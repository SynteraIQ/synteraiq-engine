"""Merge heads

Revision ID: 43eb179f598d
Revises: add_approval_tables, rename_capex_currency_fields
Create Date: 2025-08-08 04:57:26.314926

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '43eb179f598d'
down_revision: Union[str, None] = ('add_approval_tables', 'rename_capex_currency_fields')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
