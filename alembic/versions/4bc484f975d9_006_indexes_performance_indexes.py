"""006_indexes - performance indexes

Revision ID: 4bc484f975d9
Revises: 4c09d3887adc
Create Date: 2025-08-11 09:48:33.825374

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4bc484f975d9'
down_revision: Union[str, None] = '4c09d3887adc'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # GIN indexes for JSONB columns (full-text search)
    op.execute('CREATE EXTENSION IF NOT EXISTS pg_trgm')
    
    # Accounts JSONB indexes
    op.create_index('idx_accounts_settings_gin', 'accounts', ['settings'], unique=False, postgresql_using='gin')
    op.create_index('idx_accounts_metadata_gin', 'accounts', ['metadata'], unique=False, postgresql_using='gin')
    
    # Users indexes
    op.create_index('idx_users_preferences_gin', 'users', ['preferences'], unique=False, postgresql_using='gin')
    op.create_index('idx_users_notification_settings_gin', 'users', ['notification_settings'], unique=False, postgresql_using='gin')
    op.create_index('idx_users_metadata_gin', 'users', ['metadata'], unique=False, postgresql_using='gin')
    op.create_index('idx_users_last_login_at', 'users', ['last_login_at'], unique=False)
    op.create_index('idx_users_sso_provider_id', 'users', ['sso_provider', 'sso_id'], unique=False)
    
    # Roles indexes
    op.create_index('idx_roles_permissions_gin', 'roles', ['permissions'], unique=False, postgresql_using='gin')
    op.create_index('idx_roles_is_system', 'roles', ['is_system'], unique=False)
    op.create_index('idx_roles_is_active', 'roles', ['is_active'], unique=False)
    
    # User roles composite indexes
    op.create_index('idx_user_roles_expires_at', 'user_roles', ['expires_at'], unique=False)
    op.create_index('idx_user_roles_is_active', 'user_roles', ['is_active'], unique=False)
    op.create_index('idx_user_roles_scope_active', 'user_roles', ['scope', 'is_active'], unique=False)
    
    # Workflow templates indexes
    op.create_index('idx_workflow_templates_is_public', 'workflow_templates', ['is_public'], unique=False)
    op.create_index('idx_workflow_templates_category', 'workflow_templates', ['category'], unique=False)
    op.create_index('idx_workflow_templates_config_gin', 'workflow_templates', ['template_config'], unique=False, postgresql_using='gin')
    op.create_index('idx_workflow_templates_is_current', 'workflow_templates', ['is_current'], unique=False)
    
    # Workflow definitions indexes
    op.create_index('idx_workflow_definitions_category', 'workflow_definitions', ['category'], unique=False)
    op.create_index('idx_workflow_definitions_is_active', 'workflow_definitions', ['is_active'], unique=False)
    op.create_index('idx_workflow_definitions_definition_gin', 'workflow_definitions', ['definition'], unique=False, postgresql_using='gin')
    op.create_index('idx_workflow_definitions_metadata_gin', 'workflow_definitions', ['metadata'], unique=False, postgresql_using='gin')
    op.create_index('idx_workflow_definitions_is_current', 'workflow_definitions', ['is_current'], unique=False)
    
    # Workflow runs indexes
    op.create_index('idx_workflow_runs_started_at', 'workflow_runs', ['started_at'], unique=False)
    op.create_index('idx_workflow_runs_completed_at', 'workflow_runs', ['completed_at'], unique=False)
    op.create_index('idx_workflow_runs_context_gin', 'workflow_runs', ['context'], unique=False, postgresql_using='gin')
    
    # Step runs indexes
    op.create_index('idx_step_runs_step_type', 'step_runs', ['step_type'], unique=False)
    op.create_index('idx_step_runs_start_time', 'step_runs', ['start_time'], unique=False)
    op.create_index('idx_step_runs_end_time', 'step_runs', ['end_time'], unique=False)
    
    # CapEx proposals indexes
    op.create_index('idx_capex_proposals_category', 'capex_proposals', ['category'], unique=False)
    # department field removed from capex_proposals
    # requester_id field removed from capex_proposals
    op.create_index('idx_capex_proposals_submitted_at', 'capex_proposals', ['submitted_at'], unique=False)
    op.create_index('idx_capex_proposals_approved_at', 'capex_proposals', ['approved_at'], unique=False)
    op.create_index('idx_capex_proposals_workflow_state_gin', 'capex_proposals', ['workflow_state'], unique=False, postgresql_using='gin')
    # idx_capex_proposals_is_current already created in migration 004
    op.create_index('idx_capex_proposals_account_status_category', 'capex_proposals', ['account_id', 'status', 'category'], unique=False)
    
    # CapEx approval rules removed - table doesn't exist in entities
    
    # AOP projects indexes
    op.create_index('idx_aop_projects_department', 'aop_projects', ['department'], unique=False)
    # idx_aop_projects_status and idx_aop_projects_is_current already created in migration 004
    # Note: owner_id, start_date, end_date, budget_breakdown, milestones fields don't exist in current entity
    
    # Soft delete indexes (for efficient filtering)
    op.create_index('idx_accounts_deleted_at', 'accounts', ['deleted_at'], unique=False)
    op.create_index('idx_users_deleted_at', 'users', ['deleted_at'], unique=False)
    op.create_index('idx_workspaces_deleted_at', 'workspaces', ['deleted_at'], unique=False)
    op.create_index('idx_workflow_definitions_deleted_at', 'workflow_definitions', ['deleted_at'], unique=False)
    op.create_index('idx_capex_proposals_deleted_at', 'capex_proposals', ['deleted_at'], unique=False)
    # capex_approval_rules indexes removed
    op.create_index('idx_aop_projects_deleted_at', 'aop_projects', ['deleted_at'], unique=False)
    
    # Versioning indexes
    # Version indexes now use string version field instead of major/minor/patch
    op.create_index('idx_workflow_templates_version', 'workflow_templates', ['version'], unique=False)
    op.create_index('idx_workflow_definitions_version', 'workflow_definitions', ['version'], unique=False)
    # idx_capex_proposals_version already created in migration 004
    # capex_approval_rules and aop_projects version indexes removed


def downgrade() -> None:
    # Drop versioning indexes
    # Drop version indexes
    # capex_approval_rules removed
    # idx_capex_proposals_version is in migration 004
    op.drop_index('idx_workflow_definitions_version', table_name='workflow_definitions')
    op.drop_index('idx_workflow_templates_version', table_name='workflow_templates')
    
    # Drop soft delete indexes
    op.drop_index('idx_aop_projects_deleted_at', table_name='aop_projects')
    # capex_approval_rules indexes removed
    op.drop_index('idx_capex_proposals_deleted_at', table_name='capex_proposals')
    op.drop_index('idx_workflow_definitions_deleted_at', table_name='workflow_definitions')
    op.drop_index('idx_workspaces_deleted_at', table_name='workspaces')
    op.drop_index('idx_users_deleted_at', table_name='users')
    op.drop_index('idx_accounts_deleted_at', table_name='accounts')
    
    # Drop AOP projects indexes
    op.drop_index('idx_aop_projects_department', table_name='aop_projects')
    # Other indexes are in migration 004 or don't exist
    
    # Drop CapEx approval rules indexes
    # capex_approval_rules indexes removed
    
    # Drop CapEx proposals indexes
    op.drop_index('idx_capex_proposals_account_status_category', table_name='capex_proposals')
    # idx_capex_proposals_is_current is in migration 004
    op.drop_index('idx_capex_proposals_workflow_state_gin', table_name='capex_proposals')
    op.drop_index('idx_capex_proposals_approved_at', table_name='capex_proposals')
    op.drop_index('idx_capex_proposals_submitted_at', table_name='capex_proposals')
    # requester_id removed
    # department field removed
    op.drop_index('idx_capex_proposals_category', table_name='capex_proposals')
    
    # Drop step runs indexes
    op.drop_index('idx_step_runs_end_time', table_name='step_runs')
    op.drop_index('idx_step_runs_start_time', table_name='step_runs')
    op.drop_index('idx_step_runs_step_type', table_name='step_runs')
    
    # Drop workflow runs indexes
    op.drop_index('idx_workflow_runs_context_gin', table_name='workflow_runs')
    op.drop_index('idx_workflow_runs_completed_at', table_name='workflow_runs')
    op.drop_index('idx_workflow_runs_started_at', table_name='workflow_runs')
    
    # Drop workflow definitions indexes
    op.drop_index('idx_workflow_definitions_is_current', table_name='workflow_definitions')
    op.drop_index('idx_workflow_definitions_metadata_gin', table_name='workflow_definitions')
    op.drop_index('idx_workflow_definitions_definition_gin', table_name='workflow_definitions')
    op.drop_index('idx_workflow_definitions_is_active', table_name='workflow_definitions')
    op.drop_index('idx_workflow_definitions_category', table_name='workflow_definitions')
    
    # Drop workflow templates indexes
    op.drop_index('idx_workflow_templates_is_current', table_name='workflow_templates')
    op.drop_index('idx_workflow_templates_config_gin', table_name='workflow_templates')
    op.drop_index('idx_workflow_templates_category', table_name='workflow_templates')
    op.drop_index('idx_workflow_templates_is_public', table_name='workflow_templates')
    
    # Drop user roles indexes
    op.drop_index('idx_user_roles_scope_active', table_name='user_roles')
    op.drop_index('idx_user_roles_is_active', table_name='user_roles')
    op.drop_index('idx_user_roles_expires_at', table_name='user_roles')
    
    # Drop roles indexes
    op.drop_index('idx_roles_is_active', table_name='roles')
    op.drop_index('idx_roles_is_system', table_name='roles')
    op.drop_index('idx_roles_permissions_gin', table_name='roles')
    
    # Drop users indexes
    op.drop_index('idx_users_sso_provider_id', table_name='users')
    op.drop_index('idx_users_last_login_at', table_name='users')
    op.drop_index('idx_users_metadata_gin', table_name='users')
    op.drop_index('idx_users_notification_settings_gin', table_name='users')
    op.drop_index('idx_users_preferences_gin', table_name='users')
    
    # Drop accounts indexes
    op.drop_index('idx_accounts_metadata_gin', table_name='accounts')
    op.drop_index('idx_accounts_settings_gin', table_name='accounts')
