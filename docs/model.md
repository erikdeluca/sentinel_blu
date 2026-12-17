# Model

This document describes the trophic network and the simulation engine as they are in the repository. The counts were computed from `data/nodes.json` and `data/edges.json` on this branch (network built 2026-12-12).

The model is a prototype for scientific review. Its outputs are labelled in the data: the biology is a **SYNTHETIC** sensitivity analysis under **MODELLED** environmental context. The outputs are not observed abundances, and they are not calibrated forecasts.

## Trophic network

### Counts

| Item | Count | Notes |
|---|---|---|
| Nodes (compartments and drivers) | 70 | `data/nodes.json` |
| Edges (links) | 137 | `data/edges.json` |
| Edges with status `established` | 114 | Used by the diet ledger and the simulation |
| Edges with status `hypothetical` | 23 | Kept for review, no weights, not simulated |
| Established edges with weights | 88 | All weighted edges are established |
| Established edges without weights | 26 | |
| Edges with `LITERATURE` evidence | 70 | `evidence_category` |
| Edges with `INFERRED` evidence | 67 | `evidence_category` |

Node kinds: 31 `compartment`, 21 `functional_group`, 8 `pool`, 6 `environmental_variable`, 4 `group`.

Simulation roles (`sim_role`): 46 `leaf` nodes are simulated directly, 10 `aggregate` nodes are expanded into their leaf children, 9 `forcing` nodes are driven by the environment, 4 `pool` nodes are state variables, and 1 node is a `diagnostic`. The 46 leaves are the same 46 consumers in the diet ledger and in the activation manifest.

Edge types: 43 predation, 22 grazing, 20 resource dependency, 9 environmental stress, 9 within-group feeding, 9 filter feeding, 8 detritivory, 7 organic matter production, 4 nutrient recycling, 3 decomposition, 1 seasonal association, 1 bacterial uptake, 1 cannibalism.

Every edge endpoint exists in the node list. `aliases` in `nodes.json` maps `E_SALP` to `E_THAL`.

**Discrepancy to resolve.** The project summary ([project.md](project.md)) cites 119 weighted relations. The data files contain 88 weighted edges, and 114 established edges in total. The total of 137 links matches. The number 119 has not been traced to a file in the repository, so the summary should be checked against the data before it is reused.

### Layers

The layer letters are those stored in `nodes.json`. The legend below is inferred from the content of each layer, because the repository does not define it.

| Layer | Content | Nodes |
|---|---|---|
| A | Environmental variables (light, oxygen, salinity, stratification, temperature, turbidity) | 6 |
| B | Nutrients and organic pools (detritus, dissolved organic matter, mucilage, nitrogen, phosphate, silicate) | 8 |
| C | Microbes and microzooplankton | 9 |
| D | Primary producers (phytoplankton, benthic macrophytes) | 6 |
| E | Mesozooplankton | 11 |
| F | Gelatinous zooplankton | 6 |
| G | Benthos (bivalves, crustaceans, echinoderms, polychaetes, mussel) | 18 |
| H | Fish and dolphins | 6 |

### Confidence and sign

Edge confidence: 64 medium, 32 low, 18 high, and 23 hypothetical. Some edges carry a `sign` that gives the direction of the effect, for example `low O2 harmful` (9 edges have a sign).

### Weights

Weights on different bases are not comparable. Each edge keeps its original basis (for example an Ecopath diet fraction, a numerical prey percentage, or a BFM preference coefficient). The metadata in `edges.json` says they must not be combined, renormalised, or used as fluxes or interaction strengths.

## Simulation engine

The engine works on relative change. For each leaf `i`, `r_i = x_i / x_ref,i` is a dimensionless ratio (the "Currency A" of the network metadata).

- **Biology** is updated once a day, with synchronous updates across the leaves. The oxygen budget is tracked hourly. The reference loop is `simulate_numpy` in `sentinel/engine/simulation.py`. The app uses the compiled daily kernel in `sentinel/engine/accelerated.py`. The golden snapshots in `tests/golden` and the parity tests check the results.
- **Hypoxia** (`sentinel/engine/modules/hypoxia.py`) is the only module in the `modules/` folder. It computes oxygen demand from the sediment and the water column, ventilation from wind and stratification, and a hazard that reduces survival. It has 39 hypoxia parameters and 2 zooplankton parameters, each with units, bounds, a distribution, and an assumption ID.
- **Diets** are resolved from the evidence files without rescaling. Edges that are not `established` are excluded (`sentinel/engine/diet.py`).
- **Forcing** is hourly for seven sectors (S1–S7) and three cases:
  - `B0`: baseline, built from monthly means for 2015–2025.
  - `H-obs`: the event period from 2026-08-01 to 2026-11-30, with daily Copernicus Marine and ERA5 drivers.
  - `H-OM`: as `H-obs`, plus an autumn pulse of organic matter that raises sediment oxygen demand.

### Sectors

| Code | Name in the app |
|---|---|
| S1 | Foce dell'Isonzo |
| S2 | Panzano–Monfalcone |
| S3 | Duino–Sistiana |
| S4 | Miramare |
| S5 | Barcola–Trieste |
| S6 | Golfo centrale |
| S7 | Costa slovena–Pirano |

### Uncertainty

Parameters are sampled with a Latin hypercube, 500 members in the pilot, from a fixed root seed (20261213). The pilot summaries store the 5, 25, 50, 75 and 95 percent quantiles of each daily output across the members. These quantiles describe the spread of the parameter ensemble. They are not calibrated probabilities.

The pilot run is `pilot12-20261213-0923`. Its metadata records a first-order timestep bias of up to about 0.04 mL/L in oxygen.

## Scenarios

The dashboard exposes two kinds of perturbation, both implemented in `app/lib/whatif.py`:

- **Environmental levers** (`Levers`): the start day, the duration (3, 7 or 10 days), a multiplier on wind during the event, an added oxygen value in the water above the sediment, and a whole-column temperature change. The levers change the hourly forcing only inside the event window. Outside the window, members and seeds are identical to the baseline.
- **Harvest** `(leaf, start_day, end_day, daily_fraction)`: an extra daily removal of one leaf during a time window. This is the overfishing scenario.

What-if runs use up to 100 members, the same members as the pilot subset. Each scenario is compared with its baseline member by member, so the results are paired differences.

## Limitations

- The network is a draft for scientific review. Several edges are hypothetical and not simulated.
- Forcing comes from a reanalysis and from ERA5 wind. It is not buoy data. The wind series is provided by Open-Meteo under a non-commercial licence (see [data-sources.md](data-sources.md)).
- The engine has no calibration against observed abundances. The "SYNTHETIC" label in the outputs marks this.
- Some files that the engine code lists as inputs (for provenance hashes) are not in the repository: `data/sim_pathways.json`, `docs/network_v2_spec.md`, `docs/sim_spec_food.md`, `docs/sim_spec_hypoxia.md` and `docs/pending_references.md`.
