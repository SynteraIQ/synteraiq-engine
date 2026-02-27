"""add_budget_type_to_aop_projects

Revision ID: 20250224_budget_type
Revises: 20250223_add_parent
Create Date: 2025-02-24

Add budget_type to aop_projects (budgeted | unbudgeted) for Unbudgeted workflow v2.
Existing rows get default 'budgeted'.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '20250224_budget_type'
down_revision: Union[str, None] = '20250223_add_parent'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'aop_projects',
        sa.Column(
            'budget_type',
            sa.String(20),
            nullable=False,
            server_default='budgeted',
            comment='Budgeted or Unbudgeted project'
        )
    )
    op.create_check_constraint(
        'ck_aop_project_budget_type',
        'aop_projects',
        "budget_type IN ('budgeted', 'unbudgeted')"
    )


def downgrade() -> None:
    op.drop_constraint('ck_aop_project_budget_type', 'aop_projects', type_='check')
    op.drop_column('aop_projects', 'budget_type')
