"""002_workflow_entities - WorkflowDefinition, WorkflowRun, StepRun

Revision ID: ed86b3328b74
Revises: 5e6061db66ab
Create Date: 2025-08-18 20:56:09.886290

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ed86b3328b74'
down_revision: Union[str, None] = '5e6061db66ab'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create workflow_definitions table
    op.create_table('workflow_definitions',
        sa.Column('id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('workspace_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('trigger', sa.String(50), nullable=False),
        sa.Column('steps', sa.JSON(), nullable=False),
        sa.Column('status', sa.String(20), nullable=False, default='DRAFT'),
        sa.Column('is_active', sa.Boolean(), nullable=False, default=True),
        sa.Column('category', sa.String(50), nullable=True),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.Index('ix_workflow_definitions_account_workspace', 'account_id', 'workspace_id'),
        sa.Index('ix_workflow_definitions_trigger', 'trigger'),
        sa.Index('ix_workflow_definitions_status', 'status')
    )

    # Create workflow_runs table
    op.create_table('workflow_runs',
        sa.Column('id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('workspace_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('workflow_definition_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('triggered_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('entity_type', sa.String(50), nullable=False),
        sa.Column('entity_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('status', sa.String(20), nullable=False, default='PENDING'),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('context', sa.JSON(), nullable=False, default={}),
        sa.Column('external_run_id', sa.String(255), nullable=True),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id']),
        sa.ForeignKeyConstraint(['triggered_by'], ['users.id']),
        sa.ForeignKeyConstraint(['workflow_definition_id'], ['workflow_definitions.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.Index('ix_workflow_runs_definition', 'workflow_definition_id'),
        sa.Index('ix_workflow_runs_entity', 'entity_type', 'entity_id'),
        sa.Index('ix_workflow_runs_status', 'status'),
        sa.Index('ix_workflow_runs_account', 'account_id')
    )

    # Create step_runs table
    op.create_table('step_runs',
        sa.Column('id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('workspace_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('workflow_run_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('step_name', sa.String(100), nullable=False),
        sa.Column('step_type', sa.String(50), nullable=False),
        sa.Column('assigned_to', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('status', sa.String(20), nullable=False, default='PENDING'),
        sa.Column('decision', sa.String(20), nullable=True),
        sa.Column('comments', sa.Text(), nullable=True),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('due_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('step_config', sa.JSON(), nullable=False, default={}),
        sa.Column('step_order', sa.Integer(), nullable=False, default=0),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id']),
        sa.ForeignKeyConstraint(['assigned_to'], ['users.id']),
        sa.ForeignKeyConstraint(['workflow_run_id'], ['workflow_runs.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.Index('ix_step_runs_workflow_run', 'workflow_run_id'),
        sa.Index('ix_step_runs_assigned_to', 'assigned_to'),
        sa.Index('ix_step_runs_status', 'status'),
        sa.Index('ix_step_runs_order', 'workflow_run_id', 'step_order')
    )


def downgrade() -> None:
    op.drop_table('step_runs')
    op.drop_table('workflow_runs')
    op.drop_table('workflow_definitions')
