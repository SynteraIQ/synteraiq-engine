"""Add notifications table

Revision ID: 647e040fd8f4
Revises: 8758229a1875
Create Date: 2025-10-20 21:11:39.621635

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '647e040fd8f4'
down_revision: Union[str, None] = '8758229a1875'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create notifications table
    op.create_table(
        'notifications',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('user_id', sa.UUID(), nullable=False, comment='User who receives this notification'),
        sa.Column('type', sa.String(length=50), nullable=False, comment='Notification type: info, warning, error, success, etc.'),
        sa.Column('title', sa.String(length=255), nullable=False, comment='Notification title'),
        sa.Column('message', sa.Text(), nullable=False, comment='Notification message content'),
        sa.Column('read', sa.Boolean(), nullable=False, comment='Whether notification has been read'),
        sa.Column('read_at', sa.DateTime(), nullable=True, comment='When notification was marked as read'),
        sa.Column('extra_data', sa.JSON(), nullable=True, comment='Additional metadata (links, actions, etc.)'),
        sa.Column('category', sa.String(length=50), nullable=True, comment='Notification category: workflow, approval, chat, etc.'),
        sa.Column('priority', sa.String(length=20), nullable=False, comment='Priority: low, normal, high, urgent'),
        sa.Column('expires_at', sa.DateTime(), nullable=True, comment='When notification expires and can be auto-deleted'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_notifications_users'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_notifications'))
    )
    
    # Create indexes
    op.create_index(op.f('ix_notifications_user_id'), 'notifications', ['user_id'], unique=False)
    op.create_index(op.f('ix_notifications_type'), 'notifications', ['type'], unique=False)
    op.create_index(op.f('ix_notifications_read'), 'notifications', ['read'], unique=False)
    op.create_index(op.f('ix_notifications_category'), 'notifications', ['category'], unique=False)
    op.create_index(op.f('ix_notifications_expires_at'), 'notifications', ['expires_at'], unique=False)
    op.create_index('ix_notifications_user_read', 'notifications', ['user_id', 'read'], unique=False)
    op.create_index('ix_notifications_user_created', 'notifications', ['user_id', 'created_at'], unique=False)
    op.create_index('ix_notifications_user_category', 'notifications', ['user_id', 'category'], unique=False)


def downgrade() -> None:
    # Drop indexes
    op.drop_index('ix_notifications_user_category', table_name='notifications')
    op.drop_index('ix_notifications_user_created', table_name='notifications')
    op.drop_index('ix_notifications_user_read', table_name='notifications')
    op.drop_index(op.f('ix_notifications_expires_at'), table_name='notifications')
    op.drop_index(op.f('ix_notifications_category'), table_name='notifications')
    op.drop_index(op.f('ix_notifications_read'), table_name='notifications')
    op.drop_index(op.f('ix_notifications_type'), table_name='notifications')
    op.drop_index(op.f('ix_notifications_user_id'), table_name='notifications')
    
    # Drop table
    op.drop_table('notifications')
