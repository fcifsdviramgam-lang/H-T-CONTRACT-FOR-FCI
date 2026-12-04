"""Preserve quintal-to-MT dispatch weights without rounding individual wagons.

Revision ID: 0002_dispatch_weight_precision
Revises: 0001_initial_schema
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_dispatch_weight_precision"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade():
    # SQLite does not enforce the declared numeric scale; ORM precision handles it.
    if op.get_bind().dialect.name == "sqlite":
        return
    for table in ("operations", "railway_wagons"):
        op.alter_column(table, "expected_weight_mt", existing_type=sa.Numeric(14, 4),
                        type_=sa.Numeric(15, 5), existing_nullable=False)


def downgrade():
    if op.get_bind().dialect.name == "sqlite":
        return
    for table in ("operations", "railway_wagons"):
        op.alter_column(table, "expected_weight_mt", existing_type=sa.Numeric(15, 5),
                        type_=sa.Numeric(14, 4), existing_nullable=False)
