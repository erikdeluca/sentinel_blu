"""Sentinel Blu control centre (prototype). Run: scripts/run_dashboard.sh  (or: streamlit run dashboard/app.py)

"Do not intervene unless you know what you destroy."
Monitor: precomputed 500-member pilot (SYNTHETIC sensitivity under MODELLED context).
Simulate: live paired what-if runs (100 members) on the unmodified engine, levers applied inside an event window.
"""
from pathlib import Path
import json
import os
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(HERE))
os.environ.setdefault('SENTINEL_TASK22_ROOT', str(Path.home() / 'sentinel_runs'))
os.environ.setdefault('NUMBA_CACHE_DIR', str(Path.home() / 'sentinel_runs/numba_cache'))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402
import folium  # noqa: E402
from branca.colormap import LinearColormap  # noqa: E402
from streamlit_folium import st_folium  # noqa: E402

import network as net  # noqa: E402

st.set_page_config(page_title='Sentinel Blu — control centre (prototype)', layout='wide', page_icon='🌊')

CASES = {'H-obs': '2026 event conditions (Copernicus Aug–Nov 2026)',
         'H-OM': '2026 conditions + organic-matter pulse',
         'B0': 'Seasonal baseline (climatology)'}
SECTORS = [f'S{i}' for i in range(1, 8)]
DATES = pd.date_range('2026-08-01', periods=122, freq='D')
Q = dict(p5=0, p25=1, p50=2, p75=3, p95=4)
STATUS = ('PROTOTYPE · SYNTHETIC sensitivity under MODELLED context · not observed abundance · '
          'known first-order timestep bias (≤0.04 mL/L O₂) · baseline priors under review')
PRESETS = {
    'Custom': [],
    'Mussel farmer': ['G_MYT', 'G_BIV_SUS', 'D_DIAT', 'D_DINO'],
    'Bottom-trawl / demersal fisher': ['H_DEM', 'G_CRU_PRED', 'G_POLY_PRED', 'G_BIV_OTHER'],
    'Small-pelagic fisher': ['H_SARD', 'H_ANCH', 'E_COP'],
    'Marine-reserve manager (Miramare)': ['H_TURS', 'H_PRED', 'G_ECH_SUS', 'G_BIV_SUS'],
}


# ---------------------------------------------------------------- data
@st.cache_resource
def load():
    data = np.load(ROOT / 'data/sim/dashboard/pilot_daily.npz')
    arrays = {k: data[k] for k in data.files}
    meta = json.loads((ROOT / 'data/sim/dashboard/pilot_meta.json').read_text())
    sectors = json.loads((ROOT / 'data/spatial/sectors.geojson').read_text())
    farms = json.loads((ROOT / 'data/mussel_farms.json').read_text())['sites']
    from sentinel.engine.modules.hypoxia import LEAF_BLOCK
    return arrays, meta, sectors, farms, set(LEAF_BLOCK)


ARR, META, GEO, FARMS, O2_RESPONSIVE = load()
G = net.graph()


def series(case, sector, var, leaf=None):
    """Daily quantiles (day, 5) for a leaf or O2_b; None if the leaf is not simulated in this sector."""
    a = ARR[f'{case}|{sector}|{var}']
    if leaf is None:
        return a
    leaves = META['leaves'][f'{case}|{sector}']
    return a[:, :, leaves.index(leaf)] if leaf in leaves else None


def driver(case, sector, name):
    if name == 'O2_b':
        return series(case, sector, 'O2_b')[:, Q['p50']]
    return ARR[f'{"B0" if case == "B0" else "H-obs"}|{sector}|drv|{name}']


def sector_props():
    return {f['properties']['id']: f['properties'] for f in GEO['features']}


def centroid(feature):
    coords = np.array([c for ring in feature['geometry']['coordinates'] for c in (ring if feature['geometry']['type'] == 'Polygon' else ring[0])], dtype=float)
    return float(coords[:, 1].mean()), float(coords[:, 0].mean())


# ---------------------------------------------------------------- state
ss = st.session_state
ss.setdefault('area', ['S5'])
ss.setdefault('focus', 'S5')
ss.setdefault('species', PRESETS['Mussel farmer'])
if 'pending_area' in ss:          # map clicks are applied before widgets are created
    ss.area = ss.pop('pending_area')
