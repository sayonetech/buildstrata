"""Test settings: set here, before the app is imported. Tests never read .env, so a developer's values cannot
change a result. DATABASE_URL still comes from the environment (CI's database service); unset, a fresh SQLite file.
"""

import atexit
import os
import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="tests-")
atexit.register(shutil.rmtree, _tmp, ignore_errors=True)
os.environ["APP_ENV"] = "test"
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/test.db")
for name in (
    "REDIS_URL",
    "CELERY_BROKER_URL",
    "CORS_ORIGINS",
    "RATE_LIMIT",
    "RATE_LIMIT_STORAGE_URL",
    "API_DOCS_ENABLED",
    "LOG_FORMAT",
    "SENTRY_DSN",
):
    os.environ.pop(name, None)

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"


def alembic_config() -> Config:
    config = Config(str(ALEMBIC_INI))
    config.attributes["configure_logger"] = False  # keep pytest's log capture
    return config


@pytest.fixture(scope="session")
def migrated() -> None:
    """The test database with every migration applied."""
    command.upgrade(alembic_config(), "head")


@pytest.fixture
def client(migrated: None) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
