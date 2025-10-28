"""add_account_id_to_cross_utilization_allocations

Revision ID: 726f1f4aafa6
Revises: 1a4d09008895
Create Date: 2025-10-28 13:21:01.589550

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '726f1f4aafa6'
down_revision: Union[str, None] = '1a4d09008895'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add account_id column to cross_utilization_allocations
    op.add_column('cross_utilization_allocations',
                  sa.Column('account_id', sa.UUID(), nullable=True))
    
    # Populate account_id from the related request
    op.execute("""
        UPDATE cross_utilization_allocations AS alloc
        SET account_id = req.account_id
        FROM cross_utilization_requests AS req
        WHERE alloc.request_id = req.id
    """)
    
    # Make account_id NOT NULL after populating
    op.alter_column('cross_utilization_allocations', 'account_id',
                    nullable=False)
    
    # Add foreign key constraint
    op.create_foreign_key('fk_cross_util_alloc_accounts',
                         'cross_utilization_allocations', 'accounts',
                         ['account_id'], ['id'],
                         ondelete='RESTRICT')
    
    # Add index
    op.create_index('ix_cross_utilization_allocations_account_id',
                   'cross_utilization_allocations', ['account_id'])


def downgrade() -> None:
    # Remove index
    op.drop_index('ix_cross_utilization_allocations_account_id',
                 'cross_utilization_allocations')
    
    # Remove foreign key
    op.drop_constraint('fk_cross_util_alloc_accounts',
                      'cross_utilization_allocations', type_='foreignkey')
    
    # Remove column
    op.drop_column('cross_utilization_allocations', 'account_id')
