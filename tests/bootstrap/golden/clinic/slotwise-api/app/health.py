"""The probes, outside /api/v1 and never rate limited.

- GET /healthz (liveness): the process answers. Checks nothing else, so a slow database never restarts the app.
- GET /readyz (readiness): the database answers, every migration is applied and the cache answers (when REDIS_URL is set).
  503 with each check's status when one fails. A check that takes longer than CHECK_TIMEOUT seconds is
  reported as "timeout" (CHECK_TIMEOUT is for all the checks together), so a database that hangs gives 503 in
  that time instead of no answer.
"""

import logging
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as CheckTimeout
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
# The probes' paths: the rate limit never counts them (app/main.py).
PATHS = ("/healthz", "/readyz")
CHECK_TIMEOUT = 3


# The checks run side by side on a few threads of their own. A check still running from an earlier call (a database
# that hangs) is waited on again, not started again: a probe every few seconds never piles up threads.
_POOL = ThreadPoolExecutor(max_workers=len(CHECKS), thread_name_prefix="readyz")
_RUNNING: dict[str, Future[str]] = {}
_LOCK = threading.Lock()


def _start(name: str, check: Callable[[], str]) -> Future[str]:
    with _LOCK:
        running = _RUNNING.get(name)
        if running is None or running.done():
            running = _RUNNING[name] = _POOL.submit(check)
        return running


@router.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz", responses={503: {"description": "A check failed; `checks` says which."}})
def readyz() -> JSONResponse:
    checks: dict[str, str] = {}
    futures = {name: _start(name, check) for name, check in CHECKS.items()}
    deadline = time.monotonic() + CHECK_TIMEOUT  # for all the checks together
    for name, future in futures.items():
        try:
            checks[name] = future.result(timeout=max(0.0, deadline - time.monotonic()))
        except CheckTimeout:
            logger.warning("readiness check %s took over %ss", name, CHECK_TIMEOUT)
            checks[name] = "timeout"
        except Exception as exc:  # a probe reports every failure, whatever it is
            logger.warning("readiness check %s failed: %s", name, exc)
            checks[name] = "error"
    ready = all(value in FINE for value in checks.values())
    return JSONResponse(
        {"status": "ok" if ready else "unavailable", "checks": checks}, status_code=200 if ready else 503
    )
