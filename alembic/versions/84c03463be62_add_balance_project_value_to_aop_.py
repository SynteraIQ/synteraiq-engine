"""add_balance_project_value_to_aop_projects

Revision ID: 84c03463be62
Revises: 6d6d17dbbcdf
Create Date: 2025-11-26 08:15:31.883258

Add balance_project_value column to aop_projects table.
This column stores the balance/remaining project value from Excel uploads (optional, for reference only).
Usage is TBD - stored for future analysis/reporting.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import text


# revision identifiers, used by Alembic.
revision: str = '84c03463be62'
down_revision: Union[str, None] = '6d6d17dbbcdf'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Check if column already exists (idempotent migration)
    conn = op.get_bind()
    result = conn.execute(text("""
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema='public' AND table_name='aop_projects' AND column_name='balance_project_value'
    """))

    column_exists = result.fetchone() is not None

    if not column_exists:
        # Add balance_project_value column (nullable, optional field)
        op.add_column(
            'aop_projects',
            sa.Column(
                'balance_project_value',
                sa.Numeric(precision=15, scale=2),
                nullable=True,
                comment='Balance/remaining project value from Excel (optional, for reference only). Stored for reference, usage TBD.'
            )
        )


def downgrade() -> None:
    # Remove balance_project_value column
    op.drop_column('aop_projects', 'balance_project_value')
