"""Sentinel Blu - client control centre (v2). Run: scripts/run_client.sh  (port 8502)

Plain-language view for stakeholders. The technical draft stays in dashboard/ (port 8501).
Engine, network helpers and what-if wrapper are shared from dashboard/.
"""
from datetime import date, timedelta
from pathlib import Path
import json
import os
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'dashboard'))
os.environ.setdefault('SENTINEL_TASK22_ROOT', str(Path.home() / 'sentinel_runs'))
os.environ.setdefault('NUMBA_CACHE_DIR', str(Path.home() / 'sentinel_runs/numba_cache'))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import plotly.io as pio  # noqa: E402
import streamlit as st  # noqa: E402
import folium  # noqa: E402
from streamlit_folium import st_folium  # noqa: E402

import network as net  # noqa: E402

st.set_page_config(page_title='Sentinel Blu', layout='wide', initial_sidebar_state='expanded')

CASE = 'H-obs'                      # clients always see the 2026 conditions run
SECTORS = [f'S{i}' for i in range(1, 8)]
START = date(2026, 8, 1)
DAYS = 122
DATES = pd.date_range(START, periods=DAYS, freq='D')
HEAT_WATCH_C = 26.0                 # indicative mussel heat-stress watch level (see About)
PROFILES = {
    'Mussel farming': ['G_MYT'],
    'Bottom fishing': ['H_DEM', 'G_CRU_PRED', 'G_BIV_OTHER'],
    'Small pelagic fishing': ['H_SARD', 'H_ANCH', 'E_COP'],
    'Marine protected area': ['H_TURS', 'H_PRED', 'G_ECH_SUS', 'G_BIV_SUS'],
}
PROXY = {'G_MYT': 'G_BIV_SUS'}      # mussels are not simulated; wild filter-feeding bivalves stand in
EVENTS = {
    'Heatwave and calm sea': dict(d_above_O2=-1.0, wind_factor=.3, d_temp=2.0),
    'Low-oxygen water mass': dict(d_above_O2=-2.0, wind_factor=.5, d_temp=0.0),
    'Heatwave, calm sea and low-oxygen water': dict(d_above_O2=-2.0, wind_factor=.2, d_temp=2.0),
    'Well-mixed, oxygen-rich water': dict(d_above_O2=2.0, wind_factor=2.0, d_temp=0.0),
}

# ------------------------------------------------------------------ theme
ss = st.session_state
ss.setdefault('dark', False)
DARK = ss.dark
C = dict(bg='#0b1220' if DARK else '#f7f9fb', card='#111a2e' if DARK else '#ffffff', text='#e5e7eb' if DARK else '#0f172a',
         muted='#94a3b8' if DARK else '#64748b', border='#1f2a44' if DARK else '#e2e8f0', good='#22c55e', watch='#f59e0b',
         alert='#ef4444', accent='#38bdf8' if DARK else '#0369a1', grid='#1e293b' if DARK else '#eef2f6')
pio.templates.default = 'plotly_dark' if DARK else 'plotly_white'
st.markdown(f"""<style>
  [data-testid="stToolbar"], [data-testid="stDecoration"], footer {{display:none !important;}}
  .block-container {{padding-top:1.2rem; padding-bottom:2rem; max-width:1500px;}}
  .sb-title {{font-size:1.65rem; font-weight:700; letter-spacing:.04em; margin:0; color:{C['text']};}}
  .sb-sub {{color:{C['muted']}; margin:0 0 .6rem 0; font-size:.95rem;}}
  .sb-card {{background:{C['card']}; border:1px solid {C['border']}; border-radius:12px; padding:14px 16px; margin-bottom:10px;}}
  .sb-alert {{border-left:5px solid var(--lvl); }}
  .sb-alert h4 {{margin:0 0 4px 0; font-size:1.02rem; color:{C['text']};}}
  .sb-alert p {{margin:0; color:{C['muted']}; font-size:.9rem; line-height:1.35;}}
  .sb-chip {{display:inline-block; padding:2px 10px; border-radius:999px; font-size:.78rem; font-weight:600;
            margin-right:6px; color:white; background:var(--lvl);}}
  .sb-kpi {{font-size:1.9rem; font-weight:700; color:{C['text']}; line-height:1.1;}}
  .sb-kpi-l {{font-size:.82rem; color:{C['muted']}; text-transform:uppercase; letter-spacing:.05em;}}
  .sb-src, .stApp p.sb-src {{font-size:.78rem !important; color:{C['muted']} !important; line-height:1.35;}}
  .sb-legend span {{display:inline-block; width:12px; height:12px; border-radius:3px; margin:0 5px -1px 14px;}}
</style>""", unsafe_allow_html=True)

