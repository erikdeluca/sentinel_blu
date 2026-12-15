"""Rebuild the forcing from the downloaded raw data and compare it with data/sim/dashboard/forcing_bundle.npz.

Prints the maximum absolute deviation per forcing variable. A new download is not byte-identical to the original
one, so the sha256 hashes stored in the bundle are informational only; the ERA5 point also matters (see
config/data_sources.toml). The mapped-forcing cache is keyed by the raw-file hashes, so changed files are recomputed.
Run from the repository root:  uv run --group data python -m pipeline.verify_raw [--bundle PATH]
"""
from pathlib import Path
import argparse
import os
import sys

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault('SENTINEL_TASK22_ROOT', str(Path.home() / 'sentinel_runs'))
os.environ.setdefault('NUMBA_CACHE_DIR', str(Path.home() / 'sentinel_runs/numba_cache'))

import numpy as np
from sentinel.engine.core import CASES, SECTORS
from sentinel.engine.forcing import load_sector

FIELDS = ('Tb', 'Sb', 'Ts', 'Ss', 'sat_bottom', 'above', 'wind')


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--bundle', default=str(ROOT / 'data/sim/dashboard/forcing_bundle.npz'))
    args = ap.parse_args()
    worst = {name: 0.0 for name in FIELDS}
    where = {name: '' for name in FIELDS}
    with np.load(args.bundle, allow_pickle=False) as bundle:
        for case in CASES:
            for sector in SECTORS:
                f = load_sector(sector, case)
                sets = [(f'{case}|{sector}', f)] + ([(f'{case}|{sector}|spinup', f.spinup)] if f.spinup is not None else [])
                for key, forcing in sets:
                    for name in FIELDS:
                        new, old = np.asarray(getattr(forcing, name), dtype=float), bundle[f'{key}|{name}']
                        if new.shape != old.shape:
                            print(f'shape mismatch {key}|{name}: {new.shape} vs {old.shape}')
                            return 1
                        d = float(np.max(np.abs(new - old)))
                        if d > worst[name]:
                            worst[name], where[name] = d, key
            print(f'compared {case}', flush=True)
    print(f'\n{"variable":<12}{"max |raw - bundle|":>22}  at')
    for name in FIELDS:
        print(f'{name:<12}{worst[name]:>22.6g}  {where[name]}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
