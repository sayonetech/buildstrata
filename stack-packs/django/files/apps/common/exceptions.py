"""API errors as RFC 9457 problem details (application/problem+json), with an error `code` and the `request_id`.

    {"type": "about:blank", "title": "Not Found", "status": 404, "detail": "Not found.",
     "instance": "/api/v1/things/9", "code": "not_found", "request_id": "..."}

A validation error adds `errors`, the field messages. Document each `code` your API returns in docs/.
https://www.rfc-editor.org/rfc/rfc9457
"""

import logging
from http import HTTPStatus
from typing import Any

from django.conf import settings
from rest_framework import exceptions
from rest_framework.response import Response
from rest_framework.views import exception_handler

from apps.common.middleware import request_id

logger = logging.getLogger(__name__)
CONTENT_TYPE = "application/problem+json"


def _code(exc: Exception) -> str:
    if isinstance(exc, exceptions.ValidationError):
        return "invalid"
    if isinstance(exc, exceptions.APIException):
        codes = exc.get_codes()
        return codes if isinstance(codes, str) else exc.default_code
    return "error"


def problem(status: int, detail: str, code: str, instance: str, **extra: Any) -> Response:
    body = {
        "type": "about:blank",
        "title": HTTPStatus(status).phrase,
        "status": status,
        "detail": detail,
        "instance": instance,
        "code": code,
        "request_id": request_id.get(),
        **extra,
    }
    return Response(body, status=status, content_type=CONTENT_TYPE)


def problem_details_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    """REST_FRAMEWORK["EXCEPTION_HANDLER"]: DRF's own handler first, then its answer rewritten as a problem."""
    request = context.get("request")
    instance = request.path if request is not None else ""
    response = exception_handler(exc, context)
    if response is None:
        if settings.DEBUG:
            return None  # Django's debug page shows the traceback
        logger.exception("unhandled error in %s", instance, exc_info=exc)
        return problem(500, "The server could not complete the request.", "server_error", instance)
    if isinstance(exc, exceptions.ValidationError):
        detail, extra = "The request has invalid fields.", {"errors": response.data}
    else:
        data = response.data
        detail = str(data.get("detail", "")) if isinstance(data, dict) else str(data)
        extra = {}
    out = problem(response.status_code, detail, _code(exc), instance, **extra)
    for name, value in response.headers.items():  # Retry-After, WWW-Authenticate, Allow
        if name.lower() != "content-type":
            out[name] = value
    return out
