import pytest
from django.test import Client, override_settings

pytestmark = pytest.mark.urls("apps.common.tests.urls")


def test_an_api_error_is_a_problem_with_a_code_and_the_request_id() -> None:
    response = Client().get("/fail/missing", headers={"X-Request-ID": "req-1"})
    assert response.status_code == 404
    assert response["Content-Type"] == "application/problem+json"
    assert response.json() == {
        "type": "about:blank",
        "title": "Not Found",
        "status": 404,
        "detail": "No such thing.",
        "instance": "/fail/missing",
        "code": "not_found",
        "request_id": "req-1",
    }


def test_a_validation_error_lists_the_fields() -> None:
    body = Client().get("/fail/invalid").json()
    assert body["status"] == 400
    assert body["code"] == "invalid"
    assert body["errors"] == {"name": ["This field is required."]}


def test_a_throttled_answer_keeps_retry_after() -> None:
    response = Client().get("/fail/throttled")
    assert response.status_code == 429
    assert response["Retry-After"] == "30"
    assert response.json()["code"] == "throttled"


def test_the_api_is_closed_by_default() -> None:
    response = Client().get("/private")
    assert response.status_code == 403
    assert response.json()["code"] == "not_authenticated"


def test_an_unexpected_error_is_a_500_problem_without_details() -> None:
    response = Client(raise_request_exception=False).get("/fail/boom")
    assert response.status_code == 500
    body = response.json()
    assert body["code"] == "server_error"
    assert body["detail"] == "The server could not complete the request."
    assert "RuntimeError" not in response.content.decode()


@override_settings(DEBUG=True)
def test_debug_shows_the_traceback_instead() -> None:
    with pytest.raises(RuntimeError, match="boom"):
        Client().get("/fail/boom")
