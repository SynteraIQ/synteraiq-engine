"""merge_knowledgeiq_and_rbac_heads

Revision ID: 7dcd651e35a3
Revises: 007_knowledgeiq_entities, 8171775301b0
Create Date: 2025-09-08 23:43:09.151643

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7dcd651e35a3'
down_revision: Union[str, None] = ('007_knowledgeiq_entities', '8171775301b0')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
