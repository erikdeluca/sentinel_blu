"""Institutions view, state of the gulf: sector map, trophic network and the sector's time series."""
import streamlit as st

from app.lib.charts import network_page, side_plots
from app.lib.data import DATES, FARM, SETTORI, it_date
from app.lib.ui import keep_widget_state, sector_picker

keep_widget_state()  # the overfishing parameters survive a visit to this page
day = FARM['day']
st.markdown(f"<p class='sb-h1'>Stato del Golfo di Trieste</p><p class='sb-sub'>Situazione di {it_date(DATES[day])} &middot; "
            "fonti: Copernicus Marine (4,2 km, giornaliero) ed ERA5</p>", unsafe_allow_html=True)
sec = sector_picker('gulf_map', day)
left, right = st.columns([1.65, 1])
with left:
    st.markdown("<p class='sb-h2'>Rete trofica del golfo</p><p class='sb-small'>Passa sopra una specie per vedere di cosa si "
                "nutre e chi la mangia; clicca per evidenziarne i collegamenti.</p>", unsafe_allow_html=True)
    st.components.v1.html(network_page(), height=900, scrolling=False)
with right:
    st.markdown(f"<p class='sb-h2'>{SETTORI[sec]}</p><p class='sb-small'>Agosto–novembre 2026 · clicca sulla mappa per "
                "cambiare area</p>", unsafe_allow_html=True)
    st.plotly_chart(side_plots(sec, day), theme=None, key='uni_side')
