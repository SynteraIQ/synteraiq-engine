"""
Chunk entity for storing text chunks with embeddings and metadata.
"""

import uuid
from typing import Optional, Dict, Any, List
from sqlalchemy import (
    Column, String, Text, Integer, ForeignKey, Index, 
    JSON, ARRAY, Float
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import MinimalEntity


class Chunk(MinimalEntity):
    """
    Text chunks with embeddings and metadata for retrieval.
    
    Each chunk represents a semantic unit of text from a knowledge item.
    """
    __tablename__ = "kb_chunks"

    # Reference to knowledge item
    knowledge_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("kb_items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Knowledge item this chunk belongs to"
    )
    
    # Chunk ordering and content
    chunk_index: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Order of this chunk within the knowledge item"
    )
    text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="The actual text content of this chunk"
    )
    tokens: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="Number of tokens in this chunk"
    )
    
    # Location information
    page: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        index=True,
        comment="Page number this chunk appears on"
    )
    section: Mapped[Optional[str]] = mapped_column(
        String(200),
        nullable=True,
        comment="Section or heading this chunk belongs to"
    )
    
    # Embedding information
    embedding_vector: Mapped[Optional[List[float]]] = mapped_column(
        ARRAY(Float),
        nullable=True,
        comment="Vector embedding for semantic search"
    )
    embedding_dim: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="Dimension of the embedding vector"
    )
    
    # Reranking features
    rerank_features: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON,
        nullable=True,
        comment="Features for reranking (BM25 score, etc.)"
    )
    
    # Rich metadata
    chunk_metadata: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON,
        nullable=True,
        comment="Chunk-specific metadata (strategy, headings, tables, figures, sop_refs)"
    )
    
    # Relationships
    knowledge_item = relationship(
        "KnowledgeItem",
        back_populates="chunks"
    )
    citations = relationship(
        "Citation",
        back_populates="chunk",
        cascade="all, delete-orphan"
    )
    
    # Indexes for performance
    __table_args__ = (
        Index("ix_kb_chunks_knowledge_item_index", "knowledge_item_id", "chunk_index"),
        Index("ix_kb_chunks_page", "page"),
        Index("ix_kb_chunks_section", "section"),
        Index("ix_kb_chunks_embedding_dim", "embedding_dim"),
    )

    def __repr__(self) -> str:
        return f"<Chunk(id={self.id}, item_id={self.knowledge_item_id}, index={self.chunk_index})>"

    @property
    def has_embedding(self) -> bool:
        """Check if this chunk has an embedding vector."""
        return self.embedding_vector is not None and len(self.embedding_vector) > 0

    @property
    def text_preview(self) -> str:
        """Get a preview of the chunk text."""
        if len(self.text) <= 100:
            return self.text
        return self.text[:97] + "..."

    def get_metadata(self, key: str, default: Any = None) -> Any:
        """Get a specific metadata value."""
        if self.chunk_metadata is None:
            return default
        return self.chunk_metadata.get(key, default)

    def set_metadata(self, key: str, value: Any) -> None:
        """Set a specific metadata value."""
        if self.chunk_metadata is None:
            self.chunk_metadata = {}
        self.chunk_metadata[key] = value

    def get_rerank_feature(self, key: str, default: Any = None) -> Any:
        """Get a specific rerank feature value."""
        if self.rerank_features is None:
            return default
        return self.rerank_features.get(key, default)

    def set_rerank_feature(self, key: str, value: Any) -> None:
        """Set a specific rerank feature value."""
        if self.rerank_features is None:
            self.rerank_features = {}
        self.rerank_features[key] = value
