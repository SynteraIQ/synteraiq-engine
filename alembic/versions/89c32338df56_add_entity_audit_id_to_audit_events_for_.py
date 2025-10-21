"""Add entity_audit_id to audit_events for linking to entity-specific audits

Revision ID: 89c32338df56
Revises: c8be8711a79f
Create Date: 2025-10-20 16:59:19.556169

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '89c32338df56'
down_revision: Union[str, None] = 'c8be8711a79f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add entity_audit_id column to audit_events table
    op.add_column('audit_events',
        sa.Column('entity_audit_id', sa.UUID(), nullable=True,
                  comment='FK to entity-specific audit table (workspace_audit_logs, user_audit_logs, etc.)')
    )

    # Add composite index for fast entity timeline queries
    op.create_index(
        'idx_audit_events_entity_timeline',
        'audit_events',
        ['entity_type', 'entity_id', 'timestamp'],
        unique=False
    )

    # Add index on entity_audit_id for JOIN queries
    op.create_index(
        'idx_audit_events_entity_audit',
        'audit_events',
        ['entity_audit_id'],
        unique=False
    )


def downgrade() -> None:
    # Drop indexes
    op.drop_index('idx_audit_events_entity_audit', table_name='audit_events')
    op.drop_index('idx_audit_events_entity_timeline', table_name='audit_events')

    # Drop column
    op.drop_column('audit_events', 'entity_audit_id')
