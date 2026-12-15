"""Institutions view, overfishing scenario: one species is overfished in one sector and the effects cascade."""
from datetime import timedelta

import plotly.graph_objects as go
import streamlit as st

from app.lib import whatif
from app.lib.charts import band, network_page, style
from app.lib.data import CASE, DATES, DAYS, FARM, SETTORI, SIM_START, START, change_at, it_date, nome, with_proxy
from app.lib.ui import C, card, keep_widget_state, kpi, sector_picker

ss = st.session_state

TARGETS = {'H_ANCH': 'Acciuga', 'H_SARD': 'Sardina', 'H_DEM': 'Pesci di fondo', 'H_PRED': 'Pesci predatori'}
INTENSITY = {'Elevata': .03, 'Molto elevata': .06, 'Estrema': .10}
DURATIONS = [10, 20, 30]


def fishing_result(sim):
    (base, pert), tgt, s0 = sim['run'], sim['target'], sim['start']
    t_end = min(s0 + sim['days'] + 10, DAYS - 1)
    ch = change_at(base, pert, t_end)
    j = base['leaves'].index(tgt)
    collateral = sorted(((v, k) for k, v in ch.items() if k != tgt and v < -.5))
    with_v, without_v = 100 * float(pert['r'][t_end, :, j].mean()), 100 * float(base['r'][t_end, :, j].mean())
    k1, k2, k3 = st.columns(3)
    with k1:
        kpi(TARGETS[tgt], f"{ch[tgt]:.0f} punti", f'{SETTORI[sim["sector"]]}, 10 giorni dopo la fine della pesca',
            'alert' if ch[tgt] < -50 else 'watch')
    with k2:
        kpi('Specie colpite di riflesso', str(len(collateral)),
            ', '.join(nome(k) for _, k in collateral[:3]) or 'nessuna', 'watch' if collateral else 'good')
    with k3:
        worst = collateral[0] if collateral else (0, None)
        kpi('Effetto più forte a cascata', f'{worst[0]:.0f} punti' if worst[1] else '0', nome(worst[1]) if worst[1] else '—',
            'watch' if worst[1] else 'good')
    st.markdown(f"<div class='sb-card'><p style='margin:0;font-size:1rem;line-height:1.5;color:{C['text']}'><b>Come leggere i punti.</b> "
                "Ogni popolazione ha un indice di salute: 100 è la sua abbondanza normale, 0 la scomparsa locale. "
                f"Per {TARGETS[tgt].lower()}, 10 giorni dopo la fine della pesca, l'indice è {with_v:.0f} contro {without_v:.0f} "
                f"senza pesca: la differenza, {ch[tgt]:.0f} punti, è l'effetto della pesca.</p></div>".replace('-', '−'),
                unsafe_allow_html=True)
    left, right = st.columns([1.4, 1])
    with left:
        fig = go.Figure()
        x = DATES[s0:t_end + 1]
        band(fig, x, pert['r'][s0:t_end + 1, :, j], TARGETS[tgt], C['alert'], scale=100)
        for i, (_, k) in enumerate(collateral[:3]):
            jj = base['leaves'].index(k)
            band(fig, x, pert['r'][s0:t_end + 1, :, jj], nome(k), ['#f59e0b', '#7c3aed', '#0ea5e9'][i], scale=100)
        fig.add_vrect(x0=DATES[s0], x1=DATES[min(s0 + sim['days'], DAYS - 1)], fillcolor=C['alert'], opacity=.06, line_width=0,
                      annotation_text='periodo di pesca', annotation_font_color=C['muted'])
        style(fig, 380).update_yaxes(title='Salute della popolazione (100 = normale)', range=[0, 105])
        st.plotly_chart(fig, theme=None, key='fish_ts')
    with right:
        card('alert' if ch[tgt] < -50 else 'watch', 'VALUTAZIONE',
             f'Collasso locale di {TARGETS[tgt].lower()}' if ch[tgt] < -50 else f'Forte calo di {TARGETS[tgt].lower()}',
             f'La popolazione perde {-ch[tgt]:.0f} punti e non si riprende dopo lo stop alla pesca. '
             + (f'Ne risentono anche {", ".join(nome(k).lower() for _, k in collateral[:3])}, che se ne nutrono.' if collateral else ''))
    st.markdown("<p class='sb-h2'>Effetti sulla rete trofica</p><p class='sb-small'>Rosso: specie in calo, in rosso acceso i "
                "collegamenti tra specie entrambe in calo; grigio: non simulato. Passa sopra una specie per leggere la variazione.</p>",
                unsafe_allow_html=True)
    vals = with_proxy({k: v for k, v in ch.items()})
    st.components.v1.html(network_page(tuple(sorted(vals.items()))), height=900, scrolling=False)


keep_widget_state()
day = FARM['day']
st.markdown(f"<p class='sb-h1'>Scenario estremo: sovrapesca</p><p class='sb-sub'>Cosa succede alla rete trofica se una sola "
            f"specie viene pescata troppo in un'area del golfo &middot; situazione di {it_date(DATES[day])}</p>",
            unsafe_allow_html=True)
sec = sector_picker('fishing_map', day)
ss.setdefault('fish_target', 'H_ANCH')
ss.setdefault('fish_intensity', 'Estrema')
ss.setdefault('fish_days', 30)
ss.setdefault('fish_start', START + timedelta(days=SIM_START))
a, b, c, d = st.columns([1, 1, 1, 1.3])
target = a.selectbox('Specie pescata', list(TARGETS), format_func=lambda k: TARGETS[k], key='fish_target')
intensity = b.selectbox('Intensità di pesca', list(INTENSITY), key='fish_intensity')
days = c.segmented_control('Durata', DURATIONS, format_func=lambda v: f'{v} giorni', key='fish_days') or 30
start = d.slider('Inizio della pesca', min_value=START, max_value=START + timedelta(days=70), format='DD/MM/YYYY',
                 key='fish_start')
d0 = (start - START).days
st.markdown(f"<p class='sb-small'>Area: {SETTORI[sec]} (clicca sulla mappa per cambiarla)</p>", unsafe_allow_html=True)
if st.button('Avvia simulazione', type='primary', key='run_pesca'):
    with st.spinner('Simulazione in corso'):
        run = whatif.projection(CASE, sec, d0, harvest=(target, d0, d0 + days, INTENSITY[intensity]))
    ss.uni_sim = dict(sector=sec, start=d0, run=run, target=target, days=days)
sim = ss.get('uni_sim')
if sim and sim['sector'] == sec:
    fishing_result(sim)
