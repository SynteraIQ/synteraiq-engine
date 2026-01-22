"""add_total_budget_to_aop_projects

Revision ID: 6d6d17dbbcdf
Revises: e17ac41a9177
Create Date: 2025-11-25 17:11:45.000000

Add total_budget column to aop_projects table.
This column stores the total budget and is auto-calculated from year allocations (sum of planned amounts).
Users can also manually update this field. The column will be backfilled from existing year allocations.

CONTEXT:
--------
As part of total_budget standardization across upload/create/update operations, we need to:
1. Store total_budget as a database column (not just computed property)
2. Auto-update whenever year allocations change
3. Allow manual updates via update_project endpoint

"""
from typing import Sequence, Union
from decimal import Decimal

from alembic import op
import sqlalchemy as sa
from sqlalchemy import text


# revision identifiers, used by Alembic.
revision: str = '6d6d17dbbcdf'
down_revision: Union[str, None] = 'e17ac41a9177'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Check if column already exists (idempotent migration)
    conn = op.get_bind()
    result = conn.execute(text("""
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema='public' AND table_name='aop_projects' AND column_name='total_budget'
    """))

    column_exists = result.fetchone() is not None

    if not column_exists:
        # Add total_budget column as nullable first (for zero-downtime)
        op.add_column(
            'aop_projects',
            sa.Column(
                'total_budget',
                sa.Numeric(precision=15, scale=2),
                nullable=True,  # Start as nullable for backfill
                server_default='0',
                comment='Total budget across all years (sum of planned amounts). Auto-calculated when years change, but can be manually updated.'
            )
        )

        # Backfill existing projects from year allocations
        # Calculate sum of planned amounts from aop_project_years for each project
        op.execute(text("""
            UPDATE aop_projects p
            SET total_budget = COALESCE(
                (
                    SELECT SUM(y.planned)
                    FROM aop_project_years y
                    WHERE y.project_id = p.id
                        AND y.deleted_at IS NULL
                ),
                0
            )
            WHERE total_budget IS NULL
        """))

        # Set NOT NULL constraint after backfill
        op.alter_column(
            'aop_projects',
            'total_budget',
            nullable=False,
            server_default='0'
        )
    else:
        # Column already exists - just ensure it has correct defaults and backfill any NULL values
        op.execute(text("""
            UPDATE aop_projects p
            SET total_budget = COALESCE(
                (
                    SELECT SUM(y.planned)
                    FROM aop_project_years y
                    WHERE y.project_id = p.id
                        AND y.deleted_at IS NULL
                ),
                0
            )
            WHERE total_budget IS NULL
        """))


def downgrade() -> None:
    # Remove total_budget column
    op.drop_column('aop_projects', 'total_budget')

