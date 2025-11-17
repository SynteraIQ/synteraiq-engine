"""add_parent_group_id_to_step_runs

Revision ID: 1067a69baa62
Revises: 983538b9bdbf
Create Date: 2025-11-15 23:02:26.411609

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1067a69baa62'
down_revision: Union[str, None] = '983538b9bdbf'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add parent_group_id column to step_runs table
    op.add_column('step_runs', sa.Column('parent_group_id', sa.String(length=100), nullable=True, comment='Parent step group ID (for steps that belong to a group like approval_chain)'))

    # Create index on parent_group_id for efficient queries
    op.create_index('ix_step_run_parent_group', 'step_runs', ['parent_group_id'], unique=False)


def downgrade() -> None:
    # Drop index
    op.drop_index('ix_step_run_parent_group', table_name='step_runs')

    # Drop column
    op.drop_column('step_runs', 'parent_group_id')
