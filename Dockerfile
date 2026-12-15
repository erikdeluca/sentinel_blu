# syntax=docker/dockerfile:1
FROM --platform=linux/arm64 python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    PATH=/opt/venv/bin:$PATH \
    SENTINEL_FORCING_BUNDLE=/app/data/sim/dashboard/forcing_bundle.npz \
    SENTINEL_TASK22_ROOT=/var/lib/sentinel \
    SENTINEL_RUNS=/var/lib/sentinel \
    NUMBA_CACHE_DIR=/var/lib/sentinel/numba_cache \
    SENTINEL_CACHE_ENTRIES=12 \
    MALLOC_ARENA_MAX=2 \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    NUMEXPR_NUM_THREADS=1 \
    STREAMLIT_SERVER_FILE_WATCHER_TYPE=none \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

RUN useradd --create-home --uid 1000 sentinel \
    && mkdir -p /var/lib/sentinel \
    && chown sentinel /var/lib/sentinel
WORKDIR /app

# uv (pinned), then the locked runtime dependencies. /opt/venv stays owned by root, read-only for sentinel.
COPY --from=ghcr.io/astral-sh/uv:0.11.6 /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

# Inject GoatCounter before USER sentinel (needs root on the venv's site-packages).
RUN python -c "import pathlib, streamlit; p = pathlib.Path(streamlit.__file__).parent / 'static' / 'index.html'; html = p.read_text(); tag = '<script>window.goatcounter={path:function(p){return location.hostname+p}}</script><script data-goatcounter=\"https://erikdeluca.goatcounter.com/count\" async src=\"//gc.zgo.at/count.js\"></script></head>'; assert '</head>' in html; p.write_text(html.replace('</head>', tag, 1))"

# Only what the warm-up needs (explicit whitelist, never data/raw).
COPY --chown=sentinel sentinel/ sentinel/
COPY --chown=sentinel config/ config/
COPY --chown=sentinel data/nodes.json data/edges.json data/diet_coverage.json data/network_v2_references.json data/mussel_farms.json data/
COPY --chown=sentinel data/spatial/ data/spatial/
COPY --chown=sentinel data/sim/diet_ledger.json data/sim/
COPY --chown=sentinel data/sim/dashboard/ data/sim/dashboard/
COPY --chown=sentinel app/__init__.py app/
COPY --chown=sentinel app/lib/ app/lib/
COPY --chown=sentinel app/warmup.py app/

USER sentinel
# Compile the engine once (numba cache stored in the image) and check the bundle loads.
RUN python app/warmup.py

# UI files last: editing them does not invalidate the warm-up layer.
COPY --chown=sentinel app/streamlit_app.py app/
COPY --chown=sentinel app/pages/ app/pages/
COPY --chown=sentinel app/assets/ app/assets/
COPY --chown=sentinel .streamlit/ .streamlit/

EXPOSE 8080
HEALTHCHECK --interval=60s --timeout=10s --start-period=60s --start-interval=2s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/_stcore/health', timeout=5)"
CMD ["python", "-m", "streamlit", "run", "app/streamlit_app.py", "--server.port", "8080", "--server.address", "0.0.0.0"]
