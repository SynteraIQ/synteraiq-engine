"""merge multiple heads

Revision ID: a1d809a8f0a7
Revises: 20251024105617, d2e5f8a9b3c4
Create Date: 2025-10-25 11:09:36.978634

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1d809a8f0a7'
down_revision: Union[str, None] = ('20251024105617', 'd2e5f8a9b3c4')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
