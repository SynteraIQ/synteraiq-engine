"""add aop_project_year_id to capex_budget_movements

Revision ID: 20251107_add_budget_movement_project_year
Revises: add_temporal_workflow_id
Create Date: 2025-11-07 12:00:00

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision = '20251107_add_budget_movement_project_year'
down_revision = 'add_temporal_workflow_id'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'capex_budget_movements',
        sa.Column(
            'aop_project_year_id',
            postgresql.UUID(as_uuid=True),
            nullable=True,
            comment='AOP project year affected by this movement'
        )
    )

    op.create_index(
        'ix_capex_budget_movements_aop_project_year_id',
        'capex_budget_movements',
        ['aop_project_year_id'],
        unique=False
    )

    op.create_foreign_key(
        'fk_capex_budget_movements_aop_project_year_id',
        'capex_budget_movements',
        'aop_project_years',
        ['aop_project_year_id'],
        ['id'],
        ondelete='SET NULL'
    )


def downgrade():
    op.drop_constraint(
        'fk_capex_budget_movements_aop_project_year_id',
        'capex_budget_movements',
        type_='foreignkey'
    )
    op.drop_index('ix_capex_budget_movements_aop_project_year_id', table_name='capex_budget_movements')
    op.drop_column('capex_budget_movements', 'aop_project_year_id')
