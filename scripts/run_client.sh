#!/usr/bin/env bash
# Sentinel Blu client control centre (v2). Opens on http://localhost:${1:-8502}.
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export SENTINEL_RUNS="${SENTINEL_RUNS:-$HOME/sentinel_runs}"
export SENTINEL_TASK22_ROOT="${SENTINEL_TASK22_ROOT:-$SENTINEL_RUNS}"
export NUMBA_CACHE_DIR="${NUMBA_CACHE_DIR:-$SENTINEL_RUNS/numba_cache}"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
PY="${PYTHON:-.venv/bin/python}"
exec "$PY" -m streamlit run dashboard_client/app.py --server.port "${1:-8502}" --server.address "${HOST:-0.0.0.0}" \
  --server.headless true --browser.gatherUsageStats false --client.toolbarMode minimal --theme.base light --theme.primaryColor "#0369a1"
