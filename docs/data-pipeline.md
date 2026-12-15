# Raw data pipeline

The engine reads two kinds of raw input from `data/raw/`, which is ignored by git (`.gitignore`) and by the Docker
context (`.dockerignore`). These scripts recreate them. Everything they need (dataset ids, **fixed dataset
versions**, variables, bounding box, periods, file names, ERA5 point) lives in `config/data_sources.toml`.

## Commands

Run from the repository root:

```
uv run --group data python -m pipeline.download_copernicus --dry-run   # list and validate the requests
uv run --group data python -m pipeline.download_copernicus             # download missing files only
uv run --group data python -m pipeline.download_era5 --dry-run
uv run --group data python -m pipeline.download_era5                   # --force to overwrite
uv run --group data python -m pipeline.verify_raw                      # compare with forcing_bundle.npz
uv run python -m pipeline.export_forcing_bundle                        # only if the bundle must be regenerated
```

## Copernicus Marine

Product `MEDSEA_MULTIYEAR_PHY_006_004` (Mediterranean physics reanalysis, 4.2 km): static `mask`, daily `thetao` and
`so` for the event period (2026-08-01 to 2026-11-30) and monthly `thetao` and `so` for 2015-2025. The `my` daily
series covers up to 2026-11-30 (checked with `copernicusmarine describe`), so the interim `myint` product is not used.
The box is the extent of `config/spatial_frame.json` plus 0.05 degrees, with `coordinates_selection_method="outside"`.
Files are saved as `data/raw/copernicus/phy_{temp|sal}_{evt|mon}_*.nc` and
`cmems_mod_med_phy_my_4.2km_static_gulf.nc`, the names the engine expects. Existing files are never downloaded again.
Delete a file to fetch it again.

Credentials: either `copernicusmarine login`, or `COPERNICUSMARINE_SERVICE_USERNAME` and
`COPERNICUSMARINE_SERVICE_PASSWORD` in `.env` (copy `.env.example`; `.env` is never committed). A free Copernicus
Marine account is needed.

## ERA5 wind (Open-Meteo)

`archive-api.open-meteo.com/v1/archive` with `models=era5`, `wind_speed_unit=ms`, `timezone=GMT`, hourly
`wind_speed_10m` and `wind_direction_10m`, 2015-01-01 to 2026-11-30, requested one year at a time. The result is
`data/raw/openmeteo/era5_hourly_central_gulf.json` in the shape `load_wind` reads. `meta` also records the returned
ERA5 cell (0.25 degrees, so it differs from the requested point) and the download time.

The coordinates of the original "central gulf" point are not recorded. The configured point is the team's
**fallback, 13.60 E 45.65 N** (`open_sea_seed`). A different point gives a different wind series, so
`verify_raw` will report a nonzero deviation for `wind` and for anything depending on it.

**Licence:** Open-Meteo's free API is for non-commercial use only. This is consistent with the non-commercial
licence of the project. A commercial use would need another ERA5 source, for example the Copernicus Climate Data
Store via `cdsapi`.

## Verification

`verify_raw` runs `load_sector` (units, time alignment and ERA5 completeness are checked there) for every case and
sector, then prints the maximum absolute deviation from `data/sim/dashboard/forcing_bundle.npz` for each variable.
A new download is not byte-identical to the original, so the sha256 hashes stored in the bundle are informational.

## Not covered

EMODnet bathymetry (needed only to regenerate `data/spatial/sector_labels.npz`, whose builder is not in the repo) and
the static BGC grid (cited only in `spatial_frame.json`). Regenerating the 500-member pilot needs a change to the
engine's input hashing and is a separate task.
