from app.db import CONNECT_TIMEOUT, STATEMENT_TIMEOUT, connect_args


def test_every_driver_gives_up() -> None:
    """A database that does not answer fails the request after a while instead of holding it."""
    assert connect_args("sqlite:///local.db")["timeout"] == CONNECT_TIMEOUT
    postgres = connect_args("postgresql+psycopg://app@db/app")
    assert postgres["connect_timeout"] == CONNECT_TIMEOUT
    assert postgres["options"] == f"-c statement_timeout={STATEMENT_TIMEOUT * 1000}"
    mysql = connect_args("mysql+pymysql://app@db/app")
    assert (mysql["connect_timeout"], mysql["read_timeout"]) == (CONNECT_TIMEOUT, STATEMENT_TIMEOUT)
