"""add_rbac_extensions_to_user_roles

Revision ID: rbac_extensions
Revises: add_workspace_workspace_id
Create Date: 2025-09-03 12:45:00.000000

Add extended RBAC fields to user_roles table for comprehensive permission management.
Adds scope, resource_type, resource_id, assigned_by, assigned_at, and expires_at fields.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'rbac_extensions'
down_revision: Union[str, None] = 'add_workspace_workspace_id'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add extended RBAC fields to user_roles table"""
    
    # Add scope column with default value
    op.add_column('user_roles', sa.Column('scope', sa.String(length=50), nullable=False, server_default='account'))
    
    # Add resource-level permission columns
    op.add_column('user_roles', sa.Column('resource_type', sa.String(length=100), nullable=True))
    op.add_column('user_roles', sa.Column('resource_id', postgresql.UUID(as_uuid=True), nullable=True))
    
    # Add assignment tracking columns
    op.add_column('user_roles', sa.Column('assigned_by', postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column('user_roles', sa.Column('assigned_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')))
    op.add_column('user_roles', sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True))
    
    # Add foreign key constraint for assigned_by
    op.create_foreign_key(
        'fk_user_roles_assigned_by', 
        'user_roles', 
        'users', 
        ['assigned_by'], 
        ['id'],
        ondelete='SET NULL'
    )
    
    # Add indexes for better query performance
    op.create_index('ix_user_roles_scope', 'user_roles', ['scope'])
    op.create_index('ix_user_roles_resource_type', 'user_roles', ['resource_type'])
    op.create_index('ix_user_roles_resource_id', 'user_roles', ['resource_id'])
    op.create_index('ix_user_roles_assigned_by', 'user_roles', ['assigned_by'])
    op.create_index('ix_user_roles_assigned_at', 'user_roles', ['assigned_at'])
    op.create_index('ix_user_roles_expires_at', 'user_roles', ['expires_at'])
    
    # Update existing records to have assigned_at from created_at
    op.execute("""
        UPDATE user_roles 
        SET assigned_at = COALESCE(created_at, now())
        WHERE assigned_at IS NULL
    """)


def downgrade() -> None:
    """Remove extended RBAC fields from user_roles table"""
    
    # Drop indexes
    op.drop_index('ix_user_roles_expires_at', table_name='user_roles')
    op.drop_index('ix_user_roles_assigned_at', table_name='user_roles')
    op.drop_index('ix_user_roles_assigned_by', table_name='user_roles')
    op.drop_index('ix_user_roles_resource_id', table_name='user_roles')
    op.drop_index('ix_user_roles_resource_type', table_name='user_roles')
    op.drop_index('ix_user_roles_scope', table_name='user_roles')
    
    # Drop foreign key constraint
    op.drop_constraint('fk_user_roles_assigned_by', 'user_roles', type_='foreignkey')
    
    # Drop columns
    op.drop_column('user_roles', 'expires_at')
    op.drop_column('user_roles', 'assigned_at')
    op.drop_column('user_roles', 'assigned_by')
    op.drop_column('user_roles', 'resource_id')
    op.drop_column('user_roles', 'resource_type')
    op.drop_column('user_roles', 'scope')