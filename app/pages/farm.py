"""Mussel farmer view: sensors, map of the gulf and the 10-day projection of the oxygen at the sea bed."""
import plotly.graph_objects as go
import numpy as np
import streamlit as st

from app.lib import whatif
from app.lib.charts import band, food_web, style
from app.lib.data import (CALM, CASE, DATES, FARM, G, PROXY, SECTORS, change_at, it_date, num, o2_status, reading,
                          with_proxy)
from app.lib.ui import C, card, gulf_map, kpi, legend, lvl_colour

ss = st.session_state

day, sec = FARM['day'], FARM['sector']
today = DATES[day]
st.markdown(f"<p class='sb-h1'>Buongiorno</p><p class='sb-sub'>Situazione di {it_date(today)}</p>", unsafe_allow_html=True)
colours = {s: lvl_colour(o2_status(s, day)) for s in SECTORS}
gulf_map(colours, selected=[sec], farm=True, key='farm_map')
legend([(C['good'], 'Nella norma'), (C['watch'], 'Da tenere d\'occhio'), (C['alert'], 'Critico'), (C['farm'], 'Il tuo allevamento (area tratteggiata)')])
o2 = reading(sec, 'O2_b'); o2_now, o2_prev = float(o2[day]), float(o2[day - 3])
st.markdown("<p class='sb-h2'>I dati dai tuoi sensori</p>", unsafe_allow_html=True)
a, b, c, d = st.columns(4)
with a:
    card('watch', 'DA TENERE D\'OCCHIO', 'Ossigeno in calo',
         'Oggi non è un problema, ma potrebbe diventarlo nei prossimi giorni.', eq=True)
with b:
    kpi('Ossigeno sul fondale', f'{num(o2_now)} mL/L', f'{num(o2_now - o2_prev)} rispetto a 3 giorni fa', 'watch', eq=True)
with c:
    kpi('Temperatura acqua', f"{num(float(reading(sec, 'Ts')[day]))} °C", 'nella norma', 'good', eq=True)
with d:
    kpi('Vento', f"{num(float(reading(sec, 'wind')[day]))} m/s", 'mare calmo' if reading(sec, 'wind')[day] < 3 else 'moderato',
        'good', eq=True)
st.markdown('<div style="height:.4rem"></div>', unsafe_allow_html=True)
if st.button('Simula i prossimi giorni', type='primary', key='run_farm'):
    with st.spinner('Simulazione in corso'):
        ss.farm_sim = whatif.projection(CASE, sec, day, lv=whatif.Levers(start_day=day, duration_days=10, **CALM))
if 'farm_sim' not in ss:
    st.stop()
base, calm = ss.farm_sim
j = base['leaves'].index(PROXY['G_MYT'])
st.markdown("<p class='sb-h2'>Cosa può succedere nei prossimi giorni</p>", unsafe_allow_html=True)
left, right = st.columns([1.35, 1])
with left:
    x0 = day - 10
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=DATES[x0:day + 1], y=o2[x0:day + 1], name='Misurato', line=dict(color=C['text'], width=2.6)))
    band(fig, DATES[day:day + 11], base['O2_b'][day:day + 11], 'Previsione', C['accent'])
    band(fig, DATES[day:day + 11], calm['O2_b'][day:day + 11], 'Se il mare si calma', C['alert'])
    fig.add_hrect(y0=0, y1=2, fillcolor=C['alert'], opacity=.07, line_width=0)
    fig.add_hline(y=2, line=dict(color=C['alert'], dash='dot', width=1), annotation_text='soglia critica',
                  annotation_font_color=C['alert'])
    fig.add_vline(x=today, line=dict(color=C['muted'], dash='dot', width=1))
    style(fig, 360).update_yaxes(title='Ossigeno sul fondale (mL/L)', rangemode='tozero')
    st.plotly_chart(fig, theme=None, key='farm_o2')
with right:
    def risk(run, t):
        return float((run['r'][t, :, j] < .9).mean())
    rows = [(h, float(np.median(base['O2_b'][day + h])), risk(base, day + h), float(np.median(calm['O2_b'][day + h])),
             risk(calm, day + h)) for h in (3, 7, 10)]

    def cell(o, r):
        col = lvl_colour('alert' if r >= .4 else 'watch' if r >= .15 else 'good')
        return (f"<td style='padding:8px 6px;color:{C['text']}'>{num(o)} mL/L</td>"
                f"<td style='padding:8px 6px;color:{col};font-weight:700'>{r:.0%}</td>")
    head = (f"<tr style='color:{C['muted']};font-size:.75rem;text-transform:uppercase;letter-spacing:.05em'><td></td>"
            "<td colspan=2 style='padding:4px 6px'>Previsione</td><td colspan=2 style='padding:4px 6px'>Se il mare si calma</td></tr>"
            f"<tr style='color:{C['muted']};font-size:.75rem'><td></td><td style='padding:0 6px'>ossigeno</td>"
            "<td style='padding:0 6px'>rischio mitili</td><td style='padding:0 6px'>ossigeno</td><td style='padding:0 6px'>rischio mitili</td></tr>")
    body = ''.join(f"<tr style='border-top:1px solid {C['border']}'><td style='padding:8px 6px;color:{C['muted']}'>Fra {h} giorni</td>"
                   + cell(ob, rb) + cell(oc, rc) + '</tr>' for h, ob, rb, oc, rc in rows)
    st.markdown(f"<div class='sb-card'><p style='font-size:1.08rem;line-height:1.4;margin:0 0 10px 0;color:{C['text']}'>"
                "<b>Rischio mitili</b>: probabilità di perdere più del 10% del prodotto.</p>"
                f"<table style='width:100%;border-collapse:collapse'>{head}{body}</table></div>", unsafe_allow_html=True)
    _, ob, rb, oc, rc = rows[-1]
    if ob >= 2 and np.median(base['r'][day + 10, :, j]) > .95:
        card('watch', 'VALUTAZIONE', 'Probabilmente nessun danno, ma il rischio cresce',
             f'Nello scenario più probabile i mitili non subiscono danni. Il rischio di perdite oltre il 10% sale al {rb:.0%} '
             f'fra 10 giorni, e al {rc:.0%} se il mare si calma. Conviene anticipare la raccolta del prodotto pronto e '
             'controllare il sensore ogni giorno.')
    else:
        card('alert', 'VALUTAZIONE', 'Rischio concreto nei prossimi giorni',
             f'L\'ossigeno scende sotto la soglia critica. Rischio di perdite oltre il 10%: {rb:.0%} '
             f'({rc:.0%} se il mare si calma). Conviene raccogliere il prodotto pronto.')
vals = with_proxy(change_at(base, calm, day + 10))
st.plotly_chart(food_web({k: vals.get(k) for k in G['leaves']}, highlight=['G_MYT'], height=480,
                         title='Chi altro ne risente, fra 10 giorni se il mare si calma'), theme=None, key='farm_web')


