"""remove_step_runs_status_constraint_and_add_on_hold_status

Revision ID: 15da0db7295f
Revises: f1dd7294cb8e
Create Date: 2025-11-06 17:03:17.279342

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '15da0db7295f'
down_revision: Union[str, None] = 'f1dd7294cb8e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Use raw SQL to safely drop and recreate constraint
    # This handles case where constraint might already be dropped or modified
    op.execute("""
        ALTER TABLE step_runs
        DROP CONSTRAINT IF EXISTS ck_step_runs_ck_step_run_status_valid;

        ALTER TABLE step_runs
        ADD CONSTRAINT ck_step_runs_ck_step_run_status_valid
        CHECK (status IN (
            'pending', 'running', 'completed', 'failed', 'skipped', 'waiting',
            'on_hold', 'cancelled', 'paused', 'not_started', 'success',
            'error', 'expired', 'approved', 'rejected'
        ));
    """)


def downgrade() -> None:
    # Recreate the old constraint (for rollback only)
    op.execute("""
        ALTER TABLE step_runs
        DROP CONSTRAINT IF EXISTS ck_step_runs_ck_step_run_status_valid;

        ALTER TABLE step_runs
        ADD CONSTRAINT ck_step_runs_ck_step_run_status_valid
        CHECK (status IN (
            'pending', 'running', 'completed', 'failed', 'skipped', 'waiting'
        ));
    """)
