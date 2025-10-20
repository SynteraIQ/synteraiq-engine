"""add_workspace_id_to_departments

Revision ID: fb1a7a2df8a0
Revises: 9194e9b48e93
Create Date: 2025-10-19 19:11:40.831399

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'fb1a7a2df8a0'
down_revision: Union[str, None] = '9194e9b48e93'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add workspace_id column to departments table (idempotent)
    conn = op.get_bind()

    # Check if column exists
    result = conn.execute(sa.text("""
        SELECT column_name
        FROM information_schema.columns
        WHERE table_name='departments' AND column_name='workspace_id'
    """))

    if not result.fetchone():
        op.add_column('departments', sa.Column('workspace_id', sa.UUID(), nullable=True))
        op.create_foreign_key(
            'fk_departments_workspace_id',
            'departments', 'workspaces',
            ['workspace_id'], ['id'],
            ondelete='SET NULL'
        )
        op.create_index('ix_department_workspace', 'departments', ['workspace_id'])


def downgrade() -> None:
    # Remove workspace_id column from departments table (idempotent)
    conn = op.get_bind()

    # Check if column exists
    result = conn.execute(sa.text("""
        SELECT column_name
        FROM information_schema.columns
        WHERE table_name='departments' AND column_name='workspace_id'
    """))

    if result.fetchone():
        # Drop index first (if exists)
        try:
            op.drop_index('ix_department_workspace', 'departments')
        except:
            pass

        # Drop foreign key (if exists)
        try:
            op.drop_constraint('fk_departments_workspace_id', 'departments', type_='foreignkey')
        except:
            pass

        # Drop column
        op.drop_column('departments', 'workspace_id')
