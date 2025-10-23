"""merge approval and chat heads

Revision ID: 8760469399de
Revises: 008_chat_session_management, 20251016160000
Create Date: 2025-10-16 15:51:20.835913

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '8760469399de'
down_revision: Union[str, None] = ('008_chat_session_management', '20251016160000')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
