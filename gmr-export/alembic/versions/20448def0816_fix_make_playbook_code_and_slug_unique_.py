"""fix: Make playbook code and slug unique per account

Revision ID: 20448def0816
Revises: create_budget_track
Create Date: 2025-10-29 19:22:39.447503

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '20448def0816'
down_revision: Union[str, None] = 'create_budget_track'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Drop existing global unique constraints
    op.drop_constraint('uq_playbooks_code', 'playbooks', type_='unique')
    op.drop_constraint('uq_playbooks_slug', 'playbooks', type_='unique')

    # Create composite unique constraints (scoped to account)
    op.create_unique_constraint('uq_playbooks_code_account', 'playbooks', ['code', 'account_id'])
    op.create_unique_constraint('uq_playbooks_slug_account', 'playbooks', ['slug', 'account_id'])


def downgrade() -> None:
    # Drop composite unique constraints
    op.drop_constraint('uq_playbooks_code_account', 'playbooks', type_='unique')
    op.drop_constraint('uq_playbooks_slug_account', 'playbooks', type_='unique')

    # Restore global unique constraints
    op.create_unique_constraint('uq_playbooks_code', 'playbooks', ['code'])
    op.create_unique_constraint('uq_playbooks_slug', 'playbooks', ['slug'])
