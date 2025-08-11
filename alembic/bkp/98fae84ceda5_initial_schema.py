"""Initial schema

Revision ID: 98fae84ceda5
Revises: 
Create Date: 2025-01-11 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '98fae84ceda5'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create custom types/enums
    op.execute("CREATE TYPE role_scope AS ENUM ('global', 'account', 'workspace')")
    op.execute("CREATE TYPE permission_scope AS ENUM ('global', 'account', 'workspace')")
    op.execute("CREATE TYPE approval_type AS ENUM ('sequential', 'parallel', 'threshold')")
    op.execute("CREATE TYPE approval_status AS ENUM ('pending', 'approved', 'rejected', 'expired')")
    op.execute("CREATE TYPE workflow_status AS ENUM ('pending', 'running', 'completed', 'failed', 'cancelled')")
    op.execute("CREATE TYPE step_status AS ENUM ('pending', 'running', 'completed', 'failed', 'skipped')")
    op.execute("CREATE TYPE step_type AS ENUM ('approval', 'notification', 'action', 'condition')")
    op.execute("CREATE TYPE proposal_status AS ENUM ('draft', 'submitted', 'approved', 'rejected', 'cancelled')")
    op.execute("CREATE TYPE capex_category AS ENUM ('it', 'facilities', 'equipment', 'infrastructure', 'other')")
    op.execute("CREATE TYPE currency AS ENUM ('USD', 'EUR', 'GBP', 'INR', 'AED', 'SAR', 'QAR', 'OMR', 'KWD', 'BHD')")
    op.execute("CREATE TYPE project_status AS ENUM ('planned', 'active', 'on-hold', 'completed', 'cancelled')")

    # Create accounts table
    op.create_table('accounts',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('deleted_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('slug', sa.String(length=255), nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('settings', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('slug')
    )
    op.create_index('idx_accounts_slug', 'accounts', ['slug'], unique=False)

    # Create users table
    op.create_table('users',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('deleted_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('email', sa.String(length=255), nullable=False),
        sa.Column('username', sa.String(length=100), nullable=True),
        sa.Column('password_hash', sa.String(length=255), nullable=True),
        sa.Column('first_name', sa.String(length=100), nullable=False),
        sa.Column('last_name', sa.String(length=100), nullable=False),
        sa.Column('display_name', sa.String(length=255), nullable=True),
        sa.Column('avatar_url', sa.String(length=500), nullable=True),
        sa.Column('status', sa.String(length=20), server_default='active', nullable=False),
        sa.Column('email_verified', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('last_login_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_login_ip', sa.String(length=45), nullable=True),
        sa.Column('failed_login_attempts', sa.Integer(), server_default='0', nullable=False),
        sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True),
        sa.Column('preferences', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('notification_settings', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('sso_provider', sa.String(length=50), nullable=True),
        sa.Column('sso_id', sa.String(length=255), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_users_status', 'users', ['status'], unique=False)
    op.create_index('idx_users_account_email', 'users', ['account_id', 'email'], unique=True)
    op.create_index('idx_users_account_username', 'users', ['account_id', 'username'], unique=True)

    # Create workspaces table
    op.create_table('workspaces',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('deleted_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('slug', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('settings', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_workspaces_account_slug', 'workspaces', ['account_id', 'slug'], unique=True)

    # Create permissions table
    op.create_table('permissions',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('code', sa.String(length=100), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('scope', postgresql.ENUM('global', 'account', 'workspace', name='permission_scope', create_type=False), nullable=False),
        sa.Column('resource', sa.String(length=100), nullable=True),
        sa.Column('action', sa.String(length=100), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code')
    )
    op.create_index('idx_permissions_code', 'permissions', ['code'], unique=False)

    # Create roles table
    op.create_table('roles',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('code', sa.String(length=100), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('scope', postgresql.ENUM('global', 'account', 'workspace', name='role_scope', create_type=False), nullable=False),
        sa.Column('is_system', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_roles_account_code', 'roles', ['account_id', 'code'], unique=False)

    # Create role_permissions junction table
    op.create_table('role_permissions',
        sa.Column('role_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('permission_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(['permission_id'], ['permissions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['role_id'], ['roles.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('role_id', 'permission_id')
    )

    # Create user_roles table (not a simple junction - has additional fields)
    op.create_table('user_roles',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('role_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('scope', sa.String(length=20), nullable=False),
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('workspace_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('assigned_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('granted_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('granted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.CheckConstraint(
            """
            (scope = 'global' AND account_id IS NULL AND workspace_id IS NULL) OR
            (scope = 'account' AND account_id IS NOT NULL AND workspace_id IS NULL) OR
            (scope = 'workspace' AND account_id IS NOT NULL AND workspace_id IS NOT NULL)
            """,
            name='ck_user_role_scope_validity'
        ),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['assigned_by'], ['users.id'], ),
        sa.ForeignKeyConstraint(['granted_by'], ['users.id'], ),
        sa.ForeignKeyConstraint(['role_id'], ['roles.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'role_id', 'account_id', 'workspace_id', name='uq_user_role_scope')
    )
    op.create_index('idx_user_roles_user_id', 'user_roles', ['user_id'], unique=False)
    op.create_index('idx_user_roles_role_id', 'user_roles', ['role_id'], unique=False)
    op.create_index('idx_user_roles_account_id', 'user_roles', ['account_id'], unique=False)

    # Create workflow_templates table
    op.create_table('workflow_templates',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('version', sa.String(length=20), nullable=False),
        sa.Column('version_major', sa.Integer(), nullable=False),
        sa.Column('version_minor', sa.Integer(), nullable=False),
        sa.Column('version_patch', sa.Integer(), nullable=False),
        sa.Column('is_current', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('is_draft', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('published_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('archived_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('archive_reason', sa.Text(), nullable=True),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('category', sa.String(length=100), nullable=True),
        sa.Column('is_public', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('template_config', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_workflow_templates_name_version', 'workflow_templates', ['name', 'version'], unique=True)

    # Create workflow_definitions table
    op.create_table('workflow_definitions',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('workspace_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('deleted_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('version', sa.String(length=20), nullable=False),
        sa.Column('version_major', sa.Integer(), nullable=False),
        sa.Column('version_minor', sa.Integer(), nullable=False),
        sa.Column('version_patch', sa.Integer(), nullable=False),
        sa.Column('is_current', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('is_draft', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('published_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('archived_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('archive_reason', sa.Text(), nullable=True),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('category', sa.String(length=100), nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('definition', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_workflow_definitions_workspace_name', 'workflow_definitions', ['workspace_id', 'name'], unique=False)

    # Create workflow_runs table
    op.create_table('workflow_runs',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('workflow_definition_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('workspace_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('status', postgresql.ENUM('pending', 'running', 'completed', 'failed', 'cancelled', name='workflow_status', create_type=False), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('context', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('error', sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workflow_definition_id'], ['workflow_definitions.id'], ),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_workflow_runs_status', 'workflow_runs', ['status'], unique=False)
    op.create_index('idx_workflow_runs_workspace_status', 'workflow_runs', ['workspace_id', 'status'], unique=False)

    # Create workflow_step_runs table
    op.create_table('workflow_step_runs',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('workflow_run_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('step_id', sa.String(length=100), nullable=False),
        sa.Column('step_type', postgresql.ENUM('approval', 'notification', 'action', 'condition', name='step_type', create_type=False), nullable=False),
        sa.Column('status', postgresql.ENUM('pending', 'running', 'completed', 'failed', 'skipped', name='step_status', create_type=False), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('input_data', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('output_data', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('error', sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(['workflow_run_id'], ['workflow_runs.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_workflow_step_runs_workflow_status', 'workflow_step_runs', ['workflow_run_id', 'status'], unique=False)

    # Create capex_proposals table
    op.create_table('capex_proposals',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('version', sa.String(length=20), nullable=False),
        sa.Column('version_major', sa.Integer(), nullable=False),
        sa.Column('version_minor', sa.Integer(), nullable=False),
        sa.Column('version_patch', sa.Integer(), nullable=False),
        sa.Column('is_current', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('is_draft', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('published_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('archived_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('archive_reason', sa.Text(), nullable=True),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('deleted_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('proposal_no', sa.String(length=50), nullable=False),
        sa.Column('title', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('category', postgresql.ENUM('it', 'facilities', 'equipment', 'infrastructure', 'other', name='capex_category', create_type=False), nullable=False),
        sa.Column('department', sa.String(length=100), nullable=True),
        sa.Column('requester_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('currency', postgresql.ENUM('USD', 'EUR', 'GBP', 'INR', 'AED', 'SAR', 'QAR', 'OMR', 'KWD', 'BHD', name='currency', create_type=False), server_default='USD', nullable=False),
        sa.Column('amount_requested', sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column('amount_approved', sa.Numeric(precision=15, scale=2), nullable=True),
        sa.Column('justification', sa.Text(), nullable=True),
        sa.Column('expected_benefits', sa.Text(), nullable=True),
        sa.Column('implementation_timeline', sa.String(length=255), nullable=True),
        sa.Column('status', postgresql.ENUM('draft', 'submitted', 'approved', 'rejected', 'cancelled', name='proposal_status', create_type=False), server_default='draft', nullable=False),
        sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('approved_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('approved_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('rejected_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('rejected_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('rejection_reason', sa.Text(), nullable=True),
        sa.Column('workflow_run_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['approved_by'], ['users.id'], ),
        sa.ForeignKeyConstraint(['rejected_by'], ['users.id'], ),
        sa.ForeignKeyConstraint(['requester_id'], ['users.id'], ),
        sa.ForeignKeyConstraint(['workflow_run_id'], ['workflow_runs.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_capex_proposals_account_proposal_no', 'capex_proposals', ['account_id', 'proposal_no'], unique=False)
    op.create_index('idx_capex_proposals_status', 'capex_proposals', ['status'], unique=False)

    # Create capex_approval_rules table
    op.create_table('capex_approval_rules',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('version', sa.String(length=20), nullable=False),
        sa.Column('version_major', sa.Integer(), nullable=False),
        sa.Column('version_minor', sa.Integer(), nullable=False),
        sa.Column('version_patch', sa.Integer(), nullable=False),
        sa.Column('is_current', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('is_draft', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('published_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('archived_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('archive_reason', sa.Text(), nullable=True),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('deleted_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('category', postgresql.ENUM('it', 'facilities', 'equipment', 'infrastructure', 'other', name='capex_category', create_type=False), nullable=True),
        sa.Column('min_amount', sa.Numeric(precision=15, scale=2), nullable=True),
        sa.Column('max_amount', sa.Numeric(precision=15, scale=2), nullable=True),
        sa.Column('approval_type', postgresql.ENUM('sequential', 'parallel', 'threshold', name='approval_type', create_type=False), nullable=False),
        sa.Column('approval_levels', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('conditions', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('priority', sa.Integer(), server_default='100', nullable=False),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_capex_approval_rules_account_priority', 'capex_approval_rules', ['account_id', 'priority'], unique=False)

    # Create aop_projects table
    op.create_table('aop_projects',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('workspace_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('deleted_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('version', sa.String(length=20), nullable=False),
        sa.Column('version_major', sa.Integer(), nullable=False),
        sa.Column('version_minor', sa.Integer(), nullable=False),
        sa.Column('version_patch', sa.Integer(), nullable=False),
        sa.Column('is_current', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('is_draft', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('published_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('archived_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('archive_reason', sa.Text(), nullable=True),
        sa.Column('project_code', sa.String(length=50), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('fiscal_year', sa.Integer(), nullable=False),
        sa.Column('department', sa.String(length=100), nullable=True),
        sa.Column('owner_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('currency', postgresql.ENUM('USD', 'EUR', 'GBP', 'INR', 'AED', 'SAR', 'QAR', 'OMR', 'KWD', 'BHD', name='currency', create_type=False), server_default='USD', nullable=False),
        sa.Column('total_budget', sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column('allocated_budget', sa.Numeric(precision=15, scale=2), server_default='0', nullable=False),
        sa.Column('spent_budget', sa.Numeric(precision=15, scale=2), server_default='0', nullable=False),
        sa.Column('start_date', sa.Date(), nullable=False),
        sa.Column('end_date', sa.Date(), nullable=False),
        sa.Column('status', postgresql.ENUM('planned', 'active', 'on-hold', 'completed', 'cancelled', name='project_status', create_type=False), server_default='planned', nullable=False),
        sa.Column('budget_breakdown', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('milestones', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id'], ),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_aop_projects_fiscal_year', 'aop_projects', ['fiscal_year'], unique=False)
    op.create_index('idx_aop_projects_workspace_code', 'aop_projects', ['workspace_id', 'project_code'], unique=False)

    # Create foreign key constraints for audit fields
    op.create_foreign_key('fk_accounts_created_by', 'accounts', 'users', ['created_by'], ['id'])
    op.create_foreign_key('fk_accounts_updated_by', 'accounts', 'users', ['updated_by'], ['id'])
    op.create_foreign_key('fk_accounts_deleted_by', 'accounts', 'users', ['deleted_by'], ['id'])
    
    op.create_foreign_key('fk_users_created_by', 'users', 'users', ['created_by'], ['id'])
    op.create_foreign_key('fk_users_updated_by', 'users', 'users', ['updated_by'], ['id'])
    op.create_foreign_key('fk_users_deleted_by', 'users', 'users', ['deleted_by'], ['id'])
    
    op.create_foreign_key('fk_workspaces_created_by', 'workspaces', 'users', ['created_by'], ['id'])
    op.create_foreign_key('fk_workspaces_updated_by', 'workspaces', 'users', ['updated_by'], ['id'])
    op.create_foreign_key('fk_workspaces_deleted_by', 'workspaces', 'users', ['deleted_by'], ['id'])
    
    op.create_foreign_key('fk_permissions_created_by', 'permissions', 'users', ['created_by'], ['id'])
    op.create_foreign_key('fk_permissions_updated_by', 'permissions', 'users', ['updated_by'], ['id'])
    
    op.create_foreign_key('fk_roles_created_by', 'roles', 'users', ['created_by'], ['id'])
    op.create_foreign_key('fk_roles_updated_by', 'roles', 'users', ['updated_by'], ['id'])
    
    op.create_foreign_key('fk_workflow_templates_created_by', 'workflow_templates', 'users', ['created_by'], ['id'])
    op.create_foreign_key('fk_workflow_templates_updated_by', 'workflow_templates', 'users', ['updated_by'], ['id'])
    op.create_foreign_key('fk_workflow_templates_published_by', 'workflow_templates', 'users', ['published_by'], ['id'])
    op.create_foreign_key('fk_workflow_templates_archived_by', 'workflow_templates', 'users', ['archived_by'], ['id'])
    
    op.create_foreign_key('fk_workflow_definitions_created_by', 'workflow_definitions', 'users', ['created_by'], ['id'])
    op.create_foreign_key('fk_workflow_definitions_updated_by', 'workflow_definitions', 'users', ['updated_by'], ['id'])
    op.create_foreign_key('fk_workflow_definitions_deleted_by', 'workflow_definitions', 'users', ['deleted_by'], ['id'])
    op.create_foreign_key('fk_workflow_definitions_published_by', 'workflow_definitions', 'users', ['published_by'], ['id'])
    op.create_foreign_key('fk_workflow_definitions_archived_by', 'workflow_definitions', 'users', ['archived_by'], ['id'])
    
    op.create_foreign_key('fk_workflow_runs_created_by', 'workflow_runs', 'users', ['created_by'], ['id'])
    op.create_foreign_key('fk_workflow_runs_updated_by', 'workflow_runs', 'users', ['updated_by'], ['id'])
    
    op.create_foreign_key('fk_workflow_step_runs_created_by', 'workflow_step_runs', 'users', ['created_by'], ['id'])
    op.create_foreign_key('fk_workflow_step_runs_updated_by', 'workflow_step_runs', 'users', ['updated_by'], ['id'])
    
    op.create_foreign_key('fk_capex_proposals_created_by', 'capex_proposals', 'users', ['created_by'], ['id'])
    op.create_foreign_key('fk_capex_proposals_updated_by', 'capex_proposals', 'users', ['updated_by'], ['id'])
    op.create_foreign_key('fk_capex_proposals_deleted_by', 'capex_proposals', 'users', ['deleted_by'], ['id'])
    op.create_foreign_key('fk_capex_proposals_published_by', 'capex_proposals', 'users', ['published_by'], ['id'])
    op.create_foreign_key('fk_capex_proposals_archived_by', 'capex_proposals', 'users', ['archived_by'], ['id'])
    
    op.create_foreign_key('fk_capex_approval_rules_created_by', 'capex_approval_rules', 'users', ['created_by'], ['id'])
    op.create_foreign_key('fk_capex_approval_rules_updated_by', 'capex_approval_rules', 'users', ['updated_by'], ['id'])
    op.create_foreign_key('fk_capex_approval_rules_deleted_by', 'capex_approval_rules', 'users', ['deleted_by'], ['id'])
    op.create_foreign_key('fk_capex_approval_rules_published_by', 'capex_approval_rules', 'users', ['published_by'], ['id'])
    op.create_foreign_key('fk_capex_approval_rules_archived_by', 'capex_approval_rules', 'users', ['archived_by'], ['id'])
    
    op.create_foreign_key('fk_aop_projects_created_by', 'aop_projects', 'users', ['created_by'], ['id'])
    op.create_foreign_key('fk_aop_projects_updated_by', 'aop_projects', 'users', ['updated_by'], ['id'])
    op.create_foreign_key('fk_aop_projects_deleted_by', 'aop_projects', 'users', ['deleted_by'], ['id'])
    op.create_foreign_key('fk_aop_projects_published_by', 'aop_projects', 'users', ['published_by'], ['id'])
    op.create_foreign_key('fk_aop_projects_archived_by', 'aop_projects', 'users', ['archived_by'], ['id'])


def downgrade() -> None:
    # Drop foreign key constraints
    op.drop_constraint('fk_aop_projects_archived_by', 'aop_projects', type_='foreignkey')
    op.drop_constraint('fk_aop_projects_published_by', 'aop_projects', type_='foreignkey')
    op.drop_constraint('fk_aop_projects_deleted_by', 'aop_projects', type_='foreignkey')
    op.drop_constraint('fk_aop_projects_updated_by', 'aop_projects', type_='foreignkey')
    op.drop_constraint('fk_aop_projects_created_by', 'aop_projects', type_='foreignkey')
    
    op.drop_constraint('fk_capex_approval_rules_archived_by', 'capex_approval_rules', type_='foreignkey')
    op.drop_constraint('fk_capex_approval_rules_published_by', 'capex_approval_rules', type_='foreignkey')
    op.drop_constraint('fk_capex_approval_rules_deleted_by', 'capex_approval_rules', type_='foreignkey')
    op.drop_constraint('fk_capex_approval_rules_updated_by', 'capex_approval_rules', type_='foreignkey')
    op.drop_constraint('fk_capex_approval_rules_created_by', 'capex_approval_rules', type_='foreignkey')
    
    op.drop_constraint('fk_capex_proposals_archived_by', 'capex_proposals', type_='foreignkey')
    op.drop_constraint('fk_capex_proposals_published_by', 'capex_proposals', type_='foreignkey')
    op.drop_constraint('fk_capex_proposals_deleted_by', 'capex_proposals', type_='foreignkey')
    op.drop_constraint('fk_capex_proposals_updated_by', 'capex_proposals', type_='foreignkey')
    op.drop_constraint('fk_capex_proposals_created_by', 'capex_proposals', type_='foreignkey')
    
    op.drop_constraint('fk_workflow_step_runs_updated_by', 'workflow_step_runs', type_='foreignkey')
    op.drop_constraint('fk_workflow_step_runs_created_by', 'workflow_step_runs', type_='foreignkey')
    
    op.drop_constraint('fk_workflow_runs_updated_by', 'workflow_runs', type_='foreignkey')
    op.drop_constraint('fk_workflow_runs_created_by', 'workflow_runs', type_='foreignkey')
    
    op.drop_constraint('fk_workflow_definitions_archived_by', 'workflow_definitions', type_='foreignkey')
    op.drop_constraint('fk_workflow_definitions_published_by', 'workflow_definitions', type_='foreignkey')
    op.drop_constraint('fk_workflow_definitions_deleted_by', 'workflow_definitions', type_='foreignkey')
    op.drop_constraint('fk_workflow_definitions_updated_by', 'workflow_definitions', type_='foreignkey')
    op.drop_constraint('fk_workflow_definitions_created_by', 'workflow_definitions', type_='foreignkey')
    
    op.drop_constraint('fk_workflow_templates_archived_by', 'workflow_templates', type_='foreignkey')
    op.drop_constraint('fk_workflow_templates_published_by', 'workflow_templates', type_='foreignkey')
    op.drop_constraint('fk_workflow_templates_updated_by', 'workflow_templates', type_='foreignkey')
    op.drop_constraint('fk_workflow_templates_created_by', 'workflow_templates', type_='foreignkey')
    
    op.drop_constraint('fk_roles_updated_by', 'roles', type_='foreignkey')
    op.drop_constraint('fk_roles_created_by', 'roles', type_='foreignkey')
    
    op.drop_constraint('fk_permissions_updated_by', 'permissions', type_='foreignkey')
    op.drop_constraint('fk_permissions_created_by', 'permissions', type_='foreignkey')
    
    op.drop_constraint('fk_workspaces_deleted_by', 'workspaces', type_='foreignkey')
    op.drop_constraint('fk_workspaces_updated_by', 'workspaces', type_='foreignkey')
    op.drop_constraint('fk_workspaces_created_by', 'workspaces', type_='foreignkey')
    
    op.drop_constraint('fk_users_deleted_by', 'users', type_='foreignkey')
    op.drop_constraint('fk_users_updated_by', 'users', type_='foreignkey')
    op.drop_constraint('fk_users_created_by', 'users', type_='foreignkey')
    
    op.drop_constraint('fk_accounts_deleted_by', 'accounts', type_='foreignkey')
    op.drop_constraint('fk_accounts_updated_by', 'accounts', type_='foreignkey')
    op.drop_constraint('fk_accounts_created_by', 'accounts', type_='foreignkey')

    # Drop tables
    op.drop_index('idx_aop_projects_workspace_code', table_name='aop_projects')
    op.drop_index('idx_aop_projects_fiscal_year', table_name='aop_projects')
    op.drop_table('aop_projects')
    
    op.drop_index('idx_capex_approval_rules_account_priority', table_name='capex_approval_rules')
    op.drop_table('capex_approval_rules')
    
    op.drop_index('idx_capex_proposals_status', table_name='capex_proposals')
    op.drop_index('idx_capex_proposals_account_proposal_no', table_name='capex_proposals')
    op.drop_table('capex_proposals')
    
    op.drop_index('idx_workflow_step_runs_workflow_status', table_name='workflow_step_runs')
    op.drop_table('workflow_step_runs')
    
    op.drop_index('idx_workflow_runs_workspace_status', table_name='workflow_runs')
    op.drop_index('idx_workflow_runs_status', table_name='workflow_runs')
    op.drop_table('workflow_runs')
    
    op.drop_index('idx_workflow_definitions_workspace_name', table_name='workflow_definitions')
    op.drop_table('workflow_definitions')
    
    op.drop_index('idx_workflow_templates_name_version', table_name='workflow_templates')
    op.drop_table('workflow_templates')
    
    op.drop_table('user_roles')
    op.drop_table('role_permissions')
    
    op.drop_index('idx_roles_account_code', table_name='roles')
    op.drop_table('roles')
    
    op.drop_index('idx_permissions_code', table_name='permissions')
    op.drop_table('permissions')
    
    op.drop_index('idx_workspaces_account_slug', table_name='workspaces')
    op.drop_table('workspaces')
    
    op.drop_index('idx_users_account_username', table_name='users')
    op.drop_index('idx_users_account_email', table_name='users')
    op.drop_table('users')
    
    op.drop_index('idx_accounts_slug', table_name='accounts')
    op.drop_table('accounts')

    # Drop enums
    op.execute("DROP TYPE IF EXISTS project_status")
    op.execute("DROP TYPE IF EXISTS currency")
    op.execute("DROP TYPE IF EXISTS capex_category")
    op.execute("DROP TYPE IF EXISTS proposal_status")
    op.execute("DROP TYPE IF EXISTS step_type")
    op.execute("DROP TYPE IF EXISTS step_status")
    op.execute("DROP TYPE IF EXISTS workflow_status")
    op.execute("DROP TYPE IF EXISTS approval_status")
    op.execute("DROP TYPE IF EXISTS approval_type")
    op.execute("DROP TYPE IF EXISTS permission_scope")
    op.execute("DROP TYPE IF EXISTS role_scope")