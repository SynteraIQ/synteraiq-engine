"""001_core_entities - Account, User, Workspace, Department, Roles

Revision ID: 5e6061db66ab
Revises:
Create Date: 2025-08-18 20:54:35.960483

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5e6061db66ab'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create accounts table
    op.create_table('accounts',
        sa.Column('id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('slug', sa.String(100), nullable=False),
        sa.Column('display_name', sa.String(255), nullable=False),
        sa.Column('description', sa.String(500), nullable=True),
        sa.Column('type', sa.String(50), nullable=False, default='BUSINESS'),
        sa.Column('tax_id', sa.String(50), nullable=True),
        sa.Column('industry', sa.String(50), nullable=True),
        sa.Column('company_size', sa.String(20), nullable=True),
        sa.Column('regulatory_region', sa.String(50), nullable=True),
        sa.Column('primary_email', sa.String(255), nullable=True),
        sa.Column('primary_phone', sa.String(50), nullable=True),
        sa.Column('status', sa.String(50), nullable=False, default='ACTIVE'),
        sa.Column('country', sa.String(3), nullable=False, default='IND'),
        sa.Column('currency', sa.String(10), nullable=False, default='INR'),
        sa.Column('timezone', sa.String(50), nullable=False, default='Asia/Kolkata'),
        sa.Column('language', sa.String(10), nullable=False, default='en-IN'),
        sa.Column('subscription_tier', sa.String(50), nullable=False, default='trial'),
        sa.Column('max_workspaces', sa.Integer(), nullable=False, default=10),
        sa.Column('max_users', sa.Integer(), nullable=False, default=50),
        sa.Column('ui_labels', sa.JSON(), nullable=False, default={}),
        sa.Column('settings', sa.JSON(), nullable=False, default={}),
        sa.Column('metadata', sa.JSON(), nullable=False, default={}),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('slug'),
        sa.UniqueConstraint('tax_id'),
        sa.Index('ix_accounts_status', 'status'),
        sa.Index('ix_accounts_type', 'type')
    )

    # Create workspaces table
    op.create_table('workspaces',
        sa.Column('id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('slug', sa.String(100), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('type', sa.String(50), nullable=False, default='TEAM'),
        sa.Column('display_name_override', sa.String(100), nullable=True),
        sa.Column('parent_id', sa.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id']),
        sa.ForeignKeyConstraint(['parent_id'], ['workspaces.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('account_id', 'slug', name='uq_workspace_account_slug'),
        sa.Index('ix_workspaces_name', 'name'),
        sa.Index('ix_workspaces_slug', 'slug')
    )

    # Create departments table
    op.create_table('departments',
        sa.Column('id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('workspace_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('code', sa.String(20), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, default=True),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id']),
        sa.PrimaryKeyConstraint('id')
    )

    # Create users table
    op.create_table('users',
        sa.Column('id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('email', sa.String(255), nullable=False),
        sa.Column('username', sa.String(100), nullable=True),
        sa.Column('password_hash', sa.String(255), nullable=True),
        sa.Column('first_name', sa.String(100), nullable=False),
        sa.Column('last_name', sa.String(100), nullable=False),
        sa.Column('display_name', sa.String(255), nullable=True),
        sa.Column('avatar_url', sa.String(500), nullable=True),
        sa.Column('status', sa.String(20), nullable=False, default='ACTIVE'),
        sa.Column('email_verified', sa.Boolean(), nullable=False, default=False),
        sa.Column('last_login_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_login_ip', sa.String(45), nullable=True),
        sa.Column('failed_login_attempts', sa.Integer(), nullable=False, default=0),
        sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True),
        sa.Column('preferences', sa.JSON(), nullable=False, default={}),
        sa.Column('notification_settings', sa.JSON(), nullable=False, default={}),
        sa.Column('sso_provider', sa.String(50), nullable=True),
        sa.Column('sso_id', sa.String(255), nullable=True),
        sa.Column('metadata', sa.JSON(), nullable=False, default={}),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.Index('ix_users_email', 'email'),
        sa.Index('ix_users_status', 'status'),
        sa.Index('ix_users_account_email', 'account_id', 'email', unique=True),
        sa.Index('ix_users_account_username', 'account_id', 'username', unique=True)
    )

    # Create roles table
    op.create_table('roles',
        sa.Column('id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('display_name', sa.String(), nullable=True),
        sa.Column('description', sa.String()),
        sa.Column('account_id', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('permissions', sa.JSON(), nullable=False, default=[]),
        sa.Column('parent_role_id', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('approval_level', sa.Integer(), nullable=True),
        sa.Column('is_system', sa.Boolean(), nullable=False, default=False),
        sa.Column('is_active', sa.Boolean(), nullable=False, default=True),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id']),
        sa.ForeignKeyConstraint(['parent_role_id'], ['roles.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.Index('ix_roles_account_id', 'account_id')
    )

    # Create permissions table
    op.create_table('permissions',
        sa.Column('id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('resource', sa.String(50), nullable=False),
        sa.Column('action', sa.String(50), nullable=False),
        sa.Column('scope', sa.String(20), nullable=False, default='ACCOUNT'),
        sa.Column('description', sa.String(255), nullable=True),
        sa.Column('is_system', sa.Boolean(), nullable=False, default=False),
        sa.Column('is_active', sa.Boolean(), nullable=False, default=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('resource', 'action', 'scope', name='uq_permission_resource_action_scope'),
        sa.Index('ix_permissions_resource', 'resource'),
        sa.Index('ix_permissions_scope', 'scope')
    )

    # Create user_roles table
    op.create_table('user_roles',
        sa.Column('id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('user_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('role_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('scope', sa.String(20), nullable=False),
        sa.Column('account_id', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('workspace_id', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('assigned_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('granted_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('granted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, default=True),
        sa.CheckConstraint(
            "(scope = 'GLOBAL' AND account_id IS NULL AND workspace_id IS NULL) OR "
            "(scope = 'ACCOUNT' AND account_id IS NOT NULL AND workspace_id IS NULL) OR "
            "(scope = 'WORKSPACE' AND account_id IS NOT NULL AND workspace_id IS NOT NULL)",
            name='ck_user_role_scope_validity'
        ),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id']),
        sa.ForeignKeyConstraint(['assigned_by'], ['users.id']),
        sa.ForeignKeyConstraint(['role_id'], ['roles.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'role_id', 'account_id', 'workspace_id', name='uq_user_role_scope'),
        sa.Index('ix_user_roles_user_id', 'user_id'),
        sa.Index('ix_user_roles_role_id', 'role_id'),
        sa.Index('ix_user_roles_account_id', 'account_id')
    )


def downgrade() -> None:
    op.drop_table('user_roles')
    op.drop_table('permissions')
    op.drop_table('roles')
    op.drop_table('users')
    op.drop_table('departments')
    op.drop_table('workspaces')
    op.drop_table('accounts')
