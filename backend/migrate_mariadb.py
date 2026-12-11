"""Private logical snapshot and verified import into a NEW MariaDB database.

Run from backend: python migrate_mariadb.py --help. Credentials come only from
environment variables. This tool never deletes rows or disables foreign keys.
"""
import argparse
from datetime import date, datetime
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import sys

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Date, DateTime, Numeric, JSON, Table, Column, String
from sqlalchemy import create_engine, inspect, select, text, null

from app.config import normalize_database_url
from app.database import Base
import app.models  # noqa: F401


def current_revision():
    config = Config(str(Path(__file__).with_name("alembic.ini")))
    config.set_main_option("script_location", str(Path(__file__).with_name("alembic")))
    return ScriptDirectory.from_config(config).get_current_head()


def schema_signature():
    shape = {
        table.name: [(c.name, str(c.type), c.nullable, c.primary_key) for c in table.columns]
        for table in Base.metadata.sorted_tables
    }
    return hashlib.sha256(json.dumps(shape, sort_keys=True).encode()).hexdigest()


def encode_row(table, row):
    values = dict(row)
    sql_nulls = []
    for column in table.columns:
        if isinstance(column.type, JSON):
            if values.pop(f"__sql_null_{column.name}"):
                sql_nulls.append(column.name)
        value = values[column.name]
        if value is not None:
            if isinstance(column.type, Numeric):
                values[column.name] = format(Decimal(value).normalize(), "f")
            elif isinstance(column.type, (Date, DateTime)):
                values[column.name] = value.isoformat()
    return json.dumps({"values": values, "sql_nulls": sql_nulls}, ensure_ascii=False,
                      sort_keys=True, separators=(",", ":")) + "\n"


def decode_row(table, line):
    record = json.loads(line)
    values = record["values"]
    sql_nulls = record["sql_nulls"]
    if set(values) != set(table.columns.keys()):
        raise ValueError(f"Unexpected columns in {table.name}")
    if any(name not in table.c or not isinstance(table.c[name].type, JSON)
           or values[name] is not None for name in sql_nulls):
        raise ValueError(f"Invalid SQL NULL markers in {table.name}")
    for column in table.columns:
        value = values[column.name]
        if value is not None:
            if isinstance(column.type, Numeric):
                values[column.name] = Decimal(value)
            elif isinstance(column.type, DateTime):
                values[column.name] = datetime.fromisoformat(value)
            elif isinstance(column.type, Date):
                values[column.name] = date.fromisoformat(value)
    return values, tuple(sql_nulls)


def table_digest(connection, table, output=None):
    digest = hashlib.sha256()
    count = 0
    markers = [c.is_(None).label(f"__sql_null_{c.name}") for c in table.columns if isinstance(c.type, JSON)]
    query = select(table, *markers).order_by(*table.primary_key.columns).execution_options(yield_per=500)
    result = connection.execute(query)
    try:
        for row in result.mappings():
            encoded = encode_row(table, row).encode("utf-8")
            digest.update(encoded)
            if output is not None:
                output.write(encoded)
            count += 1
    finally:
        result.close()
    return {"rows": count, "sha256": digest.hexdigest()}


