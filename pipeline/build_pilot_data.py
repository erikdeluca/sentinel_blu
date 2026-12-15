"""Export a compact app dataset from a completed 500-member pilot run.

Usage (from the repository root):
    uv run python -m pipeline.build_pilot_data RUN_NAME
Reads  $SENTINEL_RUNS/RUN_NAME/<case>_<sector>.summary.json  (daily 5/25/50/75/95 % quantiles)
and the cached sector forcing; writes data/sim/dashboard/pilot_daily.npz and pilot_meta.json.
Everything exported is labelled: biology = SYNTHETIC sensitivity, drivers = MODELLED (Copernicus/ERA5).
"""
from pathlib import Path
import json
import os
import sys

ROOT = Path(__file__).resolve().parents[1]
# Engine scratch root and Numba cache: only needed by load_sector, overridable from the environment.
os.environ.setdefault('SENTINEL_TASK22_ROOT', str(Path.home() / 'sentinel_runs'))
os.environ.setdefault('NUMBA_CACHE_DIR', str(Path.home() / 'sentinel_runs/numba_cache'))

import numpy as np
from sentinel.engine.core import CASES, SECTORS
from sentinel.engine.forcing import load_sector

DRIVERS = ('Tb', 'Ts', 'Sb', 'Ss', 'sat_bottom', 'above', 'wind')


def daily_mean(hourly):
    return np.asarray(hourly, dtype=float).reshape(-1, 24).mean(axis=1)


def main(run_name):
    run = Path(os.environ.get('SENTINEL_RUNS', Path.home() / 'sentinel_runs')) / run_name
    if not (run / 'completed.json').exists():
        raise SystemExit(f'no completed run at {run}')
    arrays, leaves = {}, {}
    for case in CASES:
        for sector in SECTORS:
            s = json.loads((run / f'{case}_{sector}.summary.json').read_text())
            leaves[f'{case}|{sector}'] = s['leaves']
            for var in ('D', 'F', 'r'):
                arrays[f'{case}|{sector}|{var}'] = np.asarray(s['daily'][var], dtype=np.float32)  # day, quantile, leaf
            arrays[f'{case}|{sector}|O2_b'] = np.asarray(s['daily']['O2_b'], dtype=np.float32)  # day, quantile
            arrays[f'{case}|{sector}|threshold_hours'] = np.asarray(s['daily']['threshold_hours'], dtype=np.float32)
    # Drivers: B0 is the seasonal climatology (reporting segment), H-obs the 2026 event; H-OM shares H-obs physics.
    for case in ('B0', 'H-obs'):
        for sector in SECTORS:
            f = load_sector(sector, case)
            for name in DRIVERS:
                arrays[f'{case}|{sector}|drv|{name}'] = daily_mean(getattr(f, name)).astype(np.float32)
            strat = np.maximum(0, .78 * (f.Sb - f.Ss) - .20 * (f.Tb - f.Ts))  # A-RHO1 density-difference proxy, kg m-3
            arrays[f'{case}|{sector}|drv|strat'] = daily_mean(strat).astype(np.float32)
    out = ROOT / 'data/sim/dashboard'
    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out / 'pilot_daily.npz', **arrays)
    manifest = json.loads((run / 'manifest.json').read_text())
    meta = dict(run=run_name, n_members=manifest['n'], root_seed=manifest['root_seed'], start_date='2026-08-01', days=122,
                quantiles=[.05, .25, .5, .75, .95], leaves=leaves,
                labels=dict(biology='SYNTHETIC sensitivity under cached MODELLED context; not observed abundance',
                            drivers='MODELLED (Copernicus Mediterranean reanalysis/analysis, ERA5 wind); not buoy observations',
                            O2_b='MODELLED oxygen budget with SYNTHETIC parameters; first-order timestep bias up to ~0.04 mL/L'))
    (out / 'pilot_meta.json').write_text(json.dumps(meta, indent=1))
    size = (out / 'pilot_daily.npz').stat().st_size
    print(f'wrote {out}/pilot_daily.npz ({size / 1e6:.1f} MB, {len(arrays)} arrays) from {run}')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'pilot12-20261213-0923')
