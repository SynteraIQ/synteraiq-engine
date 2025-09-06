"""add_roles_is_system_and_backfill

Revision ID: 8171775301b0
Revises: 95f237ac70ec
Create Date: 2025-09-05 23:38:14.306978

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '8171775301b0'
down_revision: Union[str, None] = '95f237ac70ec'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add is_system column to roles if not exists
    # Check if column exists first
    conn = op.get_bind()
    result = conn.execute(sa.text(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name = 'roles' AND column_name = 'is_system'"
    ))
    if not result.fetchone():
        op.add_column('roles', sa.Column('is_system', sa.Boolean(), nullable=False, server_default=sa.false()))

    # Backfill protected slugs as system roles
    protected_slugs = (
        'account_owner', 'workspace_admin', 'member',
        'capex_admin', 'proposal_initiator', 'approver'
    )
    op.execute(
        sa.text(
            "UPDATE roles SET is_system = TRUE WHERE slug = ANY(:slugs)"
        ).bindparams(slugs=list(protected_slugs))
    )


def downgrade() -> None:
    # Safe to drop column (will remove the marker)
    # Check if column exists first
    conn = op.get_bind()
    result = conn.execute(sa.text(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name = 'roles' AND column_name = 'is_system'"
    ))
    if result.fetchone():
        op.drop_column('roles', 'is_system')
