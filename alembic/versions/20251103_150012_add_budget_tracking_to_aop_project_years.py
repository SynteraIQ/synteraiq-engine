"""add budget tracking to aop_project_years

Revision ID: 20251103_150012
Revises: (get from alembic current)
Create Date: 2025-11-03 15:00:12

Add allocated_amount and reserved_amount columns to aop_project_years table
to track budget allocation when proposals are created and submitted.

This enables:
- Tracking draft proposal allocations (allocated_amount)
- Tracking submitted proposal reservations (reserved_amount)
- Calculating available budget at project level
- Proper budget visibility in AOP project UI

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '20251103_150012'
down_revision = None  # TODO: Update this to the latest migration
branch_labels = None
depends_on = None


def upgrade():
    """Add budget tracking columns to aop_project_years"""

    # Add allocated_amount column (for draft proposals)
    op.add_column(
        'aop_project_years',
        sa.Column(
            'allocated_amount',
            sa.DECIMAL(precision=15, scale=2),
            nullable=False,
            server_default='0',
            comment='Amount allocated to draft proposals (budget requested)'
        )
    )

    # Add reserved_amount column (for submitted proposals)
    op.add_column(
        'aop_project_years',
        sa.Column(
            'reserved_amount',
            sa.DECIMAL(precision=15, scale=2),
            nullable=False,
            server_default='0',
            comment='Amount reserved by submitted/pending proposals'
        )
    )

    # Add check constraints
    op.create_check_constraint(
        'ck_aop_year_non_negative_allocated',
        'aop_project_years',
        'allocated_amount >= 0'
    )

    op.create_check_constraint(
        'ck_aop_year_non_negative_reserved',
        'aop_project_years',
        'reserved_amount >= 0'
    )

    # Add check constraint: allocated + reserved + actuals should not exceed planned
    # This prevents over-allocation
    op.create_check_constraint(
        'ck_aop_year_budget_not_exceeded',
        'aop_project_years',
        '(allocated_amount + reserved_amount + actuals_till_date) <= planned'
    )

    # Create index for budget queries
    op.create_index(
        'ix_aop_project_years_budget_tracking',
        'aop_project_years',
        ['project_id', 'fiscal_year'],
        postgresql_include=['allocated_amount', 'reserved_amount', 'planned', 'actuals_till_date']
    )


def downgrade():
    """Remove budget tracking columns from aop_project_years"""

    # Drop index
    op.drop_index('ix_aop_project_years_budget_tracking', table_name='aop_project_years')

    # Drop check constraints
    op.drop_constraint('ck_aop_year_budget_not_exceeded', 'aop_project_years', type_='check')
    op.drop_constraint('ck_aop_year_non_negative_reserved', 'aop_project_years', type_='check')
    op.drop_constraint('ck_aop_year_non_negative_allocated', 'aop_project_years', type_='check')

    # Drop columns
    op.drop_column('aop_project_years', 'reserved_amount')
    op.drop_column('aop_project_years', 'allocated_amount')

