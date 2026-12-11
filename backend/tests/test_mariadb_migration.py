from datetime import datetime
from decimal import Decimal
import json
import os

import pytest
from sqlalchemy import create_engine, inspect, null, select, text
from sqlalchemy.dialects.mysql.mariadb import MariaDBDialect
from sqlalchemy.schema import CreateTable
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models import AuditLog, Commodity, Depot, Role
from migrate_mariadb import (current_revision, decode_row, encode_row, export_snapshot,
                             import_snapshot, schema_signature, table_digest, validate_snapshot)


def make_snapshot(db_session, directory):
    directory.mkdir()
    manifest = {"format": 1, "schema": schema_signature(), "revision": current_revision(), "tables": {}}
    for table in Base.metadata.sorted_tables:
        with (directory / f"{table.name}.jsonl").open("wb") as output:
            manifest["tables"][table.name] = table_digest(db_session.connection(), table, output)
    (directory / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return manifest


def test_mariadb_schema_preserves_precision_and_unicode():
    dialect = MariaDBDialect()
    for table in Base.metadata.sorted_tables:
        ddl = str(CreateTable(table).compile(dialect=dialect))
        assert "ENGINE=InnoDB" in ddl
        assert "utf8mb4_bin" in ddl
        assert "utf8mb4" in ddl
    depot_ddl = str(CreateTable(Depot.__table__).compile(dialect=dialect))
    assert "DATETIME(6)" in depot_ddl
    assert "LONGTEXT" in depot_ddl
    assert "AUTO_INCREMENT" in depot_ddl


def test_snapshot_preserves_money_json_unicode_and_microseconds(db_session, tmp_path):
    moment = datetime(2026, 12, 11, 19, 10, 5, 123456)
    db_session.add(Depot(code="CASE", name="गांधीधाम 🚚", created_at=moment))
    db_session.add(Depot(code="case", name="Case-sensitive code", created_at=moment))
    db_session.add(Commodity(code="TEST", name="Test", default_bag_weight_kg=Decimal("50.125")))
    db_session.add(AuditLog(action="TEST", entity_type="TEST", previous_value=None,
                            updated_value={"amount": "1234567890.12"}, reason="x" * 70000))
    db_session.add(AuditLog(action="TEST", entity_type="TEST", previous_value=null(),
                            updated_value={"value": None}))
    db_session.flush()
    directory = tmp_path / "snapshot"
    manifest = make_snapshot(db_session, directory)
    assert validate_snapshot(directory) == manifest
    depots = [decode_row(Depot.__table__, line)[0] for line in (directory / "depots.jsonl").read_text().splitlines()]
    assert [d["code"] for d in depots] == ["CASE", "case"]
    assert depots[0]["created_at"] == moment
    assert depots[0]["name"] == "गांधीधाम 🚚"
    rows = [decode_row(AuditLog.__table__, line) for line in (directory / "audit_logs.jsonl").read_text().splitlines()]
    assert "previous_value" not in rows[0][1]  # JSON null
    assert "previous_value" in rows[1][1]  # SQL NULL
    assert len(rows[0][0]["reason"]) == 70000
    value = decode_row(Commodity.__table__, (directory / "commodities.jsonl").read_text())[0]
    assert value["default_bag_weight_kg"] == Decimal("50.125")
    (directory / "depots.jsonl").write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="checksum/count mismatch"):
        validate_snapshot(directory)


def test_snapshot_refuses_incompatible_schema_and_wrong_target(db_session, tmp_path):
    directory = tmp_path / "snapshot"
    manifest = make_snapshot(db_session, directory)
    with pytest.raises(ValueError, match="does not match"):
        import_snapshot(db_session.bind, directory, "wrong_database")
    manifest["schema"] = "wrong"
    (directory / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="incompatible"):
        validate_snapshot(directory)
    with pytest.raises(ValueError, match="requires PostgreSQL"):
        export_snapshot(create_engine("sqlite://"), tmp_path / "forbidden")


def test_postgres_to_mariadb_round_trip(db_session, tmp_path, client):
    target_url = os.environ.get("HT_MARIADB_TARGET_URL")
    if not target_url or db_session.bind.dialect.name != "postgresql":
        pytest.skip("Requires isolated PostgreSQL and MariaDB services")
    target = create_engine(target_url, hide_parameters=True)
    if target.url.host not in ("127.0.0.1", "localhost") or not target.url.database.startswith("ht_test_"):
        pytest.fail("Integration target must be an isolated loopback ht_test_* database")
    moment = datetime(2026, 12, 11, 19, 10, 5, 123456)
    db_session.add(Depot(code="CASE", name="गांधीधाम 🚚", created_at=moment))
    db_session.add(Depot(code="case", name="Case preserved", created_at=moment))
    db_session.add(Commodity(code="TEST", name="Test", default_bag_weight_kg=Decimal("50.125")))
    db_session.add(AuditLog(action="TEST", entity_type="TEST", previous_value=None,
                            updated_value={"money": "1234567890.12"}, reason="x" * 70000))
    db_session.add(AuditLog(action="TEST", entity_type="TEST", previous_value=null(), updated_value=None))
    db_session.commit()
    directory = tmp_path / "production-shaped-snapshot"
    manifest = export_snapshot(db_session.bind, directory)
    assert directory.stat().st_mode & 0o077 == 0
    assert import_snapshot(target, directory, target.url.database) == manifest
    with target.connect() as connection:
        for table in Base.metadata.sorted_tables:
            assert table_digest(connection, table) == manifest["tables"][table.name]
        assert connection.execute(select(Depot.name).where(Depot.code == "CASE")).scalar_one() == "गांधीधाम 🚚"
    # Existing target refuses a second import without altering any rows.
    with pytest.raises(ValueError, match="completely empty"):
        import_snapshot(target, directory, target.url.database)
    TargetSession = sessionmaker(bind=target)
    def target_db():
        with TargetSession() as session:
            yield session
    app.dependency_overrides[get_db] = target_db
    assert client.get("/health").status_code == 200
    response = client.post("/api/v1/auth/login", json={"username": "admin", "password": "AdminPass@123"})
    assert response.status_code == 200, response.text
    # Confirm AUTO_INCREMENT continues after preserved source primary keys.
    with TargetSession() as session:
        old_max = max(session.execute(select(Role.id)).scalars())
        role = Role(code="AFTER_COPY", name="After copy")
        session.add(role)
        session.flush()
        assert role.id > old_max
        session.rollback()
    target.dispose()
