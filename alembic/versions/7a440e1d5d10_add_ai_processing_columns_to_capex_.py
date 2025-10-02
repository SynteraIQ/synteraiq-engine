"""add_ai_processing_columns_to_capex_attachments

Revision ID: 7a440e1d5d10
Revises: fee16c338fec
Create Date: 2025-08-28 13:05:25.461714

Add AI processing columns to capex_attachments table:
- file_path: File path in storage system
- checksum: SHA-256 hash for file integrity
- extracted_text: Extracted text content for LLM processing
- vector_embeddings: Vector embeddings for semantic search
- ai_summary: AI-generated summary of document content
- ai_metadata: Structured metadata extracted by AI

Also adds appropriate indexes for performance.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '7a440e1d5d10'
down_revision: Union[str, None] = 'fee16c338fec'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add AI processing columns to capex_attachments table"""
    
    # Add new columns
    op.add_column('capex_attachments', sa.Column('file_path', sa.String(length=1000), nullable=True, 
                  comment='File path in storage system (e.g., /data/attachments/2024/12/uuid/filename.pdf)'))
    
    op.add_column('capex_attachments', sa.Column('checksum', sa.String(length=64), nullable=True,
                  comment='SHA-256 hash for file integrity verification'))
    
    op.add_column('capex_attachments', sa.Column('extracted_text', sa.Text(), nullable=True,
                  comment='Extracted text content from the document for LLM processing'))
    
    op.add_column('capex_attachments', sa.Column('vector_embeddings', postgresql.JSONB(), nullable=True,
                  comment='Vector embeddings for semantic search and similarity matching'))
    
    op.add_column('capex_attachments', sa.Column('ai_summary', sa.Text(), nullable=True,
                  comment='AI-generated summary of the document content'))
    
    op.add_column('capex_attachments', sa.Column('ai_metadata', postgresql.JSONB(), nullable=True,
                  comment='Structured metadata extracted by AI (amounts, dates, entities, etc.)'))
    
    # Create indexes for performance
    op.create_index('ix_capex_attachments_file_path', 'capex_attachments', ['file_path'])
    op.create_index('ix_capex_attachments_checksum', 'capex_attachments', ['checksum'])
    
    # Create GIN indexes for full-text search and JSON operations
    op.execute('CREATE INDEX ix_capex_attachments_extracted_text ON capex_attachments USING GIN(to_tsvector(\'english\', extracted_text))')
    op.create_index('ix_capex_attachments_vector_embeddings', 'capex_attachments', ['vector_embeddings'], 
                    postgresql_using='gin')


def downgrade() -> None:
    """Remove AI processing columns from capex_attachments table"""
    
    # Drop indexes first
    op.drop_index('ix_capex_attachments_vector_embeddings', 'capex_attachments')
    op.execute('DROP INDEX IF EXISTS ix_capex_attachments_extracted_text')
    op.drop_index('ix_capex_attachments_checksum', 'capex_attachments')
    op.drop_index('ix_capex_attachments_file_path', 'capex_attachments')
    
    # Drop columns
    op.drop_column('capex_attachments', 'ai_metadata')
    op.drop_column('capex_attachments', 'ai_summary')
    op.drop_column('capex_attachments', 'vector_embeddings')
    op.drop_column('capex_attachments', 'extracted_text')
    op.drop_column('capex_attachments', 'checksum')
    op.drop_column('capex_attachments', 'file_path')
