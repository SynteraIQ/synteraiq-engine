"""add workspace settings field

Revision ID: 4b7156cd6fc8
Revises: be3d24e74bdb
Create Date: 2025-09-20 11:04:45.549950

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4b7156cd6fc8'
down_revision: Union[str, None] = 'be3d24e74bdb'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add settings column to workspaces table
    op.add_column('workspaces', sa.Column('settings', sa.JSON(), server_default=sa.text("'{}'::jsonb"), nullable=False, comment='Workspace settings and preferences'))


def downgrade() -> None:
    # Remove settings column from workspaces table
    op.drop_column('workspaces', 'settings')