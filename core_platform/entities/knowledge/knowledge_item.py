"""
KnowledgeItem entity - type-agnostic root for all knowledge items.
"""

import uuid
from datetime import datetime
from typing import Dict, List, Optional, Any
from sqlalchemy import (
    Column, String, Text, DateTime, ForeignKey, Index,
    JSON, ARRAY, Integer, Boolean
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import BaseEntity
from ..enums import (
    KnowledgeItemType, KnowledgeItemStatus, KnowledgeItemSource,
    KnowledgeItemVisibility
)


class KnowledgeItem(BaseEntity):
    """
    Type-agnostic root entity for all knowledge items.

    Supports documents, FAQs, procedures, assets, workflows, images, videos, policies.
    """
    __tablename__ = "kb_items"

    # Core identification
    workspace_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=True,  # Nullable for account-level knowledge items
        index=True,
        comment="Workspace this knowledge item belongs to (nullable for account-level items)"
    )

    # Type and status
    type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default=KnowledgeItemType.DOCUMENT.value,
        comment="Type of knowledge item (document, faq, procedure, etc.)"
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=KnowledgeItemStatus.DRAFT.value,
        index=True,
        comment="Current status in lifecycle"
    )

    # Content metadata
    title: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        comment="Title of the knowledge item"
    )
    summary: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Brief summary/description"
    )

    # Source information
    source: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=KnowledgeItemSource.MANUAL_UPLOAD.value,
        comment="How this item was created"
    )
    source_uri: Mapped[Optional[str]] = mapped_column(
        String(1000),
        nullable=True,
        comment="Original source URI/location"
    )
    file_hash: Mapped[Optional[str]] = mapped_column(
        String(64),
        nullable=True,
        index=True,
        comment="SHA-256 hash of original file"
    )

    # Department association
    department_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Department this document belongs to"
    )

    # Playbook association (optional - knowledge can be playbook-specific or global)
    playbook_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("playbooks.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Optional playbook - None means available to all playbooks"
    )

    # RBACIQ fields
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
        index=True,
        comment="User who owns this knowledge item"
    )
    visibility: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=KnowledgeItemVisibility.PRIVATE.value,
        index=True,
        comment="Visibility level"
    )
    acl: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON,
        nullable=True,
        comment="Access control list (permissions)"
    )

    # Versioning
    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        comment="Version number"
    )
    previous_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
        comment="Previous version of this item"
    )
    effective_date: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="When this version becomes effective"
    )
    revision_no: Mapped[Optional[str]] = mapped_column(
        String(20),
        nullable=True,
        comment="Human-readable revision number"
    )

    # Lineage
    origin_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
        index=True,
        comment="Canonical/original item this derives from"
    )
    derived_from: Mapped[Optional[List[uuid.UUID]]] = mapped_column(
        ARRAY(UUID(as_uuid=True)),
        nullable=True,
        comment="List of items this was derived from (splits/extracts)"
    )

    # Flexible metadata
    tags: Mapped[Optional[List[str]]] = mapped_column(
        ARRAY(String(100)),
        nullable=True,
        comment="Tags for categorization and search"
    )
    topics: Mapped[Optional[List[str]]] = mapped_column(
        ARRAY(String(100)),
        nullable=True,
        comment="Topics for content classification and organization"
    )
    attributes: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON,
        nullable=True,
        comment="Type-specific attributes (document_type, sop_no, etc.)"
    )

    # FAQ content
    faqs: Mapped[Optional[List[str]]] = mapped_column(
        ARRAY(Text),
        nullable=True,
        comment="Generated or manually added FAQs for this document"
    )

    # Publication tracking
    published_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="When this item was published"
    )
    deleted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Soft delete timestamp"
    )

    # Relationships
    department = relationship(
        "Department",
        foreign_keys=[department_id],
        lazy="selectin"
    )
    content_blobs = relationship(
        "ContentBlob",
        back_populates="knowledge_item",
        cascade="all, delete-orphan"
    )
    chunks = relationship(
        "Chunk",
        back_populates="knowledge_item",
        cascade="all, delete-orphan"
    )
    reviews = relationship(
        "Review",
        back_populates="knowledge_item",
        cascade="all, delete-orphan"
    )
    graph_entities = relationship(
        "KbGraphEntity",
        back_populates="knowledge_item",
        cascade="all, delete-orphan",
    )
    graph_relations = relationship(
        "KbGraphRelation",
        back_populates="knowledge_item",
        cascade="all, delete-orphan",
    )

    # Indexes for performance
    __table_args__ = (
        Index("ix_kb_items_workspace_status", "workspace_id", "status"),
        Index("ix_kb_items_workspace_type", "workspace_id", "type"),
        Index("ix_kb_items_owner_visibility", "owner_id", "visibility"),
        Index("ix_kb_items_origin_id", "origin_id"),
        Index("ix_kb_items_published_at", "published_at"),
        Index("ix_kb_items_deleted_at", "deleted_at"),
    )

    def __repr__(self) -> str:
        return f"<KnowledgeItem(id={self.id}, type={self.type}, title='{self.title[:50]}...')>"

    @property
    def is_published(self) -> bool:
        """Check if this knowledge item is published."""
        return self.status == KnowledgeItemStatus.PUBLISHED.value and self.published_at is not None

    @property
    def is_deleted(self) -> bool:
        """Check if this knowledge item is soft deleted."""
        return self.deleted_at is not None

    def get_attribute(self, key: str, default: Any = None) -> Any:
        """Get a specific attribute value."""
        if self.attributes is None:
            return default
        return self.attributes.get(key, default)

    def set_attribute(self, key: str, value: Any) -> None:
        """Set a specific attribute value."""
        if self.attributes is None:
            self.attributes = {}
        self.attributes[key] = value

    def add_tag(self, tag: str) -> None:
        """Add a tag to this knowledge item."""
        if self.tags is None:
            self.tags = []
        # Check for case-insensitive duplicates
        if not any(existing_tag.lower() == tag.lower() for existing_tag in self.tags):
            self.tags.append(tag)

    def remove_tag(self, tag: str) -> None:
        """Remove a tag from this knowledge item."""
        if self.tags and tag in self.tags:
            self.tags.remove(tag)

    def add_topic(self, topic: str) -> None:
        """Add a topic to this knowledge item."""
        if self.topics is None:
            self.topics = []
        # Check for case-insensitive duplicates
        if not any(existing_topic.lower() == topic.lower() for existing_topic in self.topics):
            self.topics.append(topic)

    def remove_topic(self, topic: str) -> None:
        """Remove a topic from this knowledge item."""
        if self.topics and topic in self.topics:
            self.topics.remove(topic)
