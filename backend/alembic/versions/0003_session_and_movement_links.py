"""Add session revocation and explicit physical-event links without changing historical data."""
from alembic import op
import sqlalchemy as sa

revision = '0003_session_movement'
down_revision = '0002_dispatch_weight_precision'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    # The initial migration uses current metadata on fresh databases.
    if 'session_version' not in {c['name'] for c in inspector.get_columns('users')}:
        op.add_column('users', sa.Column('session_version', sa.Integer(), nullable=False, server_default='1'))
    if 'handling_transaction_id' not in {c['name'] for c in inspector.get_columns('physical_movements')}:
        with op.batch_alter_table('physical_movements') as batch:
            batch.add_column(sa.Column('handling_transaction_id', sa.Integer(), nullable=True))
            batch.create_foreign_key('fk_physical_handling_transaction', 'handling_transactions', ['handling_transaction_id'], ['id'])
            batch.create_unique_constraint('uq_physical_handling_transaction', ['handling_transaction_id'])


def downgrade():
    # Deliberately refuse a destructive downgrade of the event/session safety information.
    raise RuntimeError('Use a reviewed forward migration; do not discard session or physical-event links.')
