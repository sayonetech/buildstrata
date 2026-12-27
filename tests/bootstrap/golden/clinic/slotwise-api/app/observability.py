"""Logs and errors: one log line per record on stdout, each with the request id; Sentry only when SENTRY_DSN is set.

The request id is one per request: in every log line, in the X-Request-ID response header and in API errors. An
incoming X-Request-ID (from a load balancer or the caller) is kept when it is 1 to 255 letters, digits, `_`, `-`
or `@`; anything else is replaced by a new UUID.
"""

import logging
import logging.config
import re
import uuid
from contextvars import ContextVar
from typing import Any

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.settings import Settings

HEADER = "X-Request-ID"
VALID = re.compile(r"[\w\-@]{1,255}", re.ASCII)
request_id: ContextVar[str] = ContextVar("request_id", default="-")


class RequestIdMiddleware:
    """Pure ASGI, so it adds no task or thread per request. Add it last: the outermost middleware sees every answer."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        incoming = Headers(scope=scope).get(HEADER, "")
        rid = incoming if VALID.fullmatch(incoming) else str(uuid.uuid4())
        # Not reset afterwards: the error handlers run after this middleware returns, and their answer carries the
        # id too. Each request runs in its own task, so the next request never sees this one's id.
        request_id.set(rid)

        async def send_with_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)[HEADER] = rid
            await send(message)

        await self.app(scope, receive, send_with_id)


class RequestIdLogFilter(logging.Filter):
    """Adds `request_id` to every log record ("-" outside a request), for the formatters below."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id.get()
        return True


def logging_config(settings: Settings) -> dict[str, Any]:
    """LOG_FORMAT=json: JSON lines (python-json-logger), the server's own lines included; otherwise text, and the
    dev server keeps its own coloured lines."""
    json_logs = settings.log_format == "json"
    config: dict[str, Any] = {
        "version": 1,
        "disable_existing_loggers": False,
        "filters": {"request_id": {"()": RequestIdLogFilter}},
        "formatters": {
            "json": {
                "()": "pythonjsonlogger.json.JsonFormatter",
                "format": "%(asctime)s %(levelname)s %(name)s %(request_id)s %(message)s",
            },
            "text": {"format": "%(asctime)s %(levelname)s %(name)s [%(request_id)s] %(message)s"},
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "filters": ["request_id"],
                "formatter": "json" if json_logs else "text",
            },
        },
        "root": {"handlers": ["console"], "level": settings.log_level.upper()},
    }
    if json_logs:
        server = {"handlers": ["console"], "propagate": False}
        config["loggers"] = dict.fromkeys(("uvicorn", "uvicorn.error", "uvicorn.access"), server)
    return config


def configure_logging(settings: Settings) -> None:
    logging.config.dictConfig(logging_config(settings))


def init_sentry(settings: Settings) -> bool:
    """Errors and traces to Sentry, only when SENTRY_DSN is set. The SDK sends no personal data unless you turn it on.
    https://docs.sentry.io/platforms/python/integrations/fastapi/"""
    if not settings.sentry_dsn:
        return False
    import sentry_sdk

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.sentry_environment or settings.app_env,
        traces_sample_rate=settings.sentry_traces_sample_rate,
    )
    return True