DARK_CSS = """<style>
  .stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"], [data-testid="stBottom"] {background:#0b1220 !important;}
  [data-testid="stSidebar"], [data-testid="stSidebarContent"] {background:#0f172a !important;}
  .stApp :is(p, label, li, h1, h2, h3, h4, h5, h6, [data-testid="stWidgetLabel"] *, [data-testid="stMarkdownContainer"],
             [data-testid="stCaptionContainer"], [data-testid="stSliderTickBarMin"], [data-testid="stSliderTickBarMax"],
             [data-testid="stThumbValue"], [data-baseweb="tab"] p) {color:#e5e7eb;}
  .stApp :is([data-baseweb="select"] > div, [data-baseweb="input"], [data-baseweb="input"] > div, input, textarea,
             [data-baseweb="base-input"]) {background:#111a2e !important; color:#e5e7eb !important; border-color:#1f2a44 !important;}
  [data-baseweb="select"] :is(div, span, svg) {color:#e5e7eb; fill:#e5e7eb;}
  [data-baseweb="popover"] :is(ul, li, div[role="listbox"]), [data-baseweb="menu"], [data-baseweb="calendar"],
  [data-baseweb="calendar"] * {background:#111a2e !important; color:#e5e7eb !important;}
  li[role="option"]:hover {background:#1e293b !important;}
  .stApp button[kind="secondary"], .stApp [data-testid*="stBaseButton-segmented_control"] {background:#111a2e !important; color:#e5e7eb !important; border-color:#1f2a44 !important;}
  .stApp [data-testid*="stBaseButton-segmented_control"] * {color:#e5e7eb !important;}
  .stApp [data-testid="stBaseButton-segmented_controlActive"] {background:#0c4a6e !important; border-color:#38bdf8 !important;}
  .stApp [data-baseweb="select"] > div > div {background:transparent !important;}
  .stApp .sb-src {color:#94a3b8 !important;}
  [data-baseweb="tab-list"] {border-color:#1f2a44;}
  .sb-chip {color:#ffffff !important;}
</style>"""
if DARK:
    st.markdown(DARK_CSS, unsafe_allow_html=True)


# ------------------------------------------------------------------ data
@st.cache_resource
def load():
    data = np.load(ROOT / 'data/sim/dashboard/pilot_daily.npz')
    arrays = {k: data[k] for k in data.files}
    meta = json.loads((ROOT / 'data/sim/dashboard/pilot_meta.json').read_text())
    geo = json.loads((ROOT / 'data/spatial/sectors.geojson').read_text())
    farms = json.loads((ROOT / 'data/mussel_farms.json').read_text())['sites']
    from sentinel.engine.modules.hypoxia import LEAF_BLOCK
    return arrays, meta, geo, farms, set(LEAF_BLOCK)


ARR, META, GEO, FARMS, O2_RESPONSIVE = load()
G = net.graph()
SECTOR_NAME = {f['properties']['id']: f['properties']['name'] for f in GEO['features']}


def health(sector, leaf, case=CASE):
    """Daily quantiles of r x 100 (100 = normal); mussels use their proxy. None if not simulated here."""
    leaf = PROXY.get(leaf, leaf)
    leaves = META['leaves'][f'{case}|{sector}']
    if leaf not in leaves:
        return None
    return ARR[f'{case}|{sector}|r'][:, :, leaves.index(leaf)] * 100


def reading(sector, name, case=CASE):
    if name == 'O2_b':
        return ARR[f'{case}|{sector}|O2_b'][:, 2]
    return ARR[f'{"B0" if case == "B0" else "H-obs"}|{sector}|drv|{name}']


def seasonal(sector, name):
    return ARR[f'B0|{sector}|drv|{name}']


def display_name(leaf):
    return 'Mussels' if leaf == 'G_MYT' else net.name(leaf)


def level_colour(level):
    return {'good': C['good'], 'watch': C['watch'], 'alert': C['alert']}[level]


def oxygen_level(v):
    return 'alert' if v < 2 else 'watch' if v < 3.5 else 'good'


def health_level(v):
    return 'alert' if v < 50 else 'watch' if v < 80 else 'good'


def centroid(feature):
    rings = feature['geometry']['coordinates']
    pts = np.array([c for ring in (rings if feature['geometry']['type'] == 'Polygon' else [r[0] for r in rings]) for c in ring], float)
    return float(pts[:, 1].mean()), float(pts[:, 0].mean())


# ------------------------------------------------------------------ state
ss.setdefault('area', ['S5'])
ss.setdefault('profile', 'Mussel farming')
if 'pending_area' in ss:
    ss.area = ss.pop('pending_area')

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.markdown(f"<p class='sb-title'>SENTINEL BLU</p><p class='sb-sub'>Gulf of Trieste ecosystem watch</p>",
                unsafe_allow_html=True)
    st.selectbox('I am interested in', list(PROFILES) + ['My own selection'], key='profile')
    if ss.profile == 'My own selection':
        st.multiselect('Species', G['leaves'], default=['G_BIV_SUS'], key='own_species', format_func=display_name)
        species = list(ss.own_species)
    else:
        species = PROFILES[ss.profile]
    st.multiselect('Area', SECTORS, key='area', format_func=lambda s: f'{s}  {SECTOR_NAME[s]}',
                   help='You can also click the areas on the map')
    picked = st.slider('Date', min_value=START, max_value=START + timedelta(days=DAYS - 1), value=date(2026, 8, 20),
                       format='DD MMM YYYY')
    day = (picked - START).days
    st.toggle('Dark mode', key='dark_toggle', value=DARK, on_change=lambda: ss.update(dark=ss.dark_toggle))
    st.markdown("<p class='sb-src' style='margin-top:2rem'>Prototype for demonstration. Readings come from "
                "Copernicus model data and population outlooks from the Sentinel Blu simulator; see About.</p>",
                unsafe_allow_html=True)

