"""Windowed what-if runs for the app, on the unmodified Sentinel Blu engine.

`run_members` repeats the loop of sentinel.engine.simulation.simulate (hypoxia-only, compiled kernel) but keeps
every member's daily D, F, r and bottom O2, so the app can show *paired* member-wise differences.
`tests/test_whatif_parity.py` verifies it reproduces simulate() exactly. Levers change the hourly forcing only
inside the chosen event window; everything outside the window, the members and the seeds are identical to the
baseline. All outputs: SYNTHETIC sensitivity under cached MODELLED context (prototype; timestep bias up to
~0.04 mL/L O2).
"""
from dataclasses import dataclass, replace
from functools import lru_cache
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Defaults for a local or container run: the precomputed bundle (no raw data, no remapping), a scratch root for
# the engine and a writable Numba cache. All of them can be overridden from the environment.
os.environ.setdefault('SENTINEL_FORCING_BUNDLE', str(ROOT / 'data/sim/dashboard/forcing_bundle.npz'))
os.environ.setdefault('SENTINEL_TASK22_ROOT', str(Path.home() / 'sentinel_runs'))
os.environ.setdefault('NUMBA_CACHE_DIR', str(Path.home() / 'sentinel_runs/numba_cache'))

import numpy as np
from sentinel.engine.accelerated import day_kernel, pack, food_kernel
from sentinel.engine.core import active_leaves, evidence_diet_ledger
from sentinel.engine.diet import prepare_food
from sentinel.engine.forcing import SectorForcing, load_sector, saturation
from sentinel.engine.modules.hypoxia import sector_survival
from sentinel.engine.parameters import reduced_table

DAYS = 122
# Small devices: SENTINEL_FORCING_BUNDLE points at the pipeline/export_forcing_bundle.py output (no raw data, no
# remapping); SENTINEL_CACHE_ENTRIES bounds the cached runs (about 12 MB each at 100 members).
BUNDLE = os.environ['SENTINEL_FORCING_BUNDLE']
CACHE = int(os.environ.get('SENTINEL_CACHE_ENTRIES', '64'))
T_MAX = 29.9  # A-RHO1 applicability bound is 30 C


@dataclass(frozen=True)
class Levers:
    start_day: int = 30          # day index from 2026-08-01
    duration_days: int = 7       # 3, 7 or 10
    d_above_O2: float = 0.       # mL/L added to the oxygen of the overlying water during the event
    wind_factor: float = 1.      # wind multiplier during the event (<1 = calm, less ventilation)
    d_temp: float = 0.           # whole-column warming during the event, C (saturation recomputed)

    def is_null(self):
        return self.d_above_O2 == 0 and self.wind_factor == 1 and self.d_temp == 0


def perturb(forcing, lv):
    """Copy of the sector forcing with the levers applied inside the event window only."""
    s = lv.start_day * 24
    e = min(DAYS * 24, s + lv.duration_days * 24)
    g = replace(forcing, **{k: np.array(getattr(forcing, k), dtype=float, copy=True)
                            for k in ('Tb', 'Sb', 'Ts', 'Ss', 'sat_bottom', 'above', 'wind')})
    w = slice(s, e)
    if lv.d_temp:
        Tb = np.minimum(g.Tb[w] + lv.d_temp, T_MAX)
        Ts = np.minimum(g.Ts[w] + lv.d_temp, T_MAX)
        # Keep the engine's mapped saturations and scale them by the Garcia-Gordon ratio at the new temperature.
        g.sat_bottom[w] *= saturation(Tb, g.Sb[w]) / saturation(g.Tb[w], g.Sb[w])
        g.above[w] *= saturation(Ts, g.Ss[w]) / saturation(g.Ts[w], g.Ss[w])
        g.Tb[w], g.Ts[w] = Tb, Ts
    if lv.d_above_O2:
        g.above[w] = np.maximum(g.above[w] + lv.d_above_O2, .05)
    if lv.wind_factor != 1:
        g.wind[w] = g.wind[w] * lv.wind_factor
    g.validate()
    return g


@lru_cache(maxsize=1)
def _bundle():
    z = np.load(BUNDLE, allow_pickle=False)
    return {k: z[k] for k in z.files}


def _from_bundle(key):
    b = _bundle()
    meta = json.loads(str(b['meta']))[key]
    f = SectorForcing(**{k: b[f'{key}|{k}'] for k in ('Tb', 'Sb', 'Ts', 'Ss', 'sat_bottom', 'above', 'wind')},
                      h_eff=meta['h_eff'], volume=meta['volume'], area=meta['area'], provenance=meta['provenance'])
    if f'{key}|spinup|Tb' in b:
        f.spinup = _from_bundle(f'{key}|spinup')
    return f


@lru_cache(maxsize=32)
def base_forcing(sector, case):
    return _from_bundle(f'{case}|{sector}') if BUNDLE else load_sector(sector, case)


