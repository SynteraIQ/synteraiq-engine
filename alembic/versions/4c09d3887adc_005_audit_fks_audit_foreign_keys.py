"""005_audit_fks - audit foreign keys

Revision ID: 4c09d3887adc
Revises: 59f3d4c41bf3
Create Date: 2025-08-11 09:42:51.363778

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4c09d3887adc'
down_revision: Union[str, None] = '59f3d4c41bf3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add audit foreign keys for accounts table
    op.create_foreign_key('fk_accounts_created_by', 'accounts', 'users', ['created_by'], ['id'])
    op.create_foreign_key('fk_accounts_updated_by', 'accounts', 'users', ['updated_by'], ['id'])
    op.create_foreign_key('fk_accounts_deleted_by', 'accounts', 'users', ['deleted_by'], ['id'])
    
    # Add audit foreign keys for users table
    op.create_foreign_key('fk_users_created_by', 'users', 'users', ['created_by'], ['id'])
    op.create_foreign_key('fk_users_updated_by', 'users', 'users', ['updated_by'], ['id'])
    op.create_foreign_key('fk_users_deleted_by', 'users', 'users', ['deleted_by'], ['id'])
    
    # Add audit foreign keys for workspaces table
    op.create_foreign_key('fk_workspaces_created_by', 'workspaces', 'users', ['created_by'], ['id'])
    op.create_foreign_key('fk_workspaces_updated_by', 'workspaces', 'users', ['updated_by'], ['id'])
    op.create_foreign_key('fk_workspaces_deleted_by', 'workspaces', 'users', ['deleted_by'], ['id'])
    
    # Add audit foreign keys for permissions table
    op.create_foreign_key('fk_permissions_created_by', 'permissions', 'users', ['created_by'], ['id'])
    op.create_foreign_key('fk_permissions_updated_by', 'permissions', 'users', ['updated_by'], ['id'])
    
    # Add audit foreign keys for roles table
    op.create_foreign_key('fk_roles_created_by', 'roles', 'users', ['created_by'], ['id'])
    op.create_foreign_key('fk_roles_updated_by', 'roles', 'users', ['updated_by'], ['id'])
    
    # Add audit foreign keys for user_roles table
    op.create_foreign_key('fk_user_roles_created_by', 'user_roles', 'users', ['created_by'], ['id'])
    op.create_foreign_key('fk_user_roles_updated_by', 'user_roles', 'users', ['updated_by'], ['id'])
    
    # Add audit foreign keys for workflow_templates table
    op.create_foreign_key('fk_workflow_templates_created_by', 'workflow_templates', 'users', ['created_by'], ['id'])
    op.create_foreign_key('fk_workflow_templates_updated_by', 'workflow_templates', 'users', ['updated_by'], ['id'])
    op.create_foreign_key('fk_workflow_templates_published_by', 'workflow_templates', 'users', ['published_by'], ['id'])
    op.create_foreign_key('fk_workflow_templates_archived_by', 'workflow_templates', 'users', ['archived_by'], ['id'])
    
    # Add audit foreign keys for workflow_definitions table
    op.create_foreign_key('fk_workflow_definitions_created_by', 'workflow_definitions', 'users', ['created_by'], ['id'])
    op.create_foreign_key('fk_workflow_definitions_updated_by', 'workflow_definitions', 'users', ['updated_by'], ['id'])
    op.create_foreign_key('fk_workflow_definitions_deleted_by', 'workflow_definitions', 'users', ['deleted_by'], ['id'])
    op.create_foreign_key('fk_workflow_definitions_published_by', 'workflow_definitions', 'users', ['published_by'], ['id'])
    op.create_foreign_key('fk_workflow_definitions_archived_by', 'workflow_definitions', 'users', ['archived_by'], ['id'])
    
    # Add audit foreign keys for workflow_runs table
    op.create_foreign_key('fk_workflow_runs_created_by', 'workflow_runs', 'users', ['created_by'], ['id'])
    op.create_foreign_key('fk_workflow_runs_updated_by', 'workflow_runs', 'users', ['updated_by'], ['id'])
    
    # Add audit foreign keys for workflow_step_runs table
    op.create_foreign_key('fk_workflow_step_runs_created_by', 'workflow_step_runs', 'users', ['created_by'], ['id'])
    op.create_foreign_key('fk_workflow_step_runs_updated_by', 'workflow_step_runs', 'users', ['updated_by'], ['id'])
    
    # Add audit foreign keys for capex_proposals table
    op.create_foreign_key('fk_capex_proposals_created_by', 'capex_proposals', 'users', ['created_by'], ['id'])
    op.create_foreign_key('fk_capex_proposals_updated_by', 'capex_proposals', 'users', ['updated_by'], ['id'])
    op.create_foreign_key('fk_capex_proposals_deleted_by', 'capex_proposals', 'users', ['deleted_by'], ['id'])
    op.create_foreign_key('fk_capex_proposals_published_by', 'capex_proposals', 'users', ['published_by'], ['id'])
    op.create_foreign_key('fk_capex_proposals_archived_by', 'capex_proposals', 'users', ['archived_by'], ['id'])
    
    # Add audit foreign keys for capex_approval_rules table
    op.create_foreign_key('fk_capex_approval_rules_created_by', 'capex_approval_rules', 'users', ['created_by'], ['id'])
    op.create_foreign_key('fk_capex_approval_rules_updated_by', 'capex_approval_rules', 'users', ['updated_by'], ['id'])
    op.create_foreign_key('fk_capex_approval_rules_deleted_by', 'capex_approval_rules', 'users', ['deleted_by'], ['id'])
    op.create_foreign_key('fk_capex_approval_rules_published_by', 'capex_approval_rules', 'users', ['published_by'], ['id'])
    op.create_foreign_key('fk_capex_approval_rules_archived_by', 'capex_approval_rules', 'users', ['archived_by'], ['id'])
    
    # Add audit foreign keys for aop_projects table
    op.create_foreign_key('fk_aop_projects_created_by', 'aop_projects', 'users', ['created_by'], ['id'])
    op.create_foreign_key('fk_aop_projects_updated_by', 'aop_projects', 'users', ['updated_by'], ['id'])
    op.create_foreign_key('fk_aop_projects_deleted_by', 'aop_projects', 'users', ['deleted_by'], ['id'])
    op.create_foreign_key('fk_aop_projects_published_by', 'aop_projects', 'users', ['published_by'], ['id'])
    op.create_foreign_key('fk_aop_projects_archived_by', 'aop_projects', 'users', ['archived_by'], ['id'])


def downgrade() -> None:
    # Drop audit foreign keys for aop_projects table
    op.drop_constraint('fk_aop_projects_archived_by', 'aop_projects', type_='foreignkey')
    op.drop_constraint('fk_aop_projects_published_by', 'aop_projects', type_='foreignkey')
    op.drop_constraint('fk_aop_projects_deleted_by', 'aop_projects', type_='foreignkey')
    op.drop_constraint('fk_aop_projects_updated_by', 'aop_projects', type_='foreignkey')
    op.drop_constraint('fk_aop_projects_created_by', 'aop_projects', type_='foreignkey')
    
    # Drop audit foreign keys for capex_approval_rules table
    op.drop_constraint('fk_capex_approval_rules_archived_by', 'capex_approval_rules', type_='foreignkey')
    op.drop_constraint('fk_capex_approval_rules_published_by', 'capex_approval_rules', type_='foreignkey')
    op.drop_constraint('fk_capex_approval_rules_deleted_by', 'capex_approval_rules', type_='foreignkey')
    op.drop_constraint('fk_capex_approval_rules_updated_by', 'capex_approval_rules', type_='foreignkey')
    op.drop_constraint('fk_capex_approval_rules_created_by', 'capex_approval_rules', type_='foreignkey')
    
    # Drop audit foreign keys for capex_proposals table
    op.drop_constraint('fk_capex_proposals_archived_by', 'capex_proposals', type_='foreignkey')
    op.drop_constraint('fk_capex_proposals_published_by', 'capex_proposals', type_='foreignkey')
    op.drop_constraint('fk_capex_proposals_deleted_by', 'capex_proposals', type_='foreignkey')
    op.drop_constraint('fk_capex_proposals_updated_by', 'capex_proposals', type_='foreignkey')
    op.drop_constraint('fk_capex_proposals_created_by', 'capex_proposals', type_='foreignkey')
    
    # Drop audit foreign keys for workflow_step_runs table
    op.drop_constraint('fk_workflow_step_runs_updated_by', 'workflow_step_runs', type_='foreignkey')
    op.drop_constraint('fk_workflow_step_runs_created_by', 'workflow_step_runs', type_='foreignkey')
    
    # Drop audit foreign keys for workflow_runs table
    op.drop_constraint('fk_workflow_runs_updated_by', 'workflow_runs', type_='foreignkey')
    op.drop_constraint('fk_workflow_runs_created_by', 'workflow_runs', type_='foreignkey')
    
    # Drop audit foreign keys for workflow_definitions table
    op.drop_constraint('fk_workflow_definitions_archived_by', 'workflow_definitions', type_='foreignkey')
    op.drop_constraint('fk_workflow_definitions_published_by', 'workflow_definitions', type_='foreignkey')
    op.drop_constraint('fk_workflow_definitions_deleted_by', 'workflow_definitions', type_='foreignkey')
    op.drop_constraint('fk_workflow_definitions_updated_by', 'workflow_definitions', type_='foreignkey')
    op.drop_constraint('fk_workflow_definitions_created_by', 'workflow_definitions', type_='foreignkey')
    
    # Drop audit foreign keys for workflow_templates table
    op.drop_constraint('fk_workflow_templates_archived_by', 'workflow_templates', type_='foreignkey')
    op.drop_constraint('fk_workflow_templates_published_by', 'workflow_templates', type_='foreignkey')
    op.drop_constraint('fk_workflow_templates_updated_by', 'workflow_templates', type_='foreignkey')
    op.drop_constraint('fk_workflow_templates_created_by', 'workflow_templates', type_='foreignkey')
    
    # Drop audit foreign keys for user_roles table
    op.drop_constraint('fk_user_roles_updated_by', 'user_roles', type_='foreignkey')
    op.drop_constraint('fk_user_roles_created_by', 'user_roles', type_='foreignkey')
    
    # Drop audit foreign keys for roles table
    op.drop_constraint('fk_roles_updated_by', 'roles', type_='foreignkey')
    op.drop_constraint('fk_roles_created_by', 'roles', type_='foreignkey')
    
    # Drop audit foreign keys for permissions table
    op.drop_constraint('fk_permissions_updated_by', 'permissions', type_='foreignkey')
    op.drop_constraint('fk_permissions_created_by', 'permissions', type_='foreignkey')
    
    # Drop audit foreign keys for workspaces table
    op.drop_constraint('fk_workspaces_deleted_by', 'workspaces', type_='foreignkey')
    op.drop_constraint('fk_workspaces_updated_by', 'workspaces', type_='foreignkey')
    op.drop_constraint('fk_workspaces_created_by', 'workspaces', type_='foreignkey')
    
    # Drop audit foreign keys for users table
    op.drop_constraint('fk_users_deleted_by', 'users', type_='foreignkey')
    op.drop_constraint('fk_users_updated_by', 'users', type_='foreignkey')
    op.drop_constraint('fk_users_created_by', 'users', type_='foreignkey')
    
    # Drop audit foreign keys for accounts table
    op.drop_constraint('fk_accounts_deleted_by', 'accounts', type_='foreignkey')
    op.drop_constraint('fk_accounts_updated_by', 'accounts', type_='foreignkey')
    op.drop_constraint('fk_accounts_created_by', 'accounts', type_='foreignkey')
