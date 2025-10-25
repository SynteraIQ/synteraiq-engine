"""add_standard_entity_mixin_to_cross_util

Adds StandardEntityMixin columns to cross_utilization_requests and cross_utilization_allocations tables.

Revision ID: a5c9b20f3b10
Revises: a1d809a8f0a7
Create Date: 2025-10-25 14:28:09.241506

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'a5c9b20f3b10'
down_revision: Union[str, None] = 'a1d809a8f0a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add StandardEntityMixin columns to cross_utilization_requests
    op.add_column('cross_utilization_requests', sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('cross_utilization_requests', sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column('cross_utilization_requests', sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column('cross_utilization_requests', sa.Column('deleted_by', postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column('cross_utilization_requests', sa.Column('delete_reason', sa.String(length=500), nullable=True))
    
    # Add foreign key constraints
    op.create_foreign_key(
        'fk_cross_util_requests_created_by',
        'cross_utilization_requests',
        'users',
        ['created_by'],
        ['id'],
        ondelete='SET NULL'
    )
    op.create_foreign_key(
        'fk_cross_util_requests_updated_by',
        'cross_utilization_requests',
        'users',
        ['updated_by'],
        ['id'],
        ondelete='SET NULL'
    )
    op.create_foreign_key(
        'fk_cross_util_requests_deleted_by',
        'cross_utilization_requests',
        'users',
        ['deleted_by'],
        ['id'],
        ondelete='SET NULL'
    )

    # Add StandardEntityMixin columns to cross_utilization_allocations
    op.add_column('cross_utilization_allocations', sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('cross_utilization_allocations', sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column('cross_utilization_allocations', sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column('cross_utilization_allocations', sa.Column('deleted_by', postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column('cross_utilization_allocations', sa.Column('delete_reason', sa.String(length=500), nullable=True))
    
    # Add foreign key constraints
    op.create_foreign_key(
        'fk_cross_util_allocations_created_by',
        'cross_utilization_allocations',
        'users',
        ['created_by'],
        ['id'],
        ondelete='SET NULL'
    )
    op.create_foreign_key(
        'fk_cross_util_allocations_updated_by',
        'cross_utilization_allocations',
        'users',
        ['updated_by'],
        ['id'],
        ondelete='SET NULL'
    )
    op.create_foreign_key(
        'fk_cross_util_allocations_deleted_by',
        'cross_utilization_allocations',
        'users',
        ['deleted_by'],
        ['id'],
        ondelete='SET NULL'
    )


def downgrade() -> None:
    # Drop foreign key constraints for cross_utilization_allocations
    op.drop_constraint('fk_cross_util_allocations_deleted_by', 'cross_utilization_allocations', type_='foreignkey')
    op.drop_constraint('fk_cross_util_allocations_updated_by', 'cross_utilization_allocations', type_='foreignkey')
    op.drop_constraint('fk_cross_util_allocations_created_by', 'cross_utilization_allocations', type_='foreignkey')
    
    # Drop StandardEntityMixin columns from cross_utilization_allocations
    op.drop_column('cross_utilization_allocations', 'delete_reason')
    op.drop_column('cross_utilization_allocations', 'deleted_by')
    op.drop_column('cross_utilization_allocations', 'updated_by')
    op.drop_column('cross_utilization_allocations', 'created_by')
    op.drop_column('cross_utilization_allocations', 'deleted_at')

    # Drop foreign key constraints for cross_utilization_requests
    op.drop_constraint('fk_cross_util_requests_deleted_by', 'cross_utilization_requests', type_='foreignkey')
    op.drop_constraint('fk_cross_util_requests_updated_by', 'cross_utilization_requests', type_='foreignkey')
    op.drop_constraint('fk_cross_util_requests_created_by', 'cross_utilization_requests', type_='foreignkey')
    
    # Drop StandardEntityMixin columns from cross_utilization_requests
    op.drop_column('cross_utilization_requests', 'delete_reason')
    op.drop_column('cross_utilization_requests', 'deleted_by')
    op.drop_column('cross_utilization_requests', 'updated_by')
    op.drop_column('cross_utilization_requests', 'created_by')
    op.drop_column('cross_utilization_requests', 'deleted_at')
