"""Add remaining audit tables for all entities

Revision ID: 38ded524d196
Revises: f88e5c825eb8
Create Date: 2025-08-24 13:03:39.848629

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as psql


# revision identifiers, used by Alembic.
revision: str = '38ded524d196'
down_revision: Union[str, None] = 'f88e5c825eb8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # =========================
    # WORKFLOW DEFINITION AUDIT LOGS
    # =========================
    op.create_table(
        "workflow_definition_audit_logs",
        sa.Column("id", psql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", psql.UUID(as_uuid=True), nullable=True),
        
        # Base audit fields
        sa.Column("action", sa.String(50), nullable=False),
        sa.Column("entity_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("old_values", sa.JSON(), nullable=True),
        sa.Column("new_values", sa.JSON(), nullable=True),
        sa.Column("changed_fields", sa.JSON(), nullable=True),
        sa.Column("reason", sa.String(500), nullable=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("user_agent", sa.String(500), nullable=True),
        sa.Column("request_id", sa.String(100), nullable=True),
        sa.Column("session_id", sa.String(100), nullable=True),
        
        # Workflow-specific fields
        sa.Column("workflow_name", sa.String(255), nullable=True),
        sa.Column("workflow_type", sa.String(100), nullable=True),
        sa.Column("version", sa.String(20), nullable=True),
        sa.Column("workspace_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("account_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("status_change", sa.JSON(), nullable=True),
        sa.Column("steps_modified", sa.JSON(), nullable=True),
        sa.Column("approval_matrix_change", sa.JSON(), nullable=True),
        sa.Column("affected_instances_count", sa.Integer(), nullable=True),
        
        # Constraints and foreign keys
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_workflow_def_audit_workspace", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], name="fk_workflow_def_audit_account", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_workflow_def_audit_user", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_workflow_def_audit_created_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], name="fk_workflow_def_audit_updated_by", ondelete="SET NULL"),
        comment="Audit trail for workflow definition changes"
    )
    
    # Indexes for workflow_definition_audit_logs
    op.create_index("ix_workflow_def_audit_entity_timestamp", "workflow_definition_audit_logs", ["entity_id", "timestamp"])
    op.create_index("ix_workflow_def_audit_workspace", "workflow_definition_audit_logs", ["workspace_id", "timestamp"])
    op.create_index("ix_workflow_def_audit_type", "workflow_definition_audit_logs", ["workflow_type", "timestamp"])
    op.create_index("ix_workflow_def_audit_user", "workflow_definition_audit_logs", ["user_id", "timestamp"])
    op.create_index("ix_workflow_def_audit_action", "workflow_definition_audit_logs", ["action"])
    
    # =========================
    # WORKFLOW INSTANCE AUDIT LOGS
    # =========================
    op.create_table(
        "workflow_instance_audit_logs",
        sa.Column("id", psql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", psql.UUID(as_uuid=True), nullable=True),
        
        # Base audit fields
        sa.Column("action", sa.String(50), nullable=False),
        sa.Column("entity_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("old_values", sa.JSON(), nullable=True),
        sa.Column("new_values", sa.JSON(), nullable=True),
        sa.Column("changed_fields", sa.JSON(), nullable=True),
        sa.Column("reason", sa.String(500), nullable=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("user_agent", sa.String(500), nullable=True),
        sa.Column("request_id", sa.String(100), nullable=True),
        sa.Column("session_id", sa.String(100), nullable=True),
        
        # Instance-specific fields
        sa.Column("workflow_definition_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("entity_type", sa.String(50), nullable=True),
        sa.Column("entity_ref_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("workspace_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("account_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("status_transition", sa.JSON(), nullable=True),
        sa.Column("step_transition", sa.JSON(), nullable=True),
        sa.Column("current_step", sa.Integer(), nullable=True),
        sa.Column("error_details", sa.JSON(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("retry_attempt", sa.Integer(), nullable=True),
        
        # Constraints and foreign keys
        sa.ForeignKeyConstraint(["workflow_definition_id"], ["workflow_definitions.id"], name="fk_workflow_inst_audit_definition", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_workflow_inst_audit_workspace", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], name="fk_workflow_inst_audit_account", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_workflow_inst_audit_user", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_workflow_inst_audit_created_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], name="fk_workflow_inst_audit_updated_by", ondelete="SET NULL"),
        comment="Audit trail for workflow instance execution"
    )
    
    # Indexes for workflow_instance_audit_logs
    op.create_index("ix_workflow_inst_audit_entity_timestamp", "workflow_instance_audit_logs", ["entity_id", "timestamp"])
    op.create_index("ix_workflow_inst_audit_definition", "workflow_instance_audit_logs", ["workflow_definition_id", "timestamp"])
    op.create_index("ix_workflow_inst_audit_business_entity", "workflow_instance_audit_logs", ["entity_type", "entity_ref_id"])
    op.create_index("ix_workflow_inst_audit_workspace", "workflow_instance_audit_logs", ["workspace_id", "timestamp"])
    op.create_index("ix_workflow_inst_audit_action", "workflow_instance_audit_logs", ["action"])
    
    # =========================
    # ACCOUNT MEMBERSHIP AUDIT LOGS
    # =========================
    op.create_table(
        "account_membership_audit_logs",
        sa.Column("id", psql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", psql.UUID(as_uuid=True), nullable=True),
        
        # Base audit fields
        sa.Column("action", sa.String(50), nullable=False),
        sa.Column("entity_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("old_values", sa.JSON(), nullable=True),
        sa.Column("new_values", sa.JSON(), nullable=True),
        sa.Column("changed_fields", sa.JSON(), nullable=True),
        sa.Column("reason", sa.String(500), nullable=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("user_agent", sa.String(500), nullable=True),
        sa.Column("request_id", sa.String(100), nullable=True),
        sa.Column("session_id", sa.String(100), nullable=True),
        
        # Membership-specific fields
        sa.Column("account_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("member_user_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("member_email", sa.String(255), nullable=True),
        sa.Column("role_assigned", sa.String(100), nullable=True),
        sa.Column("is_primary", sa.Boolean(), nullable=True),
        sa.Column("invitation_status", sa.String(50), nullable=True),
        sa.Column("invited_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("removal_reason", sa.String(500), nullable=True),
        
        # Constraints and foreign keys
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], name="fk_account_membership_audit_account", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["member_user_id"], ["users.id"], name="fk_account_membership_audit_member", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["invited_by"], ["users.id"], name="fk_account_membership_audit_invited_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_account_membership_audit_user", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_account_membership_audit_created_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], name="fk_account_membership_audit_updated_by", ondelete="SET NULL"),
        comment="Audit trail for account membership changes"
    )
    
    # Indexes for account_membership_audit_logs
    op.create_index("ix_account_membership_audit_entity", "account_membership_audit_logs", ["entity_id", "timestamp"])
    op.create_index("ix_account_membership_audit_account", "account_membership_audit_logs", ["account_id", "timestamp"])
    op.create_index("ix_account_membership_audit_member", "account_membership_audit_logs", ["member_user_id", "timestamp"])
    op.create_index("ix_account_membership_audit_action", "account_membership_audit_logs", ["action", "timestamp"])
    
    # =========================
    # WORKSPACE MEMBERSHIP AUDIT LOGS
    # =========================
    op.create_table(
        "workspace_membership_audit_logs",
        sa.Column("id", psql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", psql.UUID(as_uuid=True), nullable=True),
        
        # Base audit fields
        sa.Column("action", sa.String(50), nullable=False),
        sa.Column("entity_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("old_values", sa.JSON(), nullable=True),
        sa.Column("new_values", sa.JSON(), nullable=True),
        sa.Column("changed_fields", sa.JSON(), nullable=True),
        sa.Column("reason", sa.String(500), nullable=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("user_agent", sa.String(500), nullable=True),
        sa.Column("request_id", sa.String(100), nullable=True),
        sa.Column("session_id", sa.String(100), nullable=True),
        
        # Membership-specific fields
        sa.Column("workspace_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("workspace_name", sa.String(255), nullable=True),
        sa.Column("account_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("member_user_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("member_email", sa.String(255), nullable=True),
        sa.Column("role_assigned", sa.String(100), nullable=True),
        sa.Column("permissions_granted", sa.JSON(), nullable=True),
        sa.Column("access_level", sa.String(50), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=True),
        sa.Column("invited_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("removal_reason", sa.String(500), nullable=True),
        
        # Constraints and foreign keys
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_workspace_membership_audit_workspace", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], name="fk_workspace_membership_audit_account", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["member_user_id"], ["users.id"], name="fk_workspace_membership_audit_member", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["invited_by"], ["users.id"], name="fk_workspace_membership_audit_invited_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_workspace_membership_audit_user", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_workspace_membership_audit_created_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], name="fk_workspace_membership_audit_updated_by", ondelete="SET NULL"),
        comment="Audit trail for workspace membership changes"
    )
    
    # Indexes for workspace_membership_audit_logs
    op.create_index("ix_workspace_membership_audit_entity", "workspace_membership_audit_logs", ["entity_id", "timestamp"])
    op.create_index("ix_workspace_membership_audit_workspace", "workspace_membership_audit_logs", ["workspace_id", "timestamp"])
    op.create_index("ix_workspace_membership_audit_member", "workspace_membership_audit_logs", ["member_user_id", "timestamp"])
    op.create_index("ix_workspace_membership_audit_account", "workspace_membership_audit_logs", ["account_id", "timestamp"])
    
    # =========================
    # DEPARTMENT AUDIT LOGS
    # =========================
    op.create_table(
        "department_audit_logs",
        sa.Column("id", psql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", psql.UUID(as_uuid=True), nullable=True),
        
        # Base audit fields
        sa.Column("action", sa.String(50), nullable=False),
        sa.Column("entity_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("old_values", sa.JSON(), nullable=True),
        sa.Column("new_values", sa.JSON(), nullable=True),
        sa.Column("changed_fields", sa.JSON(), nullable=True),
        sa.Column("reason", sa.String(500), nullable=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("user_agent", sa.String(500), nullable=True),
        sa.Column("request_id", sa.String(100), nullable=True),
        sa.Column("session_id", sa.String(100), nullable=True),
        
        # Department-specific fields
        sa.Column("department_name", sa.String(255), nullable=True),
        sa.Column("department_code", sa.String(50), nullable=True),
        sa.Column("workspace_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("account_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("parent_department_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("manager_user_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("manager_change", sa.JSON(), nullable=True),
        sa.Column("cost_center", sa.String(50), nullable=True),
        sa.Column("budget_allocated", sa.JSON(), nullable=True),
        sa.Column("headcount", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=True),
        sa.Column("hierarchy_change", sa.JSON(), nullable=True),
        sa.Column("metadata_changes", sa.JSON(), nullable=True),
        sa.Column("reorganization_id", sa.String(100), nullable=True),
        
        # Constraints and foreign keys
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_department_audit_workspace", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], name="fk_department_audit_account", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["parent_department_id"], ["departments.id"], name="fk_department_audit_parent", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["manager_user_id"], ["users.id"], name="fk_department_audit_manager", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_department_audit_user", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_department_audit_created_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], name="fk_department_audit_updated_by", ondelete="SET NULL"),
        comment="Audit trail for department configuration changes"
    )
    
    # Indexes for department_audit_logs
    op.create_index("ix_department_audit_entity", "department_audit_logs", ["entity_id", "timestamp"])
    op.create_index("ix_department_audit_workspace", "department_audit_logs", ["workspace_id", "timestamp"])
    op.create_index("ix_department_audit_account", "department_audit_logs", ["account_id", "timestamp"])
    op.create_index("ix_department_audit_code", "department_audit_logs", ["department_code", "timestamp"])
    op.create_index("ix_department_audit_parent", "department_audit_logs", ["parent_department_id", "timestamp"])
    
    # Add triggers for updated_at
    op.execute("""
        CREATE TRIGGER update_workflow_def_audit_updated_at BEFORE UPDATE ON workflow_definition_audit_logs
        FOR EACH ROW EXECUTE PROCEDURE update_updated_at_column();
    """)
    
    op.execute("""
        CREATE TRIGGER update_workflow_inst_audit_updated_at BEFORE UPDATE ON workflow_instance_audit_logs
        FOR EACH ROW EXECUTE PROCEDURE update_updated_at_column();
    """)
    
    op.execute("""
        CREATE TRIGGER update_account_membership_audit_updated_at BEFORE UPDATE ON account_membership_audit_logs
        FOR EACH ROW EXECUTE PROCEDURE update_updated_at_column();
    """)
    
    op.execute("""
        CREATE TRIGGER update_workspace_membership_audit_updated_at BEFORE UPDATE ON workspace_membership_audit_logs
        FOR EACH ROW EXECUTE PROCEDURE update_updated_at_column();
    """)
    
    op.execute("""
        CREATE TRIGGER update_department_audit_updated_at BEFORE UPDATE ON department_audit_logs
        FOR EACH ROW EXECUTE PROCEDURE update_updated_at_column();
    """)


def downgrade() -> None:
    # Drop tables in reverse order
    op.drop_table("department_audit_logs")
    op.drop_table("workspace_membership_audit_logs")
    op.drop_table("account_membership_audit_logs")
    op.drop_table("workflow_instance_audit_logs")
    op.drop_table("workflow_definition_audit_logs")