area = ss.area or ['S5']
mussels = 'G_MYT' in species

# ------------------------------------------------------------------ header
st.markdown(f"<p class='sb-title'>Gulf of Trieste</p><p class='sb-sub'>{picked:%A %d %B %Y} &middot; "
            f"{', '.join(f'{s} {SECTOR_NAME[s]}' for s in area)}</p>", unsafe_allow_html=True)

# ------------------------------------------------------------------ map
layer = st.segmented_control('Map shows', ['Seabed oxygen', 'Water temperature', 'Your species'],
                             default='Seabed oxygen', key='map_layer', label_visibility='collapsed') or 'Seabed oxygen'


def sector_value(s):
    if layer == 'Seabed oxygen':
        v = float(reading(s, 'O2_b')[day]); return v, oxygen_level(v), f'{v:.1f} mL/L'
    if layer == 'Water temperature':
        v = float(reading(s, 'Ts')[day]); return v, None, f'{v:.1f} °C at the surface'
    vals = [h[day, 2] for h in (health(s, leaf) for leaf in species) if h is not None]
    if not vals:
        return np.nan, None, 'not simulated here'
    v = float(np.mean(vals)); return v, health_level(v), f'{v:.0f} / 100'


def temp_colour(v, lo=14., hi=28.):
    t = min(max((v - lo) / (hi - lo), 0), 1)
    stops = [(0, (37, 99, 235)), (.5, (250, 204, 21)), (1, (220, 38, 38))]
    for (a, ca), (b, cb) in zip(stops, stops[1:]):
        if t <= b:
            f = (t - a) / (b - a)
            return '#%02x%02x%02x' % tuple(int(ca[i] + f * (cb[i] - ca[i])) for i in range(3))


tiles = ('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}' if DARK
         else 'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}')
m = folium.Map(location=[45.64, 13.6], zoom_start=10, tiles=tiles, attr='Tiles &copy; Esri', control_scale=True,
               max_zoom=16, zoom_control=True)
for f in GEO['features']:
    sid = f['properties']['id']
    v, lvl, txt = sector_value(sid)
    colour = level_colour(lvl) if lvl else (temp_colour(v) if not np.isnan(v) else '#94a3b8')
    f['properties']['reading'] = txt
    chosen = sid in area
    folium.GeoJson(f, style_function=lambda _f, c=colour, ch=chosen: dict(
                       fillColor=c, color=C['text'] if ch else c, weight=3 if ch else 1, fillOpacity=.55 if ch else .35),
                   highlight_function=lambda _f: dict(weight=4),
                   tooltip=folium.GeoJsonTooltip(['id', 'name', 'reading'], labels=False)).add_to(m)
    lat, lon = centroid(f)
    folium.Marker((lat, lon), icon=folium.DivIcon(html=f"<div style='font:600 12px sans-serif;color:{C['text']};"
                                                       f"text-shadow:0 0 3px {C['bg']}'>{sid}</div>")).add_to(m)
if mussels:
    for farm in FARMS:
        pos = farm['position']
        if pos.get('lat') is not None:
            folium.CircleMarker((pos['lat'], pos['lon']), radius=5, color='#ffffff', weight=1.5, fill=True,
                                fill_color='#0f766e', fill_opacity=1, tooltip=f"Mussel farm ({farm['sector']})").add_to(m)
m.fit_bounds([[45.47, 13.40], [45.79, 13.80]])
out = st_folium(m, height=470, use_container_width=True, returned_objects=['last_active_drawing'], key='map')
clicked = ((out or {}).get('last_active_drawing') or {}).get('properties') or {}
if clicked.get('id') and clicked['id'] != ss.get('last_click'):
    ss.last_click = clicked['id']
    ss.pending_area = [clicked['id']] if clicked['id'] not in area else area
    st.rerun()
if layer == 'Water temperature':
    legend = "<span style='background:#2563eb'></span>14 °C<span style='background:#facc15'></span>21 °C<span style='background:#dc2626'></span>28 °C"
elif layer == 'Seabed oxygen':
    legend = (f"<span style='background:{C['good']}'></span>Healthy (above 3.5 mL/L)<span style='background:{C['watch']}'></span>"
              f"Watch (2 to 3.5)<span style='background:{C['alert']}'></span>Low (below 2)")
else:
    legend = (f"<span style='background:{C['good']}'></span>Normal (80 to 100)<span style='background:{C['watch']}'></span>"
              f"Declining (50 to 80)<span style='background:{C['alert']}'></span>Depleted (below 50)")
st.markdown(f"<div class='sb-legend sb-src'>{legend}{' &nbsp; Dots: mussel farms with known positions' if mussels else ''}"
            f" &nbsp; Click an area to select it.</div>", unsafe_allow_html=True)


