"""add_cross_util_fields_to_proposals

Revision ID: 771575e33abf
Revises: 0f23777447f4
Create Date: 2025-10-26 17:43:40.905938

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '771575e33abf'
down_revision: Union[str, None] = '0f23777447f4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add cross_util_type column
    op.add_column(
        'capex_proposals',
        sa.Column(
            'cross_util_type',
            sa.String(20),
            nullable=True,
            comment="Cross-utilization type: internal | external | none"
        )
    )

    # Add cross_util_initiator_selections column (JSONB for selections)
    op.add_column(
        'capex_proposals',
        sa.Column(
            'cross_util_initiator_selections',
            sa.dialects.postgresql.JSONB,
            nullable=True,
            comment="Initiator's project selections for internal cross-util"
        )
    )


def downgrade() -> None:
    op.drop_column('capex_proposals', 'cross_util_initiator_selections')
    op.drop_column('capex_proposals', 'cross_util_type')
