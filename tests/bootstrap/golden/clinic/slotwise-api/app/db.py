"""The database: one SQLAlchemy engine, a session per request, and the base class of every model.

    from typing import Annotated
    from fastapi import Depends
    from sqlalchemy.orm import Session
    from app.db import get_session

    def list_things(session: Annotated[Session, Depends(get_session)]) -> ...

Models live in app/models.py (or a package of that name). After a change, `make migration` writes the migration
into migrations/versions/ and `make migrate` applies it.

https://docs.sqlalchemy.org/en/20/orm/quickstart.html
"""

from collections.abc import Iterator

from sqlalchemy import Engine, MetaData, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.settings import get_settings

# Constraint names Alembic can find again later: a migration can then drop or rename them on every database.
NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


# Seconds to wait for a connection, and for one statement, before the request fails instead of waiting on.
CONNECT_TIMEOUT = 5
STATEMENT_TIMEOUT = 30


def connect_args(url: str) -> dict[str, object]:
    if url.startswith("sqlite"):
        # FastAPI runs a request's sync code in a thread pool, so one connection may move between threads.
        return {"check_same_thread": False, "timeout": CONNECT_TIMEOUT}
    if url.startswith("postgresql"):
        return {"connect_timeout": CONNECT_TIMEOUT, "options": f"-c statement_timeout={STATEMENT_TIMEOUT * 1000}"}
    if url.startswith("mysql"):
        return {
            "connect_timeout": CONNECT_TIMEOUT,
            "read_timeout": STATEMENT_TIMEOUT,
            "write_timeout": STATEMENT_TIMEOUT,
        }
    return {}


def make_engine(url: str) -> Engine:
    return create_engine(url, pool_pre_ping=True, connect_args=connect_args(url))


# Nothing connects until the first query.
engine = make_engine(get_settings().sqlalchemy_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_session() -> Iterator[Session]:
    """A FastAPI dependency: one session per request, closed afterwards. Commit in the code that changes data."""
    with SessionLocal() as session:
        yield session
