"""make_workflow_tracking_events_workspace_id_nullable

Revision ID: 49075fa5c569
Revises: 54fecc5e1697
Create Date: 2025-10-24 12:30:21.876511

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '49075fa5c569'
down_revision: Union[str, None] = '54fecc5e1697'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    Make workspace_id nullable in workflow_tracking_events table.
    This allows tracking events for account-level workflow runs.
    """
    
    # Simply alter the column to be nullable
    # PostgreSQL foreign keys and indexes handle NULL values correctly by default
    op.alter_column('workflow_tracking_events', 'workspace_id',
                    existing_type=postgresql.UUID(),
                    nullable=True)


def downgrade() -> None:
    """
    Revert workspace_id back to non-nullable.
    WARNING: This will fail if there are any NULL workspace_id values in the database.
    """
    
    # Step 1: Alter the column back to non-nullable
    # This will fail if there are NULL values
    op.alter_column('workflow_tracking_events', 'workspace_id',
                    existing_type=postgresql.UUID(),
                    nullable=False)
    
    # Note: No need to drop/recreate constraints as we didn't modify them
    # The constraint fk_workflow_tracking_events_workspaces remains unchanged
