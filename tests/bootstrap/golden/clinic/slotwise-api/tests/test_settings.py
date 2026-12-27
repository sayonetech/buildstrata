import pytest
from pydantic import ValidationError

from app.settings import Settings, load_settings


def test_tests_never_read_dotenv() -> None:
    assert load_settings().app_env == "test"


def test_servers_need_a_database_url() -> None:
    with pytest.raises(ValidationError, match="DATABASE_URL"):
        Settings(app_env="production", database_url="")


@pytest.mark.parametrize(
    ("given", "used"),
    [
        ("postgres://u:p@db:5432/x", "postgresql+psycopg://u:p@db:5432/x"),
        ("postgresql://u:p@db:5432/x", "postgresql+psycopg://u:p@db:5432/x"),
        ("mysql://u:p@db:3306/x", "mysql+pymysql://u:p@db:3306/x"),
        ("sqlite:///tmp/x.db", "sqlite:///tmp/x.db"),
    ],
)
def test_database_url_gets_a_driver(given: str, used: str) -> None:
    assert Settings(database_url=given).sqlalchemy_url == used


def test_local_sqlite_when_unset() -> None:
    assert Settings(database_url="").sqlalchemy_url.endswith("local.db")


def test_cors_origins_are_comma_separated() -> None:
    settings = Settings(cors_origins=" http://a.test, http://b.test ,")
    assert settings.cors_origins == ["http://a.test", "http://b.test"]


def test_docs_on_servers_only_when_asked() -> None:
    assert Settings().docs_enabled
    assert not Settings(app_env="production", database_url="sqlite://").docs_enabled
    assert Settings(app_env="production", database_url="sqlite://", api_docs_enabled=True).docs_enabled