if 'pending_focus' in ss:
    ss.focus = ss.pop('pending_focus')
if 'pending_species' in ss:
    ss.species = ss.pop('pending_species')

# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.markdown('### 🌊 Sentinel Blu')
    st.caption('Gulf of Trieste control centre · *do not intervene unless you know what you destroy*')
    case = st.radio('Scenario', list(CASES), format_func=lambda c: f'{c} — {CASES[c]}', key='case')
    if case == 'B0':
        st.caption('⚠ B0 fails its diagnostic gate: simulated seasonal bottom O₂ is far below the observed '
                   'climatology (near 0 for much of the window). Prefer H-obs for the demo.')
    day = st.slider('Date', 0, 121, 45, format='%d', key='day',
                    help='Day index from 1 Aug 2026; the selected date is marked on every chart')
    st.caption(f'Selected date: **{DATES[day]:%a %d %b %Y}**')

    st.markdown('#### Area')
    st.multiselect('Sectors', SECTORS, key='area', format_func=lambda s: f"{s} {sector_props()[s]['name']}",
                   help='Click a sector on the map to add it')
    if ss.area and ss.focus not in ss.area:
        ss.focus = ss.area[0]
    if ss.area:
        st.selectbox('Focus sector for charts', ss.area, key='focus', format_func=lambda s: f"{s} {sector_props()[s]['name']}")

    st.markdown('#### Species of interest')
    preset = st.selectbox('Stakeholder preset', list(PRESETS), key='preset_choice')
    if st.button('Apply preset', disabled=preset == 'Custom'):
        ss.pending_species = PRESETS[preset]; st.rerun()
    st.multiselect('Species (type to search)', G['leaves'], key='species', format_func=lambda k: f'{net.name(k)} · {k}')
    with_neigh = st.toggle('Include food-web neighbours (prey & predators)', value=False)
    st.markdown('#### Map colour')
    map_var = st.selectbox('Driver shown on map', ['O2_b', 'above', 'Tb', 'strat', 'wind', 'Sb'],
                           format_func=lambda d: net.DRIVER_LABEL[d])
    st.divider()
    st.caption(STATUS)

selected = list(ss.species)
focus_species = selected + (net.neighbours(selected) if with_neigh else [])

# ---------------------------------------------------------------- header
st.markdown('## Sentinel Blu — Gulf of Trieste ecosystem control centre')
st.warning(STATUS, icon='⚠️')

# ---------------------------------------------------------------- map + KPIs
col_map, col_kpi = st.columns([1.55, 1])
with col_map:
    values = {s: float(driver(case, s, map_var)[day]) for s in SECTORS}
    lo, hi = min(values.values()), max(values.values())
    if hi - lo < 1e-6:
        hi = lo + 1
    colours = ['#b91c1c', '#f59e0b', '#fde68a', '#93c5fd', '#1d4ed8'] if map_var in ('O2_b', 'above') else \
              ['#1d4ed8', '#93c5fd', '#fde68a', '#f59e0b', '#b91c1c']
    cmap = LinearColormap(colours, vmin=lo, vmax=hi, caption=f'{net.DRIVER_LABEL[map_var]} · {DATES[day]:%d %b}')
    m = folium.Map(location=[45.66, 13.62], zoom_start=10, tiles='OpenStreetMap', control_scale=True)
    for f in GEO['features']:
        sid = f['properties']['id']
        f['properties']['value'] = f"{values[sid]:.2f}"
        chosen = sid in ss.area
        folium.GeoJson(f, style_function=lambda _f, c=cmap(values[sid]), chosen=chosen: dict(
                           fillColor=c, color='#111827' if chosen else '#475569', weight=3.5 if chosen else 1,
                           fillOpacity=.65 if chosen else .45),
                       highlight_function=lambda _f: dict(weight=4, color='#0f172a'),
                       tooltip=folium.GeoJsonTooltip(['id', 'name', 'value'], aliases=['Sector', 'Name', net.DRIVER_LABEL[map_var]])).add_to(m)
    for farm in FARMS:
        pos = farm['position']
        if pos.get('lat') is not None:
            loc, note = (pos['lat'], pos['lon']), 'coordinates from source'
        else:
            feat = next(f for f in GEO['features'] if f['properties']['id'] == farm['sector'])
            loc, note = centroid(feat), 'APPROXIMATE: place name only, drawn at sector centre'
        folium.CircleMarker(loc, radius=6, color='#065f46', fill=True, fill_color='#10b981', fill_opacity=.9,
                            tooltip=f"Mussel farm {farm['id']} ({farm['sector']}) · {note}").add_to(m)
    cmap.add_to(m)
    m.fit_bounds([[45.47, 13.40], [45.79, 13.80]])
    out = st_folium(m, height=430, use_container_width=True, returned_objects=['last_active_drawing'], key='map')
    clicked = (out or {}).get('last_active_drawing') or {}
    sid = (clicked.get('properties') or {}).get('id')
    if sid and sid != ss.get('last_click'):
        ss.last_click = sid
        ss.pending_area = list(dict.fromkeys(ss.area + [sid]))
        ss.pending_focus = sid
        st.rerun()
    st.caption('Click a sector to select it · green dots: mussel farms · colours: daily mean on the selected date · '
               'O₂ map = simulated bottom O₂ (median of 500 members); other drivers MODELLED (Copernicus/ERA5)')

