"""Export the precomputed inputs the dashboards need, so a small device never remaps raw Copernicus data.

Writes data/sim/dashboard/forcing_bundle.npz: the mapped hourly forcing of every sector and case (exactly what
sentinel.engine.forcing.load_sector returns, B0 spin-up included) and the 100-member parameter table used by the
what-if runs. Use it by setting SENTINEL_FORCING_BUNDLE to that path (dashboard/whatif.py then skips load_sector).
Run from the project folder:  .venv/bin/python -I dashboard/export_bundle.py
"""
from pathlib import Path
import json
import os
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('SENTINEL_TASK22_ROOT', str(Path.home() / 'sentinel_runs'))
import numpy as np  # noqa: E402
from sentinel.engine.core import CASES, SECTORS  # noqa: E402
from sentinel.engine.forcing import load_sector  # noqa: E402
from sentinel.engine.parameters import reduced_table  # noqa: E402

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
