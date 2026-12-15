"""Look and feel shared by every page: palette, stylesheet, cards, legend and the gulf map."""
import json

import folium
import streamlit as st
from streamlit_folium import st_folium

from app.lib.data import FARM, FEATURES, SECTORS, SETTORI, interior_point, o2_status

C = dict(bg='#f6f8fa', card='#ffffff', text='#0f172a', muted='#64748b', border='#e2e8f0', good='#16a34a',
         watch='#f59e0b', alert='#dc2626', accent='#0369a1', grid='#eef2f6', farm='#2563eb')

CSS = f"""<style>
  .block-container {{padding-bottom:2rem; max-width:1400px;}}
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
</style>"""


def inject_css():
    st.markdown(CSS, unsafe_allow_html=True)


def lvl_colour(lvl):
    return {'good': C['good'], 'watch': C['watch'], 'alert': C['alert']}[lvl]



MAP_CENTRE, MAP_ZOOM, MAP_HEIGHT = [45.635, 13.60], 10, 430
TILES = 'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}'
ATTRIBUTION = 'Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ'


def gulf_map(colours, selected=(), farm=False, height=MAP_HEIGHT, key='map'):
    # Fixed view, identical in every page: no zoom, no panning (sectors stay clickable).
    m = folium.Map(location=MAP_CENTRE, zoom_start=MAP_ZOOM, max_zoom=16, tiles=TILES, attr=ATTRIBUTION,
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
    out = st_folium(m, height=height, use_container_width=True, returned_objects=['last_active_drawing'], key=key)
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


# Widgets whose value must survive a visit to another page.
PERSISTENT_WIDGETS = ('fish_target', 'fish_intensity', 'fish_days', 'fish_start')


def keep_widget_state():
    """Streamlit drops the state of widgets that were not rendered in a run; re-assigning it keeps it."""
    for key in PERSISTENT_WIDGETS:
        if key in st.session_state:
            st.session_state[key] = st.session_state[key]


def sector_picker(key, day, colours=None):
    """Gulf map shared by the institutions' pages. The selected sector lives in ``uni_sec``, so it survives page changes."""
    ss = st.session_state
    ss.setdefault('uni_sec', FARM['sector'])
    colours = colours or {s: lvl_colour(o2_status(s, day)) for s in SECTORS}
    clicked = gulf_map(colours, selected=[ss.uni_sec], key=key)
    if clicked and clicked != ss.uni_sec and clicked != ss.get('uni_last'):
        ss.uni_sec = clicked
        ss.uni_last = clicked
        st.rerun()
    legend([(C['good'], 'Nella norma'), (C['watch'], 'Da tenere d\'occhio'), (C['alert'], 'Critico')])
    return ss.uni_sec


def logout():
    """Logout page: forget the profile and every result, then go back to the login page."""
    for key in list(st.session_state.keys()):
        del st.session_state[key]
    st.rerun()
