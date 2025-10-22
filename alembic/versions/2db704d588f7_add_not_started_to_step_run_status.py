"""add_not_started_to_step_run_status

Revision ID: 2db704d588f7
Revises: 
Create Date: 2025-10-20 09:42:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '2db704d588f7'
down_revision: Union[str, None] = '8ef48d9efec7'  # Set to the latest migration
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Drop the old constraint if it exists
    # The original constraint name is 'ck_step_run_status_valid' (without 'ck_step_runs_' prefix)
    try:
        op.drop_constraint('ck_step_run_status_valid', 'step_runs', type_='check')
    except Exception:
        # Constraint doesn't exist, which is fine
        pass
    
    # Add the new constraint with 'not_started' included
    op.create_check_constraint(
        'ck_step_run_status_valid',
        'step_runs',
        "status IN ('pending', 'running', 'completed', 'failed', 'skipped', 'cancelled', 'paused', 'not_started')"
    )


def downgrade() -> None:
    # Drop the new constraint
    op.drop_constraint('ck_step_run_status_valid', 'step_runs', type_='check')
    
    # Restore the old constraint without 'not_started'
    op.create_check_constraint(
        'ck_step_run_status_valid',
        'step_runs',
        "status IN ('pending', 'running', 'completed', 'failed', 'skipped', 'cancelled', 'paused')"
    )
