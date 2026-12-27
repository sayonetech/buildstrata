"""Background jobs and their schedule (D8): Celery, with Celery's own beat as the scheduler.

    worker:    uv run celery -A app.worker worker -l info
    schedule:  uv run celery -A app.worker beat -l info     (one beat process only, or jobs run twice)

The broker (and the result store) is CELERY_BROKER_URL, else REDIS_URL. Tasks run in the test's own process during tests (no broker).
Put tasks in modules under app/ and list them in `include`; the schedule is `beat_schedule` below.
https://docs.celeryq.dev/en/stable/getting-started/first-steps-with-celery.html
"""

import logging
from typing import Any

from celery import Celery, signals

from app.observability import configure_logging
from app.settings import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

broker = settings.celery_broker_url or settings.redis_url or "redis://localhost:6379/0"
# results go to the broker's Redis, kept a day, so `task.delay(...).get()` works; set another backend when it grows
celery = Celery("app", broker=broker, backend=broker)
celery.conf.update(
    result_expires=86400,
    include=["app.worker"],
    task_acks_late=True,  # a job a crashed worker held runs again: write tasks that are safe to run twice
    task_time_limit=600,
    task_soft_time_limit=300,
    worker_prefetch_multiplier=1,
    task_always_eager=settings.app_env == "test",
    task_eager_propagates=True,
    beat_schedule={"heartbeat": {"task": "app.worker.heartbeat", "schedule": 300.0}},
)


@signals.setup_logging.connect
def _logging(**_: Any) -> None:
    """The worker logs like the app (LOG_FORMAT, request id field) instead of Celery's own setup."""
    configure_logging(settings)


@celery.task
def heartbeat() -> str:
    """An example scheduled task: it logs one line, so the worker and the schedule are seen working."""
    logger.info("heartbeat")
    return "ok"
