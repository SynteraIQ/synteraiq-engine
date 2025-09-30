"""add_department_id_to_kb_items

Revision ID: 8758229a1875
Revises: 9b2a0b5c6a1a
Create Date: 2025-09-30 14:56:06.208734

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '8758229a1875'
down_revision: Union[str, None] = '9b2a0b5c6a1a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add department_id column to kb_items table."""

    # Add department_id column to kb_items table
    op.add_column('kb_items',
        sa.Column('department_id',
                  sa.UUID(),
                  nullable=True,
                  comment='Department this document belongs to')
    )

    # Create index for performance
    op.create_index(op.f('ix_kb_items_department_id'), 'kb_items', ['department_id'], unique=False)

    # Create foreign key constraint
    op.create_foreign_key(op.f('fk_kb_items_departments'),
                          'kb_items',
                          'departments',
                          ['department_id'],
                          ['id'],
                          ondelete='SET NULL')


def downgrade() -> None:
    """Remove department_id column from kb_items table."""

    # Drop foreign key constraint
    op.drop_constraint(op.f('fk_kb_items_departments'), 'kb_items', type_='foreignkey')

    # Drop index
    op.drop_index(op.f('ix_kb_items_department_id'), table_name='kb_items')

    # Drop column
    op.drop_column('kb_items', 'department_id')