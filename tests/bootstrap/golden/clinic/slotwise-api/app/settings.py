"""Settings: read once, at startup, from the environment (pydantic-settings). Every variable is in .env.example.

APP_ENV picks the environment: `development` (the default) also reads the .env file, `test` (pytest) and the
servers (`staging`, `production`) read the process environment only. On a server a missing required variable stops
the app at startup, with its name.

https://docs.pydantic.dev/latest/concepts/pydantic_settings/
"""

import os
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
Environment = Literal["development", "test", "staging", "production"]
LOCAL: tuple[Environment, ...] = ("development", "test")
# The drivers SQLAlchemy uses for the URL schemes .env.example and the platforms write.
DRIVERS = {
    "postgres://": "postgresql+psycopg://",
    "postgresql://": "postgresql+psycopg://",
    "mysql://": "mysql+pymysql://",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    app_env: Environment = "development"
    # The port of `fastapi dev` and `fastapi run`; they read PORT themselves. Listed here so it is documented.
    port: int = 8000
    log_level: str = "info"
    # "json": one JSON object per line (python-json-logger); anything else, text.
    log_format: str = "text"

    # postgres://, mysql:// or sqlite:///path. Unset in development and tests: a local SQLite file.
    database_url: str = ""
    # The cache /readyz checks when set (redis://host:6379/0).
    redis_url: str = ""
    # Celery's broker; unset, REDIS_URL.
    celery_broker_url: str = ""

    # The browser origins allowed to call the API, comma-separated; empty, same origin only.
    cors_origins: Annotated[list[str], NoDecode] = []
    # Requests per client address, across the API ("100/minute", app/rate_limit.py); the probes are not counted.
    rate_limit: str = "100/minute"
    # Where the counts live: memory:// is per process; redis://... shares them between processes.
    rate_limit_storage_url: str = "memory://"
    # Serve /api/v1/schema and /api/v1/docs on a server too; they are always on in development and tests.
    api_docs_enabled: bool = False

    # Errors to Sentry, only when SENTRY_DSN is set.
    sentry_dsn: str = ""
    sentry_environment: str = ""
    sentry_traces_sample_rate: float = 0.0

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def _required_on_servers(self) -> "Settings":
        """A server never falls back to a local default: name every missing variable at once."""
        if self.app_env in LOCAL:
            return self
        missing = [name for name, value in (("DATABASE_URL", self.database_url),) if not value]
        if missing:
            raise ValueError(f"APP_ENV={self.app_env} needs these environment variables: {', '.join(missing)}")
        return self

    @property
    def local(self) -> bool:
        return self.app_env in LOCAL

    @property
    def docs_enabled(self) -> bool:
        return self.local or self.api_docs_enabled

    @property
    def sqlalchemy_url(self) -> str:
        """DATABASE_URL with the driver SQLAlchemy needs; unset (development, tests), a SQLite file here."""
        url = self.database_url or f"sqlite:///{BASE_DIR / 'local.db'}"
        for scheme, driver in DRIVERS.items():
            if url.startswith(scheme):
                return driver + url[len(scheme) :]
        return url


def load_settings() -> Settings:
    """Development reads .env as well as the environment (the environment wins); tests and servers never do."""
    env_file = BASE_DIR / ".env" if os.environ.get("APP_ENV", "development") == "development" else None
    return Settings(_env_file=env_file)


@lru_cache
def get_settings() -> Settings:
    return load_settings()
