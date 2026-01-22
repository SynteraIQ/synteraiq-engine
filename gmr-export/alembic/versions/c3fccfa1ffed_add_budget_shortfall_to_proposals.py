"""add_budget_shortfall_to_proposals

Revision ID: c3fccfa1ffed
Revises: af4a15f57123
Create Date: 2025-11-10 19:11:18.872750

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3fccfa1ffed'
down_revision: Union[str, None] = 'af4a15f57123'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add budget_shortfall column to capex_proposals
    op.add_column(
        'capex_proposals',
        sa.Column('budget_shortfall', sa.Numeric(15, 2), nullable=True, comment='Budget shortfall amount for cross-utilization (in proposal currency units)')
    )


def downgrade() -> None:
    # Remove budget_shortfall column
    op.drop_column('capex_proposals', 'budget_shortfall')
