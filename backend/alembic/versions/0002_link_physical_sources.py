"""Link new physical events to their handling source, preserving all historical rows.

Revision ID: 0002_link_physical_sources
Revises: 0001_initial_schema
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_link_physical_sources"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    columns = {column["name"] for column in sa.inspect(bind).get_columns("physical_movements")}
    if "source_handling_transaction_id" not in columns:
        with op.batch_alter_table("physical_movements") as batch:
            batch.add_column(sa.Column("source_handling_transaction_id", sa.Integer(), nullable=True))
            batch.create_foreign_key("fk_physical_handling_source", "handling_transactions", ["source_handling_transaction_id"], ["id"], ondelete="RESTRICT")
            batch.create_index("ix_physical_movements_source_handling_transaction_id", ["source_handling_transaction_id"], unique=True)


def downgrade():
    # Removing the linkage would discard provenance. Restore a verified backup
    # into a separate database and review rollback instead of dropping this data.
    raise RuntimeError("This provenance migration requires a reviewed backup-based rollback")
