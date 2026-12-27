"""The API reference builds, and the committed openapi.json still matches the code (`make openapi` rewrites it)."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.api.docs import SCALAR
from app.main import create_app
from app.settings import Settings

COMMITTED = Path(__file__).resolve().parent.parent / "openapi.json"


def test_schema_is_openapi_3_1(client: TestClient) -> None:
    schema = client.get("/api/v1/schema").json()
    assert schema["openapi"].startswith("3.1.")
    assert "/healthz" in schema["paths"]


def test_committed_schema_matches_the_code(client: TestClient) -> None:
    schema = client.get("/api/v1/schema").json()
    assert json.loads(COMMITTED.read_text(encoding="utf-8")) == schema, "run: uv run python scripts/openapi.py"


def test_docs_page(client: TestClient) -> None:
    response = client.get("/api/v1/docs")
    assert response.status_code == 200
    assert SCALAR in response.text
    directives = dict(
        d.strip().split(" ", 1) for d in response.headers["Content-Security-Policy"].split(";") if d.strip()
    )
    assert directives["script-src"] == "'self' 'unsafe-inline' https://cdn.jsdelivr.net"


def test_no_docs_on_a_server_by_default() -> None:
    client = TestClient(create_app(Settings(app_env="production", database_url="sqlite://")))
    assert client.get("/api/v1/schema").status_code == 404
    assert client.get("/api/v1/docs").status_code == 404
