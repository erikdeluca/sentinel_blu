"""How strongly do the levers move r, depending on event start date? (diagnostic for choosing demo defaults)"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
import whatif  # noqa: E402

case, sector = sys.argv[1] if len(sys.argv) > 1 else 'H-obs', sys.argv[2] if len(sys.argv) > 2 else 'S6'
for start in (0, 7, 14, 30, 45, 60, 90):
    lv = whatif.Levers(start_day=start, duration_days=7, d_above_O2=-1.5, wind_factor=.3, d_temp=1.)
    base, pert = whatif.scenario(case, sector, lv)
    end = start + 7
    leaves = base['leaves']
    med_base = np.median(base['r'][end], axis=0)
    d = np.median(pert['r'][end] - base['r'][end], axis=0)
    order = np.argsort(d)[:4]
    o2b, o2p = np.median(base['O2_b'][start:end]), np.median(pert['O2_b'][start:end])
    print(f'start day {start:3d}: O2_b {o2b:.2f}->{o2p:.2f} | ' +
          ', '.join(f'{leaves[i]} r {med_base[i]:.2f} d{d[i]:+.3f}' for i in order))
