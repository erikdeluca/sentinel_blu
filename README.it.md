[English](README.md) · **Italiano**

# Sentinel Blu

Sentinel Blu è un digital twin dell'ecosistema marino del Golfo di Trieste, in forma di prototipo. Unisce una rete trofica di 70 compartimenti e 137 collegamenti, un motore di simulazione che propaga sulla rete gli effetti di eventi come carenza di ossigeno, riscaldamento o sovrapesca, e una dashboard Streamlit per l'allevatore di mitili e per le istituzioni. Il progetto è un prototipo in attesa di revisione scientifica: i suoi risultati sono analisi di sensibilità, non previsioni.

## Quickstart / Riprodurre la dashboard

Il repository include il bundle delle forzanti e i risultati del pilota già calcolati, quindi non servono dati grezzi. Usa uno dei due metodi.

### A. Locale con uv

Richiede [uv](https://docs.astral.sh/uv/). uv installa Python 3.12 se non è disponibile.

```bash
uv sync
uv run python -m streamlit run app/streamlit_app.py
```

Apri http://localhost:8501 e scegli un profilo nella pagina di accesso. Non c'è una password. Se la porta 8501 è già occupata, Streamlit indica la porta che ha scelto.

### B. Docker

Richiede Docker con Compose. L'immagine è pensata per `linux/arm64` (Raspberry Pi 5).

```bash
docker compose up --build
```

Apri http://localhost:8080. La prima build scarica le dipendenze e compila il motore; vedi [docs/deployment.md](docs/deployment.md). La dashboard non ha un login: non esporre la porta su internet.

## Struttura del repository

| Percorso | Contenuto |
|---|---|
| `app/` | Dashboard Streamlit: punto di ingresso, pagine, funzioni condivise e il wrapper what-if (`app/lib/whatif.py`). |
| `sentinel/` | Motore di simulazione: logica della rete, forzanti, modulo ipossia e kernel giornaliero compilato. |
| `pipeline/` | Script che costruiscono i dati: download grezzi, bundle delle forzanti, riepiloghi del pilota e verifica. |
| `data/` | File di rete, spaziali e risultati già calcolati. I dati grezzi vanno in `data/raw/`, che git ignora. Vedi [data/README.md](data/README.md). |
| `config/` | Impostazioni della pipeline e della simulazione (JSON e TOML). |
| `tests/` | Snapshot golden, test di parità, di layout, di sensibilità e smoke test dell'app. |
| `docs/` | Architettura, modello, fonti dei dati, scheda di progetto, deployment e pipeline dei dati. |

I file Docker sono `Dockerfile` e `compose.yaml` nella radice.

## Test e controlli

```bash
uv run pytest        # suite di test, inclusi gli snapshot golden
uv run ruff check    # lint
```

I test usano il bundle già calcolato e non richiedono dati grezzi. Gli snapshot golden sono stati generati su un Raspberry Pi (arm64).

## Documentazione

- [Architettura](docs/architecture.md) (in inglese)
- [Modello](docs/model.md) (in inglese)
- [Fonti dei dati](docs/data-sources.md) (in italiano)
- [Scheda di progetto](docs/project.md) (in italiano)
- [Pipeline dei dati](docs/data-pipeline.md) (in inglese)
- [Deployment](docs/deployment.md) (in inglese)

## Dati

[data/README.md](data/README.md) elenca ogni file con la sua provenienza, i moduli che lo leggono e lo stato della licenza. I download grezzi non sono inclusi: [docs/data-pipeline.md](docs/data-pipeline.md) spiega come ricrearli.

## Contribuire

Leggi [CONTRIBUTING.md](CONTRIBUTING.md): un branch per issue, una issue per pull request e la checklist di verifica.

## Licenza

Tutti i diritti riservati in attesa della licenza definitiva, vedi #8. I dati di terze parti restano soggetti alle loro licenze (vedi [docs/data-sources.md](docs/data-sources.md)). Il servizio Open-Meteo è solo per uso non commerciale.
