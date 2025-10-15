"""merge_feature_flags_and_chat

Revision ID: 7d29c8bc092c
Revises: 008_chat_session_management, cee4dbfb55e7
Create Date: 2025-10-14 10:15:10.886231

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7d29c8bc092c'
down_revision: Union[str, None] = ('008_chat_session_management', 'cee4dbfb55e7')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