def export_snapshot(source, directory):
    if source.dialect.name != "postgresql":
        raise ValueError("The production export requires PostgreSQL.")
    directory = Path(directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    manifest = {"format": 1, "schema": schema_signature(), "revision": current_revision(), "tables": {}}
    # A single read-only snapshot prevents a mix of rows from different moments.
    with source.connect().execution_options(isolation_level="REPEATABLE READ") as connection:
        with connection.begin():
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            inspector = inspect(connection)
            expected = set(Base.metadata.tables) | {"alembic_version"}
            if set(inspector.get_table_names()) != expected:
                raise ValueError("Source tables differ from the application; review schema before export.")
            revisions = connection.execute(text("SELECT version_num FROM alembic_version")).scalars().all()
            if revisions != [manifest["revision"]]:
                raise ValueError("Source migration revision differs from this application.")
            for table in Base.metadata.sorted_tables:
                actual = {c["name"] for c in inspector.get_columns(table.name)}
                if actual != set(table.columns.keys()):
                    raise ValueError(f"Source columns differ in {table.name}")
                file = directory / f"{table.name}.jsonl"
                with file.open("xb") as output:
                    os.chmod(file, 0o600)
                    manifest["tables"][table.name] = table_digest(connection, table, output)
    # A manifest exists only after the entire snapshot completed successfully.
    file = directory / "manifest.json"
    with file.open("x", encoding="utf-8") as output:
        os.chmod(file, 0o600)
        json.dump(manifest, output, indent=2)
    return manifest


def validate_snapshot(directory):
    directory = Path(directory)
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if (manifest.get("format") != 1 or manifest.get("schema") != schema_signature()
            or manifest.get("revision") != current_revision()
            or set(manifest.get("tables", {})) != set(Base.metadata.tables)):
        raise ValueError("Snapshot is incompatible with this application.")
    for table in Base.metadata.sorted_tables:
        digest = hashlib.sha256()
        count = 0
        with (directory / f"{table.name}.jsonl").open("rb") as rows:
            for line in rows:
                decode_row(table, line)
                digest.update(line)
                count += 1
        if manifest["tables"][table.name] != {"rows": count, "sha256": digest.hexdigest()}:
            raise ValueError(f"Snapshot checksum/count mismatch in {table.name}")
    return manifest


def import_snapshot(target, directory, expected_database):
    manifest = validate_snapshot(directory)  # Validate ALL input before any DDL.
    if target.url.database != expected_database:
        raise ValueError("Target database does not match --target-database.")
    if target.dialect.name not in ("mysql", "mariadb"):
        raise ValueError("Target must be MariaDB.")
    with target.connect() as connection:
        if "mariadb" not in connection.exec_driver_sql("SELECT VERSION()").scalar_one().lower():
            raise ValueError("Target server is not MariaDB.")
        if inspect(connection).get_table_names() or inspect(connection).get_view_names():
            raise ValueError("Target must be a dedicated, completely empty database.")
    # MariaDB commits DDL implicitly. On failure new empty tables may remain;
    # no existing database is ever reset and the data transaction rolls back.
    Base.metadata.create_all(target)
    version = Table("alembic_version", Base.metadata.__class__(),
                    Column("version_num", String(32), primary_key=True), mysql_engine="InnoDB")
    version.create(target)
    with target.begin() as connection:
        modes = connection.exec_driver_sql("SELECT @@SESSION.sql_mode").scalar_one().split(",")
        if "STRICT_ALL_TABLES" not in modes:
            modes.append("STRICT_ALL_TABLES")
        connection.exec_driver_sql("SET SESSION sql_mode = %s", (",".join(modes),))
        # Keep foreign-key checks enabled and load parents before children.
        connection.exec_driver_sql("SET SESSION foreign_key_checks = 1")
        for table in Base.metadata.sorted_tables:
            batches = {}
            def flush():
                for sql_nulls, batch in batches.items():
                    statement = table.insert().values(**{name: null() for name in sql_nulls})
                    connection.execute(statement, batch)
                batches.clear()
            with (Path(directory) / f"{table.name}.jsonl").open("r", encoding="utf-8") as rows:
                for index, line in enumerate(rows, 1):
                    values, sql_nulls = decode_row(table, line)
                    for name in sql_nulls:
                        values.pop(name)
                    batches.setdefault(sql_nulls, []).append(values)
                    if index % 500 == 0:
                        flush()
            if batches:
                flush()
            if table_digest(connection, table) != manifest["tables"][table.name]:
                raise ValueError(f"Target values differ in {table.name}; import rolled back.")
        connection.execute(version.insert().values(version_num=manifest["revision"]))
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("export", "validate", "import"))
    parser.add_argument("directory", help="Private snapshot directory outside public_html and Git")
    parser.add_argument("--target-database", help="Exact NEW database name, required for import")
    args = parser.parse_args()
    engine = None
    try:
        if args.action == "validate":
            manifest = validate_snapshot(args.directory)
        else:
            variable = "SOURCE_DATABASE_URL" if args.action == "export" else "TARGET_DATABASE_URL"
            url = os.environ.get(variable)
            if not url:
                raise ValueError(f"Set {variable} securely before running.")
            if args.action == "import" and not args.target_database:
                raise ValueError("Import requires --target-database.")
            engine = create_engine(normalize_database_url(url), pool_pre_ping=True, hide_parameters=True)
            if args.action == "export":
                manifest = export_snapshot(engine, args.directory)
            else:
                manifest = import_snapshot(engine, args.directory, args.target_database)
        print(json.dumps({"action": args.action, "tables": len(manifest["tables"]),
                          "rows": sum(t["rows"] for t in manifest["tables"].values()), "status": "verified"}))
    except Exception as error:
        # DBAPI exceptions can include SQL values or credentials. Keep them private.
        message = str(error) if isinstance(error, ValueError) else type(error).__name__
        print(f"Migration stopped: {message}", file=sys.stderr)
        return 1
    finally:
        if engine is not None:
            engine.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(main())
