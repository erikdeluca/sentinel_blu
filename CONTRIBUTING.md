# Contributing to Sentinel Blu

## Branches

- Never commit or push directly to `master`.
- Create one branch per issue from an up-to-date `master`, named `<type>/<issue>-<slug>`
  (for example `chore/1-hygiene-uv`, `fix/12-forcing-cache`).

## Issues and pull requests

- One issue per pull request. Keep the diff scoped to the issue.
- The PR description must contain `Closes #<n>` so the issue closes on merge.
- Fill in the pull request template, including the verification steps.
- Do not edit `sentinel/engine/accelerated.py`, the precomputed bundles in `data/`, or existing golden tests unless a dedicated issue explicitly asks for it.
- Rebase your branch onto `master` before merging. Do not force-push shared branches.
- Merging, approving and opening pull requests is done by a maintainer after review.

## Environment

The project is managed with [uv](https://docs.astral.sh/uv/) and Python 3.12.

```bash
uv sync --all-groups          # runtime + dev + data dependencies
uv sync                       # runtime + dev only
```

Runtime versions are pinned in `pyproject.toml` and locked in `uv.lock`; the Docker image installs them with `uv sync --frozen`.

Copy `.env.example` to `.env` for local runs. Never commit `.env` or any credentials.

## Verification checklist

Run these before asking for review:

```bash
uv lock --check               # lock file is in sync with pyproject.toml
uv run ruff check             # lint
uv run pytest                 # tests, including golden snapshots
git status                    # no unintended files
```

## AI-assisted contributions

AI coding agents follow the rules in [AGENTS.md](AGENTS.md). If you use an AI assistant, review the full diff yourself before opening a pull request.
