"""Replace uq_budget_allocation with partial unique indexes (project vs dept-level).

Revision ID: 20260325_ba_partial_uq
Revises: 20260324_ba_currency
Create Date: 2026-03-25

The previous unique constraint (account, workspace, FY, department, category, type)
allowed only one BudgetAllocation per department per fiscal year. AOP requires one
row per (aop_project_id, fiscal_year). This migration:

1. Removes duplicate rows (keeping the oldest by created_at, then id).
2. Drops uq_budget_allocation.
3. Adds:
   - uq_budget_allocation_aop_project_fy: UNIQUE (aop_project_id, fiscal_year)
     WHERE aop_project_id IS NOT NULL
   - uq_budget_allocation_dept_natural: UNIQUE (account_id, workspace_id,
     fiscal_year, department_id, category, budget_type) WHERE aop_project_id IS NULL
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260325_ba_partial_uq"
down_revision: Union[str, None] = "20260324_ba_currency"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1) Dedupe project-scoped rows (should be rare)
    op.execute(
        sa.text(
            """
            DELETE FROM budget_allocations ba
            WHERE ba.aop_project_id IS NOT NULL
              AND ba.id IN (
                SELECT id FROM (
                  SELECT id,
                         ROW_NUMBER() OVER (
                           PARTITION BY aop_project_id, fiscal_year
                           ORDER BY created_at NULLS LAST, id
                         ) AS rn
                  FROM budget_allocations
                  WHERE aop_project_id IS NOT NULL
                ) sub
                WHERE sub.rn > 1
              );
            """
        )
    )

    # 2) Dedupe department / non-project rows (natural key) where aop_project_id IS NULL
    op.execute(
        sa.text(
            """
            DELETE FROM budget_allocations ba
            WHERE ba.aop_project_id IS NULL
              AND ba.id IN (
                SELECT id FROM (
                  SELECT id,
                         ROW_NUMBER() OVER (
                           PARTITION BY account_id, workspace_id, fiscal_year,
                                        department_id, category, budget_type
                           ORDER BY created_at NULLS LAST, id
                         ) AS rn
                  FROM budget_allocations
                  WHERE aop_project_id IS NULL
                ) sub
                WHERE sub.rn > 1
              );
            """
        )
    )

    # 3) Drop old constraint
    op.drop_constraint("uq_budget_allocation", "budget_allocations", type_="unique")

    # 4) Partial unique: one allocation per AOP project per fiscal year
    op.create_index(
        "uq_budget_allocation_aop_project_fy",
        "budget_allocations",
        ["aop_project_id", "fiscal_year"],
        unique=True,
        postgresql_where=sa.text("aop_project_id IS NOT NULL"),
    )

    # 5) Partial unique: department-level bucket when not tied to an AOP project
    op.create_index(
        "uq_budget_allocation_dept_natural",
        "budget_allocations",
        [
            "account_id",
            "workspace_id",
            "fiscal_year",
            "department_id",
            "category",
            "budget_type",
        ],
        unique=True,
        postgresql_where=sa.text("aop_project_id IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_budget_allocation_dept_natural", table_name="budget_allocations")
    op.drop_index("uq_budget_allocation_aop_project_fy", table_name="budget_allocations")

    op.create_unique_constraint(
        "uq_budget_allocation",
        "budget_allocations",
        [
            "account_id",
            "workspace_id",
            "fiscal_year",
            "department_id",
            "category",
            "budget_type",
        ],
    )
