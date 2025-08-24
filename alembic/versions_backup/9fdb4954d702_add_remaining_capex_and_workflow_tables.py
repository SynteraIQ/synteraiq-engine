"""Add remaining CapEx and workflow tables

Revision ID: 9fdb4954d702
Revises: a1a58bf9aa01
Create Date: 2025-08-23 17:50:49.123430

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as psql


# revision identifiers, used by Alembic.
revision: str = '9fdb4954d702'
down_revision: Union[str, None] = 'a1a58bf9aa01'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create the essential tables first
    
    # =========================
    # CAPEX APPROVAL HISTORY
    # =========================
    op.create_table(
        "capex_approval_history",
        sa.Column("id", psql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("account_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by", psql.UUID(as_uuid=True), nullable=True),
        
        # Core fields
        sa.Column("proposal_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("step_sequence", sa.Integer(), nullable=False),
        sa.Column("step_name", sa.String(255), nullable=False),
        sa.Column("action", sa.String(50), nullable=False),
        sa.Column("action_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("action_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("role_required", sa.String(100), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("amount_reviewed", sa.DECIMAL(15, 2), nullable=False),
        sa.Column("amount_approved", sa.DECIMAL(15, 2), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False, server_default="USD"),
        
        # Constraints
        sa.CheckConstraint("step_sequence > 0", name="ck_approval_positive_step"),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], name="fk_capex_approval_history_account", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["proposal_id"], ["capex_proposals.id"], name="fk_capex_approval_history_proposal", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["action_by"], ["users.id"], name="fk_capex_approval_history_action_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_capex_approval_history_created_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], name="fk_capex_approval_history_updated_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["deleted_by"], ["users.id"], name="fk_capex_approval_history_deleted_by", ondelete="SET NULL"),
    )
    
    # Indexes
    op.create_index("ix_capex_approval_proposal", "capex_approval_history", ["proposal_id"])
    op.create_index("ix_capex_approval_action", "capex_approval_history", ["action"])
    
    # =========================
    # APPROVAL THRESHOLDS
    # =========================
    op.create_table(
        "approval_thresholds",
        sa.Column("id", psql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("account_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by", psql.UUID(as_uuid=True), nullable=True),
        
        # Core fields
        sa.Column("min_amount", sa.DECIMAL(15, 2), nullable=False),
        sa.Column("max_amount", sa.DECIMAL(15, 2), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("approval_role", sa.String(50), nullable=False),
        sa.Column("approval_level", sa.Integer(), nullable=False),
        sa.Column("approval_title", sa.String(100), nullable=False),
        sa.Column("sla_hours", sa.Integer(), nullable=False, server_default="48"),
        sa.Column("can_delegate", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("auto_approve_below", sa.DECIMAL(15, 2), nullable=True),
        sa.Column("skip_if_budgeted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        
        # Constraints
        sa.UniqueConstraint("workspace_id", "min_amount", "max_amount", name="uq_threshold_workspace_range"),
        sa.UniqueConstraint("workspace_id", "approval_level", name="uq_threshold_workspace_level"),
        sa.CheckConstraint("min_amount >= 0", name="ck_threshold_positive_min"),
        sa.CheckConstraint("approval_level > 0 AND approval_level <= 10", name="ck_threshold_valid_level"),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], name="fk_approval_thresholds_account", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_approval_thresholds_workspace", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_approval_thresholds_created_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], name="fk_approval_thresholds_updated_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["deleted_by"], ["users.id"], name="fk_approval_thresholds_deleted_by", ondelete="SET NULL"),
    )
    
    # Indexes
    op.create_index("ix_threshold_workspace_amount", "approval_thresholds", ["workspace_id", "min_amount", "max_amount"])
    op.create_index("ix_threshold_active", "approval_thresholds", ["is_active"])
    
    # Triggers for updated_at
    op.execute("""
        CREATE TRIGGER update_capex_approval_history_updated_at BEFORE UPDATE ON capex_approval_history
        FOR EACH ROW EXECUTE PROCEDURE update_updated_at_column();
    """)
    op.execute("""
        CREATE TRIGGER update_approval_thresholds_updated_at BEFORE UPDATE ON approval_thresholds
        FOR EACH ROW EXECUTE PROCEDURE update_updated_at_column();
    """)
    op.execute("""
        CREATE TRIGGER update_capex_proposals_updated_at BEFORE UPDATE ON capex_proposals
        FOR EACH ROW EXECUTE PROCEDURE update_updated_at_column();
    """)


def downgrade() -> None:
    # Drop tables in reverse order
    op.drop_table("approval_thresholds")
    op.drop_table("capex_approval_history")
