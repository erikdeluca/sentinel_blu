"""Smoke test of the current demo app (``dashboard_demo/app.py``) with ``streamlit.testing.v1.AppTest``.

The app has two entry points (mussel farmer, institutions); each one runs the engine before its first rerun, so the
timeout is generous. The test only asserts that the pages render and that the simulation buttons produce a result:
it is a safety net for the shared modules, not a check of the layout.
"""
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / 'dashboard_demo' / 'app.py'
TIMEOUT = 300


def open_app():
    return AppTest.from_file(str(APP), default_timeout=TIMEOUT).run()


def clicks(at, label):
    return [button for button in at.button if button.label == label]


def test_login_screen_renders():
    at = open_app()
    assert not at.exception
    assert [button.label for button in at.button] == ['Accedi', 'Accedi']


def test_farm_view_and_mussel_projection():
    at = open_app()
    at.button(key='login_farm').click().run()
    assert not at.exception
    assert any('Situazione di' in markdown.value for markdown in at.markdown)
    simulate = clicks(at, 'Simula i prossimi giorni')
    assert len(simulate) == 1
    simulate[0].click().run()
    assert not at.exception
    base, pert = at.session_state['farm_sim']
    assert base['r'].shape[0] == pert['r'].shape[0] == 122


def test_policy_view_renders():
    at = open_app()
    at.button(key='login_uni').click().run()
    assert not at.exception
    assert [tab.label for tab in at.tabs] == ['Rete trofica e condizioni', 'Simulazione']
    assert [box.label for box in at.selectbox] == ['Specie pescata', 'Intensità di pesca']
