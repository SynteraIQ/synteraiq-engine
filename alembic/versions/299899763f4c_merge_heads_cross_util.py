"""merge_heads_cross_util

Revision ID: 299899763f4c
Revises: 726f1f4aafa6, add_cross_util_hod
Create Date: 2025-10-29 11:04:54.758812

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '299899763f4c'
down_revision: Union[str, None] = ('726f1f4aafa6', 'add_cross_util_hod')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
