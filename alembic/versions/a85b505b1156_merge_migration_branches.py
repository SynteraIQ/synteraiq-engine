"""Merge migration branches

Revision ID: a85b505b1156
Revises: 54ca7665deb8, 5781c4cac95d
Create Date: 2025-09-23 10:54:49.541256

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a85b505b1156'
down_revision: Union[str, None] = ('54ca7665deb8', '5781c4cac95d')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
