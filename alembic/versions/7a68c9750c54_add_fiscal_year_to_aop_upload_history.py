"""add_fiscal_year_to_aop_upload_history

Revision ID: 7a68c9750c54
Revises: ec78f54e6cda
Create Date: 2025-12-02 20:46:08.282707

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7a68c9750c54'
down_revision: Union[str, None] = 'ec78f54e6cda'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add fiscal_year and fiscal_year_display columns to aop_upload_history
    op.add_column('aop_upload_history',
        sa.Column('fiscal_year', sa.Integer(), nullable=True,
                 comment='Fiscal year for this upload (e.g., 2026)')
    )
    op.add_column('aop_upload_history',
        sa.Column('fiscal_year_display', sa.String(length=20), nullable=True,
                 comment='Formatted fiscal year (e.g., "FY2026")')
    )


def downgrade() -> None:
    # Remove fiscal_year columns if rolling back
    op.drop_column('aop_upload_history', 'fiscal_year_display')
    op.drop_column('aop_upload_history', 'fiscal_year')
