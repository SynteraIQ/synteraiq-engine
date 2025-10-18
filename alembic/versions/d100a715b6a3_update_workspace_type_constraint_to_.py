"""Update workspace type constraint to include legacy values

Revision ID: d100a715b6a3
Revises: 96dea54e0426
Create Date: 2025-10-17 22:02:35.061129

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd100a715b6a3'
down_revision: Union[str, None] = '96dea54e0426'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Drop the old constraint
    op.drop_constraint('ck_workspace_type_valid', 'workspaces', type_='check')

    # Add the new constraint with legacy types included
    op.create_check_constraint(
        'ck_workspace_type_valid',
        'workspaces',
        "type IN ('individual', 'business', 'enterprise', 'demo', 'internal', 'location', 'division', 'business_unit', 'department', 'team', 'function', 'cost_center')"
    )


def downgrade() -> None:
    # Drop the new constraint
    op.drop_constraint('ck_workspace_type_valid', 'workspaces', type_='check')

    # Restore the old constraint (without legacy types)
    op.create_check_constraint(
        'ck_workspace_type_valid',
        'workspaces',
        "type IN ('location', 'division', 'business_unit', 'department', 'team', 'function', 'cost_center')"
    )
