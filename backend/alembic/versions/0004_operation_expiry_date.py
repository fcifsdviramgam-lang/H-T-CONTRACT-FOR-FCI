"""Store optional operation expiry dates without changing existing records."""
from alembic import op
import sqlalchemy as sa

revision = '0004_operation_expiry'
down_revision = '0003_session_movement'
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    # Fresh installs already include the column through the initial metadata migration.
    if 'expiry_date' not in {column['name'] for column in inspector.get_columns('operations')}:
        op.add_column('operations', sa.Column('expiry_date', sa.Date(), nullable=True))


def downgrade():
    raise RuntimeError('Use a reviewed forward migration; do not discard recorded operation expiry dates.')
