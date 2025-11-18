"""add_project_cost_to_aop_projects

Revision ID: e17ac41a9177
Revises: 551fe0931306
Create Date: 2025-01-XX XX:XX:XX.XXXXXX

Add project_cost field to aop_projects table for storing original project cost from Excel upload.
This field is optional and used for reference only - total_budget is always calculated from sum of planned amounts in year allocations.

CONTEXT:
--------
As part of AOP Excel mapping improvements, we need to track the original "Project Cost" value from Excel
for reference purposes. The actual total_budget calculation remains based on sum(AOPProjectYear.planned).

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e17ac41a9177'
down_revision: Union[str, None] = '551fe0931306'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add project_cost column to aop_projects table
    op.add_column(
        'aop_projects',
        sa.Column(
            'project_cost',
            sa.Numeric(precision=15, scale=2),
            nullable=True,
            comment='Original project cost from Excel (optional, for reference only)'
        )
    )


def downgrade() -> None:
    # Remove project_cost column
    op.drop_column('aop_projects', 'project_cost')

