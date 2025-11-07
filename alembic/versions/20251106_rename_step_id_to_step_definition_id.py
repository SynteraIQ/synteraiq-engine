"""rename step_id to step_definition_id

Revision ID: 20251106_rename_step_id
Revises: 20251103_150012
Create Date: 2025-11-06 10:30:00.000000

IMPORTANT: This migration renames step_id -> step_definition_id for clarity.
- step_definition_id = Logical ID from workflow definition (e.g., "approval_level_1")
- StepRun.id = Physical UUID (database primary key)

This eliminates confusion between:
1. API parameter step_id (StepRun UUID) -> will become step_run_id
2. StepRun field step_id (definition ID) -> now step_definition_id
3. Temporal signal step_id (definition ID) -> matches step_definition_id

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '20251106_rename_step_id'
down_revision = 'add_temporal_workflow_id'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """
    1. Rename column step_id -> step_definition_id
    2. Add unique constraint (workflow_run_id, step_definition_id)
    3. Add index on step_definition_id
    """
    # Step 1: Rename column
    op.alter_column(
        'step_runs',
        'step_id',
        new_column_name='step_definition_id',
        existing_type=sa.String(100),
        existing_nullable=False,
        comment="Logical step identifier from workflow definition (e.g., 'approval_level_1'). Same across all instances of this workflow."
    )

    # Step 2: Add unique constraint
    # This prevents duplicate step_definition_ids within the same workflow_run
    op.create_unique_constraint(
        'uq_workflow_run_step_definition',
        'step_runs',
        ['workflow_run_id', 'step_definition_id']
    )

    # Step 3: Add index for faster lookups by step_definition_id
    op.create_index(
        'ix_step_run_definition',
        'step_runs',
        ['step_definition_id']
    )


def downgrade() -> None:
    """
    Reverse the changes
    """
    # Remove index
    op.drop_index('ix_step_run_definition', table_name='step_runs')

    # Remove unique constraint
    op.drop_constraint('uq_workflow_run_step_definition', 'step_runs', type_='unique')

    # Rename column back
    op.alter_column(
        'step_runs',
        'step_definition_id',
        new_column_name='step_id',
        existing_type=sa.String(100),
        existing_nullable=False,
        comment="Unique step identifier from workflow definition"
    )
