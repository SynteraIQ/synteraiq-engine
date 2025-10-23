"""add audit columns to tracking events

Revision ID: 8ef48d9efec7
Revises: 005_agent_registry
Create Date: 2025-10-20 08:09:42.154185

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '8ef48d9efec7'
down_revision: Union[str, None] = '005_agent_registry'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add audit columns to workflow_tracking_events if missing
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    columns = {col['name'] for col in inspector.get_columns('workflow_tracking_events')}

    if 'created_by' not in columns:
        op.add_column('workflow_tracking_events', sa.Column('created_by', sa.UUID(), nullable=True))
    if 'updated_by' not in columns:
        op.add_column('workflow_tracking_events', sa.Column('updated_by', sa.UUID(), nullable=True))
    if 'updated_at' not in columns:
        op.add_column('workflow_tracking_events', sa.Column('updated_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False))


def downgrade() -> None:
    # Remove added columns (if exist)
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    columns = {col['name'] for col in inspector.get_columns('workflow_tracking_events')}

    if 'updated_at' in columns:
        op.drop_column('workflow_tracking_events', 'updated_at')
    if 'updated_by' in columns:
        op.drop_column('workflow_tracking_events', 'updated_by')
    if 'created_by' in columns:
        op.drop_column('workflow_tracking_events', 'created_by')
