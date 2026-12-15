"""Check that dashboard/whatif.run_members reproduces sentinel.engine.simulation.simulate, and time it."""
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
from sentinel.engine.core import active_leaves  # noqa: E402
from sentinel.engine.simulation import simulate  # noqa: E402
import whatif  # noqa: E402

Q = [.05, .25, .5, .75, .95]
for case, sector in (('H-OM', 'S6'), ('B0', 'S4')):
    f = whatif.base_forcing(sector, case)
    p = whatif.members(100)
    leaves = active_leaves(sector)
    t = time.perf_counter(); ref = simulate(case, sector, f, p, leaves); t_ref = time.perf_counter() - t
    t = time.perf_counter(); mine = whatif.run_members(case, sector, f, p, tuple(leaves)); t_mine = time.perf_counter() - t
    for var in ('D', 'F', 'r'):
        q = np.moveaxis(np.quantile(mine[var], Q, axis=1), 0, 1)
        assert np.array_equal(q, ref['daily'][var]), (case, sector, var, np.max(abs(q - ref['daily'][var])))
    assert np.array_equal(np.moveaxis(np.quantile(mine['O2_b'], Q, axis=1), 0, 1), ref['daily']['O2_b'])
    assert np.array_equal(mine['r'][-1], ref['metrics']['r'])
    print(f'{case} {sector}: identical to simulate(); engine {t_ref:.2f} s, wrapper {t_mine:.2f} s')

lv = whatif.Levers(start_day=40, duration_days=7, d_above_O2=-1.5, wind_factor=.3, d_temp=1.)
t = time.perf_counter(); base, pert = whatif.scenario('H-obs', 'S6', lv); dt = time.perf_counter() - t
end = lv.start_day + lv.duration_days
d = pert['r'][end] - base['r'][end]
outside = np.max(abs(pert['r'][:lv.start_day] - base['r'][:lv.start_day]))
print(f'scenario S6 in {dt:.2f} s; changes before the window: {outside}; median dr at end of event (min leaf): {np.median(d, axis=0).min():.4f}')
print('O2_b median base vs pert at end:', float(np.median(base['O2_b'][end])), float(np.median(pert['O2_b'][end])))
