"""001 core entities

Revision ID: 96f459647a52
Revises: 
Create Date: 2025-08-23 21:23:17.657772

Core platform entities and their audit logs:
- accounts: Multi-tenant customer organizations
- users: Global user identities
- workspaces: Logical containers within accounts
- departments: Organizational units for hierarchy
- *_audit_logs: Audit trail for each entity type

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '96f459647a52'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create users table first (no dependencies)
    op.create_table('users',
        sa.Column('email', sa.String(length=255), nullable=False),
        sa.Column('password_hash', sa.String(length=255), nullable=True),
        sa.Column('first_name', sa.String(length=100), nullable=False),
        sa.Column('last_name', sa.String(length=100), nullable=False),
        sa.Column('display_name', sa.String(length=255), nullable=True),
        sa.Column('avatar_url', sa.String(length=500), nullable=True),
        sa.Column('status', sa.String(length=20), server_default=sa.text("'active'"), nullable=False),
        sa.Column('email_verified', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('last_login_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('settings', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('created_by', sa.UUID(), nullable=True, comment='User ID who created this record (no FK constraint)'),
        sa.Column('updated_by', sa.UUID(), nullable=True, comment='User ID who last updated this record (no FK constraint)'),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True, comment='Soft delete timestamp'),
        sa.Column('deleted_by', sa.UUID(), nullable=True, comment='User who deleted this record'),
        sa.Column('delete_reason', sa.String(length=500), nullable=True, comment='Reason for deletion'),
        sa.CheckConstraint("email LIKE '%%@%%'", name='ck_users_email_format'),
        sa.CheckConstraint("status in ('active','inactive','suspended','deleted')", name='ck_users_status_known'),
        sa.CheckConstraint('length(email) >= 3', name='ck_users_email_min_length'),
        sa.ForeignKeyConstraint(['deleted_by'], ['users.id'], name='fk_users_deleted_by', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name='pk_users'),
        comment='Global user identities with authentication and profile data'
    )
    
    # Create indexes for users
    op.create_index('ix_users_active', 'users', ['status', 'email_verified'], unique=False)
    op.create_index('ix_users_created_at', 'users', ['created_at'], unique=False)
    op.create_index('ix_users_created_by', 'users', ['created_by'], unique=False)
    op.create_index('ix_users_deleted_at', 'users', ['deleted_at'], unique=False)
    op.create_index('ix_users_email_verified', 'users', ['email_verified'], unique=False)
    op.create_index('ix_users_last_login', 'users', ['last_login_at'], unique=False)
    op.create_index('ix_users_status', 'users', ['status'], unique=False)
    op.create_index('ix_users_unverified', 'users', ['email_verified', 'created_at'], unique=False)
    op.create_index('ix_users_updated_by', 'users', ['updated_by'], unique=False)
    op.create_index('ux_users_lower_email', 'users', [sa.text('lower(email)')], unique=True)
    
    # Create accounts table
    op.create_table('accounts',
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('slug', sa.String(length=100), nullable=False),
        sa.Column('display_name', sa.String(length=255), nullable=False),
        sa.Column('description', sa.String(length=500), nullable=True),
        sa.Column('type', sa.String(length=50), server_default=sa.text("'business'"), nullable=False),
        sa.Column('status', sa.String(length=50), server_default=sa.text("'active'"), nullable=False),
        sa.Column('tax_id', sa.String(length=50), nullable=True),
        sa.Column('industry', sa.String(length=50), nullable=True),
        sa.Column('company_size', sa.String(length=20), nullable=True),
        sa.Column('regulatory_region', sa.String(length=50), nullable=True),
        sa.Column('primary_email', sa.String(length=255), nullable=True),
        sa.Column('primary_phone', sa.String(length=50), nullable=True),
        sa.Column('country', sa.String(length=3), server_default=sa.text("'IND'"), nullable=False),
        sa.Column('currency', sa.String(length=10), server_default=sa.text("'INR'"), nullable=False),
        sa.Column('timezone', sa.String(length=50), server_default=sa.text("'Asia/Kolkata'"), nullable=False),
        sa.Column('language', sa.String(length=10), server_default=sa.text("'en-IN'"), nullable=False),
        sa.Column('subscription_tier', sa.String(length=50), server_default=sa.text("'trial'"), nullable=False),
        sa.Column('max_workspaces', sa.Integer(), server_default=sa.text('10'), nullable=False),
        sa.Column('max_users', sa.Integer(), server_default=sa.text('50'), nullable=False),
        sa.Column('ui_labels', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('settings', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('config', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('created_by', sa.UUID(), nullable=True, comment='User ID who created this record (no FK constraint)'),
        sa.Column('updated_by', sa.UUID(), nullable=True, comment='User ID who last updated this record (no FK constraint)'),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True, comment='Soft delete timestamp'),
        sa.Column('deleted_by', sa.UUID(), nullable=True, comment='User who deleted this record'),
        sa.Column('delete_reason', sa.String(length=500), nullable=True, comment='Reason for deletion'),
        sa.CheckConstraint('length(name) >= 2', name='ck_accounts_name_min_length'),
        sa.CheckConstraint('length(slug) >= 3', name='ck_accounts_slug_min_length'),
        sa.CheckConstraint('max_users >= 0', name='ck_accounts_max_users_nonneg'),
        sa.CheckConstraint('max_workspaces >= 0', name='ck_accounts_max_workspaces_nonneg'),
        sa.ForeignKeyConstraint(['deleted_by'], ['users.id'], name='fk_accounts_deleted_by', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name='pk_accounts'),
        sa.UniqueConstraint('tax_id', name='uq_accounts_tax_id'),
        comment='Multi-tenant accounts representing customer organizations'
    )
    
    # Create indexes for accounts
    op.create_index('ix_accounts_active', 'accounts', ['status', 'created_at'], unique=False)
    op.create_index('ix_accounts_created_at', 'accounts', ['created_at'], unique=False)
    op.create_index('ix_accounts_created_by', 'accounts', ['created_by'], unique=False)
    op.create_index('ix_accounts_deleted_at', 'accounts', ['deleted_at'], unique=False)
    op.create_index('ix_accounts_name', 'accounts', ['name'], unique=False)
    op.create_index('ix_accounts_primary_email', 'accounts', ['primary_email'], unique=False)
    op.create_index('ix_accounts_slug', 'accounts', ['slug'], unique=False)
    op.create_index('ix_accounts_status', 'accounts', ['status'], unique=False)
    op.create_index('ix_accounts_status_type', 'accounts', ['status', 'type'], unique=False)
    op.create_index('ix_accounts_subscription_tier', 'accounts', ['subscription_tier'], unique=False)
    op.create_index('ix_accounts_trial', 'accounts', ['subscription_tier', 'created_at'], unique=False)
    op.create_index('ix_accounts_type', 'accounts', ['type'], unique=False)
    op.create_index('ix_accounts_updated_by', 'accounts', ['updated_by'], unique=False)
    op.create_index('ux_accounts_lower_slug', 'accounts', [sa.text('lower(slug)')], unique=True)
    
    # Create workspaces table
    op.create_table('workspaces',
        sa.Column('account_id', sa.UUID(), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('slug', sa.String(length=100), nullable=False),
        sa.Column('description', sa.String(length=500), nullable=True),
        sa.Column('is_default', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('created_by', sa.UUID(), nullable=True, comment='User ID who created this record (no FK constraint)'),
        sa.Column('updated_by', sa.UUID(), nullable=True, comment='User ID who last updated this record (no FK constraint)'),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True, comment='Soft delete timestamp'),
        sa.Column('deleted_by', sa.UUID(), nullable=True, comment='User who deleted this record'),
        sa.Column('delete_reason', sa.String(length=500), nullable=True, comment='Reason for deletion'),
        sa.CheckConstraint('length(name) >= 2', name='ck_workspaces_name_min_length'),
        sa.CheckConstraint('length(slug) >= 2', name='ck_workspaces_slug_min_length'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name='fk_workspaces_account', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['deleted_by'], ['users.id'], name='fk_workspaces_deleted_by', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name='pk_workspaces'),
        sa.UniqueConstraint('account_id', 'slug', name='uq_workspaces_account_slug'),
        comment='Workspaces for organizing resources within accounts'
    )
    
    # Create indexes for workspaces
    op.create_index('ix_workspaces_account_id', 'workspaces', ['account_id'], unique=False)
    op.create_index('ix_workspaces_active', 'workspaces', ['account_id', 'deleted_at'], unique=False)
    op.create_index('ix_workspaces_created_at', 'workspaces', ['created_at'], unique=False)
    op.create_index('ix_workspaces_created_by', 'workspaces', ['created_by'], unique=False)
    op.create_index('ix_workspaces_default', 'workspaces', ['account_id', 'is_default'], unique=False)
    op.create_index('ix_workspaces_deleted_at', 'workspaces', ['deleted_at'], unique=False)
    op.create_index('ix_workspaces_name', 'workspaces', ['name'], unique=False)
    op.create_index('ix_workspaces_updated_by', 'workspaces', ['updated_by'], unique=False)
    op.create_index('ux_workspaces_account_lower_slug', 'workspaces', ['account_id', sa.text('lower(slug)')], unique=True)
    
    # Create departments table
    op.create_table('departments',
        sa.Column('code', sa.String(length=50), nullable=False, comment='Unique department code within account'),
        sa.Column('name', sa.String(length=255), nullable=False, comment='Department name'),
        sa.Column('description', sa.Text(), nullable=True, comment='Department description'),
        sa.Column('parent_id', sa.UUID(), nullable=True, comment='Parent department for hierarchical structure'),
        sa.Column('manager_id', sa.UUID(), nullable=True, comment='Department manager/head'),
        sa.Column('cost_center', sa.String(length=50), nullable=True, comment='Cost center code for financial tracking'),
        sa.Column('annual_budget', sa.String(length=50), nullable=True, comment='Annual budget allocation (stored as string for flexibility)'),
        sa.Column('currency', sa.String(length=3), nullable=False, comment='Default currency for department'),
        sa.Column('is_active', sa.Boolean(), nullable=False, comment='Whether department is active'),
        sa.Column('email', sa.String(length=255), nullable=True, comment='Department contact email'),
        sa.Column('phone', sa.String(length=50), nullable=True, comment='Department contact phone'),
        sa.Column('location', sa.String(length=255), nullable=True, comment='Physical location of department'),
        sa.Column('metadata', sa.Text(), nullable=True, comment='Additional department metadata in JSON format'),
        sa.Column('created_by', sa.UUID(), nullable=True, comment='User ID who created this record (no FK constraint)'),
        sa.Column('updated_by', sa.UUID(), nullable=True, comment='User ID who last updated this record (no FK constraint)'),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('account_id', sa.UUID(), nullable=False, comment='Tenant/Account owner'),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True, comment='Soft delete timestamp'),
        sa.Column('deleted_by', sa.UUID(), nullable=True, comment='User who deleted this record'),
        sa.Column('delete_reason', sa.String(length=500), nullable=True, comment='Reason for deletion'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name='fk_departments_account', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['deleted_by'], ['users.id'], name='fk_departments_deleted_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['manager_id'], ['users.id'], name='fk_departments_manager', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['parent_id'], ['departments.id'], name='fk_departments_parent', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name='pk_departments'),
        sa.UniqueConstraint('account_id', 'code', name='uq_department_account_code')
    )
    
    # Create indexes for departments
    op.create_index('ix_department_account_id', 'departments', ['account_id'], unique=False)
    op.create_index('ix_department_is_active', 'departments', ['is_active'], unique=False)
    op.create_index('ix_department_parent', 'departments', ['parent_id'], unique=False)
    op.create_index('ix_departments_created_by', 'departments', ['created_by'], unique=False)
    op.create_index('ix_departments_deleted_at', 'departments', ['deleted_at'], unique=False)
    op.create_index('ix_departments_updated_by', 'departments', ['updated_by'], unique=False)
    
    # Create account_audit_logs table
    op.create_table('account_audit_logs',
        sa.Column('entity_id', sa.UUID(), nullable=False),
        sa.Column('action', sa.String(length=50), nullable=False),
        sa.Column('performed_by', sa.UUID(), nullable=True),
        sa.Column('performed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('old_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('new_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('session_id', sa.String(length=100), nullable=True),
        sa.Column('request_id', sa.String(length=100), nullable=True),
        sa.Column('ip_address', sa.String(length=45), nullable=True),
        sa.Column('user_agent', sa.Text(), nullable=True),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['performed_by'], ['users.id'], name='fk_account_audit_logs_user', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['entity_id'], ['accounts.id'], name='fk_account_audit_logs_entity', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='pk_account_audit_logs'),
        comment='Audit trail for account changes'
    )
    op.create_index('ix_account_audit_action', 'account_audit_logs', ['action'], unique=False)
    op.create_index('ix_account_audit_performed_at', 'account_audit_logs', ['performed_at'], unique=False)
    op.create_index('ix_account_audit_performed_by', 'account_audit_logs', ['performed_by'], unique=False)
    op.create_index('ix_account_audit_entity_id', 'account_audit_logs', ['entity_id'], unique=False)
    
    # Create user_audit_logs table
    op.create_table('user_audit_logs',
        sa.Column('entity_id', sa.UUID(), nullable=False),
        sa.Column('action', sa.String(length=50), nullable=False),
        sa.Column('performed_by', sa.UUID(), nullable=True),
        sa.Column('performed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('old_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('new_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('session_id', sa.String(length=100), nullable=True),
        sa.Column('request_id', sa.String(length=100), nullable=True),
        sa.Column('ip_address', sa.String(length=45), nullable=True),
        sa.Column('user_agent', sa.Text(), nullable=True),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['performed_by'], ['users.id'], name='fk_user_audit_logs_user', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['entity_id'], ['users.id'], name='fk_user_audit_logs_entity', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='pk_user_audit_logs'),
        comment='Audit trail for user changes'
    )
    op.create_index('ix_user_audit_action', 'user_audit_logs', ['action'], unique=False)
    op.create_index('ix_user_audit_performed_at', 'user_audit_logs', ['performed_at'], unique=False)
    op.create_index('ix_user_audit_performed_by', 'user_audit_logs', ['performed_by'], unique=False)
    op.create_index('ix_user_audit_entity_id', 'user_audit_logs', ['entity_id'], unique=False)
    
    # Create workspace_audit_logs table
    op.create_table('workspace_audit_logs',
        sa.Column('entity_id', sa.UUID(), nullable=False),
        sa.Column('action', sa.String(length=50), nullable=False),
        sa.Column('performed_by', sa.UUID(), nullable=True),
        sa.Column('performed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('old_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('new_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('session_id', sa.String(length=100), nullable=True),
        sa.Column('request_id', sa.String(length=100), nullable=True),
        sa.Column('ip_address', sa.String(length=45), nullable=True),
        sa.Column('user_agent', sa.Text(), nullable=True),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['performed_by'], ['users.id'], name='fk_workspace_audit_logs_user', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['entity_id'], ['workspaces.id'], name='fk_workspace_audit_logs_entity', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='pk_workspace_audit_logs'),
        comment='Audit trail for workspace changes'
    )
    op.create_index('ix_workspace_audit_action', 'workspace_audit_logs', ['action'], unique=False)
    op.create_index('ix_workspace_audit_performed_at', 'workspace_audit_logs', ['performed_at'], unique=False)
    op.create_index('ix_workspace_audit_performed_by', 'workspace_audit_logs', ['performed_by'], unique=False)
    op.create_index('ix_workspace_audit_entity_id', 'workspace_audit_logs', ['entity_id'], unique=False)
    
    # Create department_audit_logs table
    op.create_table('department_audit_logs',
        sa.Column('entity_id', sa.UUID(), nullable=False),
        sa.Column('action', sa.String(length=50), nullable=False),
        sa.Column('performed_by', sa.UUID(), nullable=True),
        sa.Column('performed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('old_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('new_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('session_id', sa.String(length=100), nullable=True),
        sa.Column('request_id', sa.String(length=100), nullable=True),
        sa.Column('ip_address', sa.String(length=45), nullable=True),
        sa.Column('user_agent', sa.Text(), nullable=True),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['performed_by'], ['users.id'], name='fk_department_audit_logs_user', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['entity_id'], ['departments.id'], name='fk_department_audit_logs_entity', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='pk_department_audit_logs'),
        comment='Audit trail for department changes'
    )
    op.create_index('ix_department_audit_action', 'department_audit_logs', ['action'], unique=False)
    op.create_index('ix_department_audit_performed_at', 'department_audit_logs', ['performed_at'], unique=False)
    op.create_index('ix_department_audit_performed_by', 'department_audit_logs', ['performed_by'], unique=False)
    op.create_index('ix_department_audit_entity_id', 'department_audit_logs', ['entity_id'], unique=False)


def downgrade() -> None:
    # Drop audit tables first (they have FK to main tables)
    op.drop_table('department_audit_logs')
    op.drop_table('workspace_audit_logs')
    op.drop_table('user_audit_logs')
    op.drop_table('account_audit_logs')
    
    # Drop main tables in reverse order
    op.drop_table('departments')
    op.drop_table('workspaces')
    op.drop_table('accounts')
    op.drop_table('users')