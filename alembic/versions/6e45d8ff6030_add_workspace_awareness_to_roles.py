"""Add workspace awareness to roles

Revision ID: 6e45d8ff6030
Revises: 29ae6d91911b
Create Date: 2025-09-22 13:45:36.774950

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '6e45d8ff6030'
down_revision: Union[str, None] = '29ae6d91911b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add workspace awareness to roles table
    op.add_column('roles', sa.Column('workspace_id', sa.UUID(), nullable=True))
    op.add_column('roles', sa.Column('parent_role_id', sa.UUID(), nullable=True))
    op.add_column('roles', sa.Column('role_level', sa.String(length=20), nullable=False, server_default='custom'))

    # Add foreign keys
    op.create_foreign_key('fk_roles_workspace_id', 'roles', 'workspaces', ['workspace_id'], ['id'], ondelete='CASCADE')
    op.create_foreign_key('fk_roles_parent_role_id', 'roles', 'roles', ['parent_role_id'], ['id'], ondelete='SET NULL')

    # Update unique constraints - drop old ones
    op.drop_constraint('uq_roles_account_slug', 'roles', type_='unique')
    op.drop_constraint('uq_roles_account_name', 'roles', type_='unique')
    op.drop_index('ux_roles_account_lower_slug', table_name='roles')

    # Create new unique constraints with workspace support
    op.create_unique_constraint('uq_roles_account_workspace_slug', 'roles', ['account_id', 'workspace_id', 'slug'])
    op.create_unique_constraint('uq_roles_account_workspace_name', 'roles', ['account_id', 'workspace_id', 'name'])

    # Add indexes
    op.create_index('ix_roles_workspace_id', 'roles', ['workspace_id'])
    op.create_index('ix_roles_parent_role_id', 'roles', ['parent_role_id'])
    op.create_index('ix_roles_role_level', 'roles', ['role_level'])

    # Add check constraints
    op.create_check_constraint('ck_roles_valid_level', 'roles', "role_level IN ('admin', 'manager', 'user', 'viewer', 'custom')")
    op.create_check_constraint('ck_roles_no_self_parent', 'roles', 'parent_role_id != id')

    # Add scope fields to user_roles table
    op.add_column('user_roles', sa.Column('scope_type', sa.String(length=50), nullable=True))
    op.add_column('user_roles', sa.Column('scope_id', sa.UUID(), nullable=True))

    # Add delegation fields to user_roles table
    op.add_column('user_roles', sa.Column('is_delegated', sa.Boolean(), nullable=False, server_default='false'))
    op.add_column('user_roles', sa.Column('delegation_chain', sa.String(length=500), nullable=True))

    # Migrate existing data
    op.execute("""
        UPDATE user_roles
        SET scope_type = 'account',
            scope_id = account_id
        WHERE scope_id IS NULL
    """)

    # Make scope fields required
    op.alter_column('user_roles', 'scope_type', nullable=False)
    op.alter_column('user_roles', 'scope_id', nullable=False)

    # Add check constraints for user_roles
    op.create_check_constraint(
        'ck_user_roles_scope_type',
        'user_roles',
        "scope_type IN ('account', 'workspace', 'resource')"
    )


def downgrade() -> None:
    # Remove check constraints from user_roles
    op.drop_constraint('ck_user_roles_scope_type', 'user_roles', type_='check')

    # Remove delegation columns from user_roles (if they exist)
    try:
        op.drop_column('user_roles', 'delegation_chain')
    except:
        pass  # Column might not exist
    try:
        op.drop_column('user_roles', 'is_delegated')
    except:
        pass  # Column might not exist

    # Remove scope columns from user_roles
    op.drop_column('user_roles', 'scope_id')
    op.drop_column('user_roles', 'scope_type')

    # Remove check constraints from roles
    op.drop_constraint('ck_roles_no_self_parent', 'roles', type_='check')
    op.drop_constraint('ck_roles_valid_level', 'roles', type_='check')

    # Remove indexes
    op.drop_index('ix_roles_role_level', table_name='roles')
    op.drop_index('ix_roles_parent_role_id', table_name='roles')
    op.drop_index('ix_roles_workspace_id', table_name='roles')

    # Remove unique constraints
    op.drop_constraint('uq_roles_account_workspace_name', 'roles', type_='unique')
    op.drop_constraint('uq_roles_account_workspace_slug', 'roles', type_='unique')

    # Restore old unique constraints
    op.create_index('ux_roles_account_lower_slug', 'roles', ['account_id', sa.text('lower(slug)')], unique=True)
    op.create_unique_constraint('uq_roles_account_name', 'roles', ['account_id', 'name'])
    op.create_unique_constraint('uq_roles_account_slug', 'roles', ['account_id', 'slug'])

    # Remove foreign keys
    op.drop_constraint('fk_roles_parent_role_id', 'roles', type_='foreignkey')
    op.drop_constraint('fk_roles_workspace_id', 'roles', type_='foreignkey')

    # Remove columns from roles
    op.drop_column('roles', 'role_level')
    op.drop_column('roles', 'parent_role_id')
    op.drop_column('roles', 'workspace_id')
