"""make_cross_util_workspace_nullable

Revision ID: 96de0560e5a1
Revises:
Create Date: 2025-10-28

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '96de0560e5a1'
down_revision = '5075c47d5b2e'
branch_labels = None
depends_on = None


def upgrade():
    # Make workspace_id nullable in cross_utilization_requests
    op.alter_column('cross_utilization_requests', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=True)


def downgrade():
    # Make workspace_id not nullable again
    op.alter_column('cross_utilization_requests', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=False)