with col_kpi:
    s = ss.focus if ss.area else 'S6'
    st.markdown(f"#### {s} · {sector_props()[s]['name']} · {DATES[day]:%d %b}")
    o2 = series(case, s, 'O2_b')[day]
    k1, k2 = st.columns(2)
    k1.metric('Bottom O₂ (sim.)', f'{o2[Q["p50"]]:.2f} mL/L', f'5–95 %: {o2[0]:.2f}–{o2[4]:.2f}', delta_color='off',
              help='Median of 500 members; 5–95%: ' + f'{o2[0]:.2f}–{o2[4]:.2f} mL/L. 2 mL/L ≈ 2.9 mg/L hypoxia threshold')
    tb = driver(case, s, 'Tb')[day]; tb0 = driver('B0', s, 'Tb')[day]
    k2.metric('Bottom temperature', f'{tb:.1f} °C', f'{tb - tb0:+.1f} vs climatology', delta_color='inverse')
    hrs = series(case, s, 'threshold_hours')[:day + 1, Q['p50'], 0].sum()
    k3, k4 = st.columns(2)
    k3.metric('Hours < 2 mL/L since 1 Aug', f'{hrs:.0f} h', help='Median member, cumulative')
    st_ = driver(case, s, 'strat')[day]
    k4.metric('Stratification', f'{st_:.2f} kg/m³', f'{st_ - driver("B0", s, "strat")[day]:+.2f} vs climatology', delta_color='inverse')
    rows = []
    for leaf in selected:
        q = series(case, s, 'r', leaf)
        if q is None:
            rows.append((net.name(leaf), '—', 'not simulated here'))
            continue
        val = q[day, Q['p50']]
        flag = 'no modelled response' if leaf == 'G_MYT' else ('depleted' if val < .2 else 'declining' if val < .8 else 'stable')
        rows.append((net.name(leaf), f'{val:.2f}', flag))
    if rows:
        st.markdown('**Your species (relative index r, 1 = reference)**')
        st.dataframe(pd.DataFrame(rows, columns=['Species', 'r (median)', 'status']), hide_index=True, height=min(250, 38 + 35 * len(rows)))
    if 'G_MYT' in selected:
        st.info('Mussels (G_MYT) have no oxygen or food response in this model version (open scientific decision). '
                'Suspension-feeding bivalves (G_BIV_SUS) are the labelled proxy.', icon='ℹ️')

tab_mon, tab_sim, tab_net = st.tabs(['📈 Monitor', '🧪 Simulate an event', '🕸️ Food web & sources'])


