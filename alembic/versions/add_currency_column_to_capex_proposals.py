"""add_currency_column_to_capex_proposals

Revision ID: add_currency_column_to_capex_proposals
Revises: 7a440e1d5d10
Create Date: 2025-01-20 12:00:00.000000

Add currency column to capex_proposals table to support multiple currency units
like Lacs, Crores, USD, INR, etc. Default value is 'Lacs'.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'add_currency_column_to_capex_proposals'
down_revision: Union[str, None] = '7a440e1d5d10'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add currency column to capex_proposals table"""
    # Add currency column with default 'Lacs'
    op.add_column('capex_proposals', 
        sa.Column('currency', 
                 sa.String(length=10), 
                 nullable=False, 
                 server_default='Lacs',
                 comment='Currency unit for the proposal amount (e.g., Lacs, Crores, USD, INR)')
    )


def downgrade() -> None:
    """Remove currency column from capex_proposals table"""
    op.drop_column('capex_proposals', 'currency')
