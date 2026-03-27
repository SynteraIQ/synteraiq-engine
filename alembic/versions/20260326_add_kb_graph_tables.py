"""Add kb_graph_entities and kb_graph_relations for document knowledge graphs.

Revision ID: 20260326_kb_graph
Revises: 20260325_ba_partial_uq
Create Date: 2026-03-26
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB


revision: str = "20260326_kb_graph"
down_revision: Union[str, None] = "20260325_ba_partial_uq"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "kb_graph_entities",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("workspace_id", UUID(as_uuid=True), nullable=True),
        sa.Column("account_id", UUID(as_uuid=True), nullable=True),
        sa.Column("knowledge_item_id", UUID(as_uuid=True), nullable=False),
        sa.Column("canonical_key", sa.String(512), nullable=True),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("entity_type", sa.String(120), nullable=False),
        sa.Column("properties", JSONB, nullable=True),
        sa.Column("source_chunk_id", UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["knowledge_item_id"], ["kb_items.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_chunk_id"], ["kb_chunks.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_kb_graph_entities_workspace_id", "kb_graph_entities", ["workspace_id"])
    op.create_index("ix_kb_graph_entities_account_id", "kb_graph_entities", ["account_id"])
    op.create_index(
        "ix_kb_graph_entities_knowledge_item_id",
        "kb_graph_entities",
        ["knowledge_item_id"],
    )
    op.create_index("ix_kb_graph_entities_canonical_key", "kb_graph_entities", ["canonical_key"])
    op.create_index("ix_kb_graph_entities_entity_type", "kb_graph_entities", ["entity_type"])
    op.create_index(
        "ix_kb_graph_entities_source_chunk_id",
        "kb_graph_entities",
        ["source_chunk_id"],
    )
    op.create_index(
        "ix_kb_graph_entities_item_type",
        "kb_graph_entities",
        ["knowledge_item_id", "entity_type"],
    )

    op.create_table(
        "kb_graph_relations",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("workspace_id", UUID(as_uuid=True), nullable=True),
        sa.Column("account_id", UUID(as_uuid=True), nullable=True),
        sa.Column("knowledge_item_id", UUID(as_uuid=True), nullable=False),
        sa.Column("subject_entity_id", UUID(as_uuid=True), nullable=False),
        sa.Column("object_entity_id", UUID(as_uuid=True), nullable=False),
        sa.Column("predicate", sa.String(255), nullable=False),
        sa.Column("provenance", JSONB, nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["knowledge_item_id"], ["kb_items.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["subject_entity_id"],
            ["kb_graph_entities.id"],
            ondelete="CASCADE",
            name="fk_kb_graph_relations_subject_kb_graph_entities",
        ),
        sa.ForeignKeyConstraint(
            ["object_entity_id"],
            ["kb_graph_entities.id"],
            ondelete="CASCADE",
            name="fk_kb_graph_relations_object_kb_graph_entities",
        ),
    )
    op.create_index("ix_kb_graph_relations_workspace_id", "kb_graph_relations", ["workspace_id"])
    op.create_index("ix_kb_graph_relations_account_id", "kb_graph_relations", ["account_id"])
    op.create_index(
        "ix_kb_graph_relations_knowledge_item_id",
        "kb_graph_relations",
        ["knowledge_item_id"],
    )
    op.create_index(
        "ix_kb_graph_relations_subject_entity_id",
        "kb_graph_relations",
        ["subject_entity_id"],
    )
    op.create_index(
        "ix_kb_graph_relations_object_entity_id",
        "kb_graph_relations",
        ["object_entity_id"],
    )


def downgrade() -> None:
    op.drop_table("kb_graph_relations")
    op.drop_table("kb_graph_entities")
