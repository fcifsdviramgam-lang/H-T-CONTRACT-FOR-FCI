"""Add wagon-scoped bag transfers linked to handling entries."""
from alembic import op
import sqlalchemy as sa

revision = "0005_bag_transfer_ledger"
down_revision = "0004_operation_expiry"
branch_labels = None
depends_on = None


def upgrade():
    if sa.inspect(op.get_bind()).has_table("bag_transfers"):
        return
    op.create_table(
        "bag_transfers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("handling_transaction_id", sa.Integer(), sa.ForeignKey("handling_transactions.id"), nullable=False, unique=True),
        sa.Column("operation_id", sa.Integer(), sa.ForeignKey("operations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("wagon_id", sa.Integer(), sa.ForeignKey("railway_wagons.id"), nullable=False),
        sa.Column("commodity_id", sa.Integer(), sa.ForeignKey("commodities.id"), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("destination", sa.String(20), nullable=False),
        sa.Column("truck_id", sa.Integer(), sa.ForeignKey("trucks.id"), nullable=True),
        sa.Column("bags", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("bags > 0", name="ck_bag_transfer_positive"),
    )
    op.create_index("ix_bag_transfers_operation_id", "bag_transfers", ["operation_id"])
    op.create_index("ix_bag_transfers_wagon_id", "bag_transfers", ["wagon_id"])


def downgrade():
    raise RuntimeError("Bag transfers are audit records; use a reviewed forward migration.")
