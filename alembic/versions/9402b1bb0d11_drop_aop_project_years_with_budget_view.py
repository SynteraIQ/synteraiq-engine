"""drop_aop_project_years_with_budget_view

Revision ID: 9402b1bb0d11
Revises: 20251129162811
Create Date: 2025-12-01 19:00:30.379999

Remove the aop_project_years_with_budget view that was part of an incomplete refactoring.
The view was created to compute reserved_amount and allocated_amount from budget_allocations,
but the refactoring was never completed and created a split-brain architecture issue.

Going forward, aop_project_years table columns (reserved_amount, allocated_amount) are the
single source of truth and are updated directly by all budget mutation operations.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9402b1bb0d11'
down_revision: Union[str, None] = '20251129162811'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Drop the aop_project_years_with_budget view."""
    op.execute("DROP VIEW IF EXISTS aop_project_years_with_budget CASCADE;")


def downgrade() -> None:
    """Recreate the view if needed for rollback."""
    op.execute("""
        CREATE OR REPLACE VIEW aop_project_years_with_budget AS
        SELECT
            apy.id,
            apy.account_id,
            apy.project_id,
            apy.fiscal_year,
            apy.planned,
            apy.approved,
            apy.actuals_till_date,
            apy.estimate,
            apy.likely,
            apy.upload_unit,
            apy.created_at,
            apy.updated_at,
            apy.created_by,
            apy.updated_by,
            -- Original fields (for backwards compatibility during transition)
            apy.reserved_amount as original_reserved_amount,
            apy.allocated_amount as original_allocated_amount,
            -- Computed fields from budget_allocations (single source of truth)
            COALESCE(SUM(
                CASE
                    WHEN ba.entity_type = 'CapExProposal'
                    THEN ba.reserved
                    ELSE 0
                END
            ), 0) as reserved_amount,
            COALESCE(SUM(ba.allocated_amount), 0) as allocated_amount,
            -- Computed available amount
            (apy.planned -
             COALESCE(SUM(ba.allocated_amount), 0) -
             COALESCE(SUM(
                CASE
                    WHEN ba.entity_type = 'CapExProposal'
                    THEN ba.reserved
                    ELSE 0
                END
            ), 0) -
             COALESCE(apy.actuals_till_date, 0)
            ) as available_amount
        FROM aop_project_years apy
        LEFT JOIN budget_allocations ba
            ON ba.aop_project_id = apy.project_id
            AND ba.fiscal_year = apy.fiscal_year
            AND ba.account_id = apy.account_id
        GROUP BY
            apy.id,
            apy.account_id,
            apy.project_id,
            apy.fiscal_year,
            apy.planned,
            apy.approved,
            apy.actuals_till_date,
            apy.estimate,
            apy.likely,
            apy.upload_unit,
            apy.created_at,
            apy.updated_at,
            apy.created_by,
            apy.updated_by,
            apy.reserved_amount,
            apy.allocated_amount;
    """)
