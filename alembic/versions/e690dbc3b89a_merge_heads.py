"""merge_heads

Revision ID: e690dbc3b89a
Revises: 067_add_connect_iq_tables, adfd6b9d89b1
Create Date: 2025-11-02 20:58:50.563796

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e690dbc3b89a'
down_revision: Union[str, None] = ('067_add_connect_iq_tables', 'adfd6b9d89b1')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
