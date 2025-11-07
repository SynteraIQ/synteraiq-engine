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
    """Drop the workflow_runs status constraint (handle legacy names)."""
    op.execute(
        """
        ALTER TABLE workflow_runs
        DROP CONSTRAINT IF EXISTS ck_workflow_runs_ck_workflow_run_status_valid;

        ALTER TABLE workflow_runs
        DROP CONSTRAINT IF EXISTS ck_workflow_runs_status_valid;

        ALTER TABLE workflow_runs
        DROP CONSTRAINT IF EXISTS ck_workflow_runs_ck_workflow_runs_ck_workflow_run_status_valid;
        """
    )


def downgrade() -> None:
    """Re-create the original constraint (without 'rejected')."""
    op.create_check_constraint(
        'ck_workflow_runs_ck_workflow_run_status_valid',
        'workflow_runs',
        "status IN ('running', 'completed', 'failed', 'cancelled', 'paused')"
    )
