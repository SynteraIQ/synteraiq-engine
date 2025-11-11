"""add requesting_department_id and fiscal_year to cross_utilization_requests

Revision ID: add_cross_util_fields
Revises: 15da0db7295f
Create Date: 2025-11-07 10:00:00

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'add_cross_util_fields'
down_revision = '15da0db7295f'
branch_labels = None
depends_on = None


def upgrade():
    # Add requesting_department_id column
    op.add_column(
        'cross_utilization_requests',
        sa.Column(
            'requesting_department_id',
            sa.UUID(),
            sa.ForeignKey('departments.id', ondelete='SET NULL'),
            nullable=True,
            comment='Department of the requesting entity (for HOD resolution in cross-util workflow)'
        )
    )

    # Create index for requesting_department_id
    op.create_index(
        'ix_cross_utilization_requests_requesting_department_id',
        'cross_utilization_requests',
        ['requesting_department_id'],
        unique=False
    )

    # Add fiscal_year column
    op.add_column(
        'cross_utilization_requests',
        sa.Column(
            'fiscal_year',
            sa.Integer(),
            nullable=True,  # Temporarily nullable for migration
            comment='Fiscal year for this cross-utilization request'
        )
    )

    # Set fiscal_year to current year for existing records
    # Using SQL to extract year from created_at
    op.execute("""
        UPDATE cross_utilization_requests
        SET fiscal_year = EXTRACT(YEAR FROM created_at)::INTEGER
        WHERE fiscal_year IS NULL
    """)

    # Make fiscal_year NOT NULL after backfilling
    op.alter_column(
        'cross_utilization_requests',
        'fiscal_year',
        nullable=False
    )

    # Create index for fiscal_year
    op.create_index(
        'ix_cross_utilization_requests_fiscal_year',
        'cross_utilization_requests',
        ['fiscal_year'],
        unique=False
    )


def downgrade():
    # Drop indexes
    op.drop_index('ix_cross_utilization_requests_fiscal_year', table_name='cross_utilization_requests')
    op.drop_index('ix_cross_utilization_requests_requesting_department_id', table_name='cross_utilization_requests')

    # Drop columns
    op.drop_column('cross_utilization_requests', 'fiscal_year')
    op.drop_column('cross_utilization_requests', 'requesting_department_id')
