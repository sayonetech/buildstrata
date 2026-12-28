import logging
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as CheckTimeout
from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.db import DEFAULT_DB_ALIAS, connections
from django.db.migrations.executor import MigrationExecutor
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render
from django.utils.csp import CSP
from django.views.decorators.csp import csp_override
from drf_spectacular.utils import extend_schema
from drf_spectacular.views import SpectacularAPIView
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response

logger = logging.getLogger(__name__)


def healthz(request: HttpRequest) -> JsonResponse:
    """Liveness: the process answers. Checks nothing else, so a slow database never restarts the app."""
    return JsonResponse({"status": "ok"})


def _database() -> str:
    with connections[DEFAULT_DB_ALIAS].cursor() as cursor:
        cursor.execute("SELECT 1")
    return "ok"


def _cache() -> str:
    cache.set("readyz", "1", 5)
    return "ok" if cache.get("readyz") == "1" else "no value read back"


def _migrations() -> str:
    executor = MigrationExecutor(connections[DEFAULT_DB_ALIAS])
    plan = executor.migration_plan(executor.loader.graph.leaf_nodes())
    return "ok" if not plan else f"{len(plan)} pending"


CHECKS: dict[str, Callable[[], str]] = {"database": _database, "cache": _cache, "migrations": _migrations}
# Seconds for all the checks together: a check still running then is reported as "timeout", so a database that
# hangs gives 503 in that time instead of no answer.
CHECK_TIMEOUT = 3.0

# The checks run side by side on a few threads of their own. A check still running from an earlier call (a database
# that hangs) is waited on again, not started again: a probe every few seconds never piles up threads.
_POOL = ThreadPoolExecutor(max_workers=len(CHECKS), thread_name_prefix="readyz")
_RUNNING: dict[str, Future[str]] = {}
_LOCK = threading.Lock()


def _run(check: Callable[[], str]) -> str:
    try:
        return check()
    finally:
        connections.close_all()  # this thread's connections: the next probe connects afresh


def _start(name: str, check: Callable[[], str]) -> Future[str]:
    with _LOCK:
        running = _RUNNING.get(name)
        if running is None or running.done():
            running = _RUNNING[name] = _POOL.submit(_run, check)
        return running


def readyz(request: HttpRequest) -> JsonResponse:
    """Readiness: the database answers, the cache works and every migration is applied. 503 when one fails or
    takes longer than CHECK_TIMEOUT."""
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
    ready = all(value == "ok" for value in checks.values())
    return JsonResponse({"status": "ok" if ready else "unavailable", "checks": checks}, status=200 if ready else 503)


class ApiSchemaView(SpectacularAPIView):
    """The OpenAPI document of /api/v1 (GET /api/v1/schema; ?format=json for JSON). Only when API_DOCS_ENABLED."""

    permission_classes = (AllowAny,)
    throttle_classes = ()

    @extend_schema(exclude=True)
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        if not settings.API_DOCS_ENABLED:
            raise Http404
        return super().get(request, *args, **kwargs)


@csp_override(
    {
        "default-src": [CSP.SELF],
        "script-src": [CSP.SELF, "https://cdn.jsdelivr.net"],
        "style-src": [CSP.SELF, CSP.UNSAFE_INLINE, "https://fonts.scalar.com"],
        "font-src": [CSP.SELF, "https://fonts.scalar.com"],
        "img-src": [CSP.SELF, "data:"],
        "connect-src": [CSP.SELF],
        "frame-ancestors": [CSP.NONE],
    }
)
def api_docs(request: HttpRequest) -> HttpResponse:
    """The API reference page (Scalar, templates/common/api_docs.html) over the schema. Only when API_DOCS_ENABLED."""
    if not settings.API_DOCS_ENABLED:
        raise Http404
    return render(request, "common/api_docs.html")
