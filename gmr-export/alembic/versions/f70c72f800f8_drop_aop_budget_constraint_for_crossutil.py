"""drop_aop_budget_constraint_for_crossutil

Revision ID: f70c72f800f8
Revises: c3fccfa1ffed
Create Date: 2025-11-13 23:50:38.395420

CONTEXT:
--------
Dropping the check constraint ck_aop_year_budget_not_exceeded from aop_project_years table
to unblock cross-utilization proposals.

PROBLEM:
--------
The constraint `(allocated_amount + reserved_amount + actuals_till_date) <= planned` prevents
cross-utilization proposals from over-reserving budget when requesting department has insufficient
budget. For cross-util proposals, we need to reserve the FULL amount (e.g. 100L) even when the
requesting department only has 30L available, because the shortfall (70L) will be covered by
donor departments.

CURRENT ARCHITECTURE ISSUE:
---------------------------
We have dual budget tracking:
1. budget_allocations table (transactional/operational - single source of truth)
2. aop_project_years table (reporting/display layer)

Both tables track reserved_amount and allocated_amount, creating sync issues and constraint conflicts.

SHORT-TERM FIX (This Migration):
---------------------------------
Remove the constraint to allow cross-util over-reservation.

LONG-TERM PLAN (Future Refactoring):
-------------------------------------
See /docs/architecture/BUDGET_TRACKING_REFACTORING.md for complete refactoring plan.
Goal: Make aop_project_years.reserved_amount and allocated_amount computed/derived fields
from budget_allocations table, eliminating dual tracking and sync issues.

TECHNICAL DEBT:
---------------
- mutation_service.py still updates both tables (4 locations)
- Need to refactor to single source of truth (budget_allocations)
- Need to make aop_project_years a reporting view

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f70c72f800f8'
down_revision: Union[str, None] = 'c3fccfa1ffed'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Drop the budget constraint that prevents cross-util over-reservation
    op.drop_constraint(
        'ck_aop_year_budget_not_exceeded',
        'aop_project_years',
        type_='check'
    )


def downgrade() -> None:
    # Recreate the constraint if rolling back
    # Note: This will fail if there are existing over-reservations in the database
    op.create_check_constraint(
        'ck_aop_year_budget_not_exceeded',
        'aop_project_years',
        '(allocated_amount + reserved_amount + actuals_till_date) <= planned'
    )
