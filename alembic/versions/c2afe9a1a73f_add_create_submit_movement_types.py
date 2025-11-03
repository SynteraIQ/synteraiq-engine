"""add_create_submit_movement_types

Revision ID: c2afe9a1a73f
Revises: e690dbc3b89a
Create Date: 2025-11-02 20:58:54.293330

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c2afe9a1a73f'
down_revision: Union[str, None] = 'e690dbc3b89a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Drop the old check constraint
    op.drop_constraint(
        'chk_budget_movement_type',
        'capex_budget_movements',
        type_='check'
    )

    # Create new check constraint with 'create' and 'submit' added
    op.create_check_constraint(
        'chk_budget_movement_type',
        'capex_budget_movements',
        "movement_type IN ('create', 'submit', 'reserve', 'release', 'allocate', 'transfer_out', 'transfer_in', 'adjust', 'spend')"
    )


def downgrade() -> None:
    # Drop the new check constraint
    op.drop_constraint(
        'chk_budget_movement_type',
        'capex_budget_movements',
        type_='check'
    )

    # Restore old check constraint without 'create' and 'submit'
    op.create_check_constraint(
        'chk_budget_movement_type',
        'capex_budget_movements',
        "movement_type IN ('reserve', 'release', 'allocate', 'transfer_out', 'transfer_in', 'adjust', 'spend')"
    )
