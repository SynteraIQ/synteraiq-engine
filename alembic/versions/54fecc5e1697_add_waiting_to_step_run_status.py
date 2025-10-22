"""add_waiting_to_step_run_status

Revision ID: 54fecc5e1697
Revises: 5f32d884a907
Create Date: 2025-10-21 15:20:57.236876

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '54fecc5e1697'
down_revision: Union[str, None] = '5f32d884a907'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add 'waiting' status to step_runs check constraint"""
    # Drop the old constraint
    # Note: There are two possible constraint names depending on migration history
    try:
        op.drop_constraint('ck_step_run_status_valid', 'step_runs', type_='check')
    except Exception:
        try:
            op.drop_constraint('ck_step_runs_ck_step_run_status_valid', 'step_runs', type_='check')
        except Exception:
            pass  # Constraint doesn't exist
    
    # Add the new constraint with 'waiting' included
    # Include all valid statuses from StepStatus enum
    op.create_check_constraint(
        'ck_step_run_status_valid',
        'step_runs',
        "status IN ('pending', 'running', 'completed', 'failed', 'skipped', 'cancelled', 'paused', 'not_started', 'waiting', 'success', 'error', 'expired')"
    )


def downgrade() -> None:
    """Remove 'waiting' status from step_runs check constraint"""
    # Drop the new constraint
    op.drop_constraint('ck_step_run_status_valid', 'step_runs', type_='check')
    
    # Restore the old constraint without 'waiting'
    op.create_check_constraint(
        'ck_step_run_status_valid',
        'step_runs',
        "status IN ('pending', 'running', 'completed', 'failed', 'skipped', 'cancelled', 'paused', 'not_started')"
    )
