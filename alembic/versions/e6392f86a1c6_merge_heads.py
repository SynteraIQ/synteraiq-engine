"""merge heads

Revision ID: e6392f86a1c6
Revises: 6038dac720e6, c3ff45a18051
Create Date: 2025-09-03 17:25:06.739300

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e6392f86a1c6'
down_revision: Union[str, None] = ('6038dac720e6', 'c3ff45a18051')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
