"""Add instructions to proposals and create attachments table

Revision ID: 1cb7b4494928
Revises: 5fb7991d9838
Create Date: 2025-08-18 13:07:46.474696

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '1cb7b4494928'
down_revision: Union[str, None] = '5fb7991d9838'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create capex_attachments table
    op.create_table('capex_attachments',
        sa.Column('proposal_id', sa.UUID(), nullable=False, comment='Parent proposal ID'),
        sa.Column('file_name', sa.String(length=255), nullable=False, comment='Original file name'),
        sa.Column('file_extension', sa.String(length=10), nullable=False, comment='File extension (pdf, xlsx, etc.)'),
        sa.Column('mime_type', sa.String(length=100), nullable=False, comment='MIME type of the file'),
        sa.Column('file_size', sa.Integer(), nullable=False, comment='File size in bytes'),
        sa.Column('storage_path', sa.String(length=500), nullable=True, comment='Path/key in storage backend'),
        sa.Column('storage_bucket', sa.String(length=100), nullable=True, comment='Storage bucket/container name'),
        sa.Column('checksum', sa.String(length=64), nullable=True, comment='File checksum for integrity'),
        sa.Column('attachment_type', sa.String(length=50), nullable=False, comment='Type of attachment'),
        sa.Column('description', sa.Text(), nullable=True, comment='Description of the attachment'),
        sa.Column('status', sa.String(length=20), nullable=False, comment='Current status of attachment'),
        sa.Column('is_public', sa.Boolean(), nullable=False, comment='Whether attachment is publicly accessible'),
        sa.Column('virus_scanned', sa.Boolean(), nullable=False, comment='Whether file has been virus scanned'),
        sa.Column('virus_scan_result', sa.String(length=50), nullable=True, comment='Result of virus scan'),
        sa.Column('uploaded_by', sa.UUID(), nullable=True, comment='User who uploaded the file'),
        sa.Column('uploaded_at', sa.DateTime(), nullable=False, comment='Upload timestamp'),
        sa.Column('download_count', sa.Integer(), nullable=False, comment='Number of times downloaded'),
        sa.Column('last_accessed_at', sa.DateTime(), nullable=True, comment='Last access timestamp'),
        sa.Column('expires_at', sa.DateTime(), nullable=True, comment='Expiration time for temporary files'),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.UUID(), nullable=True, comment='User ID who created this record (no FK constraint)'),
        sa.Column('updated_by', sa.UUID(), nullable=True, comment='User ID who updated this record (no FK constraint)'),
        sa.Column('account_id', sa.UUID(), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('deleted_by', sa.UUID(), nullable=True, comment='User ID who deleted this record (no FK constraint)'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ),
        sa.ForeignKeyConstraint(['proposal_id'], ['capex_proposals.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['uploaded_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    
    # Create indexes for capex_attachments
    op.create_index(op.f('ix_capex_attachments_account_id'), 'capex_attachments', ['account_id'], unique=False)
    op.create_index(op.f('ix_capex_attachments_created_by'), 'capex_attachments', ['created_by'], unique=False)
    op.create_index(op.f('ix_capex_attachments_deleted_at'), 'capex_attachments', ['deleted_at'], unique=False)
    op.create_index('ix_capex_attachments_proposal', 'capex_attachments', ['proposal_id'], unique=False)
    op.create_index('ix_capex_attachments_status', 'capex_attachments', ['status'], unique=False)
    op.create_index('ix_capex_attachments_type', 'capex_attachments', ['attachment_type'], unique=False)
    op.create_index(op.f('ix_capex_attachments_updated_by'), 'capex_attachments', ['updated_by'], unique=False)
    
    # Add instructions column to capex_proposals
    op.add_column('capex_proposals', sa.Column('instructions', sa.Text(), nullable=True, comment='Implementation instructions and notes for approval'))


def downgrade() -> None:
    # Remove instructions column from capex_proposals
    op.drop_column('capex_proposals', 'instructions')
    
    # Drop indexes for capex_attachments
    op.drop_index(op.f('ix_capex_attachments_updated_by'), table_name='capex_attachments')
    op.drop_index('ix_capex_attachments_type', table_name='capex_attachments')
    op.drop_index('ix_capex_attachments_status', table_name='capex_attachments')
    op.drop_index('ix_capex_attachments_proposal', table_name='capex_attachments')
    op.drop_index(op.f('ix_capex_attachments_deleted_at'), table_name='capex_attachments')
    op.drop_index(op.f('ix_capex_attachments_created_by'), table_name='capex_attachments')
    op.drop_index(op.f('ix_capex_attachments_account_id'), table_name='capex_attachments')
    
    # Drop capex_attachments table
    op.drop_table('capex_attachments')