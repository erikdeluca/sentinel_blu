"""Layout checks for the single ``app/`` folder: recomputed paths, assets and the defaults set in code.

Every moved module recomputed ``ROOT`` from its own location, so these tests pin the resulting paths: a module
that moves again without updating ``ROOT`` fails here, instead of silently loading the wrong data file at run time.
"""
import json
import os
from pathlib import Path
import subprocess
import sys

from app.lib import network, rete, whatif

ROOT = Path(__file__).resolve().parents[1]


def test_root_points_at_the_repository_root():
    assert ROOT == Path(whatif.__file__).resolve().parents[2]
    assert whatif.ROOT == network.ROOT == ROOT
    assert (ROOT / 'app' / 'streamlit_app.py').is_file()
    assert (ROOT / 'pipeline' / 'export_forcing_bundle.py').is_file()
    assert (ROOT / 'pyproject.toml').is_file()


def test_modules_find_the_data_and_the_assets():
    assert Path(whatif.BUNDLE) == ROOT / 'data' / 'sim' / 'dashboard' / 'forcing_bundle.npz'
    assert rete.SRC == ROOT / 'app' / 'assets' / 'food_web.html' and rete.SRC.is_file()
    graph = network.graph()
    assert graph['leaves'] and graph['feed_edges'] and graph['nodes']


def test_engine_defaults_are_set_by_the_code():
    """With no SENTINEL_*/NUMBA_* variable in the environment, importing the wrapper sets usable defaults."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(('SENTINEL_', 'NUMBA_'))}
    code = ('import json, os\nimport app.lib.whatif as w\n'
            "print(json.dumps([w.BUNDLE, str(w.ROOT), os.environ['SENTINEL_TASK22_ROOT'], os.environ['NUMBA_CACHE_DIR']]))\n")
    out = subprocess.run([sys.executable, '-c', code], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
    bundle, root, task22, numba_cache = json.loads(out.stdout)
    assert Path(bundle) == Path(root) / 'data' / 'sim' / 'dashboard' / 'forcing_bundle.npz' and Path(bundle).is_file()
    assert Path(root) == ROOT
    assert Path(task22).name == 'sentinel_runs'
    assert Path(numba_cache) == Path(task22) / 'numba_cache'
