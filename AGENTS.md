# Repository Rules for AI Coding Agents

- **NEVER commit or push directly to `master`.** Always create or work on a dedicated feature/fix branch.
- **NEVER open, merge, or approve Pull Requests without explicit human confirmation.**
- **NEVER edit `sentinel/engine/accelerated.py`**, precomputed bundles in `data/`, or existing golden tests unless explicitly instructed in a dedicated issue.
- **NEVER run `git push --force`** or rewrite shared history.
- Use `uv run pytest` and `uv run ruff check` to verify changes before reporting completion.
- Keep diffs minimal and scoped strictly to the assigned GitHub Issue.
