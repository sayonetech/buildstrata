import logging

from django.test import Client

from apps.common.middleware import RequestIdLogFilter, request_id


def test_a_request_gets_an_id() -> None:
    response = Client().get("/healthz")
    assert len(response["X-Request-ID"]) == 36  # a UUID


def test_a_valid_incoming_id_is_kept() -> None:
    response = Client().get("/healthz", headers={"X-Request-ID": "lb-1234_abc@edge"})
    assert response["X-Request-ID"] == "lb-1234_abc@edge"


def test_an_invalid_incoming_id_is_replaced() -> None:
    response = Client().get("/healthz", headers={"X-Request-ID": "bad id; drop table"})
    assert response["X-Request-ID"] != "bad id; drop table"
    assert len(response["X-Request-ID"]) == 36


def test_log_records_carry_the_request_id() -> None:
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "hello", None, None)
    token = request_id.set("abc")
    try:
        assert RequestIdLogFilter().filter(record)
    finally:
        request_id.reset(token)
    assert record.__dict__["request_id"] == "abc"
