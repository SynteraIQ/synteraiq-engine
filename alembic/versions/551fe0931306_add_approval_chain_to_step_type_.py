"""remove step_type constraint from step_runs

Revision ID: 551fe0931306
Revises: 1067a69baa62
Create Date: 2025-11-17 14:04:36.380244

This migration removes the overly restrictive check constraint on step_runs.step_type.
The constraint was preventing new step types like 'approval_chain' from being used.
Step type validation should be done at the application level, not at the database level.

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '551fe0931306'
down_revision: Union[str, None] = '1067a69baa62'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Drop the restrictive check constraint on step_type
    # Check constraint may not exist in all environments, so use if_exists
    from sqlalchemy import inspect

    conn = op.get_bind()
    inspector = inspect(conn)

    # Get all constraints on step_runs table
    constraints = inspector.get_check_constraints('step_runs')

    # Look for any check constraint on step_type column
    for constraint in constraints:
        constraint_name = constraint.get('name', '')
        # The constraint name varies between environments
        # Could be: ck_step_runs_ck_step_type_valid or ck_step_type_valid or similar
        if 'step_type' in constraint_name.lower():
            try:
                op.drop_constraint(constraint_name, 'step_runs', type_='check')
                print(f"✅ Dropped constraint: {constraint_name}")
            except Exception as e:
                print(f"⚠️  Could not drop constraint {constraint_name}: {e}")
                # Continue anyway - constraint might already be dropped


def downgrade() -> None:
    # Recreate the constraint (for rollback purposes, though this is restrictive)
    op.create_check_constraint(
        'ck_step_runs_ck_step_type_valid',
        'step_runs',
        "step_type IN ('trigger', 'approval', 'automation', 'conditional', 'notification', 'condition', 'action', 'parallel', 'sequential', 'wait')"
    )
