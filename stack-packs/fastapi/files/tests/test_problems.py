from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.api.pagination import MAX_LIMIT, Page
from app.main import create_app
from app.problems import CONTENT_TYPE, ApiError
from app.settings import Settings


class Thing(BaseModel):
    name: str


def make_app(**settings: str) -> FastAPI:
    app = create_app(Settings(**settings))  # type: ignore[arg-type]

    @app.get("/api/v1/missing")
    def missing() -> None:
        raise HTTPException(404, "No such thing.")

    @app.get("/api/v1/taken")
    def taken() -> None:
        raise ApiError(409, "The slot is taken.", code="slot_taken", headers={"X-Hint": "pick another"})

    @app.post("/api/v1/things")
    def create(thing: Thing) -> Thing:
        return thing

    @app.get("/api/v1/broken")
    def broken() -> None:
        raise RuntimeError("boom")

    @app.get("/api/v1/page")
    def page(current: Annotated[Page, Depends()]) -> dict[str, int]:
        return {"limit": current.limit, "offset": current.offset}

    return app


def test_http_error_is_a_problem() -> None:
    response = TestClient(make_app()).get("/api/v1/missing", headers={"X-Request-ID": "req-1"})
    assert response.status_code == 404
    assert response.headers["content-type"] == CONTENT_TYPE
    assert response.json() == {
        "type": "about:blank",
        "title": "Not Found",
        "status": 404,
        "detail": "No such thing.",
        "instance": "/api/v1/missing",
        "code": "not_found",
        "request_id": "req-1",
    }


def test_own_code_and_headers() -> None:
    response = TestClient(make_app()).get("/api/v1/taken")
    assert response.status_code == 409
    assert response.json()["code"] == "slot_taken"
    assert response.headers["X-Hint"] == "pick another"


def test_unknown_route() -> None:
    response = TestClient(make_app()).get("/nowhere")
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_validation_error() -> None:
    response = TestClient(make_app()).post("/api/v1/things", json={})
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "invalid"
    assert body["errors"][0]["loc"] == ["body", "name"]


def test_server_error_hides_details() -> None:
    response = TestClient(make_app(), raise_server_exceptions=False).get("/api/v1/broken")
    assert response.status_code == 500
    assert response.json()["code"] == "server_error"
    assert "boom" not in response.text


def test_rate_limit() -> None:
    client = TestClient(make_app(rate_limit="2/minute"))
    assert [client.get("/api/v1/page").status_code for _ in range(2)] == [200, 200]
    response = client.get("/api/v1/page")
    assert response.status_code == 429
    assert response.json()["code"] == "rate_limited"
    assert int(response.headers["Retry-After"]) >= 1
    assert response.headers["content-type"] == CONTENT_TYPE
    assert response.json()["request_id"]
    assert [client.get("/healthz").status_code for _ in range(3)] == [200] * 3  # the probes are never limited
    assert 429 not in [client.get("/readyz").status_code for _ in range(3)]


def test_rate_limit_covers_routers() -> None:
    """Routes are added with include_router (app/api/__init__.py), also a router inside a router."""
    app = create_app(Settings(rate_limit="2/minute"))
    outer, inner = APIRouter(prefix="/api/v1"), APIRouter(prefix="/things")

    @inner.get("/{thing_id}")
    def thing(thing_id: int) -> int:
        return thing_id

    @outer.get("/other")
    def other() -> str:
        return "other"

    outer.include_router(inner)
    app.include_router(outer)
    client = TestClient(app)
    assert [client.get("/api/v1/things/1").status_code for _ in range(2)] == [200, 200]
    assert client.get("/api/v1/things/2").status_code == 429  # one count per client, whatever the path
    assert client.get("/api/v1/other").status_code == 429


def test_rate_limit_counts_before_the_body_is_read() -> None:
    """A malformed body or an unknown path still counts, so neither gets round the limit."""
    client = TestClient(make_app(rate_limit="2/minute"))
    bad = {"content": b"{not json", "headers": {"content-type": "application/json"}}
    assert [client.post("/api/v1/things", **bad).status_code for _ in range(2)] == [422, 422]  # type: ignore[arg-type]
    assert client.post("/api/v1/things", **bad).status_code == 429  # type: ignore[arg-type]
    assert client.get("/api/v1/no-such-path").status_code == 429


def test_page() -> None:
    client = TestClient(make_app())
    assert client.get("/api/v1/page").json() == {"limit": 25, "offset": 0}
    assert client.get("/api/v1/page", params={"limit": 5, "offset": 10}).json() == {"limit": 5, "offset": 10}
    assert client.get("/api/v1/page", params={"limit": MAX_LIMIT + 1}).status_code == 422
