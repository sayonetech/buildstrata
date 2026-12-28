"""The rate limit through the real wiring: a DRF view added to `api_v1` in config/urls.py, the documented way, with
the throttle classes and rates of the settings."""

from collections.abc import Iterator
from unittest import mock

import pytest
from django.core.cache import cache
from django.test import Client
from django.urls import clear_url_caches, path
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from config import urls


class Ping(APIView):
    permission_classes = (AllowAny,)

    def get(self, request: Request) -> Response:
        return Response({"pong": True})


@pytest.fixture
def ping() -> Iterator[None]:
    route = path("ping", Ping.as_view())
    urls.api_v1.append(route)
    clear_url_caches()
    cache.clear()
    # The throttles read their rates once, at import: set the anonymous rate (THROTTLE_ANON_RATE) to 1 a minute.
    with mock.patch.dict(SimpleRateThrottle.THROTTLE_RATES, {"anon": "1/minute"}):
        yield
    urls.api_v1.remove(route)
    clear_url_caches()
    cache.clear()


@pytest.mark.django_db
@pytest.mark.usefixtures("ping")
def test_the_api_is_rate_limited_and_the_probes_are_not() -> None:
    client = Client()
    assert client.get("/api/v1/ping").status_code == 200
    response = client.get("/api/v1/ping")
    assert response.status_code == 429
    assert response.json()["code"] == "throttled"
    assert int(response.headers["Retry-After"]) >= 1
    assert [client.get("/healthz").status_code for _ in range(3)] == [200] * 3  # the probes are never limited
    assert 429 not in [client.get("/readyz").status_code for _ in range(3)]
