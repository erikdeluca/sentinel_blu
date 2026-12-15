# Sentinel Blu dashboard on a Raspberry Pi 5 (low-memory setup)

The Pi only runs the dashboard and the live what-if simulations. Everything expensive is precomputed on the development machine and shipped as two small files:

| File | Content | Made by |
|---|---|---|
| `data/sim/dashboard/pilot_daily.npz` (1.3 MB) | 500-member pilot summary: maps, readings, trends | `python -m pipeline.build_pilot_data RUN_NAME` |
| `data/sim/dashboard/forcing_bundle.npz` (4.2 MB) | mapped hourly forcing of 7 sectors x 3 cases, B0 spin-up and the 100 what-if members | `python -m pipeline.export_forcing_bundle` |

The raw Copernicus files and the forcing remapping are never needed on the Pi. What-if results from the bundle are bit-identical to the raw-data path.

## Host

Raspberry Pi OS Lite, 64-bit (Bookworm), with Docker Engine:

```
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER   # log out and back in
```

## Files

- `Dockerfile` (repository root): Python 3.12 on arm64, dependencies installed with `uv sync --frozen --no-dev --no-install-project` from `pyproject.toml` and `uv.lock` into `/opt/venv`. The engine is compiled once at build time (`python app/warmup.py`); the UI files are copied after the warm-up, so UI edits do not recompile Numba.
- `.dockerignore`: keeps `.git`, `.venv`, `docs`, `tests`, `pipeline`, `data/raw` and `.posit` out of the build context.
- `compose.yaml`: generic deployment, port 8080, 1536m RAM and 2g RAM+swap.
- `compose.erikdeluca.yaml`: personal override (no secrets) that removes the published port and joins the external `cloudflare_net` network with the Traefik/Sablier labels.

## Run (generic)

From the repository root:

```
docker compose up -d --build
```

Open `http://<pi-address>:8080`. There is no login and the port is open to the local network: do not expose it to the internet.

## Run behind Traefik, Sablier and the Cloudflare tunnel

The override joins the existing `cloudflare_net` Docker network and publishes no port. The container keeps the name `sentinel-blu` and the Sablier group `sentinel-blu`.

```
docker compose -f compose.yaml -f compose.erikdeluca.yaml up -d --build
```

Check both configurations with `docker compose -f compose.yaml config` and `docker compose -f compose.yaml -f compose.erikdeluca.yaml config`. The dashboard has no login: protect the public hostname with a Cloudflare Access policy if it should not be public.

## Resources

| | Value |
|---|---|
| App files in the image | about 11 MB, plus the Python stack |
| Build on the Pi | wheel downloads, plus about a minute to compile the engine; no data processing |
| Server memory, idle | about 0.5 GiB |
| Container cap | 1.5 GiB RAM + 0.5 GiB swap (`mem_limit: 1536m`, `memswap_limit: 2g`), inside the Pi's 2.5 GB |
| What-if run | about 0.3 s on the desktop; expect 1-3 s on the Pi |

`SENTINEL_CACHE_ENTRIES=12` bounds the cached simulation runs to about 150 MB.

## Rebuild the precomputed files after a model change (development machine)

```
uv run python -m pipeline.build_pilot_data RUN_NAME
uv run python -m pipeline.export_forcing_bundle
```

Then rebuild the image.

## Notes

- **Build on the Pi itself**, so the compiled engine cache matches its CPU. An image cross-built elsewhere still works, but it recompiles about 20 s on first use.
- **Map background** (Esri tiles) needs internet. Offline, everything else works.