# ------------------------------------------------------------------ alerts
def alerts():
    found = []
    for s in area:
        o2 = float(reading(s, 'O2_b')[day]); o2_prev = float(reading(s, 'O2_b')[max(day - 3, 0)])
        ts, ts0 = float(reading(s, 'Ts')[day]), float(seasonal(s, 'Ts')[day])
        strat, wind = reading(s, 'strat'), reading(s, 'wind')
        tag = f'{s} {SECTOR_NAME[s]}'
        bottom_species = [display_name(x) for x in species if PROXY.get(x, x) in O2_RESPONSIVE and x != 'G_MYT']
        if o2 < 2:
            found.append(('alert', 'Low oxygen near the seabed', tag,
                          f'Bottom water holds {o2:.1f} mL/L of oxygen (healthy is above 3.5). Animals living on the seabed, '
                          'such as clams, worms, crabs and bottom fish, are stressed and may die or move away.'
                          + (f' Affects your interest: {", ".join(bottom_species)}.' if bottom_species else '')))
        elif o2 < 3.5:
            found.append(('watch', 'Oxygen near the seabed is falling', tag,
                          f'Bottom water holds {o2:.1f} mL/L of oxygen. Not yet harmful, but worth watching.'))
        if o2 - o2_prev < -.5 and o2 < 4:
            found.append(('watch', 'Rapid oxygen drop', tag, f'Seabed oxygen fell by {o2_prev - o2:.1f} mL/L in three days.'))
        if ts - ts0 > 1.5:
            found.append(('watch', 'Unusually warm water', tag,
                          f'Surface water is {ts:.1f} °C, {ts - ts0:.1f} °C above the seasonal average. Warm water holds less '
                          'oxygen and speeds up its consumption.'))
        if mussels and ts > HEAT_WATCH_C:
            found.append(('alert' if ts > 27.5 else 'watch', 'Heat stress watch for mussels', tag,
                          f'Water at farm depth is about {ts:.1f} °C, above the {HEAT_WATCH_C:.0f} °C watch level. Mussels feed '
                          'less and become more vulnerable; consider earlier harvesting of market-size stock.'))
        if strat[day] > np.percentile(strat, 75) and wind[day] < 3:
            found.append(('watch', 'Calm, layered water', tag,
                          'The sea is calm and the water column is layered, so the seabed is not being refreshed with oxygen. '
                          'Oxygen near the bottom may keep falling in the coming days.'))
    return found


found = alerts()
merged = {}
for lvl, title, where, text in found:
    key = (lvl, title)
    if key in merged:
        merged[key][2].append(where.split(' ')[0])
    else:
        merged[key] = [lvl, title, [where], text]
found = [(l_, t_, (w_[0] if len(w_) == 1 else w_[0] + ', also ' + ', '.join(w_[1:])), x_) for l_, t_, w_, x_ in merged.values()]
order = {'alert': 0, 'watch': 1}
found.sort(key=lambda a: order[a[0]])
if found:
    cols = st.columns(min(len(found), 4))
    for i, (lvl, title, where, text) in enumerate(found[:8]):
        with cols[i % len(cols)]:
            st.markdown(f"<div class='sb-card sb-alert' style='--lvl:{level_colour(lvl)}'>"
                        f"<span class='sb-chip' style='--lvl:{level_colour(lvl)}'>{'ALERT' if lvl == 'alert' else 'WATCH'}</span>"
                        f"<span class='sb-src'>{where}</span><h4>{title}</h4><p>{text}</p></div>", unsafe_allow_html=True)
    st.markdown("<p class='sb-src'>Detected by the Sentinel network for the selected area and date "
                "(demonstration: readings from Copernicus model data, not physical buoys).</p>", unsafe_allow_html=True)
else:
    st.markdown(f"<div class='sb-card sb-alert' style='--lvl:{C['good']}'><span class='sb-chip' style='--lvl:{C['good']}'>"
                "ALL CLEAR</span><h4>No unusual conditions in your area on this date</h4>"
                "<p>Oxygen, temperature and mixing are within their usual range.</p></div>", unsafe_allow_html=True)

tab_out, tab_sim, tab_web, tab_about = st.tabs(['Outlook', 'What if', 'Food web', 'About'])
focus = area[0]
PAL = ['#0ea5e9', '#e11d48', '#f59e0b', '#22c55e', '#a855f7', '#14b8a6', '#f97316']


def style(fig, height):
    fig.update_layout(height=height, margin=dict(t=30, b=10, l=10, r=10), paper_bgcolor='rgba(0,0,0,0)',
                      plot_bgcolor='rgba(0,0,0,0)', legend=dict(orientation='h', y=-.18), hovermode='x unified',
                      font=dict(color=C['text']))
    fig.update_xaxes(gridcolor=C['grid']); fig.update_yaxes(gridcolor=C['grid'])
    fig.add_vline(x=DATES[day], line=dict(color=C['muted'], dash='dot', width=1))
    return fig


def band(fig, x, q, name, colour, **kw):
    r, g, b = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    fig.add_trace(go.Scatter(x=list(x) + list(x[::-1]), y=list(q[:, 3]) + list(q[::-1, 1]), fill='toself', hoverinfo='skip',
                             fillcolor=f'rgba({r},{g},{b},.15)', line=dict(width=0), showlegend=False), **kw)
    fig.add_trace(go.Scatter(x=x, y=q[:, 2], name=name, line=dict(color=colour, width=2.6),
                             hovertemplate='%{y:.0f}'), **kw)


