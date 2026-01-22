"""relax_budget_movement_constraints_for_aop_sync

Revision ID: bd31282c0e1f
Revises: 7ce1d4d34ef3
Create Date: 2025-12-02 21:15:08.503900

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'bd31282c0e1f'
down_revision: Union[str, None] = '7ce1d4d34ef3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Drop existing check constraints using raw SQL
    op.execute('ALTER TABLE capex_budget_movements DROP CONSTRAINT ck_capex_budget_movements_chk_budget_movement_positive_amount')
    op.execute('ALTER TABLE capex_budget_movements DROP CONSTRAINT ck_capex_budget_movements_chk_budget_movement_type')

    # Recreate amount constraint to allow >= 0 (include zero for sync operations)
    op.execute(
        "ALTER TABLE capex_budget_movements ADD CONSTRAINT chk_budget_movement_positive_amount CHECK (amount >= 0)"
    )

    # Recreate movement type constraint with 'sync_from_aop' added
    op.execute(
        "ALTER TABLE capex_budget_movements ADD CONSTRAINT chk_budget_movement_type "
        "CHECK (movement_type IN ('create', 'submit', 'reserve', 'release', 'allocate', 'transfer_out', 'transfer_in', 'adjust', 'spend', 'sync_from_aop'))"
    )


def downgrade() -> None:
    # Drop modified constraints using raw SQL
    op.execute('ALTER TABLE capex_budget_movements DROP CONSTRAINT chk_budget_movement_positive_amount')
    op.execute('ALTER TABLE capex_budget_movements DROP CONSTRAINT chk_budget_movement_type')

    # Restore original constraints
    op.execute(
        "ALTER TABLE capex_budget_movements ADD CONSTRAINT ck_capex_budget_movements_chk_budget_movement_positive_amount CHECK (amount > 0)"
    )

    op.execute(
        "ALTER TABLE capex_budget_movements ADD CONSTRAINT ck_capex_budget_movements_chk_budget_movement_type "
        "CHECK (movement_type IN ('create', 'submit', 'reserve', 'release', 'allocate', 'transfer_out', 'transfer_in', 'adjust', 'spend'))"
    )
