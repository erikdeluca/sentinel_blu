"""Smoke test of the multipage app (``app/streamlit_app.py``) with ``streamlit.testing.v1.AppTest``.

Before login only the login page exists; each profile then gets its own pages plus a logout page. The tests log in with
both profiles, switch through every page and check that the session state and the chosen parameters survive the
page changes. The engine runs on the first simulation, so the timeout is generous. The assertions are a safety net for
the shared modules, not a check of the layout.
"""
from datetime import date
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / 'app' / 'streamlit_app.py'
TIMEOUT = 300


def open_app():
    return AppTest.from_file(str(APP), default_timeout=TIMEOUT).run()


FIRST_PAGE = {'login_farm': 'pages/farm.py', 'login_uni': 'pages/gulf.py'}


def login(key):
    """Click the login button, then open the profile's first page (AppTest keeps rendering the page it finished on)."""
    at = open_app()
    at.button(key=key).click().run()
    assert not at.exception
    assert at.session_state['loaded']
    return goto(at, FIRST_PAGE[key])


def goto(at, path):
    at.switch_page(path).run()
    assert not at.exception
    return at


def headline(at):
    return ' '.join(markdown.value for markdown in at.markdown)


def test_login_screen_renders():
    at = open_app()
    assert not at.exception
    assert [button.label for button in at.button] == ['Accedi', 'Accedi']
    assert at.session_state['user'] is None


def test_farm_profile_pages_and_mussel_projection():
    at = login('login_farm')
    assert at.session_state['user'] == 'farm' and at.session_state['loaded']
    assert 'Situazione di' in headline(at)
    at.button(key='run_farm').click().run()
    assert not at.exception
    base, pert = at.session_state['farm_sim']
    assert base['r'].shape[0] == pert['r'].shape[0] == 122
    # The projection is session state: it survives a round trip through the page router.
    goto(at, 'pages/farm.py')
    assert at.session_state['farm_sim'] is not None
    assert 'Rischio mitili' in headline(at)


def test_institutions_profile_pages():
    at = login('login_uni')
    assert at.session_state['user'] == 'uni'
    assert 'Stato del Golfo di Trieste' in headline(at)
    assert at.selectbox == [] and not at.tabs
    goto(at, 'pages/fishing.py')
    assert [box.label for box in at.selectbox] == ['Specie pescata', 'Intensità di pesca']
    goto(at, 'pages/gulf.py')
    assert 'Stato del Golfo di Trieste' in headline(at)


def test_institutions_parameters_survive_page_change():
    at = login('login_uni')
    goto(at, 'pages/fishing.py')
    at.selectbox(key='fish_target').select('H_SARD')
    at.selectbox(key='fish_intensity').select('Elevata')
    at.slider(key='fish_start').set_value(date(2026, 9, 15))
    at.run()
    assert not at.exception
    at.button(key='run_pesca').click().run()
    assert not at.exception
    assert at.session_state['uni_sim']['target'] == 'H_SARD'
    goto(at, 'pages/gulf.py')
    goto(at, 'pages/fishing.py')
    assert at.selectbox(key='fish_target').value == 'H_SARD'
    assert at.selectbox(key='fish_intensity').value == 'Elevata'
    assert at.slider(key='fish_start').value == date(2026, 9, 15)
    assert at.session_state['uni_sim']['target'] == 'H_SARD'


def logout_app():
    import streamlit as st

    from app.lib.ui import logout

    if 'user' in st.session_state:
        logout()
    st.write('logged out')


def test_logout_clears_the_session():
    # AppTest cannot open a callable page by path, so the logout function behind the page is run on its own.
    at = AppTest.from_function(logout_app, default_timeout=TIMEOUT)
    at.session_state['user'] = 'uni'
    at.session_state['uni_sim'] = {'target': 'H_SARD'}
    at.run()
    assert not at.exception
    assert 'user' not in at.session_state and 'uni_sim' not in at.session_state
    assert [text.value for text in at.text] == ['logged out'] or at.markdown[0].value == 'logged out'
