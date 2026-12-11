from sqlalchemy.dialects.mysql.mariadb import MariaDBDialect
from sqlalchemy.schema import CreateTable

from app.database import Base
from app.models import Depot


def test_fresh_mariadb_schema_preserves_precision_and_unicode():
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
