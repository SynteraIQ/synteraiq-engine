"""make_proposal_id_nullable_in_budget_movements

Revision ID: 7ce1d4d34ef3
Revises: 7a68c9750c54
Create Date: 2025-12-02 21:11:39.563777

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7ce1d4d34ef3'
down_revision: Union[str, None] = '7a68c9750c54'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Make proposal_id nullable to support non-proposal budget movements
    # (e.g., AOP sync operations, manual adjustments)
    op.execute('ALTER TABLE capex_budget_movements ALTER COLUMN proposal_id DROP NOT NULL')


def downgrade() -> None:
    # Revert proposal_id to NOT NULL
    # Note: This will fail if there are NULL values in the column
    op.execute('ALTER TABLE capex_budget_movements ALTER COLUMN proposal_id SET NOT NULL')
