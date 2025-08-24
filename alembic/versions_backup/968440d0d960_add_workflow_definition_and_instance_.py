"""Add workflow definition and instance tables

Revision ID: 968440d0d960
Revises: 9fdb4954d702
Create Date: 2025-08-23 17:57:00.784767

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as psql


# revision identifiers, used by Alembic.
revision: str = '968440d0d960'
down_revision: Union[str, None] = '9fdb4954d702'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # =========================
    # WORKFLOW DEFINITIONS
    # =========================
    op.create_table(
        "workflow_definitions",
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
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("workflow_type", sa.String(50), nullable=False),
        sa.Column("entity_type", sa.String(50), nullable=False),
        sa.Column("version", sa.String(20), nullable=False, server_default="1.0.0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        
        # Workflow structure
        sa.Column("steps", sa.JSON(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("config", sa.JSON(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("variables", sa.JSON(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("triggers", sa.JSON(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("permissions", sa.JSON(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        
        # Execution settings
        sa.Column("timeout_minutes", sa.Integer(), nullable=False, server_default="1440"),
        sa.Column("max_retries", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("retry_delay_seconds", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("allow_parallel", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("require_approval", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        
        # Notifications
        sa.Column("notify_on_start", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("notify_on_complete", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("notify_on_error", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("notification_channels", sa.JSON(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        
        # Stats
        sa.Column("execution_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("success_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failure_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("avg_duration_seconds", sa.DECIMAL(10, 2), nullable=True),
        sa.Column("last_executed_at", sa.DateTime(timezone=True), nullable=True),
        
        # Constraints
        sa.UniqueConstraint("workspace_id", "name", "version", name="uq_workflow_def_workspace_name_version"),
        sa.CheckConstraint("timeout_minutes > 0 AND timeout_minutes <= 10080", name="ck_workflow_def_valid_timeout"),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], name="fk_workflow_definitions_account", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_workflow_definitions_workspace", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_workflow_definitions_created_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], name="fk_workflow_definitions_updated_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["deleted_by"], ["users.id"], name="fk_workflow_definitions_deleted_by", ondelete="SET NULL"),
    )
    
    # Indexes
    op.create_index("ix_workflow_def_workspace_type", "workflow_definitions", ["workspace_id", "workflow_type"])
    op.create_index("ix_workflow_def_entity_type", "workflow_definitions", ["entity_type"])
    op.create_index("ix_workflow_def_active", "workflow_definitions", ["is_active"])
    
    # =========================
    # WORKFLOW INSTANCES
    # =========================
    op.create_table(
        "workflow_instances",
        sa.Column("id", psql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("account_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by", psql.UUID(as_uuid=True), nullable=True),
        
        # Workflow reference
        sa.Column("workflow_definition_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("workflow_version", sa.String(20), nullable=False),
        
        # Entity reference
        sa.Column("entity_type", sa.String(50), nullable=False),
        sa.Column("entity_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("entity_data", sa.JSON(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        
        # Execution state
        sa.Column("status", sa.String(50), nullable=False, server_default="pending"),
        sa.Column("current_step", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_steps", sa.Integer(), nullable=False),
        sa.Column("current_step_name", sa.String(255), nullable=True),
        
        # Timing
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("suspended_at", sa.DateTime(timezone=True), nullable=True),
        
        # Execution context
        sa.Column("context", sa.JSON(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("input_data", sa.JSON(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("output_data", sa.JSON(), nullable=True),
        
        # Error handling
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("error_step", sa.String(255), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_retries", sa.Integer(), nullable=False, server_default="3"),
        
        # User tracking
        sa.Column("initiated_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("cancelled_by", psql.UUID(as_uuid=True), nullable=True),
        
        # External integration
        sa.Column("external_id", sa.String(255), nullable=True),
        sa.Column("external_status", sa.String(100), nullable=True),
        
        # Constraints
        sa.CheckConstraint("current_step >= 0", name="ck_workflow_instance_valid_step"),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], name="fk_workflow_instances_account", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_workflow_instances_workspace", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workflow_definition_id"], ["workflow_definitions.id"], name="fk_workflow_instances_definition", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["initiated_by"], ["users.id"], name="fk_workflow_instances_initiated_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["cancelled_by"], ["users.id"], name="fk_workflow_instances_cancelled_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_workflow_instances_created_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], name="fk_workflow_instances_updated_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["deleted_by"], ["users.id"], name="fk_workflow_instances_deleted_by", ondelete="SET NULL"),
    )
    
    # Indexes
    op.create_index("ix_workflow_instance_definition", "workflow_instances", ["workflow_definition_id"])
    op.create_index("ix_workflow_instance_status", "workflow_instances", ["status"])
    op.create_index("ix_workflow_instance_entity", "workflow_instances", ["entity_type", "entity_id"])
    op.create_index("ix_workflow_instance_workspace_status", "workflow_instances", ["workspace_id", "status"])
    op.create_index("ix_workflow_instance_started", "workflow_instances", ["started_at"])
    
    # Triggers for updated_at
    op.execute("""
        CREATE TRIGGER update_workflow_definitions_updated_at BEFORE UPDATE ON workflow_definitions
        FOR EACH ROW EXECUTE PROCEDURE update_updated_at_column();
    """)
    op.execute("""
        CREATE TRIGGER update_workflow_instances_updated_at BEFORE UPDATE ON workflow_instances
        FOR EACH ROW EXECUTE PROCEDURE update_updated_at_column();
    """)


def downgrade() -> None:
    # Drop tables in reverse order
    op.drop_table("workflow_instances")
    op.drop_table("workflow_definitions")