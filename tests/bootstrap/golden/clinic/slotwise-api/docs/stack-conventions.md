# Stack conventions

Paths are relative to this project's folder.

## Commands

Run them in this folder.

- `uv sync`: install dependencies.
- `uv run fastapi dev --entrypoint app.main:app`: run the app with reload, on port 8000 (`PORT` changes it).
- `uv run pytest`: tests.
- `uv run ruff check --extend-exclude .claude,scripts/check-coverage.py`: lint.
- `uv run ruff format --extend-exclude .claude,scripts/check-coverage.py`: format.
- `uv run mypy .`: type check.
- `uv run alembic upgrade head`: apply the migrations. `uv run alembic revision --autogenerate -m "add things"`: write one from model changes.
- `uv run python -i scripts/shell.py`: a Python prompt with the app, the settings and a database session.
- `uv run python scripts/openapi.py`: rewrite `openapi.json` after an API change.
- `uv run celery -A app.worker worker -l info` and `uv run celery -A app.worker beat -l info`: the job worker and its
  schedule (D8). Run one beat process only.

## Layout

- `app/main.py`: `create_app()` builds the FastAPI app from the settings; `app` is what `fastapi dev` and the image load.
- `app/settings.py`: every setting, read from the environment (pydantic-settings). `.env` is read in development only;
  on a server a missing required variable stops the app at startup. A new variable goes here and in `.env.example`.
- `app/api/`: the API, every route under `/api/v1` (no trailing slash). One router module per part, included in
  `app/api/__init__.py`. Lists take `limit` (default 25, at most 100) and `offset` (`app/api/pagination.py`).
- `app/db.py` and `app/models.py`: SQLAlchemy 2 (engine, `get_session` dependency, `Base`). `migrations/`: Alembic;
  `migrations/versions/` is written by `uv run alembic revision --autogenerate`, then reviewed and committed.
- `app/problems.py`: errors as RFC 9457 problem details (`application/problem+json`) with `code` and `request_id`.
  Raise `HTTPException`, or `ApiError(status, detail, code=...)` for your own code, and list each code in `docs/`.
- `app/observability.py`: logs (JSON with `LOG_FORMAT=json`, level from `LOG_LEVEL`), the request id (`X-Request-ID`
  in and out, in every log line) and Sentry (only when `SENTRY_DSN` is set).
- `app/security.py`: security headers; HSTS on servers only. CORS origins come from `CORS_ORIGINS`.
- `app/worker.py`: Celery tasks and `beat_schedule`. Tasks run inline during tests.
- `tests/`: pytest. `tests/conftest.py` sets the test environment before the app loads (a fresh SQLite file unless
  `DATABASE_URL` is set) and gives the `client` fixture (a `TestClient` over a migrated database).
- `pyproject.toml` and `uv.lock`: dependencies. Add one with `uv add <name>` (`--dev` for tools) and commit both.

## Health checks and API reference

- `GET /healthz` on port 8000: `{"status": "ok"}` while the process answers. Docker calls it.
- `GET /readyz`: the database, the migrations and the cache (when `REDIS_URL` is set); 503 with each check's status when one fails.
- `GET /api/v1/schema` (OpenAPI 3.1) and `GET /api/v1/docs` (Scalar): on in development, on a server only with
  `API_DOCS_ENABLED=true`. `RATE_LIMIT` applies to every route but the probes.

## Rules

- Type hints on every function: `uv run mypy .` runs mypy and refuses an untyped one.
- A new endpoint gets a test with the `client` fixture, as in `tests/test_health.py`; `openapi.json` is rewritten and
  committed with it.
- A model change comes with its migration in the same commit.
- Never read `os.environ` in app code: add a field to `Settings`.

## Not built yet (TODO)

Chosen in `project-profile.yaml`, not in the starter yet:

- TODO: sign-in (D7: AWS Cognito) is not built: no sign-in flow, token or session check yet.
- TODO: the contract test (H6: OpenAPI schema validation) is not generated: CI does not validate `openapi.json` against the OpenAPI specification.
