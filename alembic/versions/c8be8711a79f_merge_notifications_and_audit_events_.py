"""Merge notifications and audit_events branches

Revision ID: c8be8711a79f
Revises: 647e040fd8f4, b9eb2961d689
Create Date: 2025-10-20 15:00:00.163148

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c8be8711a79f'
down_revision: Union[str, None] = ('647e040fd8f4', 'b9eb2961d689')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
