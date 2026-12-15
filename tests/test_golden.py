"""Golden regression snapshots: the engine must still reproduce ``tests/golden`` (see make_golden.py).

The snapshots were generated on the Raspberry Pi (ARM64), where the comparison is exact equality. GitHub runners are
x86_64, where libm and numpy are allowed to differ in the last bits, so there the comparison is ``allclose(rtol=1e-12)``.
Either way a real change in the simulation is orders of magnitude larger than that tolerance.
"""
import platform

import numpy as np
import pytest

from tests.make_golden import (CASES, GOLDEN, SECTORS, baseline_run, expected_keys, flatten, scenario_runs,
                               warmup_projections)

EXACT = platform.machine().lower() in ('aarch64', 'arm64')
RTOL = 1e-12


def load(name):
    with np.load(GOLDEN / f'{name}.npz', allow_pickle=False) as snapshot:
        return {key: snapshot[key] for key in snapshot.files}


def assert_matches(name, groups):
    golden = load(name)
    for key, got in flatten(groups).items():
        assert key in golden, f'{name}.npz has no snapshot {key!r}; regenerate with python -m tests.make_golden'
        want = golden[key]
        assert got.shape == want.shape, f'{key}: shape {got.shape} != {want.shape}'
        if want.dtype.kind in 'US':
            assert np.array_equal(got, want), f'{key}: leaf order changed ({got} != {want})'
        elif EXACT:
            assert np.array_equal(got, want), f'{key}: not bit-identical, max |diff| = {np.max(np.abs(got - want))!r}'
        else:
            assert np.allclose(got, want, rtol=RTOL), (f'{key}: max rel diff = '
                                                       f'{np.max(np.abs(got - want) / np.maximum(np.abs(want), 1e-300)):.3e}')


def test_snapshots_are_complete():
    """Every run the suite is meant to cover is present, with all its variables."""
    for name, keys in expected_keys().items():
        assert sorted(load(name)) == sorted(keys), f'{name}.npz does not hold exactly the expected {len(keys)} arrays'


@pytest.mark.parametrize('case', CASES)
@pytest.mark.parametrize('sector', SECTORS)
def test_baseline(case, sector):
    assert_matches('baselines', {(case, sector): baseline_run(case, sector)})


def test_warmup_projections():
    assert_matches('warmup_projections', warmup_projections())


def test_scenario():
    assert_matches('scenario', scenario_runs())