# ------------------------------------------------------------------ Outlook
with tab_out:
    left, right = st.columns(2)
    with left:
        st.markdown(f'##### Population outlook in {focus} {SECTOR_NAME[focus]}')
        fig = go.Figure()
        for i, leaf in enumerate(species):
            q = health(focus, leaf)
            if q is not None:
                label = 'Mussels (estimated from wild filter-feeding bivalves)' if leaf == 'G_MYT' else display_name(leaf)
                band(fig, DATES, q, label, PAL[i % len(PAL)])
        style(fig, 380).update_yaxes(title='Population health (100 = normal)', range=[0, 105])
        st.plotly_chart(fig, theme=None, key='trend')
        if mussels:
            st.markdown("<p class='sb-src'>Farmed mussels are not yet simulated directly. The line uses wild filter-feeding "
                        "bivalves on the seabed, which face lower oxygen than mussels on ropes at 3 to 5 m: read it as a "
                        "worst case. The farm conditions on the right are the direct readings.</p>", unsafe_allow_html=True)
        else:
            st.markdown("<p class='sb-src'>Line: most likely outlook; shaded: likely range.</p>", unsafe_allow_html=True)
    with right:
        if mussels:
            st.markdown(f'##### Farm conditions in {focus}')
            from plotly.subplots import make_subplots
            fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=.12,
                                subplot_titles=['Water temperature at farm depth (°C)', 'Oxygen in the water above the seabed (mL/L)'])
            fig.add_trace(go.Scatter(x=DATES, y=reading(focus, 'Ts'), name='This year', line=dict(color=PAL[1], width=2.4)), 1, 1)
            fig.add_trace(go.Scatter(x=DATES, y=seasonal(focus, 'Ts'), name='Seasonal average', line=dict(color=C['muted'], dash='dash')), 1, 1)
            fig.add_hline(y=HEAT_WATCH_C, line=dict(color=C['watch'], dash='dot'), row=1, col=1,
                          annotation_text='heat stress watch', annotation_font_color=C['watch'])
            fig.add_trace(go.Scatter(x=DATES, y=reading(focus, 'above'), name='Oxygen', line=dict(color=PAL[0], width=2.4),
                                     showlegend=False), 2, 1)
            fig.add_hline(y=2, line=dict(color=C['alert'], dash='dot'), row=2, col=1)
            st.plotly_chart(style(fig, 380), theme=None, key='farm')
            st.markdown("<p class='sb-src'>Surface temperature stands in for farm depth (3 to 5 m). The 26 °C watch level is "
                        "indicative, not a regulatory threshold.</p>", unsafe_allow_html=True)
        else:
            st.markdown(f'##### What your species feel in {focus}')
            rel = [d for d, _ in net.drivers_for(species, O2_RESPONSIVE)][:2] or ['Ts']
            from plotly.subplots import make_subplots
            plain = {'O2_b': 'Oxygen near the seabed (mL/L)', 'above': 'Oxygen above the seabed (mL/L)',
                     'sat_bottom': 'Oxygen the seabed water could hold (mL/L)', 'Tb': 'Temperature near the seabed (°C)',
                     'Ts': 'Surface temperature (°C)', 'strat': 'Water layering (higher = less mixing)', 'wind': 'Wind (m/s)',
                     'Sb': 'Salinity near the seabed', 'Ss': 'Surface salinity'}
            fig = make_subplots(rows=len(rel), cols=1, shared_xaxes=True, vertical_spacing=.12, subplot_titles=[plain[d] for d in rel])
            for i, d in enumerate(rel):
                fig.add_trace(go.Scatter(x=DATES, y=reading(focus, d), name='This year', showlegend=i == 0,
                                         line=dict(color=PAL[i], width=2.4)), i + 1, 1)
                if d != 'O2_b':
                    fig.add_trace(go.Scatter(x=DATES, y=seasonal(focus, d), name='Seasonal average', showlegend=i == 0,
                                             line=dict(color=C['muted'], dash='dash')), i + 1, 1)
                if d in ('O2_b', 'above'):
                    fig.add_hline(y=2, line=dict(color=C['alert'], dash='dot'), row=i + 1, col=1)
            st.plotly_chart(style(fig, 380), theme=None, key='conditions')
            st.markdown("<p class='sb-src'>Conditions chosen from what the food web says matters to your species.</p>",
                        unsafe_allow_html=True)

