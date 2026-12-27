"""The request id: one per request, in every log line, in the X-Request-ID response header and in API errors.

An incoming X-Request-ID (from a load balancer or the caller) is kept when it is 1 to 255 letters, digits, `_`,
`-` or `@`; anything else is replaced by a new UUID.
"""

import logging
import re
import uuid
from collections.abc import Callable
from contextvars import ContextVar

from django.http import HttpRequest, HttpResponse

HEADER = "X-Request-ID"
VALID = re.compile(r"[\w\-@]{1,255}", re.ASCII)
request_id: ContextVar[str] = ContextVar("request_id", default="-")


class RequestIdMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        incoming = request.headers.get(HEADER, "")
        rid = incoming if VALID.fullmatch(incoming) else str(uuid.uuid4())
        # Not reset afterwards: Django logs a failed request ("Not Found: ...") after the middleware returns, and
        # that line should carry the id too. The next request in this thread sets its own.
        request_id.set(rid)
        response = self.get_response(request)
        response[HEADER] = rid
        return response


class RequestIdLogFilter(logging.Filter):
    """Adds `request_id` to every log record ("-" outside a request), for the formatters in settings.LOGGING."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id.get()
        return True
