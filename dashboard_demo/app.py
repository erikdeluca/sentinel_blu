"""Sentinel Blu - demo v3 (italiano). Run: scripts/run_demo.sh  (port 8503)

Two points of view: mussel farmer (private sensors) and institutions / policy makers (public data, with the trophic
network from viz/index.html and a simulator for oxygen/climate events and overfishing).
Engine, network helpers and the what-if wrapper are shared from dashboard/. Mussels use the suspension-feeding
bivalve leaf (G_BIV_SUS) as proxy; projections restart populations from the reference state on the chosen day
(whatif.projection) while keeping the simulated oxygen history.
"""
from datetime import date, timedelta
from pathlib import Path
import json
import os
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'dashboard'))
os.environ.setdefault('SENTINEL_TASK22_ROOT', str(Path.home() / 'sentinel_runs'))
os.environ.setdefault('NUMBA_CACHE_DIR', str(Path.home() / 'sentinel_runs/numba_cache'))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
from plotly.subplots import make_subplots  # noqa: E402
import streamlit as st  # noqa: E402
import folium  # noqa: E402
from streamlit_folium import st_folium  # noqa: E402

import network as net  # noqa: E402
import rete  # noqa: E402
import whatif  # noqa: E402

st.set_page_config(page_title='Sentinel Blu', layout='wide', initial_sidebar_state='collapsed')

CASE = 'H-obs'
SECTORS = [f'S{i}' for i in range(1, 8)]
START = date(2026, 8, 1)
DAYS = 122
DATES = pd.date_range(START, periods=DAYS, freq='D')
MESI = ['gennaio', 'febbraio', 'marzo', 'aprile', 'maggio', 'giugno', 'luglio', 'agosto', 'settembre', 'ottobre',
        'novembre', 'dicembre']
GIORNI = ['lunedì', 'martedì', 'mercoledì', 'giovedì', 'venerdì', 'sabato', 'domenica']
SETTORI = {'S1': 'Foce dell\'Isonzo', 'S2': 'Panzano–Monfalcone', 'S3': 'Duino–Sistiana', 'S4': 'Miramare',
           'S5': 'Barcola–Trieste', 'S6': 'Golfo centrale', 'S7': 'Costa slovena–Pirano'}
NOMI = {
    'C_BAC': 'Batteri', 'C_CIL': 'Ciliati', 'C_HDINO': 'Dinoflagellati eterotrofi', 'C_HNF': 'Nanoflagellati',
    'C_MICZ_OTHER': 'Altro microzooplancton', 'C_NANO': 'Nanofitoplancton', 'C_NOCT': 'Noctiluca',
    'C_PICO': 'Picofitoplancton', 'D_DIAT': 'Diatomee', 'D_DINO': 'Dinoflagellati', 'D_MACRO': 'Macroalghe',
    'D_SEAG': 'Fanerogame marine', 'E_APP': 'Appendicolarie', 'E_CHAET': 'Chetognati', 'E_CLAD': 'Cladoceri',
    'E_COP': 'Copepodi', 'E_DECL': 'Larve di decapodi', 'E_ICHT': 'Uova e larve di pesci', 'E_MEROB': 'Meroplancton',
    'E_MESOZ_OTHER': 'Altro mesozooplancton', 'E_MOLL': 'Larve di molluschi', 'E_THAL': 'Salpe e dolioli',
    'F_AUR': 'Medusa quadrifoglio', 'F_HYD': 'Idromeduse', 'F_MNEM': 'Noce di mare', 'F_RHIZ': 'Polmone di mare',
    'G_BIV_OTHER': 'Altri bivalvi', 'G_BIV_SUS': 'Bivalvi filtratori', 'G_CRU_DEP': 'Crostacei detritivori',
    'G_CRU_OTHER': 'Altri crostacei', 'G_CRU_PRED': 'Granchi e crostacei predatori', 'G_ECH_OTHER': 'Altri echinodermi',
    'G_ECH_SUS': 'Echinodermi filtratori', 'G_MYT': 'Mitili', 'G_OTHER': 'Altro benthos', 'G_POLY_OTHER': 'Altri policheti',
    'G_POLY_PRED': 'Policheti predatori', 'G_POLY_SDEP': 'Policheti detritivori', 'G_POLY_SSDEP': 'Policheti scavatori',
    'G_POLY_SUS': 'Policheti filtratori', 'H_ANCH': 'Acciuga', 'H_DEM': 'Pesci di fondo', 'H_PRED': 'Pesci predatori',
    'H_SARD': 'Sardina', 'H_SPEL': 'Altri piccoli pelagici', 'H_TURS': 'Tursiope'}
