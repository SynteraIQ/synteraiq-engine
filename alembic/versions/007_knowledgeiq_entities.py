"""007_knowledgeiq_entities

Revision ID: 007_knowledgeiq_entities
Revises: fee16c338fec
Create Date: 2025-01-27 12:00:00.000000

KnowledgeIQ entities for document management, chunking, and retrieval:
- KnowledgeItem: Type-agnostic root for all knowledge items
- ContentBlob: Different versions of content (raw, parsed, normalized)
- Chunk: Text chunks with embeddings and metadata
- Citation: Source references and anchors
- Review: SME approvals and quality control
- Telemetry: Query performance and user feedback tracking

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '007_knowledgeiq_entities'
down_revision: Union[str, None] = 'fee16c338fec'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create KnowledgeIQ tables."""
    
    # Create kb_items table
    op.create_table('kb_items',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True, comment='User ID who created this record (no FK constraint)'),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True, comment='User ID who last updated this record (no FK constraint)'),
        sa.Column('workspace_id', postgresql.UUID(as_uuid=True), nullable=False, comment='Workspace this knowledge item belongs to'),
        sa.Column('type', sa.String(length=50), nullable=False, default='document', comment='Type of knowledge item (document, faq, procedure, etc.)'),
        sa.Column('status', sa.String(length=20), nullable=False, default='draft', comment='Current status in lifecycle'),
        sa.Column('title', sa.String(length=500), nullable=False, comment='Title of the knowledge item'),
        sa.Column('summary', sa.Text(), nullable=True, comment='Brief summary/description'),
        sa.Column('source', sa.String(length=20), nullable=False, default='manual_upload', comment='How this item was created'),
        sa.Column('source_uri', sa.String(length=1000), nullable=True, comment='Original source URI/location'),
        sa.Column('file_hash', sa.String(length=64), nullable=True, comment='SHA-256 hash of original file'),
        sa.Column('owner_id', postgresql.UUID(as_uuid=True), nullable=False, comment='User who owns this knowledge item'),
        sa.Column('visibility', sa.String(length=20), nullable=False, default='private', comment='Visibility level'),
        sa.Column('acl', sa.JSON(), nullable=True, comment='Access control list (permissions)'),
        sa.Column('version', sa.Integer(), nullable=False, default=1, comment='Version number'),
        sa.Column('previous_id', postgresql.UUID(as_uuid=True), nullable=True, comment='Previous version of this item'),
        sa.Column('effective_date', sa.DateTime(timezone=True), nullable=True, comment='When this version becomes effective'),
        sa.Column('revision_no', sa.String(length=20), nullable=True, comment='Human-readable revision number'),
        sa.Column('origin_id', postgresql.UUID(as_uuid=True), nullable=True, comment='Canonical/original item this derives from'),
        sa.Column('derived_from', postgresql.ARRAY(postgresql.UUID(as_uuid=True)), nullable=True, comment='List of items this was derived from (splits/extracts)'),
        sa.Column('tags', postgresql.ARRAY(sa.String(length=100)), nullable=True, comment='Tags for categorization and search'),
        sa.Column('attributes', sa.JSON(), nullable=True, comment='Type-specific attributes (document_type, sop_no, etc.)'),
        sa.Column('faqs', postgresql.ARRAY(sa.Text()), nullable=True, comment='Generated or manually added FAQs for this document'),
        sa.Column('published_at', sa.DateTime(timezone=True), nullable=True, comment='When this item was published'),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True, comment='Soft delete timestamp'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        comment='Knowledge items - type-agnostic root for all knowledge'
    )
    
    # Create indexes for kb_items
    op.create_index('ix_kb_items_workspace_id', 'kb_items', ['workspace_id'])
    op.create_index('ix_kb_items_status', 'kb_items', ['status'])
    op.create_index('ix_kb_items_file_hash', 'kb_items', ['file_hash'])
    op.create_index('ix_kb_items_owner_id', 'kb_items', ['owner_id'])
    op.create_index('ix_kb_items_visibility', 'kb_items', ['visibility'])
    op.create_index('ix_kb_items_origin_id', 'kb_items', ['origin_id'])
    op.create_index('ix_kb_items_published_at', 'kb_items', ['published_at'])
    op.create_index('ix_kb_items_deleted_at', 'kb_items', ['deleted_at'])
    op.create_index('ix_kb_items_workspace_status', 'kb_items', ['workspace_id', 'status'])
    op.create_index('ix_kb_items_workspace_type', 'kb_items', ['workspace_id', 'type'])
    op.create_index('ix_kb_items_owner_visibility', 'kb_items', ['owner_id', 'visibility'])
    
    # Create kb_blobs table
    op.create_table('kb_blobs',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('knowledge_item_id', postgresql.UUID(as_uuid=True), nullable=False, comment='Knowledge item this blob belongs to'),
        sa.Column('kind', sa.String(length=20), nullable=False, default='raw', comment='Type of content (raw, parsed, normalized)'),
        sa.Column('mime_type', sa.String(length=100), nullable=True, comment='MIME type of the content'),
        sa.Column('bytes_size', sa.Integer(), nullable=True, comment='Size of the content in bytes'),
        sa.Column('checksum', sa.String(length=64), nullable=True, comment='SHA-256 checksum of the content'),
        sa.Column('storage_url', sa.String(length=1000), nullable=True, comment='S3 URL or storage location'),
        sa.Column('inline_text', sa.Text(), nullable=True, comment='Inline text content for small text blobs'),
        sa.ForeignKeyConstraint(['knowledge_item_id'], ['kb_items.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        comment='Content blobs - different versions of content'
    )
    
    # Create indexes for kb_blobs
    op.create_index('ix_kb_blobs_knowledge_item_id', 'kb_blobs', ['knowledge_item_id'])
    op.create_index('ix_kb_blobs_kind', 'kb_blobs', ['kind'])
    op.create_index('ix_kb_blobs_checksum', 'kb_blobs', ['checksum'])
    op.create_index('ix_kb_blobs_knowledge_item_kind', 'kb_blobs', ['knowledge_item_id', 'kind'])
    
    # Create kb_chunks table
    op.create_table('kb_chunks',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('knowledge_item_id', postgresql.UUID(as_uuid=True), nullable=False, comment='Knowledge item this chunk belongs to'),
        sa.Column('chunk_index', sa.Integer(), nullable=False, comment='Order of this chunk within the knowledge item'),
        sa.Column('text', sa.Text(), nullable=False, comment='The actual text content of this chunk'),
        sa.Column('tokens', sa.Integer(), nullable=True, comment='Number of tokens in this chunk'),
        sa.Column('page', sa.Integer(), nullable=True, comment='Page number this chunk appears on'),
        sa.Column('section', sa.String(length=200), nullable=True, comment='Section or heading this chunk belongs to'),
        sa.Column('embedding_vector', postgresql.ARRAY(sa.Float()), nullable=True, comment='Vector embedding for semantic search'),
        sa.Column('embedding_dim', sa.Integer(), nullable=True, comment='Dimension of the embedding vector'),
        sa.Column('rerank_features', sa.JSON(), nullable=True, comment='Features for reranking (BM25 score, etc.)'),
        sa.Column('chunk_metadata', sa.JSON(), nullable=True, comment='Chunk-specific metadata (strategy, headings, tables, figures, sop_refs)'),
        sa.ForeignKeyConstraint(['knowledge_item_id'], ['kb_items.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        comment='Text chunks with embeddings and metadata'
    )
    
    # Create indexes for kb_chunks
    op.create_index('ix_kb_chunks_knowledge_item_id', 'kb_chunks', ['knowledge_item_id'])
    op.create_index('ix_kb_chunks_page', 'kb_chunks', ['page'])
    op.create_index('ix_kb_chunks_section', 'kb_chunks', ['section'])
    op.create_index('ix_kb_chunks_embedding_dim', 'kb_chunks', ['embedding_dim'])
    op.create_index('ix_kb_chunks_knowledge_item_index', 'kb_chunks', ['knowledge_item_id', 'chunk_index'])
    
    # Create kb_citations table
    op.create_table('kb_citations',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('chunk_id', postgresql.UUID(as_uuid=True), nullable=False, comment='Chunk this citation references'),
        sa.Column('anchor', sa.JSON(), nullable=True, comment='Span offsets and anchor information for UI grounding'),
        sa.Column('page', sa.Integer(), nullable=True, comment='Page number for this citation'),
        sa.Column('note', sa.Text(), nullable=True, comment='Additional notes or context for this citation'),
        sa.ForeignKeyConstraint(['chunk_id'], ['kb_chunks.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        comment='Citations for tracking source references and anchors'
    )
    
    # Create indexes for kb_citations
    op.create_index('ix_kb_citations_chunk_id', 'kb_citations', ['chunk_id'])
    op.create_index('ix_kb_citations_page', 'kb_citations', ['page'])
    
    # Create kb_reviews table
    op.create_table('kb_reviews',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('knowledge_item_id', postgresql.UUID(as_uuid=True), nullable=False, comment='Knowledge item being reviewed'),
        sa.Column('reviewer_id', postgresql.UUID(as_uuid=True), nullable=False, comment='User ID of the reviewer (no FK constraint)'),
        sa.Column('decision', sa.String(length=20), nullable=True, comment='Review decision (approve, reject, request_changes, needs_more_info)'),
        sa.Column('status', sa.String(length=20), nullable=False, default='pending', comment='Current status of the review'),
        sa.Column('scores', sa.JSON(), nullable=True, comment='Review scores (accuracy, completeness, clarity, etc.)'),
        sa.Column('comments', sa.Text(), nullable=True, comment='Review comments and feedback'),
        sa.ForeignKeyConstraint(['knowledge_item_id'], ['kb_items.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        comment='Review entity for SME approvals and quality control'
    )
    
    # Create indexes for kb_reviews
    op.create_index('ix_kb_reviews_knowledge_item_id', 'kb_reviews', ['knowledge_item_id'])
    op.create_index('ix_kb_reviews_reviewer_id', 'kb_reviews', ['reviewer_id'])
    op.create_index('ix_kb_reviews_decision', 'kb_reviews', ['decision'])
    op.create_index('ix_kb_reviews_status', 'kb_reviews', ['status'])
    op.create_index('ix_kb_reviews_knowledge_item_status', 'kb_reviews', ['knowledge_item_id', 'status'])
    op.create_index('ix_kb_reviews_reviewer_status', 'kb_reviews', ['reviewer_id', 'status'])
    
    # Create kb_queries table (telemetry)
    op.create_table('kb_queries',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('query_id', postgresql.UUID(as_uuid=True), nullable=False, comment='Unique identifier for this query session'),
        sa.Column('retrieved_chunk_ids', postgresql.ARRAY(postgresql.UUID(as_uuid=True)), nullable=True, comment='List of chunk IDs that were retrieved for this query'),
        sa.Column('confidence', sa.Float(), nullable=True, comment='Confidence score of the query results'),
        sa.Column('retrieval_time_ms', sa.Integer(), nullable=True, comment='Time taken for retrieval in milliseconds'),
        sa.Column('generation_time_ms', sa.Integer(), nullable=True, comment='Time taken for answer generation in milliseconds'),
        sa.Column('user_rating', sa.String(length=20), nullable=True, comment='User rating of the query results'),
        sa.Column('feedback', sa.Text(), nullable=True, comment='Additional user feedback'),
        sa.Column('query_text', sa.Text(), nullable=True, comment='The original query text'),
        sa.Column('query_context', sa.JSON(), nullable=True, comment='Additional context about the query (scope, filters, etc.)'),
        sa.Column('result_metadata', sa.JSON(), nullable=True, comment='Metadata about the query results (token count, cost, etc.)'),
        sa.PrimaryKeyConstraint('id'),
        comment='Telemetry for tracking query performance and user feedback'
    )
    
    # Create indexes for kb_queries
    op.create_index('ix_kb_queries_query_id', 'kb_queries', ['query_id'])
    op.create_index('ix_kb_queries_user_rating', 'kb_queries', ['user_rating'])
    op.create_index('ix_kb_queries_created_at', 'kb_queries', ['created_at'])


def downgrade() -> None:
    """Drop KnowledgeIQ tables."""
    
    # Drop tables in reverse order (respecting foreign key constraints)
    op.drop_table('kb_queries')
    op.drop_table('kb_reviews')
    op.drop_table('kb_citations')
    op.drop_table('kb_chunks')
    op.drop_table('kb_blobs')
    op.drop_table('kb_items')