# ------------------------------------------------------------------ What if
with tab_sim:
    import whatif
    st.markdown('##### What happens if conditions change for a few days?')
    a, b, c = st.columns([1.3, 1, 1])
    with a:
        event = st.selectbox('Event', list(EVENTS) + ['Custom'])
    with b:
        ev_start = st.date_input('Starting on', value=date(2026, 8, 4), min_value=START, max_value=date(2026, 11, 19))
    with c:
        duration = st.segmented_control('Lasting', [3, 7, 10], default=7, format_func=lambda d: f'{d} days') or 7
    levers = dict(EVENTS.get(event, EVENTS['Heatwave, calm sea and low-oxygen water']))
    if event == 'Custom':
        x1, x2, x3 = st.columns(3)
        levers['d_above_O2'] = x1.slider('Oxygen change in the water (mL/L)', -3.0, 3.0, -2.0, .5)
        levers['wind_factor'] = x2.slider('Wind (1 = normal, 0 = flat calm)', 0.0, 3.0, .3, .1)
        levers['d_temp'] = x3.slider('Warming (°C)', 0.0, 3.0, 2.0, .5)
    if st.button('Run', type='primary'):
        lv = whatif.Levers(start_day=(ev_start - START).days, duration_days=duration, **levers)
        res = {}
        with st.spinner('Simulating the Gulf...'):
            for s in area:
                res[s] = whatif.scenario(CASE, s, lv)
        ss.client_sim = dict(levers=lv, res=res, event=event, species=list(species))
    sim = ss.get('client_sim')
    if sim:
        lv, res = sim['levers'], sim['res']
        t10 = min(lv.start_day + 10, DAYS - 1)
        rows = []
        for s, (bs, pt) in res.items():
            for j, leaf in enumerate(bs['leaves']):
                d = (pt['r'][:, :, j] - bs['r'][:, :, j]) * 100
                rows.append(dict(sector=s, code=leaf, name=net.name(leaf), d3=d[min(lv.start_day + 3, DAYS - 1)].mean(),
                                 d7=d[min(lv.start_day + 7, DAYS - 1)].mean(), d10=d[t10].mean(), p10=(d[t10] < -10).mean()))
        table = pd.DataFrame(rows)
        mine_codes = [PROXY.get(x, x) for x in species]
        mine = table[table.code.isin(mine_codes)]
        others = table[~table.code.isin(mine_codes)]
        st.markdown(f"<p class='sb-sub'>{sim['event']} from {DATES[lv.start_day]:%d %b} for {lv.duration_days} days, "
                    f"in {', '.join(res)}.</p>", unsafe_allow_html=True)
        cards = st.columns(max(len(species), 1) + 1)
        for i, leaf in enumerate(species):
            r_ = mine[mine.code == PROXY.get(leaf, leaf)]
            if r_.empty:
                cards[i].markdown(f"<div class='sb-card'><div class='sb-kpi-l'>{display_name(leaf)}</div>"
                                  "<div class='sb-kpi'>n/a</div><p class='sb-src'>not simulated in this area</p></div>",
                                  unsafe_allow_html=True); continue
            w = r_.sort_values('d10').iloc[0]
            lvl = 'alert' if w.d10 < -10 or w.p10 > .3 else 'watch' if w.d10 < -1 else 'good'
            cards[i].markdown(
                f"<div class='sb-card sb-alert' style='--lvl:{level_colour(lvl)}'><div class='sb-kpi-l'>{display_name(leaf)}</div>"
                f"<div class='sb-kpi'>{w.d10:+.0f}</div><p class='sb-src'>expected change in population health after 10 days"
                f"<br>{w.p10:.0%} chance of a serious loss (more than 10 points)</p></div>", unsafe_allow_html=True)
        o2_min = min(float(np.median(pt['O2_b'][lv.start_day:lv.start_day + lv.duration_days + 1], axis=1).min())
                     for _, pt in res.values())
        cards[-1].markdown(f"<div class='sb-card'><div class='sb-kpi-l'>Lowest seabed oxygen</div>"
                           f"<div class='sb-kpi'>{o2_min:.1f}</div><p class='sb-src'>mL/L during the event (healthy above 3.5)</p></div>",
                           unsafe_allow_html=True)
        g1, g2 = st.columns([1.1, 1])
        with g1:
            st.markdown('##### Who else is affected')
            hit = others.groupby(['code', 'name'], as_index=False).d10.min().sort_values('d10')
            hit = hit[hit.d10 < -1].head(8)
            if hit.empty:
                st.markdown("<p class='sb-src'>No other population changes by more than 1 point.</p>", unsafe_allow_html=True)
            else:
                fig = go.Figure(go.Bar(x=hit.d10, y=hit.name, orientation='h', marker_color=C['alert'],
                                       text=[f'{v:+.0f}' for v in hit.d10], textposition='inside', insidetextanchor='start', textfont=dict(color='white')))
                style(fig, 60 + 34 * len(hit)).update_layout(hovermode=False, xaxis_title='Expected change after 10 days (points)',
                                                            yaxis=dict(autorange='reversed'))
                fig.layout.shapes = ()
                st.plotly_chart(fig, theme=None, key='others')
        with g2:
            st.markdown('##### Our assessment')
            worst = mine.d10.min() if len(mine) else 0.
            risk = mine.p10.max() if len(mine) else 0.
            n_other = int((others.groupby('code').d10.min() < -5).sum())
            if worst > -1 and risk < .05:
                lvl, head, body = 'good', 'No action needed', ('Your populations are essentially unaffected. Any intervention would '
                                                              'carry risk for no benefit.')
            elif lv.d_above_O2 > 0 or lv.wind_factor > 1:
                lvl, head, body = 'good', 'Better conditions help, but slowly', ('Losses that already happened are not undone in '
                                                                                'the simulator, so gains are small.')
            else:
                lvl = 'alert' if worst < -10 or risk > .3 else 'watch'
                head = 'Prepare, but act locally' if o2_min < 2 else 'Monitor closely'
                body = (f'Your populations could lose about {-worst:.0f} points, with a {risk:.0%} chance of a serious loss. ')
                if o2_min < 2:
                    body += 'The damage comes from low oxygen near the seabed; only a local, temporary measure is reasonable. '
                if n_other:
                    body += f'Before acting, note that {n_other} other populations would also be hit: do not intervene unless you know what you affect.'
            st.markdown(f"<div class='sb-card sb-alert' style='--lvl:{level_colour(lvl)}'><h4>{head}</h4><p>{body}</p></div>",
                        unsafe_allow_html=True)
            if mussels:
                st.markdown("<p class='sb-src'>Mussel figures use wild filter-feeding bivalves on the seabed (worst case).</p>",
                            unsafe_allow_html=True)
    else:
        st.markdown("<p class='sb-src'>Choose an event and press Run. The simulator compares the Gulf with and without the "
                    "event, using the same 100 model variants.</p>", unsafe_allow_html=True)

