"""Enforce active bill and payment-reference uniqueness without changing any rows."""
from alembic import op
import sqlalchemy as sa

revision = "0003_financial_uniqueness"
down_revision = "0002_link_physical_sources"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    for table, name, fields, where in [
        ("bill_workslip_links", "uq_active_bill_workslip", ["workslip_id"], "is_active = true"),
        ("payments", "uq_bill_payment_reference", ["bill_id", "payment_reference"], None),
    ]:
        if name in {index["name"] for index in sa.inspect(bind).get_indexes(table)}:
            continue
        columns = ", ".join(fields)
        clause = " WHERE " + where if where else ""
        duplicates = bind.execute(sa.text(f"SELECT 1 FROM {table}{clause} GROUP BY {columns} HAVING COUNT(*) > 1 LIMIT 1")).first()
        if duplicates:
            raise RuntimeError(f"Review historical duplicates in {table} against a verified backup before applying this index; no records were altered.")
        options = {"postgresql_where": sa.text(where), "sqlite_where": sa.text(where)} if where else {}
        op.create_index(name, table, fields, unique=True, **options)


def downgrade():
    op.drop_index("uq_bill_payment_reference", table_name="payments")
    op.drop_index("uq_active_bill_workslip", table_name="bill_workslip_links")
