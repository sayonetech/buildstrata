"""How Alembic reaches the database: DATABASE_URL through app/settings.py, and the models' metadata.
https://alembic.sqlalchemy.org/en/latest/autogenerate.html
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection

import app.models  # noqa: F401  (registers every model on Base.metadata)
from app.db import Base, make_engine
from app.settings import get_settings

config = context.config
if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name)
target_metadata = Base.metadata


def run(connection: Connection) -> None:
    # batch mode lets SQLite (local and tests) change tables it cannot ALTER in place
    context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


def run_offline() -> None:
    """`alembic upgrade head --sql`: the SQL, without a database."""
    context.configure(url=get_settings().sqlalchemy_url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_online() -> None:
    connection = config.attributes.get("connection")  # a test may pass its own
    if connection is not None:
        run(connection)
        return
    engine = make_engine(get_settings().sqlalchemy_url)
    try:
        with engine.connect() as connection:
            run(connection)
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_offline()
else:
    run_online()
