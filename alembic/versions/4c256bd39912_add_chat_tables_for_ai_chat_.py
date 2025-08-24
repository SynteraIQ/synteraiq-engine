"""Add chat tables for AI chat functionality

Revision ID: 4c256bd39912
Revises: 6ebcdd225945
Create Date: 2025-08-23 16:11:38.174143

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '4c256bd39912'
down_revision: Union[str, None] = '6ebcdd225945'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create chat_sessions table
    op.create_table('chat_sessions',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('agent_type', sa.String(length=50), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('last_activity', sa.DateTime(timezone=True), nullable=True),
        sa.Column('message_count', sa.Integer(), nullable=True),
        sa.Column('metadata', sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name='fk_chat_sessions_account_id'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], name='fk_chat_sessions_created_by'),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name='fk_chat_sessions_updated_by'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_chat_sessions_user_id'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_chat_sessions_account_id'), 'chat_sessions', ['account_id'], unique=False)
    op.create_index(op.f('ix_chat_sessions_agent_type'), 'chat_sessions', ['agent_type'], unique=False)
    op.create_index(op.f('ix_chat_sessions_status'), 'chat_sessions', ['status'], unique=False)
    op.create_index(op.f('ix_chat_sessions_user_id'), 'chat_sessions', ['user_id'], unique=False)

    # Create chat_messages table
    op.create_table('chat_messages',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('session_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('role', sa.String(length=20), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('agent_type', sa.String(length=50), nullable=True),
        sa.Column('metadata', sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], name='fk_chat_messages_created_by'),
        sa.ForeignKeyConstraint(['session_id'], ['chat_sessions.id'], name='fk_chat_messages_session_id'),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name='fk_chat_messages_updated_by'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_chat_messages_user_id'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_chat_messages_agent_type'), 'chat_messages', ['agent_type'], unique=False)
    op.create_index(op.f('ix_chat_messages_created_at'), 'chat_messages', ['created_at'], unique=False)
    op.create_index(op.f('ix_chat_messages_role'), 'chat_messages', ['role'], unique=False)
    op.create_index(op.f('ix_chat_messages_session_id'), 'chat_messages', ['session_id'], unique=False)
    op.create_index(op.f('ix_chat_messages_user_id'), 'chat_messages', ['user_id'], unique=False)

    # Create chat_contexts table
    op.create_table('chat_contexts',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('agent_type', sa.String(length=50), nullable=True),
        sa.Column('files', sa.JSON(), nullable=True),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('metadata', sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], name='fk_chat_contexts_created_by'),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name='fk_chat_contexts_updated_by'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_chat_contexts_user_id'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_chat_contexts_agent_type'), 'chat_contexts', ['agent_type'], unique=False)
    op.create_index(op.f('ix_chat_contexts_status'), 'chat_contexts', ['status'], unique=False)
    op.create_index(op.f('ix_chat_contexts_user_id'), 'chat_contexts', ['user_id'], unique=False)

    # Create chat_agent_configs table
    op.create_table('chat_agent_configs',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('agent_id', sa.String(length=50), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('system_prompt', sa.Text(), nullable=False),
        sa.Column('temperature', sa.Float(), nullable=True),
        sa.Column('max_tokens', sa.Integer(), nullable=True),
        sa.Column('capabilities', sa.JSON(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=True),
        sa.Column('requires_permission', sa.String(length=100), nullable=True),
        sa.Column('domain', sa.String(length=50), nullable=True),
        sa.Column('metadata', sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], name='fk_chat_agent_configs_created_by'),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name='fk_chat_agent_configs_updated_by'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('agent_id')
    )
    op.create_index(op.f('ix_chat_agent_configs_domain'), 'chat_agent_configs', ['domain'], unique=False)
    op.create_index(op.f('ix_chat_agent_configs_is_active'), 'chat_agent_configs', ['is_active'], unique=False)


def downgrade() -> None:
    # Drop indexes and tables in reverse order
    op.drop_index(op.f('ix_chat_agent_configs_is_active'), table_name='chat_agent_configs')
    op.drop_index(op.f('ix_chat_agent_configs_domain'), table_name='chat_agent_configs')
    op.drop_table('chat_agent_configs')
    
    op.drop_index(op.f('ix_chat_contexts_user_id'), table_name='chat_contexts')
    op.drop_index(op.f('ix_chat_contexts_status'), table_name='chat_contexts')
    op.drop_index(op.f('ix_chat_contexts_agent_type'), table_name='chat_contexts')
    op.drop_table('chat_contexts')
    
    op.drop_index(op.f('ix_chat_messages_user_id'), table_name='chat_messages')
    op.drop_index(op.f('ix_chat_messages_session_id'), table_name='chat_messages')
    op.drop_index(op.f('ix_chat_messages_role'), table_name='chat_messages')
    op.drop_index(op.f('ix_chat_messages_created_at'), table_name='chat_messages')
    op.drop_index(op.f('ix_chat_messages_agent_type'), table_name='chat_messages')
    op.drop_table('chat_messages')
    
    op.drop_index(op.f('ix_chat_sessions_user_id'), table_name='chat_sessions')
    op.drop_index(op.f('ix_chat_sessions_status'), table_name='chat_sessions')
    op.drop_index(op.f('ix_chat_sessions_agent_type'), table_name='chat_sessions')
    op.drop_index(op.f('ix_chat_sessions_account_id'), table_name='chat_sessions')
    op.drop_table('chat_sessions')
