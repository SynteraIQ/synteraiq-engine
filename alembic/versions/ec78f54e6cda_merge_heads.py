"""merge_heads

Revision ID: ec78f54e6cda
Revises: 8a3f2c1d9e5b, 9402b1bb0d11
Create Date: 2025-12-02 20:46:02.141256

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ec78f54e6cda'
down_revision: Union[str, None] = ('8a3f2c1d9e5b', '9402b1bb0d11')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
