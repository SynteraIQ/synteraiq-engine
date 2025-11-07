"""Remove workflow_runs status check constraint to support rejected status

Revision ID: f1dd7294cb8e
Revises: d2db139e2bd2
Create Date: 2025-11-06 16:24:44.597159

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f1dd7294cb8e'
down_revision: Union[str, None] = 'd2db139e2bd2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Remove the check constraint that restricts workflow_runs.status values
    # This allows 'rejected' status which wasn't in the original constraint
    op.drop_constraint(
        'ck_workflow_runs_ck_workflow_run_status_valid',
        'workflow_runs',
        type_='check'
    )


def downgrade() -> None:
    # Re-add the original constraint (without 'rejected')
    # Note: This will fail if any rows have status='rejected'
    op.create_check_constraint(
        'ck_workflow_runs_ck_workflow_run_status_valid',
        'workflow_runs',
        "status IN ('running', 'completed', 'failed', 'cancelled', 'paused')"
    )
