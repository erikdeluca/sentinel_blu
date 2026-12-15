FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    SENTINEL_FORCING_BUNDLE=/app/data/sim/dashboard/forcing_bundle.npz \
    SENTINEL_TASK22_ROOT=/var/lib/sentinel SENTINEL_RUNS=/var/lib/sentinel NUMBA_CACHE_DIR=/var/lib/sentinel/numba_cache \
    SENTINEL_CACHE_ENTRIES=12 MALLOC_ARENA_MAX=2 \
    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 \
    STREAMLIT_SERVER_FILE_WATCHER_TYPE=none STREAMLIT_BROWSER_GATHER_USAGE_STATS=false \
    PYTHON=python HOST=0.0.0.0 DASHBOARD=demo

RUN useradd --create-home --uid 1000 sentinel && mkdir -p /var/lib/sentinel && chown sentinel /var/lib/sentinel
WORKDIR /app

COPY deploy/requirements-dashboard.txt /tmp/requirements.txt
RUN pip install --only-binary=:all: -r /tmp/requirements.txt && rm /tmp/requirements.txt

# Inietta GoatCounter prima di passare a USER sentinel (richiede permessi root su site-packages)
RUN python -c "import pathlib, streamlit; p = pathlib.Path(streamlit.__file__).parent / 'static' / 'index.html'; html = p.read_text(); tag = '<script>window.goatcounter={path:function(p){return location.hostname+p}}</script><script data-goatcounter=\"https://erikdeluca.goatcounter.com/count\" async src=\"//gc.zgo.at/count.js\"></script></head>'; assert '</head>' in html; p.write_text(html.replace('</head>', tag, 1))"

# Only what the dashboards read at runtime (about 11 MB).
COPY --chown=sentinel sentinel/ sentinel/
COPY --chown=sentinel config/ config/
COPY --chown=sentinel data/nodes.json data/edges.json data/diet_coverage.json data/network_v2_references.json data/mussel_farms.json data/
COPY --chown=sentinel data/spatial/ data/spatial/
COPY --chown=sentinel data/sim/diet_ledger.json data/sim/
COPY --chown=sentinel data/sim/dashboard/ data/sim/dashboard/
COPY --chown=sentinel dashboard/ dashboard/
COPY --chown=sentinel dashboard_client/ dashboard_client/
COPY --chown=sentinel dashboard_demo/ dashboard_demo/
COPY --chown=sentinel viz/index.html viz/
COPY --chown=sentinel scripts/run_demo.sh scripts/run_client.sh scripts/
COPY --chown=sentinel deploy/warmup.py deploy/

USER sentinel
# Compile the engine once (numba cache stored in the image) and check the bundle loads. About a minute on a Pi 5.
RUN python deploy/warmup.py

EXPOSE 8080
HEALTHCHECK --interval=60s --timeout=10s --start-period=60s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/_stcore/health', timeout=5)"
CMD ["bash", "-c", "exec bash scripts/run_${DASHBOARD}.sh 8080"]