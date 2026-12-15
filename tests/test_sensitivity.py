"""Port of the former sensitivity check script: how the levers move r, depending on the event start date.

The script was a diagnostic for choosing the app defaults; the invariants it implies are what matters as a test:
an event leaves everything before its window bit-identical, lowers bottom oxygen inside the window, and changes
survival there. The exact numbers are frozen in ``tests/golden``.
"""
import numpy as np
import pytest

from app.lib import whatif

CASE, SECTOR = 'H-obs', 'S6'
STARTS = (0, 7, 14, 30, 45, 60, 90)
LEVERS = dict(duration_days=7, d_above_O2=-1.5, wind_factor=.3, d_temp=1.)


@pytest.mark.parametrize('start', STARTS)
def test_event_touches_only_its_own_window(start):
    levers = whatif.Levers(start_day=start, **LEVERS)
    base, pert = whatif.scenario(CASE, SECTOR, levers)
    end = start + levers.duration_days
    assert pert['leaves'] == base['leaves']
    # Outside the window the two runs share members, seeds and forcing: they must be identical.
    assert np.array_equal(pert['r'][:start], base['r'][:start])
    assert np.array_equal(pert['D'][:start], base['D'][:start])
    assert np.array_equal(pert['O2_b'][:start], base['O2_b'][:start])
    # Inside the window the calm, warmer, oxygen-poorer forcing bites.
    assert np.median(pert['O2_b'][start:end]) < np.median(base['O2_b'][start:end])
    assert not np.array_equal(pert['r'][start:end], base['r'][start:end])
    delta = np.median(pert['r'][end] - base['r'][end], axis=0)
    assert np.isfinite(delta).all()
    assert delta.min() < 0
