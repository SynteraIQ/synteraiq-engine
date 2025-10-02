"""Add topics column to kb_items table

Revision ID: 5781c4cac95d
Revises: 29ae6d91911b
Create Date: 2025-09-23 14:23:49.899001

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5781c4cac95d'
down_revision: Union[str, None] = '29ae6d91911b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add topics column to kb_items table
    op.add_column('kb_items', sa.Column('topics', sa.ARRAY(sa.String(100)), nullable=True, comment='Topics for content classification and organization'))


def downgrade() -> None:
    # Remove topics column from kb_items table
    op.drop_column('kb_items', 'topics')