STRATI = {'D': 'Produttori primari', 'C': 'Microbi', 'E': 'Zooplancton', 'F': 'Meduse', 'H': 'Pesci e mammiferi'}
PROXY = {'G_MYT': 'G_BIV_SUS'}
FARM = dict(sector='S2', name='Allevamento Mitili Panzano', day=104)
CALM = dict(wind_factor=.3, d_above_O2=-1.0, d_temp=0.0)
SIM_START = 31  # default start of institution simulations: 1 Sep 2026
USERS = {
    'farm': dict(title='Allevamento Mitili Panzano', role='Mitilicoltore', note='Sensori in allevamento'),
    'uni': dict(title='Istituzioni e policy makers', role='Settore pubblico', note='Solo dati pubblici'),
}


def it_date(d, weekday=True):
    d = pd.Timestamp(d)
    return (f'{GIORNI[d.weekday()]} ' if weekday else '') + f'{d.day} {MESI[d.month - 1]} {d.year}'


def num(v, nd=1):
    return f'{v:.{nd}f}'.replace('.', ',')


def nome(leaf):
    return NOMI.get(leaf, leaf)


# ------------------------------------------------------------------ theme and style
ss = st.session_state
ss.setdefault('dark', False)
ss.setdefault('user', None)
DARK = False  # light theme only
C = dict(bg='#0b1220' if DARK else '#f6f8fa', card='#111a2e' if DARK else '#ffffff', text='#e5e7eb' if DARK else '#0f172a',
         muted='#94a3b8' if DARK else '#64748b', border='#1f2a44' if DARK else '#e2e8f0', good='#16a34a', watch='#f59e0b',
         alert='#dc2626', accent='#38bdf8' if DARK else '#0369a1', grid='#1e293b' if DARK else '#eef2f6',
         farm='#2563eb')
