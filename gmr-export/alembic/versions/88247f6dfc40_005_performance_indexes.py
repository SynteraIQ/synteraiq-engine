"""005_performance_indexes

Revision ID: 88247f6dfc40
Revises: f3bf3d6db79a
Create Date: 2025-08-24 22:20:57.734511

Additional performance indexes for optimized queries:
- Composite indexes for common query patterns
- Partial indexes for filtered queries
- GIN indexes for JSONB fields
- Text search indexes for searchable fields

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import text

# revision identifiers, used by Alembic.
revision: str = '88247f6dfc40'
down_revision: Union[str, None] = 'f3bf3d6db79a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # === Composite indexes for common query patterns ===
    
    # Account queries by status and subscription
    op.create_index('ix_accounts_status_subscription', 'accounts', ['status', 'subscription_tier'], unique=False)
    
    # User queries by account and status
    op.execute("CREATE INDEX ix_users_account_status ON users USING btree (email, status) WHERE deleted_at IS NULL")
    
    # Workspace queries by account and active status
    op.execute("CREATE INDEX ix_workspaces_account_active ON workspaces USING btree (account_id, is_default) WHERE deleted_at IS NULL")
    
    # Department hierarchy queries
    op.execute("CREATE INDEX ix_departments_hierarchy ON departments USING btree (account_id, parent_id, is_active) WHERE deleted_at IS NULL")
    
    # === Partial indexes for active/pending records ===
    
    # Active memberships
    op.execute("CREATE INDEX ix_account_memberships_active_users ON account_memberships USING btree (account_id, user_id) WHERE status = 'ACTIVE' AND deleted_at IS NULL")
    
    # Pending approvals
    op.execute("CREATE INDEX ix_capex_pending ON capex_proposals USING btree (workspace_id, submitted_at, priority) WHERE status = 'pending_approval'")
    
    # Active workflows
    op.execute("CREATE INDEX ix_workflow_active_runs ON workflow_runs USING btree (workspace_id, started_at) WHERE status IN ('running', 'paused')")
    
    # Pending workflow steps
    op.execute("CREATE INDEX ix_step_runs_pending ON step_runs USING btree (workflow_run_id, created_at) WHERE status = 'pending'")
    
    # === GIN indexes for JSONB fields ===
    
    # Skip metadata indexes for V1 - column names need to be aligned
    # TODO: Re-enable after all migrations updated to use consistent column names
    # op.execute("CREATE INDEX ix_accounts_metadata_gin ON accounts USING gin (metadata)")
    # op.execute("CREATE INDEX ix_users_metadata_gin ON users USING gin (metadata)")
    # Vendor details removed from MVP - no index needed
    op.execute("CREATE INDEX ix_workflow_def_gin ON workflow_definitions USING gin (definition)")
    # op.execute("CREATE INDEX ix_workflow_runs_context_gin ON workflow_runs USING gin (context)")
    
    # Approvers field removed from ApprovalThreshold - no index needed
    
    # === Text search indexes ===
    
    # Full text search on accounts
    op.execute("""
        CREATE INDEX ix_accounts_search ON accounts 
        USING gin (to_tsvector('english', coalesce(name, '') || ' ' || coalesce(display_name, '') || ' ' || coalesce(description, '')))
    """)
    
    # Full text search on users
    op.execute("""
        CREATE INDEX ix_users_search ON users 
        USING gin (to_tsvector('english', coalesce(first_name, '') || ' ' || coalesce(last_name, '') || ' ' || coalesce(email, '')))
    """)
    
    # Full text search on CapEx proposals
    op.execute("""
        CREATE INDEX ix_capex_search ON capex_proposals 
        USING gin (to_tsvector('english', coalesce(name, '') || ' ' || coalesce(description, '') || ' ' || coalesce(justification, '')))
    """)
    
    # Full text search on AOP projects
    op.execute("""
        CREATE INDEX ix_aop_projects_search ON aop_projects 
        USING gin (to_tsvector('english', coalesce(name, '') || ' ' || coalesce(description, '')))
    """)
    
    # === Date range indexes for reporting ===
    
    # Financial year queries
    op.create_index('ix_capex_fiscal_range', 'capex_proposals', ['fiscal_year', 'status', 'created_at'], unique=False)
    op.create_index('ix_aop_year_fiscal', 'aop_project_years', ['fiscal_year', 'project_id'], unique=False)
    
    # Audit trail date ranges
    op.create_index('ix_account_audit_range', 'account_audit_logs', ['entity_id', 'performed_at', 'action'], unique=False)
    op.create_index('ix_user_audit_range', 'user_audit_logs', ['entity_id', 'performed_at', 'action'], unique=False)
    op.create_index('ix_capex_audit_range', 'capex_proposal_audit', ['entity_id', 'performed_at', 'action'], unique=False)
    
    # === Foreign key performance indexes ===
    
    # Frequently joined tables
    op.create_index('ix_capex_dept_requester', 'capex_proposals', ['department_id', 'submitted_by'], unique=False)
    op.create_index('ix_aop_dept', 'aop_projects', ['department_id'], unique=False)
    op.create_index('ix_user_roles_composite', 'user_roles', ['user_id', 'role_id', 'deleted_at'], unique=False)
    
    # === Specialized indexes for business queries ===
    
    # Budget tracking
    op.execute("""
        CREATE INDEX ix_aop_budget_tracking ON aop_project_years 
        USING btree (fiscal_year, planned, actuals_till_date) 
        WHERE deleted_at IS NULL
    """)
    
    # Approval matrix lookup
    op.execute("""
        CREATE INDEX ix_threshold_lookup ON approval_thresholds 
        USING btree (workspace_id, min_amount, max_amount) 
        WHERE is_active = true AND deleted_at IS NULL
    """)
    
    # User permission lookup
    op.execute("""
        CREATE INDEX ix_user_permissions ON user_roles
        USING btree (user_id, account_id, workspace_id)
        WHERE deleted_at IS NULL
    """)


def downgrade() -> None:
    # Drop specialized business query indexes
    op.execute("DROP INDEX IF EXISTS ix_user_permissions")
    op.execute("DROP INDEX IF EXISTS ix_threshold_lookup")
    op.execute("DROP INDEX IF EXISTS ix_aop_budget_tracking")
    
    # Drop foreign key performance indexes
    op.drop_index('ix_user_roles_composite', 'user_roles')
    op.drop_index('ix_aop_dept', 'aop_projects')
    op.drop_index('ix_capex_dept_requester', 'capex_proposals')
    
    # Drop audit trail date range indexes
    op.drop_index('ix_capex_audit_range', 'capex_proposal_audit')
    op.drop_index('ix_user_audit_range', 'user_audit_logs')
    op.drop_index('ix_account_audit_range', 'account_audit_logs')
    
    # Drop financial year indexes
    op.drop_index('ix_aop_year_fiscal', 'aop_project_years')
    op.drop_index('ix_capex_fiscal_range', 'capex_proposals')
    
    # Drop text search indexes
    op.execute("DROP INDEX IF EXISTS ix_aop_projects_search")
    op.execute("DROP INDEX IF EXISTS ix_capex_search")
    op.execute("DROP INDEX IF EXISTS ix_users_search")
    op.execute("DROP INDEX IF EXISTS ix_accounts_search")
    
    # Drop GIN indexes for JSONB
    # Approvers field removed from ApprovalThreshold - no index to drop
    # op.execute("DROP INDEX IF EXISTS ix_workflow_runs_context_gin") # Skipped for V1
    op.execute("DROP INDEX IF EXISTS ix_workflow_def_gin")
    # Vendor details removed from MVP - no index to drop
    # op.execute("DROP INDEX IF EXISTS ix_users_settings_gin") # Skipped for V1
    # op.execute("DROP INDEX IF EXISTS ix_accounts_config_gin") # Skipped for V1
    
    # Drop partial indexes
    op.execute("DROP INDEX IF EXISTS ix_step_runs_pending")
    op.execute("DROP INDEX IF EXISTS ix_workflow_active_runs")
    op.execute("DROP INDEX IF EXISTS ix_capex_pending")
    op.execute("DROP INDEX IF EXISTS ix_account_memberships_active_users")
    
    # Drop composite indexes
    op.execute("DROP INDEX IF EXISTS ix_departments_hierarchy")
    op.execute("DROP INDEX IF EXISTS ix_workspaces_account_active")
    op.execute("DROP INDEX IF EXISTS ix_users_account_status")
    op.drop_index('ix_accounts_status_subscription', 'accounts')