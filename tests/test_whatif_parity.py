"""Port of the former what-if check script: the app wrapper must reproduce ``sentinel.engine.simulation.simulate``.

``whatif.run_members`` repeats the loop of ``simulate`` but keeps every member's daily outputs; the app's paired
member-wise differences are only valid if the two agree exactly. The levers must also leave everything
outside the event window untouched.
"""
import os
from pathlib import Path

import numpy as np
import pytest

from app.lib import whatif
from sentinel.engine.core import active_leaves
from sentinel.engine.simulation import simulate

Q = [.05, .25, .5, .75, .95]
CASES = [('H-OM', 'S6'), ('B0', 'S4')]


@pytest.mark.parametrize('case,sector', CASES)
def test_run_members_reproduces_simulate(case, sector):
    forcing = whatif.base_forcing(sector, case)
    p = whatif.members(100)
    leaves = active_leaves(sector)
    reference = simulate(case, sector, forcing, p, leaves)
    mine = whatif.run_members(case, sector, forcing, p, tuple(leaves))
    for var in ('D', 'F', 'r', 'O2_b'):
        quantiles = np.moveaxis(np.quantile(mine[var], Q, axis=1), 0, 1)
        assert np.array_equal(quantiles, reference['daily'][var]), (
            case, sector, var, np.max(abs(quantiles - reference['daily'][var])))
    assert np.array_equal(mine['r'][-1], reference['metrics']['r'])


def test_scenario_changes_only_the_event_window():
    levers = whatif.Levers(start_day=40, duration_days=7, d_above_O2=-1.5, wind_factor=.3, d_temp=1.)
    base, pert = whatif.scenario('H-obs', 'S6', levers)
    end = levers.start_day + levers.duration_days
    assert np.array_equal(pert['r'][:levers.start_day], base['r'][:levers.start_day])
    assert np.array_equal(pert['O2_b'][:levers.start_day], base['O2_b'][:levers.start_day])
    assert pert['leaves'] == base['leaves']
    # Inside the window the calm, warmer, oxygen-poorer forcing must bite: lower bottom O2 and lower survival.
    assert np.median(pert['O2_b'][end]) < np.median(base['O2_b'][end])
    assert np.median(pert['O2_b'][levers.start_day:end]) < np.median(base['O2_b'][levers.start_day:end])
    delta = np.median(pert['r'][end] - base['r'][end], axis=0)
    assert np.isfinite(delta).all()
    assert delta.min() < 0


def test_forcing_bundle_is_used_and_nothing_is_remapped():
    """The suite must not touch raw data: the bundle is loaded and no forcing-cache is written."""
    assert whatif.BUNDLE and Path(whatif.BUNDLE).is_file()
    cache = Path(os.environ['SENTINEL_TASK22_ROOT']) / 'forcing-cache'
    assert not cache.exists() or not any(cache.iterdir()), f'forcing was remapped: {cache}'