st.markdown(f"""<style>
  [data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="stToolbar"],
  [data-testid="stDecoration"], [data-testid="stHeader"], footer {{display:none !important;}}
  .block-container {{padding-top:1rem; padding-bottom:2rem; max-width:1400px;}}
  .sb-logo {{font-size:1.25rem; font-weight:800; letter-spacing:.12em; color:{C['accent']}; margin:0;}}
  .sb-h1 {{font-size:1.9rem; font-weight:700; color:{C['text']}; margin:.2rem 0 0 0;}}
  .sb-h2 {{font-size:1.15rem; font-weight:650; color:{C['text']}; margin:.6rem 0 .3rem 0;}}
  .sb-sub, .stApp p.sb-sub {{color:{C['muted']} !important; font-size:1rem; margin:0 0 .4rem 0;}}
  .sb-card {{background:{C['card']}; border:1px solid {C['border']}; border-radius:14px; padding:16px 18px; margin-bottom:10px;}}
  .sb-alert {{border-left:6px solid var(--lvl);}}
  .sb-alert h4 {{margin:0 0 4px 0; font-size:1.1rem; color:{C['text']};}}
  .sb-alert p {{margin:0; color:{C['muted']}; font-size:.95rem; line-height:1.4;}}
  .sb-chip {{display:inline-block; padding:2px 10px; border-radius:999px; font-size:.75rem; font-weight:700;
            margin-bottom:6px; color:#fff !important; background:var(--lvl);}}
  .sb-kpi {{font-size:1.8rem; font-weight:700; color:{C['text']}; line-height:1.15;}}
  .sb-kpi-l {{font-size:.78rem; color:{C['muted']}; text-transform:uppercase; letter-spacing:.06em;}}
  .sb-small, .stApp p.sb-small {{font-size:.8rem !important; color:{C['muted']} !important;}}
  .sb-eq {{height:200px; overflow:hidden;}}
  .sb-legend span {{display:inline-block; width:12px; height:12px; border-radius:3px; margin:0 5px -1px 14px;}}
  <script data-goatcounter="https://erikdeluca.goatcounter.com/count" async src="//gc.zgo.at/count.js">
</script>
</style>""", unsafe_allow_html=True)
if DARK:
    st.markdown("""<style>
  .stApp, [data-testid="stAppViewContainer"], [data-testid="stBottom"] {background:#0b1220 !important;}
  .stApp :is(p, label, li, h1, h2, h3, h4, h5, [data-testid="stWidgetLabel"] *, [data-testid="stMarkdownContainer"],
             [data-baseweb="tab"] p, [data-testid="stThumbValue"], [data-testid="stSliderTickBarMin"],
             [data-testid="stSliderTickBarMax"]) {color:#e5e7eb;}
  .stApp :is([data-baseweb="select"] > div, [data-baseweb="input"], [data-baseweb="input"] > div, input,
             [data-baseweb="base-input"]) {background:#111a2e !important; color:#e5e7eb !important; border-color:#1f2a44 !important;}
  .stApp [data-baseweb="select"] > div > div {background:transparent !important;}
  [data-baseweb="select"] :is(div, span, svg) {color:#e5e7eb; fill:#e5e7eb;}
  [data-baseweb="popover"] :is(ul, li, div[role="listbox"]), [data-baseweb="menu"] {background:#111a2e !important; color:#e5e7eb !important;}
  .stApp button[kind="secondary"], .stApp [data-testid*="stBaseButton-segmented_control"] {background:#111a2e !important; color:#e5e7eb !important; border-color:#1f2a44 !important;}
  .stApp [data-testid*="stBaseButton-segmented_control"] * {color:#e5e7eb !important;}
  .stApp [data-testid="stBaseButton-segmented_controlActive"] {background:#0c4a6e !important; border-color:#38bdf8 !important;}
  [data-baseweb="tab-list"] {border-color:#1f2a44;}
</style>
<script data-goatcounter="https://erikdeluca.goatcounter.com/count" async src="//gc.zgo.at/count.js">
</script>
""", unsafe_allow_html=True)


# ------------------------------------------------------------------ data
@st.cache_resource
def load():
    data = np.load(ROOT / 'data/sim/dashboard/pilot_daily.npz')
    arrays = {k: data[k] for k in data.files}
    meta = json.loads((ROOT / 'data/sim/dashboard/pilot_meta.json').read_text())
    geo = json.loads((ROOT / 'data/spatial/sectors.geojson').read_text())
    return arrays, meta, geo


ARR, META, GEO = load()
G = net.graph()
FEATURES = {f['properties']['id']: f for f in GEO['features']}


def reading(sector, name):
    if name == 'O2_b':
        return ARR[f'{CASE}|{sector}|O2_b'][:, 2]
    return ARR[f'H-obs|{sector}|drv|{name}']


def o2_status(sector, day):
    v = float(reading(sector, 'O2_b')[day]); drop = float(reading(sector, 'O2_b')[max(day - 3, 0)]) - v
    return 'alert' if v < 2 else 'watch' if (v < 3.5 or drop > .8) else 'good'


def lvl_colour(lvl):
    return {'good': C['good'], 'watch': C['watch'], 'alert': C['alert']}[lvl]


def rings(feature):
    g = feature['geometry']
    return g['coordinates'] if g['type'] == 'Polygon' else [p[0] for p in g['coordinates']]


def inside(lon, lat, ring):
    hit = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


