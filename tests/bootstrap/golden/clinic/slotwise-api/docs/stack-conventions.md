# Stack conventions

Paths are relative to this project's folder. Commands: the `Makefile`.

## Layout

- `main.py`: the FastAPI app. `make dev` and the Docker image find it there.
- `tests/test_*.py`: pytest tests. The empty `conftest.py` at the root lets them import `main`; keep it.
- `pyproject.toml` and `uv.lock`: dependencies. Add one with `uv add <name>` (`--dev` for tools) and commit both.

## Health check

`GET /health` on port 8000 returns `{"status": "ok"}`. Docker calls it; change both together.

## Rules

- Type hints on every function: `make typecheck` runs mypy.
- A new endpoint gets a test with `fastapi.testclient.TestClient`, as in `tests/test_health.py`.
