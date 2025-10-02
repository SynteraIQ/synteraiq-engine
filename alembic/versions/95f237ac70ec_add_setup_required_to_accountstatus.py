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
    # No-op migration
    # Note: Account status is stored as VARCHAR(50), not as an enum type.
    # The AccountStatus enum in Python code provides application-level validation.
    # Database accepts any string value, so no migration needed for new status values.
    pass


def downgrade() -> None:
    # No-op downgrade
    pass
