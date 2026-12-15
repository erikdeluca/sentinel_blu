"""Export the precomputed inputs the app needs, so a small device never remaps raw Copernicus data.

Writes data/sim/dashboard/forcing_bundle.npz: the mapped hourly forcing of every sector and case (exactly what
sentinel.engine.forcing.load_sector returns, B0 spin-up included) and the 100-member parameter table used by the
what-if runs. app/lib/whatif.py reads SENTINEL_FORCING_BUNDLE, whose default is that path, and then skips
load_sector.
Run from the repository root:  uv run python -m pipeline.export_forcing_bundle
"""
from pathlib import Path
import json
import os

ROOT = Path(__file__).resolve().parents[1]
# Engine scratch root and Numba cache: only needed by load_sector/reduced_table, overridable from the environment.
os.environ.setdefault('SENTINEL_TASK22_ROOT', str(Path.home() / 'sentinel_runs'))
os.environ.setdefault('NUMBA_CACHE_DIR', str(Path.home() / 'sentinel_runs/numba_cache'))

import numpy as np
from sentinel.engine.core import CASES, SECTORS
from sentinel.engine.forcing import load_sector
from sentinel.engine.parameters import reduced_table

FIELDS = ('Tb', 'Sb', 'Ts', 'Ss', 'sat_bottom', 'above', 'wind')


def jsonable(o):
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    return str(o)


def put(arrays, meta, key, f):
    for name in FIELDS:
        arrays[f'{key}|{name}'] = np.asarray(getattr(f, name), dtype=np.float64)
    meta[key] = dict(h_eff=float(f.h_eff), volume=float(f.volume), area=float(f.area),
                     provenance=json.loads(json.dumps(f.provenance, default=jsonable)))


def main():
    arrays, meta = {}, {}
    for case in CASES:
        for sector in SECTORS:
            f = load_sector(sector, case)
            put(arrays, meta, f'{case}|{sector}', f)
            if f.spinup is not None:
                put(arrays, meta, f'{case}|{sector}|spinup', f.spinup)
    p, _ = reduced_table(100)
    for k, v in p.items():
        arrays[f'members|{k}'] = np.asarray(v)
    arrays['meta'] = np.array(json.dumps(meta))
    out = ROOT / 'data/sim/dashboard/forcing_bundle.npz'
    np.savez_compressed(out, **arrays)
    print(f'wrote {out} ({out.stat().st_size / 1e6:.1f} MB, {len(meta)} forcing sets, {len(p["member_id"])} members)')


if __name__ == '__main__':
    main()
