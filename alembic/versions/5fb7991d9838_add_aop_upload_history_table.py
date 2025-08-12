"""Add AOP upload history table

Revision ID: 5fb7991d9838
Revises: 870c7835e959
Create Date: 2025-08-11 19:17:08.988058

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '5fb7991d9838'
down_revision: Union[str, None] = '870c7835e959'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create the aop_upload_history table
    op.create_table('aop_upload_history',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('deleted_at', sa.DateTime(), nullable=True),
        sa.Column('deleted_by', postgresql.UUID(as_uuid=True), nullable=True),
        
        # Upload metadata
        sa.Column('filename', sa.String(length=255), nullable=False),
        sa.Column('file_size', sa.Integer(), nullable=True),
        sa.Column('file_type', sa.String(length=50), nullable=True),
        
        # Version tracking
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('version_note', sa.Text(), nullable=True),
        
        # Upload results
        sa.Column('status', sa.String(length=50), nullable=False),
        sa.Column('projects_created', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('projects_updated', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('projects_skipped', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('total_rows', sa.Integer(), nullable=False),
        
        # Error tracking
        sa.Column('error_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('errors', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('warnings', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        
        # Processing metrics
        sa.Column('processing_time_ms', sa.Integer(), nullable=True),
        
        # User who performed the upload
        sa.Column('uploaded_by', postgresql.UUID(as_uuid=True), nullable=False),
        
        # Additional metadata
        sa.Column('metadata_json', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ),
        sa.ForeignKeyConstraint(['uploaded_by'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    
    # Create indexes for better query performance
    op.create_index('ix_aop_upload_history_account_id', 'aop_upload_history', ['account_id'], unique=False)
    op.create_index('ix_aop_upload_history_status', 'aop_upload_history', ['status'], unique=False)
    op.create_index('ix_aop_upload_history_uploaded_by', 'aop_upload_history', ['uploaded_by'], unique=False)
    op.create_index('ix_aop_upload_history_created_at', 'aop_upload_history', ['created_at'], unique=False)


def downgrade() -> None:
    # Drop indexes
    op.drop_index('ix_aop_upload_history_created_at', table_name='aop_upload_history')
    op.drop_index('ix_aop_upload_history_uploaded_by', table_name='aop_upload_history')
    op.drop_index('ix_aop_upload_history_status', table_name='aop_upload_history')
    op.drop_index('ix_aop_upload_history_account_id', table_name='aop_upload_history')
    
    # Drop table
    op.drop_table('aop_upload_history')
