"""Build-time warm-up: compile the engine (numba cache) and run the demo's default cases from the forcing bundle."""
from pathlib import Path
import os
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'dashboard'))
import whatif  # noqa: E402

assert whatif.BUNDLE and Path(whatif.BUNDLE).exists(), 'SENTINEL_FORCING_BUNDLE must point to forcing_bundle.npz'
t0 = time.perf_counter()
base, calm = whatif.projection('H-obs', 'S2', 104, lv=whatif.Levers(start_day=104, duration_days=10, wind_factor=.3, d_above_O2=-1.))
print(f'compile + mussel-farm projection: {time.perf_counter() - t0:.1f} s', flush=True)
t = time.perf_counter()
whatif.projection('H-obs', 'S6', 31, harvest=('H_ANCH', 31, 61, .10))
print(f'overfishing projection: {time.perf_counter() - t:.1f} s', flush=True)
cache = Path(os.environ['SENTINEL_TASK22_ROOT']) / 'forcing-cache'
assert not cache.exists() or not any(cache.iterdir()), 'forcing was remapped: the bundle was not used'
print(f'warm-up complete in {time.perf_counter() - t0:.0f} s (no forcing remapped)')
