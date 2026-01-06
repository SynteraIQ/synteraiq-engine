"""merge workspace_apps and budget_reservations heads

Revision ID: 9aaea9f04477
Revises: bd31282c0e1f, f9e8d7c6b5a4
Create Date: 2026-01-02 23:33:36.399904

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9aaea9f04477'
down_revision: Union[str, None] = ('bd31282c0e1f', 'f9e8d7c6b5a4')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
