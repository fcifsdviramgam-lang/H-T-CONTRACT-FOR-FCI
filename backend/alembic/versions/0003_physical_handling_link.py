"""Link physical stock to its handling record without guessing historical matches."""
from alembic import op
import sqlalchemy as sa

revision = "0003_physical_handling_link"
down_revision = "0002_dispatch_weight_precision"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    columns = {column["name"] for column in sa.inspect(bind).get_columns("physical_movements")}
    if "handling_transaction_id" not in columns:
        with op.batch_alter_table("physical_movements") as batch:
            batch.add_column(sa.Column("handling_transaction_id", sa.Integer(), nullable=True))
            batch.create_foreign_key("fk_physical_handling", "handling_transactions", ["handling_transaction_id"], ["id"], ondelete="SET NULL")
    indexes = {index["name"] for index in sa.inspect(bind).get_indexes("physical_movements")}
    if "ix_physical_movements_handling_transaction_id" not in indexes:
        op.create_index("ix_physical_movements_handling_transaction_id", "physical_movements", ["handling_transaction_id"], unique=True)


def downgrade():
    bind = op.get_bind()
    indexes = {index["name"] for index in sa.inspect(bind).get_indexes("physical_movements")}
    if "ix_physical_movements_handling_transaction_id" in indexes:
        op.drop_index("ix_physical_movements_handling_transaction_id", table_name="physical_movements")
    columns = {column["name"] for column in sa.inspect(bind).get_columns("physical_movements")}
    if "handling_transaction_id" in columns:
        with op.batch_alter_table("physical_movements") as batch:
            batch.drop_column("handling_transaction_id")
