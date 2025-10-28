"""drop_workspace_id_not_null_constraint

Revision ID: 1a4d09008895
Revises: 96de0560e5a1
Create Date: 2025-10-28 13:06:28.944146

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1a4d09008895'
down_revision: Union[str, None] = '96de0560e5a1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Drop the CHECK constraint that prevents workspace_id from being nullable
    op.drop_constraint('2200_18559_3_not_null', 'cross_utilization_requests', type_='check')

    # Now make workspace_id nullable
    op.alter_column('cross_utilization_requests', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=True)


def downgrade() -> None:
    # Make workspace_id not nullable again
    op.alter_column('cross_utilization_requests', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=False)

    # Re-add the CHECK constraint
    op.create_check_constraint('2200_18559_3_not_null', 'cross_utilization_requests',
                              'workspace_id IS NOT NULL')
