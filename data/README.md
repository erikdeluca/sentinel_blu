# Data

This folder holds the network files, the spatial files and the precomputed outputs that the engine and the dashboard read. The raw downloads (Copernicus Marine, ERA5) are not in the repository: they go to `data/raw/`, which git and Docker ignore. See [docs/data-pipeline.md](../docs/data-pipeline.md) for how to recreate them.

Third-party sources and their licences are listed in [docs/data-sources.md](../docs/data-sources.md). Files marked as project-derived below have no licence yet (see the License section of the [README](../README.md)).

## Files

"Read by" lists the modules in the repository that open the file at run time. "Built by" lists the code that writes it.

| File | Provenance and content | Role | Read by |
|---|---|---|---|
| `nodes.json` | Network v2 draft (schema `network-v2-schema/0.2`). 70 nodes: compartments, functional groups, pools, environmental variables, groups. Compiled from the literature and databases in [data-sources.md](../docs/data-sources.md). | Defines every node of the trophic network. The `aliases` map `E_SALP` to `E_THAL`. | `app/lib/network.py`; `sentinel/engine/core.py` (activation manifest); `sentinel/engine/diet.py`; `sentinel/engine/runner.py` (provenance hash) |
| `edges.json` | Network v2 draft, built 2026-12-12, marked as a draft for scientific review. 137 edges: 114 `established`, 23 `hypothetical`. 88 edges carry weights. | Feeding and other links between nodes, with status, confidence, evidence category, sign and weights. | `app/lib/network.py` (graph for the app); `sentinel/engine/diet.py` (only `established` edges enter the diet) |
| `diet_coverage.json` | Draft 0.4. Coverage of each `diet_id` used in `edges.json`: 31 diets, with the residual definition. | Shows how much of each weighted diet is mapped to nodes. | `sentinel/engine/diet.py`; `sentinel/engine/runner.py` (provenance hash) |
| `network_v2_references.json` | Draft 2.0. 1,085 references from 8 sources, 244 aggregate profiles, 106 coverage profiles, 5 operators. | Literature references behind the weights and the aggregate profiles. | `sentinel/engine/diet.py`; `sentinel/engine/core.py` (input hash); `sentinel/engine/runner.py` (provenance hash) |
| `mussel_farms.json` | Built 2026-12-13, with AI assistance according to the file metadata. 8 sites. Status `partial`: the Italian sites are place-name areas without coordinates. Its source note is in `data/raw/`, which is not in the repository. | Positions and depths of mussel farms, for the mussel exposure work. | None in the code. The Docker build copies it into the image. |
| `sim/diet_ledger.json` | Task 22 version 1. The diet ledger for the 46 simulated consumers over the four event months (August to November). Labelled INFERRED diet operators, LITERATURE diet inputs, and SYNTHETIC response. | Diet inputs to the engine. | `sentinel/engine/diet.py` (`load_ledger`), used through `core.evidence_diet_ledger()` by `sentinel/engine/simulation.py` and `app/lib/whatif.py` |
| `sim/dashboard/forcing_bundle.npz` | 252 arrays. The mapped hourly forcing of 7 sectors and 3 cases, the spin-up forcing, and the what-if members. Includes wind derived from ERA5. Exported by `pipeline/export_forcing_bundle.py`. | The forcing the app and the tests use. It lets the app run without raw data. | `app/lib/whatif.py` (through `SENTINEL_FORCING_BUNDLE`, set by default); `app/warmup.py`; `pipeline/verify_raw.py`; `tests/` |
| `sim/dashboard/pilot_daily.npz` | 217 arrays. Daily 5, 25, 50, 75 and 95 percent quantiles of a 500-member pilot, per case and sector, with drivers (including ERA5 wind). | The series shown on the dashboard pages. | `app/lib/data.py` |
| `sim/dashboard/pilot_meta.json` | Metadata of the pilot: run `pilot12-20261213-0923`, 500 members, root seed 20261213, 122 days from 2026-08-01, and the labels of each output. | Records how `pilot_daily.npz` was made and how to read its labels. | None in the code. Written by `pipeline/build_pilot_data.py`. |
| `spatial/sectors.geojson` | The 7 sector polygons (S1 to S7). Depth comes from EMODnet Bathymetry (see [data-sources.md](../docs/data-sources.md)). | Map of the sectors on the dashboard. | `app/lib/data.py` |
| `spatial/sector_labels.npz` | Per-cell sector labels with longitude, latitude, depth and codes. Derived from EMODnet bathymetry. The builder is not in the repository. | Maps each model cell to a sector. | `sentinel/engine/forcing.py`; `sentinel/engine/diet.py` (provenance hash) |
| `spatial/forcing_support.json` | Horizontal support of the forcing per sector, with the assumptions (for example, the model grid is about 4.2 km). | Records which model cells support each sector. | `sentinel/engine/forcing.py` |
| `spatial/sector_summary.json` | Geometry summary of the sectors: domain area, cell size, reassigned cells and validation checks. Built 2026-12-12. | Quality record of the sector geometry. | None in the code. |

## Regenerating the outputs

From the repository root:

```bash
uv run --group data python -m pipeline.download_copernicus    # raw Copernicus Marine files into data/raw/
uv run --group data python -m pipeline.download_era5          # raw ERA5 wind into data/raw/
uv run python -m pipeline.export_forcing_bundle               # sim/dashboard/forcing_bundle.npz
uv run python -m pipeline.build_pilot_data RUN_NAME           # sim/dashboard/pilot_daily.npz and pilot_meta.json
uv run --group data python -m pipeline.verify_raw             # compares the raw data with the bundle
```

`build_pilot_data` reads the summary files of a completed 500-member run from `$SENTINEL_RUNS/RUN_NAME/`. The bundle and the pilot files are only regenerated when the model changes. See [docs/deployment.md](../docs/deployment.md) for the Raspberry Pi.

## Licences

- **Project-derived files** (`nodes.json`, `edges.json`, `diet_coverage.json`, `network_v2_references.json`, `mussel_farms.json`, `sim/`, `spatial/`): the licence is pending. All rights reserved pending final licensing, see #8.
- **Third-party content**: `sim/dashboard/forcing_bundle.npz` and `sim/dashboard/pilot_daily.npz` contain wind derived from ERA5 through Open-Meteo. Open-Meteo's free API is for non-commercial use only. The Copernicus Marine and ERA5 licences, and the licences of the literature and databases, are in [data-sources.md](../docs/data-sources.md). Check that document before any commercial use.
