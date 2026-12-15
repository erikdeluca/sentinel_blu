"""Login page: profile choice, then a short loading screen that warms the baseline run of the chosen profile."""
import time

import streamlit as st

from app.lib import whatif
from app.lib.data import CASE, FARM, SIM_START, USERS

ss = st.session_state


def loading():
    u = USERS[ss.user]
    st.markdown('<style>[data-stale="true"]{display:none !important;}</style>', unsafe_allow_html=True)
    st.markdown("<div style='height:16vh'></div>", unsafe_allow_html=True)
    _, mid, _ = st.columns([1, 1.4, 1])
    with mid:
        st.markdown(f"<p class='sb-logo' style='text-align:center'>SENTINEL BLU</p>"
                    f"<p class='sb-h1' style='text-align:center'>Buongiorno, {u['title']}</p>", unsafe_allow_html=True)
        bar = st.progress(0, text='Accesso in corso')
        steps = {'farm': ['Lettura dei sensori in allevamento', 'Aggiornamento dello stato del golfo', 'Preparazione della previsione'],
                 'uni': ['Lettura dei dati Copernicus ed ERA5', 'Aggiornamento dello stato del golfo', 'Caricamento della rete trofica']}[ss.user]
        for i, text in enumerate(steps):
            bar.progress(int(100 * i / len(steps)), text=text)
            if i == 1:
                whatif.baseline(CASE, FARM['sector'], 100, FARM['day'] if ss.user == 'farm' else SIM_START)
            time.sleep(.6)
        bar.progress(100, text='Pronto')
        time.sleep(.3)
    ss.loaded = True
    st.rerun()


def login():
    st.markdown("<div style='height:6vh'></div>", unsafe_allow_html=True)
    st.markdown("<p class='sb-logo' style='text-align:center;font-size:2rem'>SENTINEL BLU</p>"
                "<p class='sb-sub' style='text-align:center'>Il gemello digitale del Golfo di Trieste</p>",
                unsafe_allow_html=True)
    st.markdown("<div style='height:3vh'></div>", unsafe_allow_html=True)
    cols = st.columns([.8, 1, 1, .8])
    for col, key in zip(cols[1:3], USERS):
        u = USERS[key]
        with col:
            st.markdown(f"<div class='sb-card' style='text-align:center;min-height:120px'><div class='sb-kpi-l'>{u['role']}</div>"
                        f"<div class='sb-h2'>{u['title']}</div><p class='sb-small'>{u['note']}</p></div>", unsafe_allow_html=True)
            if st.button('Accedi', key=f'login_{key}', type='primary', width='stretch'):
                ss.user = key
                ss.loaded = False
                st.rerun()
    st.markdown("<div style='height:4vh'></div><p class='sb-small' style='text-align:center'>Prototipo dimostrativo</p>",
                unsafe_allow_html=True)


if ss.user is not None and not ss.loaded:
    loading()
else:
    login()