@lru_cache(maxsize=4)
def members(n):
    if BUNDLE:
        b = _bundle()
        return {k.split('|', 1)[1]: v[:n] for k, v in b.items() if k.startswith('members|')}
    p, _ = reduced_table(n)
    return p


def run_members(case, sector, forcing, p, leaves, temperature_correction=True, reset_day=None, harvest=None):
    """simulate() loop with per-member daily outputs: arrays shaped (day, member, leaf); O2 (day, member).

    Dashboard-only options (defaults reproduce simulate() exactly):
    reset_day: populations restart from the reference state (D = F = 1, no accumulated hazard) at that day; the
               oxygen history is kept. Used to project 'from a healthy population today'.
    harvest:   (leaf, start_day, end_day, daily_fraction) extra removal of one leaf, applied to its reported
               survival and propagated through the food kernel (bottom-up: consumers lose food). INFERRED lever.
    """
    forcing.validate()
    n, l = len(p['member_id']), len(leaves)
    packed, m, tau, occ0, response_index = pack(p, leaves)
    diets = evidence_diet_ledger()
    a_sh = forcing.provenance.get('a_sh', 0.)
    food_links, ci, pi, weights, sensitivity, food_tau = prepare_food(diets, sector, leaves, p)
    D = np.ones((n, l)); F = D.copy(); H = np.zeros_like(D); occ_sum = np.zeros_like(D); occ_min = np.ones_like(D)
    O = forcing.sat_bottom[0] * p['initial_fraction']; minimum = O.copy(); minhour = np.zeros(n)
    clamps = np.zeros((n, l, 2)); budget = np.zeros((n, 8))

    def run_day(day, f, biology=True):
        return day_kernel(day, 1., case == 'H-OM', temperature_correction, O, D, H, occ_sum, occ_min, minimum, minhour,
                          budget, clamps, packed, m, tau, occ0, response_index, f.Tb, f.Sb, f.Ts, f.Ss, f.sat_bottom,
                          f.above, f.wind, f.h_eff, f.provenance.get('om_multiplier', 1.),
                          f.provenance.get('ventilation_multiplier', 1.), biology, a_sh)
    if case == 'B0':
        f = forcing.spinup
        O[:] = f.sat_bottom[0] * p['initial_fraction']
        for _ in range(2):
            for day in range(365):
                run_day(day, f, False)
        minimum[:] = O; budget[:] = 0
    out = dict(D=np.empty((DAYS, n, l)), F=np.empty((DAYS, n, l)), r=np.empty((DAYS, n, l)), O2_b=np.empty((DAYS, n)),
               hours_below=np.empty((DAYS, n, 3)))
    kept = np.ones((n, l))
    h_leaf = list(leaves).index(harvest[0]) if harvest and harvest[0] in leaves else None
    for day in range(DAYS):
        if reset_day is not None and day == reset_day:
            D[:] = 1; H[:] = 0; occ_sum[:] = 0; occ_min[:] = 1; clamps[:] = 0; F = np.ones((n, l)); kept[:] = 1
        hours, *_ = run_day(day, forcing)
        if h_leaf is not None and harvest[1] <= day < harvest[2]:
            kept[:, h_leaf] *= 1 - harvest[3]
        reported = sector_survival(D, leaves, a_sh) * kept
        month = 0 if day < 31 else 1 if day < 61 else 2 if day < 92 else 3
        F, _, _ = food_kernel(reported, F, ci, pi, weights[month], sensitivity, food_tau)
        out['D'][day], out['F'][day], out['r'][day] = reported, F, reported * F
        out['O2_b'][day] = O
        out['hours_below'][day] = hours
    out['leaves'] = list(leaves)
    return out


@lru_cache(maxsize=CACHE)
def baseline(case, sector, n, reset_day=None):
    return run_members(case, sector, base_forcing(sector, case), members(n), tuple(active_leaves(sector)), reset_day=reset_day)


def scenario(case, sector, lv, n=100):
    """Baseline and perturbed member-wise runs for one sector (baseline cached)."""
    base = baseline(case, sector, n)
    if lv.is_null():
        return base, base
    pert = run_members(case, sector, perturb(base_forcing(sector, case), lv), members(n), tuple(active_leaves(sector)))
    return base, pert


def projection(case, sector, start_day, lv=None, harvest=None, n=100):
    """Healthy-start projection from start_day: (reference run, perturbed run); perturbed is None without levers/harvest."""
    base = baseline(case, sector, n, start_day)
    if (lv is None or lv.is_null()) and harvest is None:
        return base, None
    forcing = base_forcing(sector, case) if lv is None or lv.is_null() else perturb(base_forcing(sector, case), lv)
    pert = run_members(case, sector, forcing, members(n), tuple(active_leaves(sector)), reset_day=start_day, harvest=harvest)
    return base, pert
