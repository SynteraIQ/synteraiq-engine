"""008_chat_session_management

Revision ID: 008_chat_session_management
Revises: 8758229a1875
Create Date: 2025-10-12 12:00:00.000000

Chat session management entities:
- ChatSession: Conversation sessions for users
- ChatMessage: Individual messages within chat sessions

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '008_chat_session_management'
down_revision: Union[str, None] = '8758229a1875'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create chat session management tables."""
    
    # Create chat_sessions table
    op.create_table('chat_sessions',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True, comment='User ID who created this record (no FK constraint)'),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True, comment='User ID who last updated this record (no FK constraint)'),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), nullable=False, comment='User who owns this chat session'),
        sa.Column('workspace_id', postgresql.UUID(as_uuid=True), nullable=False, comment='Workspace this chat session belongs to'),
        sa.Column('title', sa.String(length=500), nullable=True, comment='Title of the chat session (auto-generated or user-provided)'),
        sa.Column('context_metadata', sa.JSON(), nullable=True, comment='Additional context and metadata for the session'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        comment='Chat sessions - conversation sessions for users'
    )
    
    # Create indexes for chat_sessions
    op.create_index('ix_chat_sessions_user_id', 'chat_sessions', ['user_id'])
    op.create_index('ix_chat_sessions_workspace_id', 'chat_sessions', ['workspace_id'])
    op.create_index('ix_chat_sessions_created_by', 'chat_sessions', ['created_by'])
    op.create_index('ix_chat_sessions_updated_by', 'chat_sessions', ['updated_by'])
    op.create_index('ix_chat_sessions_user_workspace', 'chat_sessions', ['user_id', 'workspace_id'])
    op.create_index('ix_chat_sessions_created_at', 'chat_sessions', ['created_at'])
    
    # Create chat_messages table
    op.create_table('chat_messages',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True, comment='User ID who created this record (no FK constraint)'),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True, comment='User ID who last updated this record (no FK constraint)'),
        sa.Column('chat_session_id', postgresql.UUID(as_uuid=True), nullable=False, comment='Chat session this message belongs to'),
        sa.Column('role', sa.String(length=20), nullable=False, comment='Role of the message sender (user, assistant, system)'),
        sa.Column('content', sa.Text(), nullable=False, comment='Content of the message'),
        sa.Column('citation_metadata', sa.JSON(), nullable=True, comment='Citations and references for the message (if applicable)'),
        sa.ForeignKeyConstraint(['chat_session_id'], ['chat_sessions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        comment='Chat messages - individual messages within chat sessions'
    )
    
    # Create indexes for chat_messages
    op.create_index('ix_chat_messages_chat_session_id', 'chat_messages', ['chat_session_id'])
    op.create_index('ix_chat_messages_created_by', 'chat_messages', ['created_by'])
    op.create_index('ix_chat_messages_updated_by', 'chat_messages', ['updated_by'])
    op.create_index('ix_chat_messages_session_created', 'chat_messages', ['chat_session_id', 'created_at'])


def downgrade() -> None:
    """Drop chat session management tables."""
    
    # Drop tables in reverse order (messages first due to FK)
    op.drop_index('ix_chat_messages_session_created', table_name='chat_messages')
    op.drop_index('ix_chat_messages_updated_by', table_name='chat_messages')
    op.drop_index('ix_chat_messages_created_by', table_name='chat_messages')
    op.drop_index('ix_chat_messages_chat_session_id', table_name='chat_messages')
    op.drop_table('chat_messages')
    
    op.drop_index('ix_chat_sessions_created_at', table_name='chat_sessions')
    op.drop_index('ix_chat_sessions_user_workspace', table_name='chat_sessions')
    op.drop_index('ix_chat_sessions_updated_by', table_name='chat_sessions')
    op.drop_index('ix_chat_sessions_created_by', table_name='chat_sessions')
    op.drop_index('ix_chat_sessions_workspace_id', table_name='chat_sessions')
    op.drop_index('ix_chat_sessions_user_id', table_name='chat_sessions')
    op.drop_table('chat_sessions')

