"""Plotly figures shared by the pages, and the cached trophic-network page."""
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from app.lib import rete
from app.lib.data import DATES, G, STRATI, nome, num, reading
from app.lib.ui import C

def style(fig, height):
    fig.update_layout(height=height, margin=dict(t=30, b=10, l=10, r=10), paper_bgcolor='rgba(0,0,0,0)',
                      plot_bgcolor='rgba(0,0,0,0)', legend=dict(orientation='h', y=-.15), font=dict(color=C['text']),
                      template='plotly_white', hovermode='x unified')
    fig.update_xaxes(gridcolor=C['grid'], tickformat='%d/%m', hoverformat='%d/%m/%Y'); fig.update_yaxes(gridcolor=C['grid'])
    return fig


def rgba(hex_colour, a):
    return f'rgba({int(hex_colour[1:3], 16)},{int(hex_colour[3:5], 16)},{int(hex_colour[5:7], 16)},{a})'


def band(fig, x, members, name, colour, scale=1., **kw):
    q = np.quantile(members, [.1, .5, .9], axis=1).T * scale
    fig.add_trace(go.Scatter(x=list(x) + list(x[::-1]), y=list(q[:, 2]) + list(q[::-1, 0]), fill='toself', hoverinfo='skip',
                             fillcolor=rgba(colour, .15), line=dict(width=0), showlegend=False), **kw)
    fig.add_trace(go.Scatter(x=x, y=q[:, 1], name=name, line=dict(color=colour, width=2.8), hovertemplate='%{y:.1f}'), **kw)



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


def food_web(values, highlight=(), height=560, title=''):
    """values: leaf -> change in points, or None (not simulated)."""
    pos = positions()
    nodes = [x for x in G['leaves'] if values.get(x) is not None]
    off = [x for x in G['leaves'] if values.get(x) is None]
    fig = go.Figure()
    ex, ey = [], []
    for s_, t_, _ in G['feed_edges']:
        ex += [pos[s_][0], pos[t_][0], None]; ey += [pos[s_][1], pos[t_][1], None]
    fig.add_trace(go.Scatter(x=ex, y=ey, mode='lines', opacity=.5, hoverinfo='skip', showlegend=False,
                             line=dict(width=.5, color='#cbd5e1')))
    hx, hy = [], []
    for s_, t_, _ in G['feed_edges']:
        if (values.get(s_) or 0) < -2 and (values.get(t_) or 0) < -2:
            hx += [pos[s_][0], pos[t_][0], None]; hy += [pos[s_][1], pos[t_][1], None]
    fig.add_trace(go.Scatter(x=hx, y=hy, mode='lines', hoverinfo='skip', showlegend=False, line=dict(width=2.4, color=C['alert'])))
    lim = max(5., max(abs(values[n]) for n in nodes))
    marker = dict(cmin=-lim, cmax=lim, colorscale=[[0, C['alert']], [.5, '#e2e8f0'], [1, C['good']]],
                  colorbar=dict(title='Variazione', thickness=12, len=.6))
    tip = [f'{nome(n)}<br>{num(values[n])} punti' for n in nodes]
    big = set(highlight)
    show_label = [nome(n) if n in big or values[n] < -5 else '' for n in nodes]
    fig.add_trace(go.Scatter(x=[pos[n][0] for n in nodes], y=[pos[n][1] for n in nodes], mode='markers+text', text=show_label,
                             textposition='top center', textfont=dict(color=C['text'], size=12), hovertext=tip, hoverinfo='text',
                             showlegend=False, marker=dict(size=[26 if n in big else 15 for n in nodes],
                                                           color=[values[n] for n in nodes], line=dict(width=1), **marker)))
    fig.add_trace(go.Scatter(x=[pos[n][0] for n in off], y=[pos[n][1] for n in off], mode='markers', hoverinfo='skip',
                             showlegend=False, marker=dict(size=10, color='rgba(148,163,184,.3)', line=dict(width=1, color=C['muted']))))
    for letter, y in ROWS.items():
        fig.add_annotation(x=-.02, y=y, text=STRATI[letter], showarrow=False, xanchor='right', font=dict(color=C['muted'], size=11))
    fig.add_annotation(x=.84, y=3.85, text='Fondale', showarrow=False, font=dict(color=C['muted'], size=12))
    fig.update_layout(height=height, margin=dict(t=30 if title else 10, b=10, l=140, r=10),
                      title=dict(text=title, font=dict(size=14, color=C['text'])),
                      paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)', font=dict(color=C['text']),
                      xaxis=dict(visible=False, range=[-.03, 1.0]), yaxis=dict(visible=False, range=[-.4, 4.4]))
    return fig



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
