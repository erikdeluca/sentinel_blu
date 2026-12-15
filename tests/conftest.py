"""Shared pytest setup: the whole suite runs off the prebuilt forcing bundle.

``dashboard/whatif.py`` reads ``SENTINEL_FORCING_BUNDLE`` at import time, so it is set here, before any test imports
it. With the bundle the tests need no raw data, and ``sentinel/engine/forcing.py`` never remaps the forcing; that
remapping is what writes a ``forcing-cache`` directory (``deploy/warmup.py`` guards against it the same way).
The scratch root for the engine points at a temporary directory so nothing lands in the home directory.
"""
import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / 'data' / 'sim' / 'dashboard' / 'forcing_bundle.npz'

# Engine scratch root: anything it would cache must land here.
TASK22_ROOT = Path(tempfile.mkdtemp(prefix='sentinel-tests-'))
atexit.register(shutil.rmtree, TASK22_ROOT, ignore_errors=True)

os.environ['SENTINEL_FORCING_BUNDLE'] = str(BUNDLE)
os.environ['SENTINEL_TASK22_ROOT'] = str(TASK22_ROOT)
# Bound the lru_cache of dashboard/whatif.py: the full golden suite needs ~30 runs of ~12 MB each.
os.environ.setdefault('SENTINEL_CACHE_ENTRIES', '8')

for _path in (ROOT / 'dashboard', ROOT / 'dashboard_demo', ROOT):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))
