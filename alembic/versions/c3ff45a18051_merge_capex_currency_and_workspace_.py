"""merge_capex_currency_and_workspace_migrations

Revision ID: c3ff45a18051
Revises: a1b2c3d4e5f6, add_workspace_workspace_id
Create Date: 2025-09-03 16:19:04.206938

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3ff45a18051'
down_revision: Union[str, None] = ('a1b2c3d4e5f6', 'add_workspace_workspace_id')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
