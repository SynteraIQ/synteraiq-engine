"""add_parent_proposal_id_to_capex_proposals

Revision ID: 20250223_add_parent
Revises: bd31282c0e1f
Create Date: 2025-02-23

Adds parent_proposal_id to capex_proposals for linked workflow when
final approver sets approved_amount different from requested amount.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '20250223_add_parent'
down_revision: Union[str, None] = 'bd31282c0e1f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'capex_proposals',
        sa.Column(
            'parent_proposal_id',
            sa.UUID(),
            sa.ForeignKey('capex_proposals.id', ondelete='SET NULL'),
            nullable=True,
            comment="Parent proposal when created from final approver's approved_amount override"
        )
    )


def downgrade() -> None:
    op.drop_column('capex_proposals', 'parent_proposal_id')
