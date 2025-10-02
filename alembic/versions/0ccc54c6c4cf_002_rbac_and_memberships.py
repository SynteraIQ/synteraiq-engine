"""002 rbac and memberships

Revision ID: 0ccc54c6c4cf
Revises: 96f459647a52
Create Date: 2025-08-23 21:23:27.417235

RBAC (Role-Based Access Control) and membership entities with audit logs:
- permissions: System permission definitions
- roles: Role definitions
- role_permissions: Maps roles to permissions
- user_roles: Assigns roles to users with scope
- account_memberships: Maps users to accounts
- workspace_memberships: Maps users to workspaces
- *_audit_logs: Audit trail for roles and memberships

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0ccc54c6c4cf'
down_revision: Union[str, None] = '96f459647a52'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create permissions table (account-scoped for multi-tenancy)
    op.create_table('permissions',
        sa.Column('key', sa.String(length=128), nullable=False),
        sa.Column('description', sa.String(length=255), nullable=True),
        sa.Column('account_id', sa.UUID(), nullable=False, comment='Tenant/Account owner'),
        sa.Column('created_by', sa.UUID(), nullable=True, comment='User ID who created this record (no FK constraint)'),
        sa.Column('updated_by', sa.UUID(), nullable=True, comment='User ID who last updated this record (no FK constraint)'),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True, comment='Soft delete timestamp'),
        sa.Column('deleted_by', sa.UUID(), nullable=True, comment='User who deleted this record'),
        sa.Column('delete_reason', sa.String(length=500), nullable=True, comment='Reason for deletion'),
        sa.CheckConstraint("key ~ '^[a-z0-9._]+$'", name='ck_permissions_key_format'),
        sa.CheckConstraint('length(key) >= 3', name='ck_permissions_key_min_length'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name='fk_permissions_account', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['deleted_by'], ['users.id'], name='fk_permissions_deleted_by', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name='pk_permissions'),
        sa.UniqueConstraint('account_id', 'key', name='uq_permissions_account_key'),
        comment='Permission definitions for RBAC system (account-scoped)'
    )
    op.create_index('ix_permissions_account_id', 'permissions', ['account_id'], unique=False)
    op.create_index('ix_permissions_created_at', 'permissions', ['created_at'], unique=False)
    op.create_index('ix_permissions_created_by', 'permissions', ['created_by'], unique=False)
    op.create_index('ix_permissions_deleted_at', 'permissions', ['deleted_at'], unique=False)
    op.create_index('ix_permissions_updated_by', 'permissions', ['updated_by'], unique=False)
    op.create_index('ux_permissions_account_lower_key', 'permissions', ['account_id', sa.text('lower(key)')], unique=True)
    
    # Create roles table (account-scoped for multi-tenancy)
    op.create_table('roles',
        sa.Column('name', sa.String(length=64), nullable=False),
        sa.Column('slug', sa.String(length=64), nullable=False),
        sa.Column('description', sa.String(length=255), nullable=True),
        sa.Column('account_id', sa.UUID(), nullable=False, comment='Tenant/Account owner'),
        sa.Column('created_by', sa.UUID(), nullable=True, comment='User ID who created this record (no FK constraint)'),
        sa.Column('updated_by', sa.UUID(), nullable=True, comment='User ID who last updated this record (no FK constraint)'),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True, comment='Soft delete timestamp'),
        sa.Column('deleted_by', sa.UUID(), nullable=True, comment='User who deleted this record'),
        sa.Column('delete_reason', sa.String(length=500), nullable=True, comment='Reason for deletion'),
        sa.CheckConstraint('length(name) >= 2', name='ck_roles_name_min_length'),
        sa.CheckConstraint('length(slug) >= 2', name='ck_roles_slug_min_length'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name='fk_roles_account', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['deleted_by'], ['users.id'], name='fk_roles_deleted_by', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name='pk_roles'),
        sa.UniqueConstraint('account_id', 'name', name='uq_roles_account_name'),
        sa.UniqueConstraint('account_id', 'slug', name='uq_roles_account_slug'),
        comment='Role definitions for RBAC system (account-scoped)'
    )
    op.create_index('ix_roles_account_id', 'roles', ['account_id'], unique=False)
    op.create_index('ix_roles_created_at', 'roles', ['created_at'], unique=False)
    op.create_index('ix_roles_created_by', 'roles', ['created_by'], unique=False)
    op.create_index('ix_roles_deleted_at', 'roles', ['deleted_at'], unique=False)
    op.create_index('ix_roles_updated_by', 'roles', ['updated_by'], unique=False)
    op.create_index('ux_roles_account_lower_slug', 'roles', ['account_id', sa.text('lower(slug)')], unique=True)
    
    # Create role_permissions junction table
    op.create_table('role_permissions',
        sa.Column('role_id', sa.UUID(), nullable=False),
        sa.Column('permission_id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.Column('created_by', sa.UUID(), nullable=True, comment='User ID who created this record (no FK constraint)'),
        sa.Column('updated_by', sa.UUID(), nullable=True, comment='User ID who updated this record (no FK constraint)'),
        sa.ForeignKeyConstraint(['permission_id'], ['permissions.id'], name='fk_role_permissions_permission', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['role_id'], ['roles.id'], name='fk_role_permissions_role', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('role_id', 'permission_id', name='pk_role_permissions'),
        comment='Maps roles to permissions'
    )
    op.create_index('ix_role_permissions_created_by', 'role_permissions', ['created_by'], unique=False)
    op.create_index('ix_role_permissions_permission_id', 'role_permissions', ['permission_id'], unique=False)
    op.create_index('ix_role_permissions_role_id', 'role_permissions', ['role_id'], unique=False)
    op.create_index('ix_role_permissions_updated_by', 'role_permissions', ['updated_by'], unique=False)
    
    # Create account_memberships table
    op.create_table('account_memberships',
        sa.Column('account_id', sa.UUID(), nullable=False),
        sa.Column('user_id', sa.UUID(), nullable=False),
        sa.Column('username', sa.String(length=100), nullable=True),
        sa.Column('display_name_override', sa.String(length=255), nullable=True),
        sa.Column('role_hint', sa.String(length=64), nullable=True),
        sa.Column('status', sa.String(length=32), server_default=sa.text("'active'"), nullable=False),
        sa.Column('attributes', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('created_by', sa.UUID(), nullable=True, comment='User ID who created this record (no FK constraint)'),
        sa.Column('updated_by', sa.UUID(), nullable=True, comment='User ID who last updated this record (no FK constraint)'),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True, comment='Soft delete timestamp'),
        sa.Column('deleted_by', sa.UUID(), nullable=True, comment='User who deleted this record'),
        sa.Column('delete_reason', sa.String(length=500), nullable=True, comment='Reason for deletion'),
        sa.CheckConstraint("status in ('active','invited','suspended')", name='ck_account_memberships_status_known'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name='fk_account_memberships_account', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['deleted_by'], ['users.id'], name='fk_account_memberships_deleted_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_account_memberships_user', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='pk_account_memberships'),
        sa.UniqueConstraint('account_id', 'user_id', name='uq_account_memberships_account_user'),
        comment='Maps users to accounts with membership metadata'
    )
    op.create_index('ix_account_memberships_account_id', 'account_memberships', ['account_id'], unique=False)
    op.create_index('ix_account_memberships_active', 'account_memberships', ['account_id', 'status', 'deleted_at'], unique=False)
    op.create_index('ix_account_memberships_created_at', 'account_memberships', ['created_at'], unique=False)
    op.create_index('ix_account_memberships_created_by', 'account_memberships', ['created_by'], unique=False)
    op.create_index('ix_account_memberships_deleted_at', 'account_memberships', ['deleted_at'], unique=False)
    op.create_index('ix_account_memberships_status', 'account_memberships', ['status'], unique=False)
    op.create_index('ix_account_memberships_updated_by', 'account_memberships', ['updated_by'], unique=False)
    op.create_index('ix_account_memberships_user_id', 'account_memberships', ['user_id'], unique=False)
    op.create_index('ux_account_memberships_account_lower_username', 'account_memberships', ['account_id', sa.text('lower(username)')], unique=True)
    
    # Create workspace_memberships table
    op.create_table('workspace_memberships',
        sa.Column('workspace_id', sa.UUID(), nullable=False),
        sa.Column('user_id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('joined_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.UUID(), nullable=True, comment='User ID who created this record (no FK constraint)'),
        sa.Column('updated_by', sa.UUID(), nullable=True, comment='User ID who updated this record (no FK constraint)'),
        sa.Column('status', sa.String(length=32), server_default=sa.text("'active'"), nullable=False),
        sa.Column('attributes', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.CheckConstraint("status in ('active','invited','suspended')", name='ck_ws_memberships_status_known'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_workspace_memberships_user', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name='fk_workspace_memberships_workspace', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('workspace_id', 'user_id', name='pk_workspace_memberships'),
        comment='Maps users to workspaces within accounts'
    )
    op.create_index('ix_workspace_memberships_created_by', 'workspace_memberships', ['created_by'], unique=False)
    op.create_index('ix_workspace_memberships_updated_by', 'workspace_memberships', ['updated_by'], unique=False)
    op.create_index('ix_ws_memberships_active', 'workspace_memberships', ['workspace_id', 'status'], unique=False)
    op.create_index('ix_ws_memberships_joined_at', 'workspace_memberships', ['joined_at'], unique=False)
    op.create_index('ix_ws_memberships_status', 'workspace_memberships', ['status'], unique=False)
    op.create_index('ix_ws_memberships_user_id', 'workspace_memberships', ['user_id'], unique=False)
    op.create_index('ix_ws_memberships_workspace_id', 'workspace_memberships', ['workspace_id'], unique=False)
    
    # Create user_roles table
    op.create_table('user_roles',
        sa.Column('user_id', sa.UUID(), nullable=False),
        sa.Column('role_id', sa.UUID(), nullable=False),
        sa.Column('account_id', sa.UUID(), nullable=True),
        sa.Column('workspace_id', sa.UUID(), nullable=True),
        sa.Column('created_by', sa.UUID(), nullable=True, comment='User ID who created this record (no FK constraint)'),
        sa.Column('updated_by', sa.UUID(), nullable=True, comment='User ID who last updated this record (no FK constraint)'),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True, comment='Soft delete timestamp'),
        sa.Column('deleted_by', sa.UUID(), nullable=True, comment='User who deleted this record'),
        sa.Column('delete_reason', sa.String(length=500), nullable=True, comment='Reason for deletion'),
        sa.CheckConstraint('(account_id IS NULL) OR (workspace_id IS NULL)', name='ck_user_roles_single_scope'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name='fk_user_roles_account', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['deleted_by'], ['users.id'], name='fk_user_roles_deleted_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['role_id'], ['roles.id'], name='fk_user_roles_role', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_user_roles_user', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name='fk_user_roles_workspace', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='pk_user_roles'),
        sa.UniqueConstraint('user_id', 'role_id', 'account_id', 'workspace_id', name='uq_user_roles_user_role_scope'),
        comment='Maps users to roles with scope (global, account, or workspace)'
    )
    op.create_index('ix_user_roles_account_id', 'user_roles', ['account_id'], unique=False)
    op.create_index('ix_user_roles_created_at', 'user_roles', ['created_at'], unique=False)
    op.create_index('ix_user_roles_created_by', 'user_roles', ['created_by'], unique=False)
    op.create_index('ix_user_roles_deleted_at', 'user_roles', ['deleted_at'], unique=False)
    op.create_index('ix_user_roles_role_id', 'user_roles', ['role_id'], unique=False)
    op.create_index('ix_user_roles_updated_by', 'user_roles', ['updated_by'], unique=False)
    op.create_index('ix_user_roles_user_id', 'user_roles', ['user_id'], unique=False)
    op.create_index('ix_user_roles_workspace_id', 'user_roles', ['workspace_id'], unique=False)
    
    # Create role_audit_logs table
    op.create_table('role_audit_logs',
        sa.Column('entity_id', sa.UUID(), nullable=False),
        sa.Column('action', sa.String(length=50), nullable=False),
        sa.Column('changed_by', sa.UUID(), nullable=False),
        sa.Column('changed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('old_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('new_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('session_id', sa.String(length=100), nullable=True),
        sa.Column('request_id', sa.String(length=100), nullable=True),
        sa.Column('ip_address', sa.String(length=45), nullable=True),
        sa.Column('user_agent', sa.Text(), nullable=True),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['changed_by'], ['users.id'], name='fk_role_audit_logs_user', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['entity_id'], ['roles.id'], name='fk_role_audit_logs_entity', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='pk_role_audit_logs'),
        comment='Audit trail for role changes'
    )
    op.create_index('ix_role_audit_action', 'role_audit_logs', ['action'], unique=False)
    op.create_index('ix_role_audit_changed_at', 'role_audit_logs', ['changed_at'], unique=False)
    op.create_index('ix_role_audit_changed_by', 'role_audit_logs', ['changed_by'], unique=False)
    op.create_index('ix_role_audit_entity_id', 'role_audit_logs', ['entity_id'], unique=False)
    
    # Create account_membership_audit_logs table
    op.create_table('account_membership_audit_logs',
        sa.Column('entity_id', sa.UUID(), nullable=False),
        sa.Column('action', sa.String(length=50), nullable=False),
        sa.Column('changed_by', sa.UUID(), nullable=False),
        sa.Column('changed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('old_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('new_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('session_id', sa.String(length=100), nullable=True),
        sa.Column('request_id', sa.String(length=100), nullable=True),
        sa.Column('ip_address', sa.String(length=45), nullable=True),
        sa.Column('user_agent', sa.Text(), nullable=True),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['changed_by'], ['users.id'], name='fk_account_membership_audit_user', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['entity_id'], ['account_memberships.id'], name='fk_account_membership_audit_entity', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='pk_account_membership_audit_logs'),
        comment='Audit trail for account membership changes'
    )
    op.create_index('ix_acc_membership_audit_action', 'account_membership_audit_logs', ['action'], unique=False)
    op.create_index('ix_acc_membership_audit_changed_at', 'account_membership_audit_logs', ['changed_at'], unique=False)
    op.create_index('ix_acc_membership_audit_changed_by', 'account_membership_audit_logs', ['changed_by'], unique=False)
    op.create_index('ix_acc_membership_audit_entity_id', 'account_membership_audit_logs', ['entity_id'], unique=False)
    
    # Create workspace_membership_audit_logs table
    op.create_table('workspace_membership_audit_logs',
        sa.Column('entity_id', sa.UUID(), nullable=False),
        sa.Column('action', sa.String(length=50), nullable=False),
        sa.Column('changed_by', sa.UUID(), nullable=False),
        sa.Column('changed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('old_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('new_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('session_id', sa.String(length=100), nullable=True),
        sa.Column('request_id', sa.String(length=100), nullable=True),
        sa.Column('ip_address', sa.String(length=45), nullable=True),
        sa.Column('user_agent', sa.Text(), nullable=True),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['changed_by'], ['users.id'], name='fk_ws_membership_audit_user', ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id', name='pk_workspace_membership_audit_logs'),
        comment='Audit trail for workspace membership changes (entity_id is composite key serialized)'
    )
    op.create_index('ix_ws_membership_audit_action', 'workspace_membership_audit_logs', ['action'], unique=False)
    op.create_index('ix_ws_membership_audit_changed_at', 'workspace_membership_audit_logs', ['changed_at'], unique=False)
    op.create_index('ix_ws_membership_audit_changed_by', 'workspace_membership_audit_logs', ['changed_by'], unique=False)
    op.create_index('ix_ws_membership_audit_entity_id', 'workspace_membership_audit_logs', ['entity_id'], unique=False)


def downgrade() -> None:
    # Drop audit tables first
    op.drop_table('workspace_membership_audit_logs')
    op.drop_table('account_membership_audit_logs')
    op.drop_table('role_audit_logs')
    
    # Drop main tables in reverse order of creation
    op.drop_table('user_roles')
    op.drop_table('workspace_memberships')
    op.drop_table('account_memberships')
    op.drop_table('role_permissions')
    op.drop_table('roles')
    op.drop_table('permissions')
