"""Generate the golden regression snapshots in ``tests/golden`` from the current engine behaviour.

Run from the repository root, on the Raspberry Pi (the snapshots are the ARM64 baseline):

    uv run python tests/make_golden.py

The snapshots freeze, before any refactoring:
  * ``whatif.baseline`` for the 3 cases x 7 sectors;
  * the two ``whatif.projection`` runs of the build-time warm-up (``deploy/warmup.py``: mussel farm + overfishing);
  * one ``whatif.scenario`` (the S6 event used by ``dashboard/check_whatif.py``).

Each run is stored as member quantiles per day (see ``fingerprint``). The quantile levels are linear combinations of
two neighbouring order statistics, so they are computed exactly from the member values: a change in the simulation
still shows up in the last bits, while the files stay small (~120 kB per run instead of ~12 MB of raw arrays).
"""
from pathlib import Path
import os
import sys

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault('SENTINEL_FORCING_BUNDLE', str(ROOT / 'data' / 'sim' / 'dashboard' / 'forcing_bundle.npz'))
for _path in (ROOT, ROOT / 'dashboard'):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import numpy as np
import whatif

CASES = ('B0', 'H-obs', 'H-OM')
SECTORS = tuple(f'S{i}' for i in range(1, 8))
MEMBERS = 100
Q = (0.05, 0.25, 0.5, 0.75, 0.95)
VARS = ('D', 'F', 'r', 'O2_b', 'hours_below', 'leaves')
GOLDEN = Path(__file__).resolve().parent / 'golden'

# The two projections run by deploy/warmup.py at build time.
FARM = dict(sector='S2', day=104, levers=dict(duration_days=10, wind_factor=.3, d_above_O2=-1.))
OVERFISH = dict(sector='S6', day=31, harvest=('H_ANCH', 31, 61, .10))
# The scenario printed by dashboard/check_whatif.py.
SCENARIO = dict(case='H-obs', sector='S6', levers=dict(start_day=40, duration_days=7, d_above_O2=-1.5,
                                                      wind_factor=.3, d_temp=1.))


def fingerprint(out):
    """Member quantiles per day for every reported quantity, plus the leaf order."""
    quantiles = lambda a: np.moveaxis(np.quantile(a, Q, axis=1), 0, 1)
    return {'D': quantiles(out['D']), 'F': quantiles(out['F']), 'r': quantiles(out['r']),
            'O2_b': quantiles(out['O2_b']), 'hours_below': quantiles(out['hours_below']),
            'leaves': np.array(out['leaves'], dtype='<U16')}


def baseline_run(case, sector):
    return fingerprint(whatif.baseline(case, sector, MEMBERS))


def baselines():
    return {(case, sector): baseline_run(case, sector) for case in CASES for sector in SECTORS}


def warmup_projections():
    base, calm = whatif.projection('H-obs', FARM['sector'], FARM['day'],
                                   lv=whatif.Levers(start_day=FARM['day'], **FARM['levers']))
    base2, harvest = whatif.projection('H-obs', OVERFISH['sector'], OVERFISH['day'], harvest=OVERFISH['harvest'])
    return {('farm', 'base'): fingerprint(base), ('farm', 'calm'): fingerprint(calm),
            ('overfishing', 'base'): fingerprint(base2), ('overfishing', 'harvest'): fingerprint(harvest)}


def scenario_runs():
    base, pert = whatif.scenario(SCENARIO['case'], SCENARIO['sector'], whatif.Levers(**SCENARIO['levers']),
                                 n=MEMBERS)
    return {('scenario', 'base'): fingerprint(base), ('scenario', 'pert'): fingerprint(pert)}


DATASETS = {'baselines': baselines, 'warmup_projections': warmup_projections, 'scenario': scenario_runs}


def dataset_prefixes():
    """The runs each snapshot file must contain, as the key prefixes used in the ``.npz`` files."""
    return {
        'baselines': [(case, sector) for case in CASES for sector in SECTORS],
        'warmup_projections': [('farm', 'base'), ('farm', 'calm'), ('overfishing', 'base'), ('overfishing', 'harvest')],
        'scenario': [('scenario', 'base'), ('scenario', 'pert')],
    }


def flatten(groups):
    """``{(prefix...): {var: array}}`` -> ``{'prefix|...|var': array}``."""
    return {'|'.join(prefix) + '|' + name: value
            for prefix, values in groups.items() for name, value in values.items()}


def expected_keys():
    """Every key the snapshot files must hold, independent of the simulation."""
    return {name: {f'{"|".join(prefix)}|{var}' for prefix in prefixes for var in VARS}
            for name, prefixes in dataset_prefixes().items()}


def main():
    GOLDEN.mkdir(exist_ok=True)
    for name, build in DATASETS.items():
        groups = build()
        assert sorted(groups) == sorted(dataset_prefixes()[name]), f'{name}: unexpected runs {sorted(groups)}'
        np.savez_compressed(GOLDEN / f'{name}.npz', **flatten(groups))
        print(f'{name}.npz: {len(groups)} runs -> {len(flatten(groups))} arrays')
    for path in sorted(GOLDEN.glob('*.npz')):
        print(f'  {path.name}: {path.stat().st_size / 1024:.0f} kB')


if __name__ == '__main__':
    main()
