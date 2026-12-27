import logging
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
    connections[DEFAULT_DB_ALIAS].ensure_connection()
    return "ok"


def _cache() -> str:
    cache.set("readyz", "1", 5)
    return "ok" if cache.get("readyz") == "1" else "no value read back"


def _migrations() -> str:
    executor = MigrationExecutor(connections[DEFAULT_DB_ALIAS])
    plan = executor.migration_plan(executor.loader.graph.leaf_nodes())
    return "ok" if not plan else f"{len(plan)} pending"


CHECKS = {"database": _database, "cache": _cache, "migrations": _migrations}


def readyz(request: HttpRequest) -> JsonResponse:
    """Readiness: the database answers, the cache works and every migration is applied. 503 when one fails."""
    checks: dict[str, str] = {}
    for name, check in CHECKS.items():
        try:
            checks[name] = check()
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
