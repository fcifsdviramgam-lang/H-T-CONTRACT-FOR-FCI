"""Verify fresh startup only against a disposable, already-migrated CI MariaDB.

No source database is contacted and no records are imported. The hostname and
database name guards prevent these synthetic login checks on production.
"""
import os
from pathlib import Path
import sys

from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.engine import make_url

url = make_url(os.environ["DATABASE_URL"])
if (url.get_backend_name() != "mariadb" or url.host not in ("localhost", "127.0.0.1")
        or not (url.database or "").startswith("ht_test_")):
    raise RuntimeError("Fresh-start checks require a loopback MariaDB named ht_test_*.")
if not os.environ.get("DEFAULT_ADMIN_PASSWORD") or os.environ.get("ADMIN_RECOVERY_PASSWORD"):
    raise RuntimeError("Configure a disposable admin credential without recovery settings.")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from fastapi.testclient import TestClient
from app.database import Base
from app.main import app
from app.models import User

engine = create_engine(url, hide_parameters=True)
seed_tables = {"roles", "permissions", "handling_activity_types", "app_settings", "users"}


def counts():
    with engine.connect() as connection:
        assert set(inspect(connection).get_table_names()) == set(Base.metadata.tables) | {"alembic_version"}
        return {name: connection.scalar(select(func.count()).select_from(table))
                for name, table in Base.metadata.tables.items()}


# Alembic should create structure only: no historical records or example data.
assert not any(counts().values())
with TestClient(app) as client:
    after_start = counts()
    assert after_start["users"] == 1
    assert all(after_start[name] > 0 for name in seed_tables)
    assert all(count == 0 for name, count in after_start.items() if name not in seed_tables)
    assert client.get("/health").status_code == 200
    response = client.post("/api/v1/auth/login", json={
        "username": os.environ.get("DEFAULT_ADMIN_USERNAME", "admin"),
        "password": os.environ["DEFAULT_ADMIN_PASSWORD"],
    })
    assert response.status_code == 200
    assert response.json()["access_token"]

# Startup may run again without duplicating setup data or changing credentials.
after_login = counts()
with TestClient(app) as client:
    assert counts() == after_login
    assert client.get("/health").status_code == 200
    with engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(User)) == 1
engine.dispose()
print("Fresh MariaDB schema, empty operational tables, admin login and restart checks passed.")
