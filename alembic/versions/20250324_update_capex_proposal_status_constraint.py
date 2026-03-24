"""Update capex_proposals status check constraint to include 'withdrawn' and 'failed'

Revision ID: 20250324_capex_status
Revises: 20250316_ndl
Create Date: 2025-03-24

The original migration created the constraint with:
    ('draft', 'submitted', 'pending_approval', 'approved', 'rejected', 'on_hold', 'cancelled')

The entity model now expects:
    ('draft', 'pending_approval', 'approved', 'rejected', 'on_hold', 'cancelled', 'withdrawn', 'failed')

SQLAlchemy may have auto-prefixed the constraint name with the table name,
so we drop both possible names.
"""
from typing import Sequence, Union

from alembic import op


revision: str = "20250324_capex_status"
down_revision: Union[str, None] = "20250316_ndl"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE capex_proposals
        DROP CONSTRAINT IF EXISTS ck_capex_valid_status;

        ALTER TABLE capex_proposals
        DROP CONSTRAINT IF EXISTS ck_capex_proposals_ck_capex_valid_status;
        """
    )

    op.create_check_constraint(
        "ck_capex_valid_status",
        "capex_proposals",
        "status IN ('draft', 'pending_approval', 'approved', 'rejected', "
        "'on_hold', 'cancelled', 'withdrawn', 'failed')",
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE capex_proposals
        DROP CONSTRAINT IF EXISTS ck_capex_valid_status;

        ALTER TABLE capex_proposals
        DROP CONSTRAINT IF EXISTS ck_capex_proposals_ck_capex_valid_status;
        """
    )

    op.create_check_constraint(
        "ck_capex_valid_status",
        "capex_proposals",
        "status IN ('draft', 'submitted', 'pending_approval', 'approved', "
        "'rejected', 'on_hold', 'cancelled')",
    )
