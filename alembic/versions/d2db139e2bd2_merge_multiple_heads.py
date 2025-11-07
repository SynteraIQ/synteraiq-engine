"""Merge multiple heads

Revision ID: d2db139e2bd2
Revises: 20251104_typed_steps, add_temporal_workflow_id, 87d025e584f3, c2afe9a1a73f
Create Date: 2025-11-06 16:24:40.838273

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd2db139e2bd2'
down_revision: Union[str, None] = ('20251104_typed_steps', 'add_temporal_workflow_id', '87d025e584f3', 'c2afe9a1a73f')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