# ------------------------------------------------------------------ Food web
LAYOUT_ROWS = {'D': 0, 'C': 1, 'E': 2, 'F': 3, 'H': 4}


def positions():
    pos = {}
    for letter, y in LAYOUT_ROWS.items():
        group = [x for x in G['leaves'] if x[0] == letter]
        for i, leaf in enumerate(group):
            pos[leaf] = ((i + .5) / len(group) * .62, y)
    benthos = [x for x in G['leaves'] if x[0] == 'G']
    for i, leaf in enumerate(benthos):
        col, row = i % 3, i // 3
        pos[leaf] = (.72 + col * .12, .3 + row * .62)
    return pos


with tab_web:
    POS = positions()
    sim = ss.get('client_sim')
    modes = ['Gulf conditions through the season'] + (['Consequences of the last event'] if sim else [])
    mode = st.segmented_control('View', modes, default=modes[0], key='web_mode', label_visibility='collapsed') or modes[0]
    sec = focus if not sim or focus in sim['res'] else next(iter(sim['res']))
    leaves_here = META['leaves'][f'{CASE}|{sec}']
    simulated = set(leaves_here) | ({'G_MYT'} if PROXY['G_MYT'] in leaves_here else set())
    nodes = [x for x in G['leaves'] if x in POS and x in simulated]
    off = [x for x in G['leaves'] if x in POS and x not in simulated]
    proxied = lambda n: PROXY.get(n, n)  # noqa: E731
    mine_codes = set(species) | {PROXY.get(x, x) for x in species}
    fig = go.Figure()
    edge_x, edge_y = [], []
    for s_, t_, _ in G['feed_edges']:
        edge_x += [POS[s_][0], POS[t_][0], None]; edge_y += [POS[s_][1], POS[t_][1], None]
    fig.add_trace(go.Scatter(x=edge_x, y=edge_y, mode='lines', opacity=.55, line=dict(width=.5, color='#cbd5e1' if not DARK else '#334155'),
                             hoverinfo='skip', showlegend=False))
    xs = [POS[n][0] for n in nodes]; ys = [POS[n][1] for n in nodes]
    sizes = [26 if n in mine_codes else 15 for n in nodes]
    lines = [dict(width=3 if n in mine_codes else 1, color=C['text'] if n in mine_codes else C['bg']) for n in nodes]
    labels = [display_name(n) if n in mine_codes else '' for n in nodes]

    def colours_for(values):
        return [C['muted'] if v is None else v for v in values]

    if mode.startswith('Gulf'):
        r_all = ARR[f'{CASE}|{sec}|r'][:, 2, :] * 100
        idx = {x: i for i, x in enumerate(leaves_here)}

        def values_at(d):
            return [float(r_all[d, idx[proxied(n)]]) for n in nodes]
        v0 = values_at(day)
        colorscale = [[0, C['alert']], [.5, C['watch']], [1, C['good']]]
        node_kw = dict(cmin=0, cmax=100, colorscale=colorscale, colorbar=dict(title='Health', thickness=12, len=.6))
        tip = lambda n, v: f'{display_name(n)}<br>health {v:.0f} / 100' + (' (estimated from wild filter-feeding bivalves)' if n == 'G_MYT' else '')  # noqa: E731
        hover = [tip(n, v) for n, v in zip(nodes, v0)]
        fig.add_trace(go.Scatter(x=xs, y=ys, mode='markers+text', text=labels, textposition='top center',
                                 textfont=dict(color=C['text'], size=12), hovertext=hover, hoverinfo='text', showlegend=False,
                                 marker=dict(size=sizes, color=v0, line=dict(width=1), **node_kw)))
        steps = list(range(0, DAYS, 3))
        fig.frames = [go.Frame(name=str(d), traces=[1], data=[go.Scatter(
            marker=dict(size=sizes, color=values_at(d), **node_kw),
            hovertext=[tip(n, v) for n, v in zip(nodes, values_at(d))])]) for d in steps]
        fig.update_layout(
            updatemenus=[dict(type='buttons', showactive=False, x=0, y=-.04, xanchor='left', yanchor='top',
                              buttons=[dict(label='Play', method='animate', args=[None, dict(frame=dict(duration=160, redraw=True),
                                                                                              fromcurrent=True, transition=dict(duration=0))]),
                                       dict(label='Pause', method='animate', args=[[None], dict(mode='immediate', frame=dict(duration=0))])])],
            sliders=[dict(active=day // 3, x=.12, len=.88, y=-.02, currentvalue=dict(prefix='', font=dict(color=C['text'])),
                          steps=[dict(label=f'{DATES[d]:%d %b}', method='animate',
                                      args=[[str(d)], dict(mode='immediate', frame=dict(duration=0, redraw=True))]) for d in steps])])
        note = (f'Population health in {sec} {SECTOR_NAME[sec]} under 2026 conditions. Press Play to watch the season. '
                'Grey: not simulated. Mussels are estimated from wild filter-feeding bivalves.')
    else:
        bs, pt = sim['res'][sec]
        t10 = min(sim['levers'].start_day + 10, DAYS - 1)
        delta = dict(zip(bs['leaves'], (pt['r'][t10] - bs['r'][t10]).mean(axis=0) * 100))
        vals = [delta.get(proxied(n), 0.) for n in nodes]
        hit_edges_x, hit_edges_y = [], []
        for s_, t_, _ in G['feed_edges']:
            if (delta.get(s_, 0) < -2) and (delta.get(t_, 0) < -2):
                hit_edges_x += [POS[s_][0], POS[t_][0], None]; hit_edges_y += [POS[s_][1], POS[t_][1], None]
        fig.add_trace(go.Scatter(x=hit_edges_x, y=hit_edges_y, mode='lines', line=dict(width=2.2, color=C['alert']),
                                 hoverinfo='skip', showlegend=False))
        lim = max(5., max(abs(v) for v in vals))
        fig.add_trace(go.Scatter(x=xs, y=ys, mode='markers+text', text=labels, textposition='top center',
                                 textfont=dict(color=C['text'], size=12), showlegend=False, hoverinfo='text',
                                 hovertext=[f'{display_name(n)}<br>{v:+.1f} points after 10 days' for n, v in zip(nodes, vals)],
                                 marker=dict(size=sizes, color=vals, cmin=-lim, cmax=lim,
                                             colorscale=[[0, C['alert']], [.5, '#e2e8f0' if not DARK else '#475569'], [1, C['good']]],
                                             colorbar=dict(title='Change', thickness=12, len=.6), line=dict(width=1))))
        note = (f'Expected change 10 days after the start of "{sim["event"]}" in {sec}. Red links: feeding links where both '
                'partners lose; this is how a local change travels through the food web.')
    fig.add_trace(go.Scatter(x=[POS[n][0] for n in off], y=[POS[n][1] for n in off], mode='markers', showlegend=False,
                             marker=dict(size=11, color='rgba(148,163,184,.35)', line=dict(width=1, color=C['muted'])),
                             hovertext=[f'{display_name(n)}<br>not simulated' for n in off], hoverinfo='text'))
    for letter, y in LAYOUT_ROWS.items():
        fig.add_annotation(x=-.02, y=y, text=net.LAYERS[letter], showarrow=False, xanchor='right', font=dict(color=C['muted'], size=11))
    fig.add_annotation(x=.84, y=3.85, text='Seabed', showarrow=False, font=dict(color=C['muted'], size=12))
    fig.update_layout(height=620, margin=dict(t=20, b=70, l=170, r=10), paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
                      xaxis=dict(visible=False, range=[-.03, 1.0]), yaxis=dict(visible=False, range=[-.4, 4.4]),
                      font=dict(color=C['text']))
    st.plotly_chart(fig, theme=None, key=f'web_{mode}')
    st.markdown(f"<p class='sb-src'>{note} Links: who eats whom, from the Sentinel Blu trophic network (literature-sourced).</p>",
                unsafe_allow_html=True)

# ------------------------------------------------------------------ About
with tab_about:
    st.markdown(f"""
##### About these figures
- **Prototype.** Sentinel Blu is a demonstration digital twin of the Gulf of Trieste. Figures support discussion, not operational decisions.
- **Readings** (oxygen, temperature, layering, wind) come from Copernicus Marine model products and ERA5, mapped to the seven areas. In a deployment they would come from the Sentinel sensor network.
- **Seabed oxygen and population health** come from the Sentinel Blu simulator: {META['n_members']} model variants (Monte Carlo ensemble) with uncertain biological sensitivities, run on 2026 conditions. "Population health" is a relative index (100 = normal on 1 August), not a head count or biomass.
- **Mussels** on farm ropes are not yet simulated; the outlook uses wild filter-feeding bivalves on the seabed, a worst case.
- **What if** compares the Gulf with and without the event using the same model variants, so the difference is caused by the event alone. The simulator has no recovery: losses persist.
- **Known limits:** the oxygen calculation has a small time-step error (up to 0.04 mL/L); the seasonal baseline under-estimates seabed oxygen and is still being calibrated.
""")
