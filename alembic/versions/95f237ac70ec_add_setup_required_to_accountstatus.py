"""add_setup_required_to_accountstatus

Revision ID: 95f237ac70ec
Revises: e6392f86a1c6
Create Date: 2025-09-05 14:13:17.499559

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '95f237ac70ec'
down_revision: Union[str, None] = 'e6392f86a1c6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add SETUP_REQUIRED to accountstatus enum if not present
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1
                FROM pg_type t
                JOIN pg_enum e ON t.oid = e.enumtypid
                WHERE t.typname = 'accountstatus'
                AND e.enumlabel = 'SETUP_REQUIRED'
            ) THEN
                ALTER TYPE accountstatus ADD VALUE 'SETUP_REQUIRED';
            END IF;
        END$$;
        """
    )


def downgrade() -> None:
    # Cannot easily remove enum value in Postgres; noop downgrade
    pass