def band_trace(fig, x, q, name, colour, dash=None, show_band=True):
    if show_band:
        fig.add_trace(go.Scatter(x=list(x) + list(x[::-1]), y=list(q[:, Q['p95']]) + list(q[::-1, Q['p5']]), fill='toself',
                                 fillcolor=colour.replace('rgb', 'rgba').replace(')', ',0.10)'), line=dict(width=0),
                                 hoverinfo='skip', showlegend=False, legendgroup=name))
        fig.add_trace(go.Scatter(x=list(x) + list(x[::-1]), y=list(q[:, Q['p75']]) + list(q[::-1, Q['p25']]), fill='toself',
                                 fillcolor=colour.replace('rgb', 'rgba').replace(')', ',0.22)'), line=dict(width=0),
                                 hoverinfo='skip', showlegend=False, legendgroup=name))
    fig.add_trace(go.Scatter(x=x, y=q[:, Q['p50']], name=name, line=dict(color=colour, width=2.4, dash=dash), legendgroup=name))


PALETTE = ['rgb(14,116,144)', 'rgb(190,24,93)', 'rgb(234,88,12)', 'rgb(22,163,74)', 'rgb(124,58,237)', 'rgb(202,138,4)',
           'rgb(71,85,105)', 'rgb(220,38,38)']

# ---------------------------------------------------------------- Monitor
with tab_mon:
    s = ss.focus if ss.area else 'S6'
    c1, c2 = st.columns(2)
    with c1:
        st.markdown(f'#### Population trend · {s}')
        st.caption('Relative index r = D·F (direct survival × food factor); 1 = reference state on 1 Aug. '
                   'Line: median of 500 members; bands: 25–75 % and 5–95 %. SYNTHETIC sensitivity, not observed abundance.')
        show = st.multiselect('Species on chart', focus_species, default=focus_species[:6], format_func=net.name, key='mon_species')
        bands = st.toggle('Show uncertainty bands', value=True)
        fig = go.Figure()
        for i, leaf in enumerate(show):
            q = series(case, s, 'r', leaf)
            if q is not None:
                band_trace(fig, DATES, q, net.name(leaf), PALETTE[i % len(PALETTE)], show_band=bands)
        fig.add_vline(x=DATES[day], line=dict(color='#0f172a', dash='dot'))
        fig.update_layout(height=430, yaxis=dict(title='r (relative to reference)', range=[0, 1.05]),
                          margin=dict(t=10, b=10, l=10, r=10), legend=dict(orientation='h', y=-.15))
        st.plotly_chart(fig, key='trend')
    with c2:
        st.markdown(f'#### Environmental drivers for your species · {s}')
        rel = net.drivers_for(show or selected, O2_RESPONSIVE)
        picks = st.multiselect('Drivers', [d for d, _ in rel] + [d for d in net.DRIVER_LABEL if d not in dict(rel)],
                               default=[d for d, _ in rel][:3], format_func=lambda d: net.DRIVER_LABEL[d], key='drivers')
        st.caption('Solid: selected scenario · dashed: seasonal baseline (B0 climatology) · red dotted: 2 mL/L hypoxia. '
                   'Chosen from the food-web stress links: ' +
                   '; '.join(f'**{net.DRIVER_LABEL[d].split(" (")[0]}** ({why})' for d, why in rel[:4]))
        from plotly.subplots import make_subplots
        nrow = max(len(picks), 1)
        fig = make_subplots(rows=nrow, cols=1, shared_xaxes=True, vertical_spacing=.04,
                            subplot_titles=[net.DRIVER_LABEL[d] for d in picks] or [''])
        for i, d in enumerate(picks):
            colour = PALETTE[i % len(PALETTE)]
            fig.add_trace(go.Scatter(x=DATES, y=driver(case, s, d), name=net.DRIVER_LABEL[d], showlegend=False,
                                     line=dict(color=colour, width=2.2)), row=i + 1, col=1)
            if case != 'B0' and d != 'O2_b':   # B0 bottom O2 fails its diagnostic gate: not used as a reference
                fig.add_trace(go.Scatter(x=DATES, y=driver('B0', s, d), name='seasonal baseline', showlegend=False,
                                         line=dict(color=colour, width=1.2, dash='dash')), row=i + 1, col=1)
            if d in ('O2_b', 'above'):
                fig.add_hline(y=2, line=dict(color='#b91c1c', width=1, dash='dot'), row=i + 1, col=1)
            fig.add_vline(x=DATES[day], line=dict(color='#0f172a', dash='dot'), row=i + 1, col=1)
        fig.update_layout(height=max(300, 150 * nrow + 60), margin=dict(t=30, b=10, l=10, r=10))
        fig.update_annotations(font_size=12)
        st.plotly_chart(fig, key='drivers_chart')
        st.caption('Drivers are MODELLED daily means (Copernicus Mediterranean products, ERA5 wind) mapped to the sector, '
                   'not buoy observations. Bottom O₂ is simulated by the engine.')

