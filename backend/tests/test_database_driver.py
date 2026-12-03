import pytest
from sqlalchemy import create_engine

from app.config import normalize_database_url


@pytest.mark.parametrize("scheme", ["postgres", "postgresql", "postgresql+psycopg2"])
def test_render_postgres_urls_load_installed_driver(scheme):
    url = normalize_database_url(f"{scheme}://user:password@localhost/fci?sslmode=require")
    engine = create_engine(url)
    try:
        assert engine.dialect.driver == "psycopg2"
        assert engine.dialect.dbapi.__name__ == "psycopg2"
        assert engine.url.query["sslmode"] == "require"
    finally:
        engine.dispose()


def test_sqlite_url_remains_usable():
    engine = create_engine(normalize_database_url("sqlite:///:memory:"))
    try:
        with engine.connect() as connection:
            assert connection.exec_driver_sql("SELECT 1").scalar_one() == 1
    finally:
        engine.dispose()
