"""
Telemetry entity for tracking query performance and user feedback.
"""

import uuid
from typing import Optional, Dict, Any, List
from sqlalchemy import Column, String, Text, ForeignKey, Index, JSON, ARRAY, Float, Integer
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from ..base import MinimalEntity
from ..enums import QueryFeedback


class Telemetry(MinimalEntity):
    """
    Telemetry entity for tracking query performance and user feedback.
    
    Stores query results, confidence scores, and user ratings for analytics.
    """
    __tablename__ = "kb_queries"

    # Query identification
    query_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
        index=True,
        comment="Unique identifier for this query session"
    )
    
    # Retrieved chunks
    retrieved_chunk_ids: Mapped[Optional[List[uuid.UUID]]] = mapped_column(
        ARRAY(UUID(as_uuid=True)),
        nullable=True,
        comment="List of chunk IDs that were retrieved for this query"
    )
    
    # Performance metrics
    confidence: Mapped[Optional[float]] = mapped_column(
        Float,
        nullable=True,
        comment="Confidence score of the query results"
    )
    retrieval_time_ms: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="Time taken for retrieval in milliseconds"
    )
    generation_time_ms: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="Time taken for answer generation in milliseconds"
    )
    
    # User feedback
    user_rating: Mapped[Optional[str]] = mapped_column(
        String(20),
        nullable=True,
        index=True,
        comment="User rating of the query results"
    )
    feedback: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Additional user feedback"
    )
    
    # Query metadata
    query_text: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="The original query text"
    )
    query_context: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON,
        nullable=True,
        comment="Additional context about the query (scope, filters, etc.)"
    )
    
    # Result metadata
    result_metadata: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON,
        nullable=True,
        comment="Metadata about the query results (token count, cost, etc.)"
    )
    
    # Indexes for performance
    __table_args__ = (
        Index("ix_kb_queries_query_id", "query_id"),
        Index("ix_kb_queries_user_rating", "user_rating"),
        Index("ix_kb_queries_created_at", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<Telemetry(id={self.id}, query_id={self.query_id}, rating={self.user_rating})>"

    @property
    def is_helpful(self) -> bool:
        """Check if the user rated this query as helpful."""
        return self.user_rating == QueryFeedback.HELPFUL.value

    @property
    def is_not_helpful(self) -> bool:
        """Check if the user rated this query as not helpful."""
        return self.user_rating == QueryFeedback.NOT_HELPFUL.value

    @property
    def total_time_ms(self) -> Optional[int]:
        """Get total query time (retrieval + generation)."""
        if self.retrieval_time_ms is not None and self.generation_time_ms is not None:
            return self.retrieval_time_ms + self.generation_time_ms
        return None

    def get_query_context(self, key: str, default: Any = None) -> Any:
        """Get a specific query context value."""
        if self.query_context is None:
            return default
        return self.query_context.get(key, default)

    def set_query_context(self, key: str, value: Any) -> None:
        """Set a specific query context value."""
        if self.query_context is None:
            self.query_context = {}
        self.query_context[key] = value

    def get_result_metadata(self, key: str, default: Any = None) -> Any:
        """Get a specific result metadata value."""
        if self.result_metadata is None:
            return default
        return self.result_metadata.get(key, default)

    def set_result_metadata(self, key: str, value: Any) -> None:
        """Set a specific result metadata value."""
        if self.result_metadata is None:
            self.result_metadata = {}
        self.result_metadata[key] = value

    def add_retrieved_chunk(self, chunk_id: uuid.UUID) -> None:
        """Add a chunk ID to the retrieved chunks list."""
        if self.retrieved_chunk_ids is None:
            self.retrieved_chunk_ids = []
        if chunk_id not in self.retrieved_chunk_ids:
            self.retrieved_chunk_ids.append(chunk_id)
