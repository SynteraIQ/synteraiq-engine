"""add typed workflow steps

Revision ID: 20251104_typed_steps
Revises: 20251104_add_workflow_foreign_keys
Create Date: 2025-11-04 22:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '20251104_typed_steps'
down_revision = '20251104_add_workflow_fks'
branch_labels = None
depends_on = None


def upgrade():
    """
    Add support for new typed workflow steps: trigger, automation, conditional

    Updates the step_type check constraint to include:
    - trigger: Workflow initiation step
    - automation: Automated task step
    - conditional: Branching logic step
    """
    # Drop old constraint
    op.drop_constraint('ck_step_type_valid', 'step_runs', type_='check')

    # Create new constraint with additional types
    op.create_check_constraint(
        'ck_step_type_valid',
        'step_runs',
        "step_type IN ('trigger', 'approval', 'automation', 'conditional', 'notification', 'condition', 'action', 'parallel', 'sequential', 'wait')"
    )


def downgrade():
    """
    Revert to original step types
    """
    # Drop new constraint
    op.drop_constraint('ck_step_type_valid', 'step_runs', type_='check')

    # Restore original constraint
    op.create_check_constraint(
        'ck_step_type_valid',
        'step_runs',
        "step_type IN ('approval', 'notification', 'action', 'condition', 'parallel', 'sequential')"
    )

