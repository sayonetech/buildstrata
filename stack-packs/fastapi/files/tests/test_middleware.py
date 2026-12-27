import logging

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.observability import HEADER, RequestIdLogFilter, init_sentry, logging_config, request_id
from app.settings import Settings


def test_request_id_kept_when_valid(client: TestClient) -> None:
    response = client.get("/healthz", headers={HEADER: "abc-123"})
    assert response.headers[HEADER] == "abc-123"


def test_request_id_made_when_missing_or_invalid(client: TestClient) -> None:
    made = client.get("/healthz").headers[HEADER]
    replaced = client.get("/healthz", headers={HEADER: "bad id;"}).headers[HEADER]
    assert len(made) == 36
    assert len(replaced) == 36
    assert made != replaced


def test_log_records_carry_the_request_id() -> None:
    token = request_id.set("req-9")
    try:
        record = logging.LogRecord("x", logging.INFO, __file__, 1, "hello", None, None)
        assert RequestIdLogFilter().filter(record)
        assert record.request_id == "req-9"  # type: ignore[attr-defined]
    finally:
        request_id.reset(token)


def test_json_logs_take_over_the_server_lines() -> None:
    json_config = logging_config(Settings(log_format="json"))
    assert json_config["handlers"]["console"]["formatter"] == "json"
    assert json_config["loggers"]["uvicorn.access"]["propagate"] is False
    assert "loggers" not in logging_config(Settings())


def test_sentry_only_with_a_dsn(monkeypatch: pytest.MonkeyPatch) -> None:
    assert init_sentry(Settings()) is False
    seen = {}
    monkeypatch.setattr("sentry_sdk.init", lambda **kwargs: seen.update(kwargs))
    assert init_sentry(Settings(sentry_dsn="https://sentry.example.invalid/1")) is True
    assert seen["environment"] == "test"


def test_security_headers(client: TestClient) -> None:
    headers = client.get("/healthz").headers
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert "default-src 'none'" in headers["Content-Security-Policy"]
    assert "Strict-Transport-Security" not in headers  # only on servers


def test_hsts_on_servers() -> None:
    app = create_app(Settings(app_env="production", database_url="sqlite://"))
    assert "Strict-Transport-Security" in TestClient(app).get("/healthz").headers


def test_cors_allows_the_listed_origins() -> None:
    app = create_app(Settings(cors_origins="http://localhost:3000"))
    client = TestClient(app)
    asked = {"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"}
    assert (
        client.options("/api/v1/schema", headers=asked).headers["access-control-allow-origin"]
        == "http://localhost:3000"
    )
    other = client.get("/healthz", headers={"Origin": "https://elsewhere.example"})
    assert "access-control-allow-origin" not in other.headers
