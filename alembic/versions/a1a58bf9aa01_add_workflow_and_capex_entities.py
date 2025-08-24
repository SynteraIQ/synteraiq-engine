"""Add workflow and CapEx entities

Revision ID: a1a58bf9aa01
Revises: 6ebcdd225945
Create Date: 2025-08-23 17:33:52.692993

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as psql


# revision identifiers, used by Alembic.
revision: str = 'a1a58bf9aa01'
down_revision: Union[str, None] = '6ebcdd225945'  # Points to seed_bootstrap_account
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # =========================
    # CAPEX PROPOSALS
    # =========================
    op.create_table(
        "capex_proposals",
        sa.Column("id", psql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", psql.UUID(as_uuid=True), nullable=True),
        
        # WorkspaceEntityMixin
        sa.Column("account_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by", psql.UUID(as_uuid=True), nullable=True),
        
        # LockedMixin
        sa.Column("is_locked", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("lock_reason", sa.String(100), nullable=True),
        
        # CapExProposal fields
        sa.Column("proposal_no", sa.String(50), nullable=False),
        sa.Column("category", sa.String(50), nullable=False, server_default="budgeted"),
        sa.Column("aop_project_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("justification", sa.Text(), nullable=True),
        sa.Column("payback_roi", sa.Text(), nullable=True),
        sa.Column("instructions", sa.Text(), nullable=True),
        sa.Column("status", sa.String(50), nullable=False, server_default="draft"),
        sa.Column("submitted_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("submission_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("current_approval_step", sa.Integer(), nullable=True),
        sa.Column("total_approval_steps", sa.Integer(), nullable=True),
        sa.Column("next_approver_role", sa.String(100), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("budget_requested", sa.DECIMAL(15, 2), nullable=False),
        sa.Column("exchange_rate", sa.DECIMAL(10, 6), nullable=False, server_default="1.0"),
        sa.Column("budget_base", sa.DECIMAL(15, 2), nullable=False),
        sa.Column("cost_breakdown", sa.JSON(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("approved_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approval_notes", sa.Text(), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("priority", sa.String(20), nullable=False, server_default="medium"),
        sa.Column("expected_completion_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("vendor_details", sa.JSON(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("workflow_definition_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("workflow_instance_id", sa.String(100), nullable=True),
        sa.Column("workflow_state", sa.JSON(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        
        # Foreign keys with unique names
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], name="fk_capex_proposals_account", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_capex_proposals_workspace", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["submitted_by"], ["users.id"], name="fk_capex_proposals_submitted_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"], name="fk_capex_proposals_approved_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["locked_by"], ["users.id"], name="fk_capex_proposals_locked_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_capex_proposals_created_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], name="fk_capex_proposals_updated_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["deleted_by"], ["users.id"], name="fk_capex_proposals_deleted_by", ondelete="SET NULL"),
    )
    
    # Indexes for capex_proposals
    op.create_index("ix_capex_proposals_account_status", "capex_proposals", ["account_id", "status"])
    op.create_index("ix_capex_proposals_aop_project", "capex_proposals", ["aop_project_id"])
    op.create_index("ix_capex_proposals_submitted_by", "capex_proposals", ["submitted_by"])
    op.create_index("ix_capex_proposals_proposal_no", "capex_proposals", ["proposal_no"])
    op.create_index("ix_capex_proposals_workspace", "capex_proposals", ["workspace_id"])


def downgrade() -> None:
    # Drop tables in reverse order
    op.drop_table("capex_proposals")