@st.cache_data
def interior_point(sid):
    ring = [tuple(c) for c in max(rings(FEATURES[sid]), key=len)]
    pts = np.array(ring)
    cx, cy = pts.mean(axis=0)
    xs, ys = np.linspace(pts[:, 0].min(), pts[:, 0].max(), 60), np.linspace(pts[:, 1].min(), pts[:, 1].max(), 60)
    cand = [(x, y) for x in xs for y in ys if inside(x, y, ring)]
    x, y = min(cand, key=lambda p: (p[0] - cx) ** 2 + (p[1] - cy) ** 2)
    return float(y), float(x)


MAP_CENTRE, MAP_ZOOM, MAP_HEIGHT = [45.635, 13.60], 10, 430


def gulf_map(colours, selected=(), farm=False, height=MAP_HEIGHT, key='map'):
    tiles = ('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}'
             if DARK else 'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}')
    # Fixed view, identical in every page: no zoom, no panning (sectors stay clickable).
    m = folium.Map(location=MAP_CENTRE, zoom_start=MAP_ZOOM, max_zoom=16, tiles=tiles, attr='&copy; Esri',
                   zoom_control=False, scrollWheelZoom=False, dragging=False, doubleClickZoom=False, touchZoom=False,
                   boxZoom=False, keyboard=False, )
    for sid, f in FEATURES.items():
        f = json.loads(json.dumps(f))
        f['properties']['nome'] = SETTORI[sid]
        col = colours.get(sid, C['muted'])
        ch = sid in selected
        folium.GeoJson(f, style_function=lambda _f, c=col, ch=ch: dict(fillColor=c, color=C['text'] if ch else c,
                                                                       weight=3 if ch else 1, fillOpacity=.5 if ch else .38),
                       highlight_function=lambda _f: dict(weight=4),
                       tooltip=folium.GeoJsonTooltip(['nome'], labels=False)).add_to(m)
    if farm:
        lat, lon = interior_point(FARM['sector'])
        folium.Rectangle([[lat - .007, lon - .011], [lat + .007, lon + .011]], color=C['farm'], weight=2.5, dash_array='4 4',
                         fill=True, fill_color=C['farm'], fill_opacity=.25, tooltip='Il tuo allevamento').add_to(m)
        folium.Marker((lat, lon), icon=folium.DivIcon(
            icon_size=(160, 20), icon_anchor=(-30, 30),
            html=f"<div style='font:700 13px sans-serif;color:{C['farm']};text-shadow:0 0 3px #fff'>Il tuo allevamento</div>")).add_to(m)
    out = st_folium(m, height=MAP_HEIGHT, use_container_width=True, returned_objects=['last_active_drawing'], key=key)
    return (((out or {}).get('last_active_drawing') or {}).get('properties') or {}).get('id')


def legend(items):
    st.markdown("<div class='sb-legend sb-small'>" + ''.join(f"<span style='background:{c}'></span>{t}" for c, t in items)
                + '</div>', unsafe_allow_html=True)


def card(lvl, chip, title, text, eq=False):
    st.markdown(f"<div class='sb-card sb-alert{' sb-eq' if eq else ''}' style='--lvl:{lvl_colour(lvl)}'><span class='sb-chip' style='--lvl:{lvl_colour(lvl)}'>"
                f"{chip}</span><h4>{title}</h4><p>{text}</p></div>", unsafe_allow_html=True)


def kpi(label, value, sub='', lvl=None, eq=False):
    border = f" sb-alert' style='--lvl:{lvl_colour(lvl)}'" if lvl else "'"
    st.markdown(f"<div class='sb-card{' sb-eq' if eq else ''}{border}><div class='sb-kpi-l'>{label}</div><div class='sb-kpi'>{value}</div>"
                f"<p class='sb-small'>{sub}</p></div>", unsafe_allow_html=True)


def style(fig, height):
    fig.update_layout(height=height, margin=dict(t=30, b=10, l=10, r=10), paper_bgcolor='rgba(0,0,0,0)',
                      plot_bgcolor='rgba(0,0,0,0)', legend=dict(orientation='h', y=-.15), font=dict(color=C['text']),
                      template='plotly_dark' if DARK else 'plotly_white', hovermode='x unified')
    fig.update_xaxes(gridcolor=C['grid'], tickformat='%d/%m', hoverformat='%d/%m/%Y'); fig.update_yaxes(gridcolor=C['grid'])
    return fig


