## Summary
<!-- Brief description of the change -->

Closes #

## Verification steps
<!-- Commands run and their results, e.g. `uv lock --check`, `uv run ruff check`, `uv run pytest` -->

## Checklist
- [ ] Changes are scoped to a single issue/branch (no direct commits to `master`)
- [ ] `uv lock --check` passes
- [ ] `uv run ruff check` passes
- [ ] `uv run pytest` passes locally (including golden snapshots)
- [ ] No unintended edits to `sentinel/engine/accelerated.py`, `data/` bundles or existing golden tests (pass through discussion if you need to change them)
- [ ] If AI-assisted (e.g., Claude Code, Posit Assistant), I personally reviewed the full diff
