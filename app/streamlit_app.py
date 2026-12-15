"""Sentinel Blu - demo v3 (italiano). Run: uv run python -m streamlit run app/streamlit_app.py

Entrypoint and router. Before the profile is chosen only the login page exists (hidden navigation); afterwards the
pages of the chosen profile appear in the top navigation bar, with a logout page. Views live in app/pages, shared
helpers in app/lib. Two points of view: mussel farmer (private sensors) and institutions / policy makers (public
data, trophic network and a simulator for overfishing).
"""
from pathlib import Path

import streamlit as st

from app.lib.ui import inject_css, logout

ASSETS = Path(__file__).resolve().parent / 'assets'

st.set_page_config(page_title='Sentinel Blu', layout='wide')
st.logo(str(ASSETS / 'wordmark.svg'), size='large')
inject_css()

ss = st.session_state
ss.setdefault('user', None)
ss.setdefault('loaded', False)


login_page = st.Page('pages/login.py', title='Accesso', url_path='login', default=True)
logout_page = st.Page(logout, title='Esci', icon=':material/logout:', url_path='logout')
PROFILE_PAGES = {
    'farm': [st.Page('pages/farm.py', title='Il mio allevamento', icon=':material/set_meal:', url_path='farm', default=True)],
    'uni': [st.Page('pages/gulf.py', title='Stato del golfo', icon=':material/waves:', url_path='gulf', default=True),
            st.Page('pages/fishing.py', title='Sovrapesca', icon=':material/phishing:', url_path='fishing')],
}

if ss.user is None or not ss.loaded:
    page = st.navigation([login_page], position='hidden')
else:
    page = st.navigation(PROFILE_PAGES[ss.user] + [logout_page], position='top')
page.run()
