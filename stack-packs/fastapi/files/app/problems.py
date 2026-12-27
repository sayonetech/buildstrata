"""API errors as RFC 9457 problem details (application/problem+json), with an error `code` and the `request_id`.

    {"type": "about:blank", "title": "Not Found", "status": 404, "detail": "Not Found",
     "instance": "/api/v1/things/9", "code": "not_found", "request_id": "..."}

A validation error adds `errors`, the field messages. Raise `HTTPException(status_code, detail)` in a route and the
handler below writes the problem; `code` is the status phrase in snake case unless you raise `ApiError` with your
own. Document each `code` your API returns in docs/.
https://www.rfc-editor.org/rfc/rfc9457
"""

import logging
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.observability import request_id

logger = logging.getLogger(__name__)
CONTENT_TYPE = "application/problem+json"


class ApiError(StarletteHTTPException):
    """An HTTP error with its own `code`: `raise ApiError(409, "The slot is taken.", code="slot_taken")`."""

    def __init__(self, status_code: int, detail: str, code: str, headers: dict[str, str] | None = None) -> None:
        super().__init__(status_code, detail, headers)
        self.code = code


def _code(status: int) -> str:
    return HTTPStatus(status).phrase.lower().replace(" ", "_").replace("-", "_")


def problem(request: Request, status: int, detail: str, code: str | None = None, **extra: Any) -> JSONResponse:
    body = {
        "type": "about:blank",
        "title": HTTPStatus(status).phrase,
        "status": status,
        "detail": detail,
        "instance": request.url.path,
        "code": code or _code(status),
        "request_id": request_id.get(),
        **extra,
    }
    return JSONResponse(jsonable_encoder(body), status_code=status, media_type=CONTENT_TYPE)


async def http_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)  # noqa: S101  (registered for this type only)
    out = problem(request, exc.status_code, str(exc.detail), getattr(exc, "code", None))
    for name, value in (exc.headers or {}).items():  # Allow, Retry-After, WWW-Authenticate
        out.headers[name] = value
    return out


async def validation_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)  # noqa: S101
    errors = [{"loc": list(e.get("loc", ())), "msg": e.get("msg", ""), "type": e.get("type", "")} for e in exc.errors()]
    return problem(request, 422, "The request has invalid fields.", "invalid", errors=errors)


async def rate_limited(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RateLimitExceeded)  # noqa: S101
    out = problem(request, 429, f"Too many requests: {exc.detail}.", "rate_limited")
    limiter = request.app.state.limiter
    return limiter._inject_headers(out, request.state.view_rate_limit)  # Retry-After and the X-RateLimit headers


async def server_error(request: Request, exc: Exception) -> JSONResponse:
    """Anything unhandled: logged with its traceback (and sent to Sentry when set up); the caller sees no details."""
    logger.exception("unhandled error in %s %s", request.method, request.url.path, exc_info=exc)
    return problem(request, 500, "The server could not complete the request.", "server_error")


def install(app: FastAPI) -> None:
    app.add_exception_handler(StarletteHTTPException, http_error)
    app.add_exception_handler(RequestValidationError, validation_error)
    app.add_exception_handler(RateLimitExceeded, rate_limited)
    app.add_exception_handler(Exception, server_error)
