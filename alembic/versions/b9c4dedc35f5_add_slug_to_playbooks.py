"""add_slug_to_playbooks

Revision ID: b9c4dedc35f5
Revises: 299899763f4c
Create Date: 2025-10-29 11:02:34.320974

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b9c4dedc35f5'
down_revision: Union[str, None] = '299899763f4c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add slug column to playbooks table (nullable at first)
    op.add_column('playbooks',
        sa.Column('slug', sa.String(100), nullable=True)
    )

    # Populate slug from code for existing playbooks
    # Use code as default slug value
    op.execute("""
        UPDATE playbooks
        SET slug = code
        WHERE slug IS NULL
    """)

    # Make slug non-nullable after populating
    op.alter_column('playbooks', 'slug',
        existing_type=sa.String(100),
        nullable=False
    )

    # Add unique constraint
    op.create_unique_constraint('uq_playbooks_slug', 'playbooks', ['slug'])

    # Add index for better query performance
    op.create_index('ix_playbooks_slug', 'playbooks', ['slug'])


def downgrade() -> None:
    # Drop index
    op.drop_index('ix_playbooks_slug', table_name='playbooks')

    # Drop unique constraint
    op.drop_constraint('uq_playbooks_slug', 'playbooks', type_='unique')

    # Drop column
    op.drop_column('playbooks', 'slug')
