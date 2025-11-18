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
    op.drop_constraint('ck_step_runs_ck_step_type_valid', 'step_runs', type_='check')


def downgrade() -> None:
    # Recreate the constraint (for rollback purposes, though this is restrictive)
    op.create_check_constraint(
        'ck_step_runs_ck_step_type_valid',
        'step_runs',
        "step_type IN ('trigger', 'approval', 'automation', 'conditional', 'notification', 'condition', 'action', 'parallel', 'sequential', 'wait')"
    )
