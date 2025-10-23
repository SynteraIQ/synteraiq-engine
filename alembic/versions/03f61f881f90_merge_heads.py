"""merge_heads

Revision ID: 03f61f881f90
Revises: ad94d10589a2, d711fef86e5b
Create Date: 2025-10-21 15:16:51.654797

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '03f61f881f90'
down_revision: Union[str, None] = ('ad94d10589a2', 'd711fef86e5b')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
