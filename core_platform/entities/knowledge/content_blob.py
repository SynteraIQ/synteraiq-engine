"""
ContentBlob entity for storing different versions of content.
"""

import uuid
from typing import Optional
from sqlalchemy import Column, String, Text, Integer, ForeignKey, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import MinimalEntity
from ..enums import ContentBlobKind


class ContentBlob(MinimalEntity):
    """
    Stores different versions of content for a knowledge item.
    
    Multiple blobs per item allow keeping: original file, parsed text, cleaned text.
    """
    __tablename__ = "kb_blobs"

    # Reference to knowledge item
    knowledge_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("kb_items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Knowledge item this blob belongs to"
    )
    
    # Blob type and metadata
    kind: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=ContentBlobKind.RAW.value,
        index=True,
        comment="Type of content (raw, parsed, normalized)"
    )
    mime_type: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="MIME type of the content"
    )
    bytes_size: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="Size of the content in bytes"
    )
    checksum: Mapped[Optional[str]] = mapped_column(
        String(64),
        nullable=True,
        index=True,
        comment="SHA-256 checksum of the content"
    )
    
    # Storage information
    storage_url: Mapped[Optional[str]] = mapped_column(
        String(1000),
        nullable=True,
        comment="S3 URL or storage location"
    )
    inline_text: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Inline text content for small text blobs"
    )
    
    # Relationships
    knowledge_item = relationship(
        "KnowledgeItem",
        back_populates="content_blobs"
    )
    
    # Indexes for performance
    __table_args__ = (
        Index("ix_kb_blobs_knowledge_item_kind", "knowledge_item_id", "kind"),
        Index("ix_kb_blobs_checksum", "checksum"),
    )

    def __repr__(self) -> str:
        return f"<ContentBlob(id={self.id}, kind={self.kind}, size={self.bytes_size})>"

    @property
    def size_bytes(self) -> int:
        """Byte size for parser limits; mirrors legacy name (column is `bytes_size`)."""
        return self.get_content_size()

    @size_bytes.setter
    def size_bytes(self, value: Optional[int]) -> None:
        self.bytes_size = value

    @property
    def content_type(self) -> Optional[str]:
        """MIME type alias for parsers (column is `mime_type`)."""
        return self.mime_type

    @content_type.setter
    def content_type(self, value: Optional[str]) -> None:
        self.mime_type = value

    @property
    def is_inline(self) -> bool:
        """Check if this blob stores content inline."""
        return self.inline_text is not None

    @property
    def is_stored_externally(self) -> bool:
        """Check if this blob is stored externally (S3, etc.)."""
        return self.storage_url is not None

    def get_content_size(self) -> int:
        """Get the content size, either from bytes_size or inline text length."""
        if self.bytes_size is not None:
            return self.bytes_size
        if self.inline_text is not None:
            return len(self.inline_text.encode('utf-8'))
        return 0
