"""Add audit_events table for event sourcing

Revision ID: b9eb2961d689
Revises: fb1a7a2df8a0
Create Date: 2025-10-20 08:58:47.800307

Increment 1: Foundation for event-sourcing audit system.
This is a safe, non-breaking change - just adds a new table.
No business logic changes, zero impact on existing features.

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB


# revision identifiers, used by Alembic.
revision: str = 'b9eb2961d689'
down_revision: Union[str, None] = 'fb1a7a2df8a0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    import logging
    logger = logging.getLogger('alembic.runtime.migration')

    logger.info("=" * 80)
    logger.info("MIGRATION: Adding audit_events table for event-sourcing")
    logger.info("=" * 80)

    # Create audit_events table - universal event store
    logger.info("Step 1/8: Creating audit_events table...")
    op.create_table(
        'audit_events',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('event_type', sa.String(100), nullable=False, comment='e.g., workspace.created, proposal.updated'),
        sa.Column('entity_type', sa.String(50), nullable=False, comment='e.g., workspace, proposal, user'),
        sa.Column('entity_id', UUID(as_uuid=True), nullable=False, comment='ID of the entity this event relates to'),
        sa.Column('account_id', UUID(as_uuid=True), nullable=False, comment='Account context for multi-tenancy'),
        sa.Column('actor_id', UUID(as_uuid=True), nullable=True, comment='User who performed the action'),
        sa.Column('payload', JSONB, nullable=False, comment='Full event data (entity state, changes, etc.)'),
        sa.Column('metadata', JSONB, nullable=True, comment='Request context (request_id, ip, user_agent, etc.)'),
        sa.Column('timestamp', sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('stream_id', sa.String(100), nullable=False, comment='Redis stream name for event publishing'),
    )
    logger.info("✅ Table created successfully")

    # Indexes for common query patterns
    logger.info("Step 2/8: Creating index idx_audit_events_entity...")
    op.create_index('idx_audit_events_entity', 'audit_events', ['entity_type', 'entity_id'])
    logger.info("✅ Index created")

    logger.info("Step 3/8: Creating index idx_audit_events_account...")
    op.create_index('idx_audit_events_account', 'audit_events', ['account_id', 'timestamp'])
    logger.info("✅ Index created")

    logger.info("Step 4/8: Creating index idx_audit_events_actor...")
    op.create_index('idx_audit_events_actor', 'audit_events', ['actor_id', 'timestamp'])
    logger.info("✅ Index created")

    logger.info("Step 5/8: Creating index idx_audit_events_type...")
    op.create_index('idx_audit_events_type', 'audit_events', ['event_type'])
    logger.info("✅ Index created")

    logger.info("Step 6/8: Creating index idx_audit_events_timestamp...")
    op.create_index('idx_audit_events_timestamp', 'audit_events', ['timestamp'])
    logger.info("✅ Index created")

    # GIN index for JSONB payload queries (fast searches within payload)
    logger.info("Step 7/8: Creating GIN index idx_audit_events_payload...")
    op.execute('CREATE INDEX idx_audit_events_payload ON audit_events USING gin(payload)')
    logger.info("✅ GIN index created")

    # Composite index for entity history queries (most common use case)
    logger.info("Step 8/8: Creating composite index idx_audit_events_entity_history...")
    op.create_index('idx_audit_events_entity_history', 'audit_events', ['entity_type', 'entity_id', 'timestamp'])
    logger.info("✅ Composite index created")

    logger.info("=" * 80)
    logger.info("✅ MIGRATION COMPLETED: audit_events table ready for event-sourcing")
    logger.info("=" * 80)


def downgrade() -> None:
    import logging
    logger = logging.getLogger('alembic.runtime.migration')

    logger.info("=" * 80)
    logger.info("ROLLBACK: Removing audit_events table")
    logger.info("=" * 80)

    # Safe to drop - this is increment 1, no dependencies yet
    logger.info("Step 1/8: Dropping composite index idx_audit_events_entity_history...")
    op.drop_index('idx_audit_events_entity_history', table_name='audit_events')
    logger.info("✅ Index dropped")

    logger.info("Step 2/8: Dropping GIN index idx_audit_events_payload...")
    op.drop_index('idx_audit_events_payload', table_name='audit_events')
    logger.info("✅ Index dropped")

    logger.info("Step 3/8: Dropping index idx_audit_events_timestamp...")
    op.drop_index('idx_audit_events_timestamp', table_name='audit_events')
    logger.info("✅ Index dropped")

    logger.info("Step 4/8: Dropping index idx_audit_events_type...")
    op.drop_index('idx_audit_events_type', table_name='audit_events')
    logger.info("✅ Index dropped")

    logger.info("Step 5/8: Dropping index idx_audit_events_actor...")
    op.drop_index('idx_audit_events_actor', table_name='audit_events')
    logger.info("✅ Index dropped")

    logger.info("Step 6/8: Dropping index idx_audit_events_account...")
    op.drop_index('idx_audit_events_account', table_name='audit_events')
    logger.info("✅ Index dropped")

    logger.info("Step 7/8: Dropping index idx_audit_events_entity...")
    op.drop_index('idx_audit_events_entity', table_name='audit_events')
    logger.info("✅ Index dropped")

    logger.info("Step 8/8: Dropping table audit_events...")
    op.drop_table('audit_events')
    logger.info("✅ Table dropped")

    logger.info("=" * 80)
    logger.info("✅ ROLLBACK COMPLETED: audit_events table removed")
    logger.info("=" * 80)
