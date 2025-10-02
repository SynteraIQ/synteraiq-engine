"""
Citation entity for tracking source references and anchors.
"""

import uuid
from typing import Optional, Dict, Any
from sqlalchemy import Column, String, Text, Integer, ForeignKey, Index, JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import MinimalEntity


class Citation(MinimalEntity):
    """
    Citations for tracking source references and anchors.
    
    Future-friendly for inline grounding in UI with span offsets.
    """
    __tablename__ = "kb_citations"

    # Reference to chunk
    chunk_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("kb_chunks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Chunk this citation references"
    )
    
    # Anchor information
    anchor: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON,
        nullable=True,
        comment="Span offsets and anchor information for UI grounding"
    )
    page: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        index=True,
        comment="Page number for this citation"
    )
    note: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Additional notes or context for this citation"
    )
    
    # Relationships
    chunk = relationship(
        "Chunk",
        back_populates="citations"
    )
    
    # Indexes for performance
    __table_args__ = (
        Index("ix_kb_citations_chunk_id", "chunk_id"),
        Index("ix_kb_citations_page", "page"),
    )

    def __repr__(self) -> str:
        return f"<Citation(id={self.id}, chunk_id={self.chunk_id}, page={self.page})>"

    def get_anchor_start(self) -> Optional[int]:
        """Get the start offset of the anchor span."""
        if self.anchor and "start" in self.anchor:
            return self.anchor["start"]
        return None

    def get_anchor_end(self) -> Optional[int]:
        """Get the end offset of the anchor span."""
        if self.anchor and "end" in self.anchor:
            return self.anchor["end"]
        return None

    def set_anchor_span(self, start: int, end: int) -> None:
        """Set the anchor span offsets."""
        if self.anchor is None:
            self.anchor = {}
        self.anchor["start"] = start
        self.anchor["end"] = end

    def get_anchor_text(self) -> Optional[str]:
        """Get the anchor text if available."""
        if self.anchor and "text" in self.anchor:
            return self.anchor["text"]
        return None

    def set_anchor_text(self, text: str) -> None:
        """Set the anchor text."""
        if self.anchor is None:
            self.anchor = {}
        self.anchor["text"] = text
