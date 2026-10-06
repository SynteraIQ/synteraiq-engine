"""Add Family Safety saved places and invitations.

Revision ID: 20261006_family_safety_entities
Revises: 20261005_oauth_identities
Create Date: 2026-10-06
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "20261006_family_safety_entities"
down_revision: Union[str, None] = "20261005_oauth_identities"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "family_saved_places",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("account_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("category", sa.String(length=60), nullable=False),
        sa.Column("address", sa.String(length=300), nullable=True),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("geofence_radius_m", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.CheckConstraint(
            "(latitude IS NULL AND longitude IS NULL) OR "
            "(latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180)",
            name="ck_family_saved_places_valid_coordinates",
        ),
        sa.CheckConstraint(
            "geofence_radius_m IS NULL OR geofence_radius_m > 0",
            name="ck_family_saved_places_positive_radius",
        ),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_family_saved_places_account_id", "family_saved_places", ["account_id"])
    op.create_index("ix_family_saved_places_account_active", "family_saved_places", ["account_id", "is_active"])
    op.create_index("ix_family_saved_places_created_by", "family_saved_places", ["created_by"])
    op.create_index("ix_family_saved_places_updated_by", "family_saved_places", ["updated_by"])

    op.create_table(
        "family_invitations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("account_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("member_name", sa.String(length=100), nullable=False),
        sa.Column("relationship", sa.String(length=60), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("invited_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'accepted', 'revoked', 'expired')",
            name="ck_family_invitations_valid_status",
        ),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["accepted_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["invited_by"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash", name="uq_family_invitations_token_hash"),
    )
    op.create_index("ix_family_invitations_account_id", "family_invitations", ["account_id"])
    op.create_index("ix_family_invitations_account_status", "family_invitations", ["account_id", "status"])
    op.create_index("ix_family_invitations_email", "family_invitations", ["email"])
    op.create_index("ix_family_invitations_created_by", "family_invitations", ["created_by"])
    op.create_index("ix_family_invitations_updated_by", "family_invitations", ["updated_by"])


def downgrade() -> None:
    op.drop_index("ix_family_invitations_updated_by", table_name="family_invitations")
    op.drop_index("ix_family_invitations_created_by", table_name="family_invitations")
    op.drop_index("ix_family_invitations_email", table_name="family_invitations")
    op.drop_index("ix_family_invitations_account_status", table_name="family_invitations")
    op.drop_index("ix_family_invitations_account_id", table_name="family_invitations")
    op.drop_table("family_invitations")
    op.drop_index("ix_family_saved_places_updated_by", table_name="family_saved_places")
    op.drop_index("ix_family_saved_places_created_by", table_name="family_saved_places")
    op.drop_index("ix_family_saved_places_account_active", table_name="family_saved_places")
    op.drop_index("ix_family_saved_places_account_id", table_name="family_saved_places")
    op.drop_table("family_saved_places")
