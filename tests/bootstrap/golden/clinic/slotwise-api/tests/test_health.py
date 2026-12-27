import threading
import time

import httpx
import pytest
import redis
from alembic import command
from fastapi.testclient import TestClient

from app import health
from app.main import app
from tests.conftest import alembic_config


def test_healthz(client: TestClient) -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_healthz_async() -> None:
    """The same probe through httpx's async client, for tests that await (pytest-asyncio)."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/healthz")
    assert response.status_code == 200


def test_readyz(client: TestClient) -> None:
    response = client.get("/readyz")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"]["database"] == "ok"
    assert body["checks"]["migrations"] == "ok"


def test_readyz_pending_migrations(client: TestClient) -> None:
    command.downgrade(alembic_config(), "base")
    try:
        response = client.get("/readyz")
    finally:
        command.upgrade(alembic_config(), "head")
    assert response.status_code == 503
    assert response.json()["checks"]["migrations"] == "pending"


def test_readyz_failed_check(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken() -> str:
        raise ConnectionError("database down")

    monkeypatch.setitem(health.CHECKS, "database", broken)
    response = client.get("/readyz")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "unavailable"
    assert body["checks"]["database"] == "error"


def test_readyz_hung_check(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """A database that hangs (paused, not refusing) gives 503 within the timeout, not no answer, and the probes that
    follow wait on the same check instead of starting more."""
    release = threading.Event()
    calls = []

    def hung() -> str:
        calls.append(1)
        release.wait(5)
        return "ok"

    monkeypatch.setitem(health.CHECKS, "database", hung)
    monkeypatch.setattr(health, "CHECK_TIMEOUT", 0.2)
    started = time.monotonic()
    try:
        responses = [client.get("/readyz") for _ in range(3)]
    finally:
        release.set()
    assert time.monotonic() - started < 3
    assert [r.status_code for r in responses] == [503] * 3
    assert responses[0].json()["checks"]["database"] == "timeout"
    assert len(calls) == 1


def test_cache_not_configured() -> None:
    assert health._cache() == "not configured"


def test_cache_unreachable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(health.get_settings(), "redis_url", "redis://127.0.0.1:1/0")
    with pytest.raises(redis.exceptions.ConnectionError):
        health._cache()
