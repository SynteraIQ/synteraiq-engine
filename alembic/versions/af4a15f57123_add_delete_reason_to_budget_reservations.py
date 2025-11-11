"""add_delete_reason_to_budget_reservations

Revision ID: af4a15f57123
Revises: add_cross_util_fields
Create Date: 2025-11-10 13:20:50.473996

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'af4a15f57123'
down_revision: Union[str, None] = 'add_cross_util_fields'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add delete_reason column to budget_reservations table
    op.add_column('budget_reservations',
        sa.Column('delete_reason', sa.String(length=500), nullable=True,
                  comment='Reason for deletion'))


def downgrade() -> None:
    # Remove delete_reason column from budget_reservations table
    op.drop_column('budget_reservations', 'delete_reason')
