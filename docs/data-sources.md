# Sentinel Blu – Risorse di terze parti

> Versione Markdown del documento "Risorse di terze parti". Il PDF originale non è incluso nel repository. Questo elenco è la base per il futuro `NOTICE.md` (Issue #8).

Elenco di dati, modelli, codice e componenti esistenti usati nel prototipo. Tutto il resto (motore di simulazione, rete trofica, dashboard, distribuzione) è stato sviluppato dal team.

## 1. Dati

Licenze verificate il 13/12/2026, sui metadati dei file scaricati e sulle pagine ufficiali dei fornitori.

| Risorsa | Uso nel progetto | Licenza |
|---|---|---|
| Copernicus Marine – Mediterraneo, fisica: temperatura, salinità, strato rimescolato, correnti | Condizioni ambientali dei 7 settori | Licenza Copernicus Marine (gratuita). Consente prodotti a valore aggiunto "per qualsiasi scopo", con citazione e DOI |
| Copernicus Marine – Mediterraneo, biogeochimica: ossigeno, nutrienti, plancton | Riferimenti di ossigeno e plancton | Come sopra |
| Copernicus Marine – colore del mare: clorofilla, torbidità | Controllo dei dati sul plancton | Come sopra |
| ERA5 (ECMWF / Copernicus Climate Change Service) | Vento orario nel golfo centrale | Licenza Copernicus C3S: uso "per qualsiasi scopo lecito", con citazione |
| …scaricato tramite l'API gratuita di Open-Meteo | Download dei dati ERA5 | Dati CC BY 4.0, ma il servizio gratuito è riservato all'uso non commerciale (termini Open-Meteo) |
| EMODnet Bathymetry (DTM) | Profondità e definizione dei settori | CC BY 4.0 |
| OGS – NODC/IPT: mesozooplancton LTER, microzooplancton LTER, picoplancton LTER (3 dataset) | Valori di riferimento delle popolazioni | CC BY 4.0 (dai metadati) |
| OGS – MAISHA (diete dei pesci del Mediterraneo) | Diete dei pesci | CC BY 4.0 (dai metadati) |
| OGS – NODC/IPT: fitoplancton C1-LTER (1986–2005, 2006–2009, dal 2010), fitoplancton Grado 2016, SOSTEMITS, microzooplancton C1 (1986–1990, 1998–2010), macrozoobenthos C1-LTER, avvistamenti di delfini e meduse (AvvistApp): 10 dataset | Valori di riferimento delle popolazioni | CC BY-NC 4.0 (dai metadati) |
| OBIS – dataset fitoplancton C1-LTER dal 2010 (via EurOBIS) | Abbondanze del fitoplancton 2010–2011 | CC BY-NC 4.0 (dai metadati) |
| OBIS – presenze di specie nel golfo | Elenco delle specie presenti | Licenza diversa per ogni dataset (CC0, CC BY o CC BY-NC) |
| WoRMS (World Register of Marine Species) | Nomi e tassonomia | Testi in CC BY. Le condizioni d'uso vietano sublicenze e la ridistribuzione dell'intero database |
| ARPA FVG – bollettini oceanografici (ottobre 2022–2026) | Confronto con osservazioni reali | CC BY 3.0 IT (dichiarata nel bollettino) |
| Protezione Civile FVG – API delle stazioni | Solo verifica di disponibilità; non usati nel modello | Non verificata |
| Fonti sugli allevamenti: AMP Miramare, Quaderno mitilicoltura 2023; Environments 12:152 (2025, MDPI); registro UVHVVR sloveno | Posizione e profondità degli allevamenti | Pubblicazioni e registri pubblici; usati solo i fatti (posizioni, profondità), non i testi |

## 2. Modelli e letteratura scientifica (rete trofica e parametri)

- Libralato et al. 2006, modello Ecopath della Riserva di Miramare (EcoBase #452). L'accordo d'accesso di EcoBase richiede di citare gli autori del modello.
- Libralato et al. 2010, Biol. Conserv. 143: reti trofiche di aree protette e sfruttate dell'Adriatico.
- Coll et al. 2007, J. Mar. Syst. 67: modello ecologico dell'Adriatico settentrionale e centrale.
- Barausse et al. 2009, Estuar. Coast. Shelf Sci. 83: rete trofica dell'Adriatico settentrionale.
- Mussap et al. 2016, Reg. Stud. Mar. Sci. 6: modello 1-D (BFM) del Golfo di Trieste, usato per le preferenze alimentari del plancton.
- Borme et al. 2022, J. Mar. Sci. Eng. 10: dieta della sardina nel Golfo di Trieste.
- Mavrič et al. 2025, Water 17: dieta di Mnemiopsis leidyi nel Golfo di Trieste.
- Banche dati di tratti biologici, usate solo per i collegamenti "candidati", che non entrano nella simulazione:
  - Trophic Mode Database v1.1 (Jones et al. 2025): Zenodo, CC BY 4.0.
  - Tratti del benthos di Clare et al. 2022 (Cefas, doi:10.14466/CefasDataHub.123): Open Government Licence, secondo il record di data.gov.uk.
- Garcia & Gordon (1992), equazione di solubilità dell'ossigeno in acqua di mare.

## 3. Software e librerie (open source)

| Componente | Uso | Licenza |
|---|---|---|
| Python 3.12 | Linguaggio | PSF |
| NumPy, SciPy (incluso il campionamento Latin Hypercube) | Calcolo numerico, insieme di 500 varianti | BSD |
| Numba, llvmlite | Compilazione veloce del motore | BSD |
| pandas, xarray, netCDF4, h5netcdf, cftime, PyArrow | Lettura e gestione dei dati NetCDF e tabellari | BSD / Apache-2.0 / MIT |
| Shapely, rasterio, pyproj | Geometria dei settori, batimetria, coordinate | BSD / MIT |
| Copernicus Marine Toolbox | Download dei dati | vedi i termini del pacchetto / Apache-2.0 |
| pypdf | Estrazione del testo dai PDF di riferimento | BSD |
| Streamlit, streamlit-folium | Dashboard web | Apache-2.0 / MIT |
| Folium, Leaflet, branca | Mappa interattiva | MIT / BSD-2 |
| Plotly | Grafici | MIT |
| Matplotlib | Figure tecniche | Licenza Matplotlib (stile BSD) |
| FastAPI, Uvicorn, Pydantic | API per le simulazioni "what-if" | MIT / BSD |
| psutil, pytest | Controllo delle risorse, test | BSD / MIT |

## 4. Servizi e componenti di distribuzione

- Esri World Light Gray Canvas: sfondo della mappa (servizio online). L'attribuzione ufficiale è "Esri, HERE, Garmin, (c) OpenStreetMap contributors, and the GIS user community"; la dashboard oggi mostra solo "© Esri". Non ho potuto verificare le condizioni d'uso senza un account ArcGIS, e il servizio non viene più aggiornato. Per un prodotto commerciale conviene passare a uno sfondo con licenza chiara (account Esri, oppure tile basate su OpenStreetMap con la relativa attribuzione).
- Docker e l'immagine ufficiale python:3.12-slim-bookworm (Debian): contenitore per il Raspberry Pi.
- Cloudflare Tunnel (cloudflared, già presente sul Pi): pubblicazione della dashboard.
- Raspberry Pi OS (64 bit) su Raspberry Pi 5.

## 5. Strumenti di intelligenza artificiale

- OpenAI Codex (Sol 6.1 medium reasoning): sviluppo e revisione del motore e della rete trofica.
- Anthropic Claude Code (Claude Opus 5.5 high effort): sviluppo della dashboard, ottimizzazione e distribuzione su Raspberry Pi, raccolta delle fonti sugli allevamenti.
