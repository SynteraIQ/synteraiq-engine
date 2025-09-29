"""
add type to workspaces

Revision ID: 9b2a0b5c6a1a
Revises: a85b505b1156
Create Date: 2025-09-28 00:00:00.000000
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9b2a0b5c6a1a'
down_revision: Union[str, None] = 'a85b505b1156'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('workspaces', sa.Column('type', sa.String(length=50), nullable=True))


def downgrade() -> None:
    op.drop_column('workspaces', 'type')


