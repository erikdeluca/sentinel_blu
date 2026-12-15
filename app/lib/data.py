"""Data and constants shared by every page: sectors, labels, the pilot daily series and the network graph."""
from datetime import date
from pathlib import Path
import json

import numpy as np
import pandas as pd
import streamlit as st

from app.lib import network as net

ROOT = Path(__file__).resolve().parents[2]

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



# ------------------------------------------------------------------ data
@st.cache_resource
def load():
    data = np.load(ROOT / 'data/sim/dashboard/pilot_daily.npz')
    arrays = {k: data[k] for k in data.files}
    geo = json.loads((ROOT / 'data/spatial/sectors.geojson').read_text())
    return arrays, geo


ARR, GEO = load()
G = net.graph()
FEATURES = {f['properties']['id']: f for f in GEO['features']}


def reading(sector, name):
    if name == 'O2_b':
        return ARR[f'{CASE}|{sector}|O2_b'][:, 2]
    return ARR[f'H-obs|{sector}|drv|{name}']

def o2_status(sector, day):
    v = float(reading(sector, 'O2_b')[day]); drop = float(reading(sector, 'O2_b')[max(day - 3, 0)]) - v
    return 'alert' if v < 2 else 'watch' if (v < 3.5 or drop > .8) else 'good'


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



def change_at(base, pert, t):
    return {leaf: float((pert['r'][t, :, j] - base['r'][t, :, j]).mean() * 100) for j, leaf in enumerate(base['leaves'])}


def with_proxy(values):
    values = dict(values)
    if PROXY['G_MYT'] in values:
        values['G_MYT'] = values[PROXY['G_MYT']]
    return values
