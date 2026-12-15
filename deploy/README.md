# Sentinel Blu dashboard on a Raspberry Pi 5 (low-memory setup)

The Pi only runs the dashboard and the live what-if simulations. Everything expensive is precomputed on the development machine and shipped as two small files:

| File | Content | Made by |
|---|---|---|
| `data/sim/dashboard/pilot_daily.npz` (1.3 MB) | 500-member pilot summary: maps, readings, trends | `python -m pipeline.build_pilot_data RUN_NAME` |
| `data/sim/dashboard/forcing_bundle.npz` (4.2 MB) | mapped hourly forcing of 7 sectors × 3 cases, B0 spin-up and the 100 what-if members | `python -m pipeline.export_forcing_bundle` |

The raw Copernicus files (243 MB) and the forcing remapping (about 3.5 minutes on a desktop CPU) are never needed on the Pi. What-if results from the bundle are bit-identical to the raw-data path.

## Host

Raspberry Pi OS Lite, 64-bit (Bookworm), with Docker Engine:

```
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER   # log out and back in
```

## Publish through the Cloudflare tunnel (Docker Compose)

`deploy/docker-compose.yml` joins the dashboard to the tunnel's existing Docker network; no port is opened on the Pi.

1. Find the tunnel's network: `docker inspect cloudflared --format '{{range $k, $v := .NetworkSettings.Networks}}{{$k}} {{end}}'`. If it is not `cloudflared`, write `TUNNEL_NETWORK=<name>` into `deploy/.env`.
2. From the project folder: `docker compose -f deploy/docker-compose.yml up -d --build`
3. In Cloudflare Zero Trust, point the tunnel's public hostname to `http://sentinel-blu:8080`.

The dashboard has no login: protect the hostname with a Cloudflare Access policy if it should not be public.

## Build and run on the Pi without Compose, from the project folder

```
docker build -f deploy/Dockerfile -t sentinel-blu .
docker run -d --name sentinel-blu --restart unless-stopped -p 8080:8080 --memory 1536m --memory-swap 2g sentinel-blu
```

Open `http://<pi-address>:8080`. The default is the Italian demo (v3). Add `-e DASHBOARD=client` for the English client view (v2).

## Resources (measured on the development machine with the image's exact file set)

| | Value |
|---|---|
| App files in the image | about 11 MB, plus the Python stack |
| Build on the Pi | wheel downloads, plus about a minute to compile the engine; no data processing |
| Server memory, idle | about 0.5 GiB |
| Peak memory, all three demo cases in both themes | about 0.5 GiB |
| Container cap | 1.5 GiB RAM + 0.5 GiB swap (`--memory 1536m --memory-swap 2g`), inside the Pi's 2.5 GB |
| What-if run | about 0.3 s on the desktop; expect 1–3 s on the Pi |

`SENTINEL_CACHE_ENTRIES=12` bounds the cached simulation runs to about 150 MB.

## Rebuild the precomputed files after a model change (development machine)

```
.venv/bin/python -I dashboard/build_data.py RUN_NAME
.venv/bin/python -I dashboard/export_bundle.py
```

Then rebuild the image.

## Notes

- **Build on the Pi itself**, so the compiled engine cache matches its CPU. An image cross-built elsewhere still works, but it recompiles about 20 s on first use.
- **Map background** (Esri tiles) needs internet. Offline, everything else works.
- **No login, and the port is open to the local network.** Do not expose it to the internet.
