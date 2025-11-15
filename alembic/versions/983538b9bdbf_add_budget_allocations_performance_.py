"""add_budget_allocations_performance_indexes

Revision ID: 983538b9bdbf
Revises: f70c72f800f8
Create Date: 2025-01-14 20:00:00.000000

Add performance indexes to budget_allocations table to support:
1. AOP project budget queries (aop_project_id)
2. Fiscal year + project composite queries
3. Polymorphic entity queries (entity_type, entity_id)

These indexes improve query performance for the budget tracking refactoring
where aop_project_years budget fields will be computed from budget_allocations.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '983538b9bdbf'
down_revision: Union[str, None] = 'f70c72f800f8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add index on aop_project_id for project budget lookups
    op.create_index(
        'ix_budget_allocations_aop_project_id',
        'budget_allocations',
        ['aop_project_id'],
        unique=False
    )

    # Add composite index on (fiscal_year, aop_project_id) for project-year queries
    # This supports the view JOIN and common query pattern
    op.create_index(
        'ix_budget_allocations_fiscal_year_project',
        'budget_allocations',
        ['fiscal_year', 'aop_project_id'],
        unique=False
    )

    # Add composite index on (entity_type, entity_id) for polymorphic queries
    # Supports cross-util donor/recipient lookups
    op.create_index(
        'ix_budget_allocations_entity_polymorphic',
        'budget_allocations',
        ['entity_type', 'entity_id'],
        unique=False
    )

    # Create view for computed budget fields from budget_allocations
    # This makes aop_project_years.reserved_amount and allocated_amount computed/derived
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
            apy.likely,
            apy.upload_unit,
            apy.currency,
            apy.exchange_rate,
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
            AND ba.deleted_at IS NULL
        GROUP BY
            apy.id,
            apy.account_id,
            apy.project_id,
            apy.fiscal_year,
            apy.planned,
            apy.approved,
            apy.actuals_till_date,
            apy.likely,
            apy.upload_unit,
            apy.currency,
            apy.exchange_rate,
            apy.created_at,
            apy.updated_at,
            apy.created_by,
            apy.updated_by,
            apy.reserved_amount,
            apy.allocated_amount
    """)


def downgrade() -> None:
    # Drop view first
    op.execute("DROP VIEW IF EXISTS aop_project_years_with_budget")

    # Drop indexes in reverse order
    op.drop_index('ix_budget_allocations_entity_polymorphic', table_name='budget_allocations')
    op.drop_index('ix_budget_allocations_fiscal_year_project', table_name='budget_allocations')
    op.drop_index('ix_budget_allocations_aop_project_id', table_name='budget_allocations')
