# Architecture

Sentinel Blu has three Python packages and a data folder:

- `app/` is the Streamlit dashboard: pages, shared helpers in `app/lib/`, and the what-if wrapper `app/lib/whatif.py`.
- `sentinel/` is the offline simulation engine: the trophic network logic, the forcing, the hypoxia module and a compiled daily kernel.
- `pipeline/` contains the scripts that build the data: raw downloads, the forcing bundle, the pilot summaries.
- `data/` contains the network files, the spatial files and the precomputed outputs. Raw inputs go to `data/raw/`, which git ignores.

The dashboard never needs raw data at run time. It reads the precomputed forcing bundle, so the engine can run on a small device.

## Runtime

```mermaid
flowchart LR
    user(["Browser"]) --> app["app/<br/>streamlit_app.py, pages/"]
    app --> lib["app/lib/<br/>data, charts, ui, network"]
    app --> whatif["app/lib/whatif.py"]
    lib --> files[("data/nodes.json, data/edges.json<br/>data/spatial/sectors.geojson<br/>data/sim/dashboard/pilot_daily.npz")]
    whatif -->|"simulation calls"| sentinel["sentinel/engine/<br/>simulation, forcing, diet, core,<br/>modules/hypoxia, accelerated"]
    whatif -->|"base_forcing() reads the bundle"| bundle[("data/sim/dashboard/forcing_bundle.npz")]
    sentinel -. "forcing supplied by whatif" .-> bundle
```

The chain is `app/` → `app/lib/whatif.py` → `sentinel/` → `data/sim/dashboard/forcing_bundle.npz`. In the code, `whatif.py` reads the bundle itself and passes the forcing to the engine. `app/lib/data.py` and `app/lib/network.py` read the other files directly.

`sentinel/engine/forcing.py` has a second forcing path, `load_sector()`. It remaps the raw Copernicus and ERA5 files and is used by the pipeline. The app uses it only when `SENTINEL_FORCING_BUNDLE` is unset.

### What-if request

1. The user changes a lever on a page (start day, duration, wind factor, oxygen, temperature, or a harvest).
2. `whatif.projection()` and `whatif.scenario()` take the base forcing from the bundle. `base_forcing()` is cached, and the cache size is set by `SENTINEL_CACHE_ENTRIES`.
3. `perturb()` changes the hourly forcing only inside the event window. Everything outside the window stays identical to the baseline.
4. `run_members()` runs the 100 members in the same loop as `sentinel.engine.simulation.simulate`, but keeps the daily values of each member. The compiled kernel in `sentinel/engine/accelerated.py` runs the daily step.
5. The page shows the paired difference between the scenario and the baseline, member by member.

`tests/test_whatif_parity.py` checks that `run_members` gives the same numbers as `simulate`.

## Build-time data flow

```mermaid
flowchart LR
    cfg["config/data_sources.toml"] --> dl["pipeline/download_copernicus.py<br/>pipeline/download_era5.py"]
    dl --> raw[("data/raw/<br/>git-ignored")]
    raw --> exp["pipeline/export_forcing_bundle.py"]
    engine["sentinel/engine/forcing.py<br/>load_sector()"] --> exp
    exp --> bundle[("data/sim/dashboard/forcing_bundle.npz")]
    raw --> ver["pipeline/verify_raw.py"]
    bundle --> ver
    runs[("$SENTINEL_RUNS/RUN_NAME/<br/>summary files")] --> bpd["pipeline/build_pilot_data.py"]
    bpd --> pilot[("data/sim/dashboard/pilot_daily.npz")]
    bpd --> meta[("data/sim/dashboard/pilot_meta.json")]
```

The steps are described in [data-pipeline.md](data-pipeline.md). The commands for the Raspberry Pi are in [deployment.md](deployment.md).

## Components

| Path | Role |
|---|---|
| `app/streamlit_app.py` | Entry point and router. It shows the login page, then the pages of the chosen profile. |
| `app/pages/` | One file per page: `farm.py`, `gulf.py`, `fishing.py`, `login.py`. |
| `app/lib/whatif.py` | Levers, the bundle reader, `run_members`, `scenario`, `projection`. |
| `app/lib/data.py`, `charts.py`, `ui.py`, `rete.py`, `network.py` | Shared constants, loaders, charts, layout and graph helpers. |
| `app/warmup.py` | Build-time check: compiles the engine and runs the default cases. Run inside the Docker image. |
| `sentinel/engine/core.py` | Evidence inputs, activation manifest and diet ledger access. |
| `sentinel/engine/diet.py` | Deterministic diet resolution from the evidence files. |
| `sentinel/engine/forcing.py` | Sector geometry, the raw-data forcing path and the forcing checks. |
| `sentinel/engine/parameters.py` | Latin-hypercube member table (500 members, fixed root seed). |
| `sentinel/engine/modules/hypoxia.py` | Oxygen dynamics and the hypoxia hazard. |
| `sentinel/engine/simulation.py` | Reference NumPy loop (`simulate`, `simulate_numpy`). |
| `sentinel/engine/accelerated.py` | Numba-compiled daily kernel. Changes need a dedicated issue (see [CONTRIBUTING.md](../CONTRIBUTING.md)). |
| `pipeline/` | Downloads, forcing export, pilot summaries and verification. |
| `config/` | Pipeline and simulation settings, including `data_sources.toml` and the activation manifest. |
| `tests/` | Golden snapshots, parity, layout, sensitivity and app smoke tests. |

## Deployment

The Dockerfile copies an explicit list of files. It installs the locked dependencies, runs `app/warmup.py` to compile the engine once, and then copies the UI files. The container serves port 8080. See [deployment.md](deployment.md) for the Raspberry Pi setup.
