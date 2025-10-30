"""Add project management fields to capex proposals

Revision ID: 5a02321a33bb
Revises: 20448def0816
Create Date: 2025-10-30 10:13:22.331803

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5a02321a33bb'
down_revision: Union[str, None] = '20448def0816'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add project management fields to capex_proposals table
    op.add_column('capex_proposals', sa.Column('pm_name', sa.String(255), nullable=True, comment='Project Manager name'))
    op.add_column('capex_proposals', sa.Column('proposed_start_date', sa.DateTime(), nullable=True, comment='Proposed project start date'))
    op.add_column('capex_proposals', sa.Column('proposed_end_date', sa.DateTime(), nullable=True, comment='Proposed project end date'))
    op.add_column('capex_proposals', sa.Column('total_budget', sa.DECIMAL(15, 2), nullable=True, comment='Total project budget (uses same currency as amount field)'))


def downgrade() -> None:
    # Remove project management fields from capex_proposals table
    op.drop_column('capex_proposals', 'total_budget')
    op.drop_column('capex_proposals', 'proposed_end_date')
    op.drop_column('capex_proposals', 'proposed_start_date')
    op.drop_column('capex_proposals', 'pm_name')
