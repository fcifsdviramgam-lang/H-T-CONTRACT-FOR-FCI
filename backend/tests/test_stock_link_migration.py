import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations


def migration():
    path = Path(__file__).parents[1] / "alembic/versions/0003_physical_handling_link.py"
    spec = importlib.util.spec_from_file_location("physical_link_migration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_stock_link_migration_preserves_old_quantities_and_enforces_unique_links():
    engine = sa.create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(sa.text("PRAGMA foreign_keys=ON"))
        connection.execute(sa.text("CREATE TABLE handling_transactions (id INTEGER PRIMARY KEY)"))
        connection.execute(sa.text("CREATE TABLE physical_movements (id INTEGER PRIMARY KEY, physical_bags INTEGER NOT NULL)"))
        connection.execute(sa.text("INSERT INTO handling_transactions VALUES (1)"))
        connection.execute(sa.text("INSERT INTO physical_movements VALUES (17,123)"))
        context = MigrationContext.configure(connection)
        with Operations.context(context):
            migration().upgrade()
            migration().upgrade()
        assert connection.execute(sa.text("SELECT physical_bags, handling_transaction_id FROM physical_movements WHERE id=17")).one() == (123, None)
        connection.execute(sa.text("INSERT INTO physical_movements VALUES (18,100,1)"))
        with pytest.raises(sa.exc.IntegrityError):
            connection.execute(sa.text("INSERT INTO physical_movements VALUES (19,200,1)"))
        connection.execute(sa.text("DELETE FROM handling_transactions WHERE id=1"))
        assert connection.execute(sa.text("SELECT physical_bags, handling_transaction_id FROM physical_movements WHERE id=18")).one() == (100, None)
        with Operations.context(context):
            migration().downgrade()
        assert connection.execute(sa.text("SELECT physical_bags FROM physical_movements WHERE id=17")).scalar() == 123
        assert "handling_transaction_id" not in {column["name"] for column in sa.inspect(connection).get_columns("physical_movements")}


def test_stock_link_migration_also_accepts_fresh_metadata_schema(db_session):
    connection = db_session.connection()
    with Operations.context(MigrationContext.configure(connection)):
        migration().upgrade()
    assert "handling_transaction_id" in {column["name"] for column in sa.inspect(connection).get_columns("physical_movements")}