def rgba(hex_colour, a):
    return f'rgba({int(hex_colour[1:3], 16)},{int(hex_colour[3:5], 16)},{int(hex_colour[5:7], 16)},{a})'


def band(fig, x, members, name, colour, scale=1., **kw):
    q = np.quantile(members, [.1, .5, .9], axis=1).T * scale
    fig.add_trace(go.Scatter(x=list(x) + list(x[::-1]), y=list(q[:, 2]) + list(q[::-1, 0]), fill='toself', hoverinfo='skip',
                             fillcolor=rgba(colour, .15), line=dict(width=0), showlegend=False), **kw)
    fig.add_trace(go.Scatter(x=x, y=q[:, 1], name=name, line=dict(color=colour, width=2.8), hovertemplate='%{y:.1f}'), **kw)


# ------------------------------------------------------------------ food web figure
ROWS = {'D': 0, 'C': 1, 'E': 2, 'F': 3, 'H': 4}


@st.cache_data
def positions():
    pos = {}
    for letter, y in ROWS.items():
        group = [x for x in G['leaves'] if x[0] == letter]
        for i, leaf in enumerate(group):
            pos[leaf] = ((i + .5) / len(group) * .62, y)
    benthos = [x for x in G['leaves'] if x[0] == 'G']
    for i, leaf in enumerate(benthos):
        pos[leaf] = (.72 + (i % 3) * .12, .3 + (i // 3) * .62)
    return pos


def food_web(values, mode, highlight=(), height=560, frames=None, title=''):
    """values: leaf -> number (health 0-100 or change in points) or None (not simulated)."""
    pos = positions()
    nodes = [x for x in G['leaves'] if values.get(x) is not None]
    off = [x for x in G['leaves'] if values.get(x) is None]
    fig = go.Figure()
    ex, ey = [], []
    for s_, t_, _ in G['feed_edges']:
        ex += [pos[s_][0], pos[t_][0], None]; ey += [pos[s_][1], pos[t_][1], None]
    fig.add_trace(go.Scatter(x=ex, y=ey, mode='lines', opacity=.5, hoverinfo='skip', showlegend=False,
                             line=dict(width=.5, color='#334155' if DARK else '#cbd5e1')))
    if mode == 'change':
        hx, hy = [], []
        for s_, t_, _ in G['feed_edges']:
            if (values.get(s_) or 0) < -2 and (values.get(t_) or 0) < -2:
                hx += [pos[s_][0], pos[t_][0], None]; hy += [pos[s_][1], pos[t_][1], None]
        fig.add_trace(go.Scatter(x=hx, y=hy, mode='lines', hoverinfo='skip', showlegend=False, line=dict(width=2.4, color=C['alert'])))
        lim = max(5., max(abs(values[n]) for n in nodes))
        marker = dict(cmin=-lim, cmax=lim, colorscale=[[0, C['alert']], [.5, '#475569' if DARK else '#e2e8f0'], [1, C['good']]],
                      colorbar=dict(title='Variazione', thickness=12, len=.6))
        tip = [f'{nome(n)}<br>{num(values[n])} punti' for n in nodes]
    else:
        marker = dict(cmin=0, cmax=100, colorscale=[[0, C['alert']], [.5, C['watch']], [1, C['good']]],
                      colorbar=dict(title='Salute', thickness=12, len=.6))
        tip = [f'{nome(n)}<br>salute {values[n]:.0f}/100' for n in nodes]
    big = set(highlight)
    show_label = [nome(n) if n in big or (mode == 'change' and values[n] < -5) else '' for n in nodes]
    fig.add_trace(go.Scatter(x=[pos[n][0] for n in nodes], y=[pos[n][1] for n in nodes], mode='markers+text', text=show_label,
                             textposition='top center', textfont=dict(color=C['text'], size=12), hovertext=tip, hoverinfo='text',
                             showlegend=False, marker=dict(size=[26 if n in big else 15 for n in nodes],
                                                           color=[values[n] for n in nodes], line=dict(width=1), **marker)))
    fig.add_trace(go.Scatter(x=[pos[n][0] for n in off], y=[pos[n][1] for n in off], mode='markers', hoverinfo='skip',
                             showlegend=False, marker=dict(size=10, color='rgba(148,163,184,.3)', line=dict(width=1, color=C['muted']))))
    for letter, y in ROWS.items():
        fig.add_annotation(x=-.02, y=y, text=STRATI[letter], showarrow=False, xanchor='right', font=dict(color=C['muted'], size=11))
    fig.add_annotation(x=.84, y=3.85, text='Fondale', showarrow=False, font=dict(color=C['muted'], size=12))
    if frames:
        node_idx = 2 if mode == 'change' else 1
        fig.frames = [go.Frame(name=k, traces=[node_idx], data=[go.Scatter(
            marker=dict(color=[v[n] for n in nodes], size=[26 if n in big else 15 for n in nodes], **marker),
            hovertext=[f'{nome(n)}<br>salute {v[n]:.0f}/100' for n in nodes])]) for k, v in frames]
        fig.update_layout(
            updatemenus=[dict(type='buttons', showactive=False, x=0, y=-.04, xanchor='left', yanchor='top',
                              buttons=[dict(label='Avvia', method='animate', args=[None, dict(frame=dict(duration=170, redraw=True),
                                                                                              fromcurrent=True, transition=dict(duration=0))]),
                                       dict(label='Pausa', method='animate', args=[[None], dict(mode='immediate', frame=dict(duration=0))])])],
            sliders=[dict(x=.12, len=.88, y=-.02, currentvalue=dict(font=dict(color=C['text'])),
                          steps=[dict(label=k, method='animate', args=[[k], dict(mode='immediate', frame=dict(duration=0, redraw=True))])
                                 for k, _ in frames])])
    fig.update_layout(height=height, margin=dict(t=30 if title else 10, b=70 if frames else 10, l=140, r=10),
                      title=dict(text=title, font=dict(size=14, color=C['text'])),
                      paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)', font=dict(color=C['text']),
                      xaxis=dict(visible=False, range=[-.03, 1.0]), yaxis=dict(visible=False, range=[-.4, 4.4]))
    return fig


def change_at(base, pert, t):
    return {leaf: float((pert['r'][t, :, j] - base['r'][t, :, j]).mean() * 100) for j, leaf in enumerate(base['leaves'])}


def with_proxy(values):
    values = dict(values)
    if PROXY['G_MYT'] in values:
        values['G_MYT'] = values[PROXY['G_MYT']]
    return values


# ------------------------------------------------------------------ top bar
def top_bar():
    a, b, c = st.columns([3, 2.6, .6])
    with a:
        st.markdown("<p class='sb-logo'>SENTINEL BLU</p>", unsafe_allow_html=True)
    with b:
        u = USERS[ss.user]
        st.markdown(f"<p class='sb-small' style='text-align:right;margin-top:.3rem'>{u['title']} &middot; {u['note']}</p>",
                    unsafe_allow_html=True)
    with c:
        if st.button('Esci'):
            for k in list(ss.keys()):
                if k not in ('dark',):
                    del ss[k]
            st.rerun()


# ------------------------------------------------------------------ login
def login():
  with PAGE.container():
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
                ss.user = key; ss.loaded = False
                st.rerun()
    st.markdown("<div style='height:4vh'></div><p class='sb-small' style='text-align:center'>Prototipo dimostrativo</p>",
                unsafe_allow_html=True)


def loading():
    u = USERS[ss.user]
    hour_greeting = 'Buongiorno'
    st.markdown('<style>[data-stale="true"]{display:none !important;}</style>', unsafe_allow_html=True)
    PAGE.empty()
    page = PAGE.container()
    page.markdown("<div style='height:16vh'></div>", unsafe_allow_html=True)
    _, mid, _ = page.columns([1, 1.4, 1])
    with mid:
        st.markdown(f"<p class='sb-logo' style='text-align:center'>SENTINEL BLU</p>"
                    f"<p class='sb-h1' style='text-align:center'>{hour_greeting}, {u['title']}</p>", unsafe_allow_html=True)
        bar = st.progress(0, text='Accesso in corso')
        steps = {'farm': ['Lettura dei sensori in allevamento', 'Aggiornamento dello stato del golfo', 'Preparazione della previsione'],
                 'uni': ['Lettura dei dati Copernicus ed ERA5', 'Aggiornamento dello stato del golfo', 'Caricamento della rete trofica']}[ss.user]
        for i, text in enumerate(steps):
            bar.progress(int(100 * i / len(steps)), text=text)
            if i == 1:
                if ss.user == 'farm':
                    whatif.baseline(CASE, FARM['sector'], 100, FARM['day'])
                else:
                    whatif.baseline(CASE, FARM['sector'], 100, SIM_START)
            time.sleep(.6)
        bar.progress(100, text='Pronto')
        time.sleep(.3)
    ss.loaded = True
    st.rerun()


# ------------------------------------------------------------------ case 1: mussel farmer
def case_farm():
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
    if st.button('Simula i prossimi giorni', type='primary'):
        with st.spinner('Simulazione in corso'):
            ss.farm_sim = whatif.projection(CASE, sec, day, lv=whatif.Levers(start_day=day, duration_days=10, **CALM))
    if 'farm_sim' not in ss:
        return
    base, calm = ss.farm_sim
    j = base['leaves'].index(PROXY['G_MYT'])
    st.markdown("<p class='sb-h2'>Cosa può succedere nei prossimi giorni</p>", unsafe_allow_html=True)
    left, right = st.columns([1.35, 1])
    with left:
        x0 = day - 10; x = DATES[x0:day + 11]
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
    st.plotly_chart(food_web({k: vals.get(k) for k in G['leaves']}, 'change', highlight=['G_MYT'], height=480,
                             title='Chi altro ne risente, fra 10 giorni se il mare si calma'), theme=None, key='farm_web')


# ------------------------------------------------------------------ case 2: institutions and policy makers (public data)
@st.cache_data(max_entries=8)
def network_page(values=None):
    """values: tuple of (node id, change in points) pairs, or None for the plain network."""
    return rete.html(False, C['bg'], C['card'], dict(values) if values else None)


def side_plots(sec, day):
    rows = [('Ossigeno sul fondale (mL/L)', [('O2_b', C['accent'], 'Fondale')]),
            ('Temperatura (°C)', [('Ts', '#e11d48', 'Superficie'), ('Tb', '#f59e0b', 'Fondale')]),
            ('Vento (m/s)', [('wind', C['muted'], 'Vento')]),
            ('Stratificazione (differenza di densità)', [('strat', '#7c3aed', 'Stratificazione')]),
            ('Salinità', [('Ss', '#0ea5e9', 'Superficie'), ('Sb', '#0f766e', 'Fondale')])]
    fig = make_subplots(rows=len(rows), cols=1, shared_xaxes=True, vertical_spacing=.055, subplot_titles=[t for t, _ in rows])
    for i, (_, series) in enumerate(rows, start=1):
        for name, colour, label in series:
            fig.add_trace(go.Scatter(x=DATES, y=reading(sec, name), name=label, showlegend=False,
                                     line=dict(color=colour, width=2 if name != 'wind' else 1.2),
                                     hovertemplate=f'{label} %{{y:.1f}}<extra></extra>'), i, 1)
        fig.add_vline(x=DATES[day], line=dict(color=C['muted'], dash='dot', width=1), row=i, col=1)
    fig.add_hline(y=2, line=dict(color=C['alert'], dash='dot', width=1), row=1, col=1)
    style(fig, 860).update_layout(margin=dict(t=24, b=10, l=10, r=10), hovermode='x')
    fig.update_annotations(font=dict(size=12, color=C['muted']))
    return fig


TARGETS = {'H_ANCH': 'Acciuga', 'H_SARD': 'Sardina', 'H_DEM': 'Pesci di fondo', 'H_PRED': 'Pesci predatori'}
INTENSITY = {'Elevata': .03, 'Molto elevata': .06, 'Estrema': .10}


def case_uni():
    day = FARM['day']
    st.markdown(f"<p class='sb-h1'>Stato del Golfo di Trieste</p><p class='sb-sub'>Situazione di {it_date(DATES[day])} &middot; "
                "fonti: Copernicus Marine (4,2 km, giornaliero) ed ERA5</p>", unsafe_allow_html=True)
    ss.setdefault('uni_sec', FARM['sector'])
    colours = {s: lvl_colour(o2_status(s, day)) for s in SECTORS}
    clicked = gulf_map(colours, selected=[ss.uni_sec], key='uni_map')
    if clicked and clicked != ss.uni_sec and clicked != ss.get('uni_last'):
        ss.uni_sec = clicked; ss.uni_last = clicked; st.rerun()
    legend([(C['good'], 'Nella norma'), (C['watch'], 'Da tenere d\'occhio'), (C['alert'], 'Critico')])
    sec = ss.uni_sec
    t1, t2 = st.tabs(['Rete trofica e condizioni', 'Simulazione'])
    with t1:
        left, right = st.columns([1.65, 1])
        with left:
            st.markdown("<p class='sb-h2'>Rete trofica del golfo</p><p class='sb-small'>Passa sopra una specie per vedere di cosa si "
                        "nutre e chi la mangia; clicca per evidenziarne i collegamenti.</p>", unsafe_allow_html=True)
            st.components.v1.html(network_page(), height=900, scrolling=False)
        with right:
            st.markdown(f"<p class='sb-h2'>{SETTORI[sec]}</p><p class='sb-small'>Agosto–novembre 2026 · clicca sulla mappa per "
                        "cambiare area</p>", unsafe_allow_html=True)
            st.plotly_chart(side_plots(sec, day), theme=None, key='uni_side')
    with t2:
        sim_panel(sec)


def sim_panel(sec):
    st.markdown("<p class='sb-h2'>Scenario estremo: sovrapesca</p><p class='sb-sub'>Cosa succede alla rete trofica se una sola "
                "specie viene pescata troppo in un'area del golfo</p>", unsafe_allow_html=True)
    a, b, c, d = st.columns([1, 1, 1, 1.3])
    target = a.selectbox('Specie pescata', list(TARGETS), format_func=lambda k: TARGETS[k])
    intensity = b.selectbox('Intensità di pesca', list(INTENSITY), index=2)
    days = c.segmented_control('Durata', [10, 20, 30], default=30, format_func=lambda v: f'{v} giorni') or 30
    start = d.slider('Inizio della pesca', min_value=START, max_value=START + timedelta(days=70),
                     value=START + timedelta(days=SIM_START), format='DD/MM/YYYY')
    d0 = (start - START).days
    st.markdown(f"<p class='sb-small'>Area: {SETTORI[sec]} (clicca sulla mappa per cambiarla)</p>", unsafe_allow_html=True)
    if st.button('Avvia simulazione', type='primary', key='run_pesca'):
        with st.spinner('Simulazione in corso'):
            run = whatif.projection(CASE, sec, d0, harvest=(target, d0, d0 + days, INTENSITY[intensity]))
        ss.uni_sim = dict(sector=sec, start=d0, run=run, target=target, days=days)
    sim = ss.get('uni_sim')
    if sim and sim['sector'] == sec:
        fishing_result(sim)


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


# ------------------------------------------------------------------ router
PAGE = st.empty()
if ss.user is None:
    login()
elif not ss.get('loaded'):
    loading()
else:
    top_bar()
    {'farm': case_farm, 'uni': case_uni}[ss.user]()
