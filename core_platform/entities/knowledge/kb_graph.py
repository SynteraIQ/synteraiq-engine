"""
Knowledge graph entities and relations extracted from documents (Postgres-backed).
Stable UUIDs support a future Neo4j MERGE migration.
"""

import uuid
from typing import Any, Dict, Optional

from sqlalchemy import ForeignKey, Index, String, Text, Float
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import MinimalEntity


class KbGraphEntity(MinimalEntity):
    """Extracted entity node scoped to a knowledge item and workspace/account."""

    __tablename__ = "kb_graph_entities"

    workspace_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    account_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    knowledge_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("kb_items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    canonical_key: Mapped[Optional[str]] = mapped_column(
        String(512),
        nullable=True,
        index=True,
        comment="Optional dedup key within document or workspace",
    )
    label: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="Human-readable entity label",
    )
    entity_type: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
        index=True,
        comment="Entity type e.g. PERSON, ORG, POLICY, PROCESS",
    )
    properties: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=True,
    )
    source_chunk_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("kb_chunks.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    knowledge_item = relationship("KnowledgeItem", back_populates="graph_entities")
    source_chunk = relationship("Chunk", foreign_keys=[source_chunk_id])
    outgoing_relations = relationship(
        "KbGraphRelation",
        foreign_keys="KbGraphRelation.subject_entity_id",
        back_populates="subject_entity",
    )
    incoming_relations = relationship(
        "KbGraphRelation",
        foreign_keys="KbGraphRelation.object_entity_id",
        back_populates="object_entity",
    )

    __table_args__ = (
        Index("ix_kb_graph_entities_item_type", "knowledge_item_id", "entity_type"),
    )


class KbGraphRelation(MinimalEntity):
    """Directed relation between two extracted entities."""

    __tablename__ = "kb_graph_relations"

    workspace_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    account_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    knowledge_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("kb_items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    subject_entity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "kb_graph_entities.id",
            ondelete="CASCADE",
            name="fk_kb_graph_relations_subject_kb_graph_entities",
        ),
        nullable=False,
        index=True,
    )
    object_entity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "kb_graph_entities.id",
            ondelete="CASCADE",
            name="fk_kb_graph_relations_object_kb_graph_entities",
        ),
        nullable=False,
        index=True,
    )
    predicate: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="Relation type e.g. APPROVES, LOCATED_IN, REQUIRES",
    )
    provenance: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=True,
        comment="chunk ids, page, confidence, etc.",
    )
    confidence: Mapped[Optional[float]] = mapped_column(
        Float,
        nullable=True,
    )

    knowledge_item = relationship("KnowledgeItem", back_populates="graph_relations")
    subject_entity = relationship(
        "KbGraphEntity",
        foreign_keys=[subject_entity_id],
        back_populates="outgoing_relations",
    )
    object_entity = relationship(
        "KbGraphEntity",
        foreign_keys=[object_entity_id],
        back_populates="incoming_relations",
    )

    __table_args__ = (
        Index("ix_kb_graph_relations_subject", "subject_entity_id"),
        Index("ix_kb_graph_relations_object", "object_entity_id"),
    )
