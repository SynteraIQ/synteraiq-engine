"""make_workspace_id_nullable_for_account_level_operations

Revision ID: ad94d10589a2
Revises: 89c32338df56
Create Date: 2025-10-20 19:52:47.845598

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ad94d10589a2'
down_revision: Union[str, None] = '89c32338df56'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    Make workspace_id nullable to support both account-level and workspace-level entities.

    This allows operations to be scoped at:
    - Account level (workspace_id = NULL)
    - Workspace level (workspace_id = UUID)
    """
    print("=" * 80)
    print("MIGRATION: Making workspace_id nullable for account-level operations")
    print("=" * 80)

    # Finance/CapEx entities
    print("Altering capex_proposals.workspace_id to nullable...")
    op.alter_column('capex_proposals', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=True)
    print("✓ capex_proposals.workspace_id is now nullable")

    print("Altering capex_attachments.workspace_id to nullable...")
    op.alter_column('capex_attachments', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=True)
    print("✓ capex_attachments.workspace_id is now nullable")
    
    print("Altering aop_projects.workspace_id to nullable...")
    op.alter_column('aop_projects', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=True)
    print("✓ aop_projects.workspace_id is now nullable")
    
    print("Altering aop_upload_history.workspace_id to nullable...")
    op.alter_column('aop_upload_history', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=True)
    print("✓ aop_upload_history.workspace_id is now nullable")
    
    print("Altering approval_thresholds.workspace_id to nullable...")
    op.alter_column('approval_thresholds', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=True)
    print("✓ approval_thresholds.workspace_id is now nullable")
    
    # Workflow entities
    print("\nWorkflow entities:")
    print("Altering workflow_definitions.workspace_id to nullable...")
    op.alter_column('workflow_definitions', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=True)
    print("✓ workflow_definitions.workspace_id is now nullable")
    
    print("Altering workflow_runs.workspace_id to nullable...")
    op.alter_column('workflow_runs', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=True)
    print("✓ workflow_runs.workspace_id is now nullable")
    
    print("Altering step_runs.workspace_id to nullable...")
    op.alter_column('step_runs', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=True)
    print("✓ step_runs.workspace_id is now nullable")
    
    # Knowledge entities
    print("\nKnowledge entities:")
    print("Altering kb_items.workspace_id to nullable...")
    op.alter_column('kb_items', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=True)
    print("✓ kb_items.workspace_id is now nullable")
    
    # Chat entities
    print("\nChat entities:")
    print("Altering chat_sessions.workspace_id to nullable...")
    op.alter_column('chat_sessions', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=True)
    print("✓ chat_sessions.workspace_id is now nullable")
    
    # Finance entities
    print("\nFinance entities:")
    print("Altering budget_allocations.workspace_id to nullable...")
    op.alter_column('budget_allocations', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=True)
    print("✓ budget_allocations.workspace_id is now nullable")
    
    # Note: departments.workspace_id is already nullable
    print("\nNote: departments.workspace_id is already nullable (skipped)")
    print("=" * 80)
    print("✓ Migration complete! All workspace_id columns are now nullable.")
    print("=" * 80)


def downgrade() -> None:
    """
    Revert workspace_id back to NOT NULL.

    WARNING: This will fail if there are any NULL workspace_id values in the tables.
    You must either delete rows with NULL workspace_id or assign them to a workspace first.
    """
    # Finance/CapEx entities
    op.alter_column('capex_proposals', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=False)

    op.alter_column('capex_attachments', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=False)

    op.alter_column('aop_projects', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=False)

    op.alter_column('aop_upload_history', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=False)

    op.alter_column('approval_thresholds', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=False)

    # Workflow entities
    op.alter_column('workflow_definitions', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=False)

    op.alter_column('workflow_runs', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=False)

    op.alter_column('step_runs', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=False)

    # Knowledge entities
    op.alter_column('kb_items', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=False)

    # Chat entities
    op.alter_column('chat_sessions', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=False)

    # Finance entities
    op.alter_column('budget_allocations', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=False)