# ---------------------------------------------------------------- Simulate
with tab_sim:
    import whatif
    st.markdown('#### What happens to the populations if the environment changes for a few days?')
    st.caption('Live paired runs of the engine (100 members, same parameters and seeds with and without the event). '
               'Levers act only inside the event window. The model has no recovery: losses are permanent.')
    a, b, c = st.columns([1.1, 1, 1])
    with a:
        start = st.slider('Event starts on', 0, 110, 3, format='%d', key='ev_start',
                          help='Day index from 1 Aug. Early August shows the clearest effects: later, bottom O₂ in the baseline is already near 0')
        st.caption(f'Start: **{DATES[start]:%d %b %Y}**')
        duration = st.radio('Event duration', [3, 7, 10], index=1, horizontal=True, format_func=lambda d: f'{d} days')
    with b:
        d_o2 = st.slider('Δ O₂ of overlying water (mL/L)', -3.0, 3.0, -2.0, .1,
                         help='Low-oxygen water mass above the bottom layer (negative) or supersaturation (positive)')
        wind = st.slider('Wind factor (calm spell < 1)', 0.0, 3.0, .2, .1, help='Less wind = less ventilation of the bottom layer')
    with c:
        dT = st.slider('Water warming (°C, whole column)', 0.0, 3.0, 2.0, .5, help='O₂ saturation recomputed; temperatures capped at 29.9 °C')
        sim_sectors = st.multiselect('Sectors to simulate', SECTORS, default=ss.area or ['S5'])
        run = st.button('▶ Run simulation', type='primary', width='stretch')
    if run:
        lv = whatif.Levers(start_day=start, duration_days=duration, d_above_O2=d_o2, wind_factor=wind, d_temp=dT)
        res = {}
        with st.spinner('Running the engine (first run loads forcing and compiled code, ~10–20 s)…'):
            for sec in sim_sectors:
                try:
                    res[sec] = whatif.scenario(case, sec, lv)
                except ValueError as exc:
                    st.error(f'{sec}: forcing outside the model applicability range ({exc}). Reduce the warming.')
        ss.sim = dict(levers=lv, res=res, case=case)
    sim = ss.get('sim')
    if sim and sim['res']:
        lv, res = sim['levers'], sim['res']
        end = min(lv.start_day + lv.duration_days, 121)
        after = min(end + 10, 121)
        lo_d, hi_d = max(lv.start_day - 5, 0), min(after + 5, 121)
        x = DATES[lo_d:hi_d + 1]
        sec = ss.focus if ss.focus in res else next(iter(res))
        base, pert = res[sec]
        leaves = base['leaves']
        st.markdown(f'##### {sec} · {sim["case"]} · event {DATES[lv.start_day]:%d %b} – {DATES[end]:%d %b} '
                    f'(ΔO₂ {lv.d_above_O2:+.1f} mL/L, wind ×{lv.wind_factor:.1f}, +{lv.d_temp:.1f} °C)')
        g1, g2 = st.columns(2)
        with g1:
            fig = go.Figure()
            qb = np.quantile(base['O2_b'], [.05, .25, .5, .75, .95], axis=1).T
            qp = np.quantile(pert['O2_b'], [.05, .25, .5, .75, .95], axis=1).T
            band_trace(fig, x, qb[lo_d:hi_d + 1], 'Bottom O₂ · no event', 'rgb(71,85,105)', dash='dash')
            band_trace(fig, x, qp[lo_d:hi_d + 1], 'Bottom O₂ · with event', 'rgb(220,38,38)')
            fig.add_vrect(x0=DATES[lv.start_day], x1=DATES[end], fillcolor='#fde68a', opacity=.35, line_width=0, annotation_text='event')
            fig.add_hline(y=2, line=dict(color='#b91c1c', width=1, dash='dot'))
            fig.update_layout(height=360, yaxis_title='Bottom O₂ (mL/L)', margin=dict(t=10, b=10, l=10, r=10), legend=dict(orientation='h', y=-.2))
            st.plotly_chart(fig, key='sim_o2')
        with g2:
            fig = go.Figure()
            for i, leaf in enumerate([l_ for l_ in focus_species if l_ in leaves][:6]):
                j = leaves.index(leaf)
                d = pert['r'][:, :, j] - base['r'][:, :, j]       # paired, member-wise
                qd = np.quantile(d, [.05, .25, .5, .75, .95], axis=1).T * 100
                qd[:, 2] = d.mean(axis=1) * 100     # line = expected (mean) paired change
                band_trace(fig, x, qd[lo_d:hi_d + 1], net.name(leaf), PALETTE[i % len(PALETTE)])
            fig.add_vrect(x0=DATES[lv.start_day], x1=DATES[end], fillcolor='#fde68a', opacity=.35, line_width=0)
            fig.update_layout(height=360, yaxis_title='Change in r (pp): line = expected, bands = 25–75 / 5–95 %', margin=dict(t=10, b=10, l=10, r=10),
                              legend=dict(orientation='h', y=-.2))
            st.plotly_chart(fig, key='sim_species')
        # impact table at +3/+7/+10 days after the event start, and collateral ranking
        rows = []
        for sid, (bs, pt) in res.items():
            for j, leaf in enumerate(bs['leaves']):
                row = dict(sector=sid, code=leaf, species=net.name(leaf), yours=leaf in selected,
                           r_before=float(np.median(bs['r'][lv.start_day, :, j])))
                for h in (3, 7, 10):
                    t = min(lv.start_day + h, 121)
                    row[f'Δr +{h} d (pp)'] = float(np.mean(pt['r'][t, :, j] - bs['r'][t, :, j])) * 100
                t = min(lv.start_day + 10, 121)
                row['P(loss >10 pp) +10 d'] = float(np.mean(pt['r'][t, :, j] - bs['r'][t, :, j] < -.10))
                row['Δr 10 d after event (pp)'] = float(np.mean(pt['r'][after, :, j] - bs['r'][after, :, j])) * 100
                rows.append(row)
        table = pd.DataFrame(rows)
        key_col = 'Δr +10 d (pp)'
        st.markdown('##### Who pays? Impact on every population in the simulated sectors')
        t1, t2 = st.columns([1.25, 1])
        with t1:
            worst = table.groupby(['code', 'species', 'yours'], as_index=False)[key_col].min().sort_values(key_col).head(12)
            fig = go.Figure(go.Bar(x=worst[key_col], y=worst['species'], orientation='h',
                                   marker_color=['#0e7490' if y else '#be123c' for y in worst['yours']],
                                   text=[f'{v:+.1f}' for v in worst[key_col]], textposition='outside'))
            fig.update_layout(height=380, xaxis_title='Expected change in r at +10 days (pp; worst sector)',
                              yaxis=dict(autorange='reversed'), margin=dict(t=10, b=10, l=10, r=40))
            st.plotly_chart(fig, key='collateral')
            st.caption('Teal: your species · red: collateral — populations you did not select. Mean of paired member-wise differences.')
        with t2:
            mine = table[table.yours].sort_values(key_col)
            st.dataframe(mine[['sector', 'species', 'r_before', 'Δr +3 d (pp)', 'Δr +7 d (pp)', 'Δr +10 d (pp)', 'P(loss >10 pp) +10 d']]
                         .round(2), hide_index=True, height=230)
            st.caption('Δr = expected (mean) paired change, percentage points of r. P = share of the 100 parameter sets '
                       'losing more than 10 pp: the response is often all-or-nothing, so read both.')
            collateral = table[~table.yours].groupby(['code', 'species'], as_index=False)[key_col].min().sort_values(key_col)
            collateral = collateral[collateral[key_col] < -.5].head(4)
            lines = []
            for _, r_ in collateral.iterrows():
                p = net.path_to(selected, r_['code'])
                via = ' → '.join(net.name(n) for n in p) if p else 'no feeding link to your species'
                cause = 'direct oxygen stress' if r_['code'] in O2_RESPONSIVE else 'food-web knock-on'
                lines.append(f"- **{r_['species']}** {r_[key_col]:+.1f} pp ({cause}) · connected via: {via}")
            if lines:
                st.markdown('**Collateral losses**\n' + '\n'.join(lines))
        # recommendation (transparent rules)
        o2_min = float(np.median(pert['O2_b'][lv.start_day:end + 1], axis=1).min())
        mine_valid = table[table.yours & (table.code != 'G_MYT')]
        worst_mine = mine_valid[key_col].min() if len(mine_valid) else 0.
        depleted = mine_valid[mine_valid.r_before < .1]['species'].unique().tolist()
        st.markdown('##### Decision support (rule-based, transparent)')
        if len(mine_valid) == 0:
            st.info('None of your species has a modelled response in the simulated sectors. No basis for intervention.')
        elif worst_mine > -1 and mine_valid['P(loss >10 pp) +10 d'].max() < .05:
            st.success(f'**Do not intervene.** Your species change by less than 1 percentage point (worst {worst_mine:+.1f} pp). '
                       'Any intervention would add risk without a demonstrated benefit.')
        else:
            pmax = float(mine_valid['P(loss >10 pp) +10 d'].max())
            msg = (f'**Your species lose up to {-worst_mine:.1f} pp (expected), with a {pmax:.0%} chance of a loss above 10 pp.** '
                   f'Minimum bottom O₂ during the event (median member): {o2_min:.2f} mL/L.')
            if o2_min < 2:
                msg += ' The loss is oxygen-driven: a *local, temporary* aeration (OXY) test is the candidate measure.'
            if lines:
                msg += f' Before acting, weigh the collateral: {len(collateral)} non-target populations also lose >0.5 pp.'
            st.warning(msg)
        if depleted:
            st.error('Already depleted in the baseline before the event (r < 0.1): ' + ', '.join(depleted) +
                     '. Nothing is left to protect there; an intervention cannot restore losses in this model.')
        st.caption('Rules: expected |Δr| < 1 pp and <5 % chance of a >10 pp loss → no intervention; oxygen-driven loss (min O₂ < 2 mL/L) → OXY only as a local test; '
                   'collateral listed before any action. SYNTHETIC sensitivity: for discussion, not for operational decisions.')
    else:
        st.info('Set the event and press **Run simulation**. Defaults: a 7-day calm, warm, low-oxygen spell from 4 Aug. '
                'Tip: start in early August; by mid-August simulated bottom O₂ in the baseline is already close to 0 in most '
                'sectors, so the populations have little left to lose. Raising O₂ helps far less than lowering it harms: '
                'the model has no recovery.')

# ---------------------------------------------------------------- Food web
with tab_net:
    st.markdown('#### Food web around your species')
    st.caption('Feeding links from data/edges.json (resource → consumer), aggregates expanded to their members. '
               'Every link carries its literature source in the network files.')
    rows = []
    for leaf in selected:
        rows.append(dict(species=net.name(leaf), code=leaf, layer=net.LAYERS.get(leaf[0], ''),
                         eats=', '.join(net.name(p) for p in sorted(G['prey'][leaf])) or '—',
                         eaten_by=', '.join(net.name(p) for p in sorted(G['predators'][leaf])) or '—',
                         oxygen_response='yes (engine)' if leaf in O2_RESPONSIVE else 'no',
                         stressors=', '.join(sorted(G['stress'][leaf])) or '—'))
    st.dataframe(pd.DataFrame(rows), hide_index=True)
    st.caption('Evidence labels: OBSERVED · MODELLED · LITERATURE · SYNTHETIC · INFERRED. '
               f"Pilot: {META['run']}, {META['n_members']} members, seed {META['root_seed']}.")
