from app.worker import celery, heartbeat


def test_heartbeat_runs() -> None:
    assert heartbeat.delay().get(timeout=5) == "ok"  # eager in tests: no broker


def test_heartbeat_is_scheduled() -> None:
    assert celery.conf.beat_schedule["heartbeat"]["task"] == heartbeat.name
