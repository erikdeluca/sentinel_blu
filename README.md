**English** · [Italiano](README.it.md)

# Sentinel Blu

Sentinel Blu is a digital twin of the marine ecosystem of the Gulf of Trieste, in prototype form. It combines a trophic network of 70 compartments and 137 links, a simulation engine that propagates the effects of events such as low oxygen, warming or overfishing across that network, and a Streamlit dashboard for a mussel farmer and for institutions. The project is a prototype for scientific review: its outputs are sensitivity analyses, not forecasts.

## Quickstart / Reproduce the dashboard

The repository includes the precomputed forcing bundle and the pilot outputs, so no raw data is needed. Use either method.

### A. Local with uv

Requires [uv](https://docs.astral.sh/uv/). uv installs Python 3.12 if it is not available.

```bash
uv sync
uv run python -m streamlit run app/streamlit_app.py
```

Open http://localhost:8501 and choose a profile on the login page. There is no password. If port 8501 is already in use, Streamlit prints the port it chose instead.

### B. Docker

Requires Docker with Compose. The image targets `linux/arm64` (Raspberry Pi 5).

```bash
docker compose up --build
```

Open http://localhost:8080. The first build downloads the dependencies and compiles the engine; see [docs/deployment.md](docs/deployment.md). The dashboard has no login, so do not expose the port to the internet.

## Repository structure

| Path | Contents |
|---|---|
| `app/` | Streamlit dashboard: entry point, pages, shared helpers and the what-if wrapper (`app/lib/whatif.py`). |
| `sentinel/` | Simulation engine: network logic, forcing, hypoxia module and the compiled daily kernel. |
| `pipeline/` | Scripts that build the data: raw downloads, forcing bundle, pilot summaries and verification. |
| `data/` | Network, spatial and precomputed files. Raw data goes to `data/raw/`, which git ignores. See [data/README.md](data/README.md). |
| `config/` | Pipeline and simulation settings (JSON and TOML). |
| `tests/` | Golden snapshots, parity, layout, sensitivity and app smoke tests. |
| `docs/` | Architecture, model, data sources, project summary, deployment and data pipeline. |

The Docker files are `Dockerfile` and `compose.yaml` at the root.

## Tests and checks

```bash
uv run pytest        # test suite, including golden snapshots
uv run ruff check    # lint
```

The tests run on the precomputed bundle and do not need raw data. The golden snapshots were generated on a Raspberry Pi (arm64).

## Documentation

- [Architecture](docs/architecture.md)
- [Model](docs/model.md)
- [Data sources](docs/data-sources.md) (in Italian)
- [Project summary](docs/project.md) (in Italian)
- [Data pipeline](docs/data-pipeline.md)
- [Deployment](docs/deployment.md)

## Data

[data/README.md](data/README.md) lists every file with its provenance, the modules that read it, and its licence status. Raw downloads are not included: [docs/data-pipeline.md](docs/data-pipeline.md) explains how to recreate them.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md): one branch per issue, one issue per pull request, and the verification checklist.

## License

All rights reserved pending final licensing, see #8. Third-party data remain under their own licences (see [docs/data-sources.md](docs/data-sources.md)). The Open-Meteo service is for non-commercial use only.
