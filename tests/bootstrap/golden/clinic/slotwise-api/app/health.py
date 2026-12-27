"""The probes, outside /api/v1 and never rate limited.

- GET /healthz (liveness): the process answers. Checks nothing else, so a slow database never restarts the app.
- GET /readyz (readiness): the database answers, every migration is applied and the cache answers (when REDIS_URL is set).
  503 with each check's status when one fails.
"""

import logging
from collections.abc import Callable
from pathlib import Path

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.db import engine
from app.settings import get_settings

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])
ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"


def _database() -> str:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return "ok"


def _migrations() -> str:
    heads = set(ScriptDirectory.from_config(Config(str(ALEMBIC_INI))).get_heads())
    with engine.connect() as connection:
        current = set(MigrationContext.configure(connection).get_current_heads())
    return "ok" if current == heads else "pending"


def _cache() -> str:
    url = get_settings().redis_url
    if not url:
        return "not configured"
    import redis

    client = redis.Redis.from_url(url, socket_connect_timeout=2, socket_timeout=2)
    try:
        return "ok" if client.ping() else "no answer"
    finally:
        client.close()


CHECKS: dict[str, Callable[[], str]] = {
    "database": _database,
    "migrations": _migrations,
    "cache": _cache,
}
FINE = ("ok", "not configured")


@router.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz", responses={503: {"description": "A check failed; `checks` says which."}})
def readyz() -> JSONResponse:
    checks: dict[str, str] = {}
    for name, check in CHECKS.items():
        try:
            checks[name] = check()
        except Exception as exc:  # a probe reports every failure, whatever it is
            logger.warning("readiness check %s failed: %s", name, exc)
            checks[name] = "error"
    ready = all(value in FINE for value in checks.values())
    return JSONResponse(
        {"status": "ok" if ready else "unavailable", "checks": checks}, status_code=200 if ready else 503
    )
