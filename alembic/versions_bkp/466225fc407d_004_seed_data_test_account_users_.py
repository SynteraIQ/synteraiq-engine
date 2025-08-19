"""004_seed_data - Test account, users, departments, approval thresholds

Revision ID: 466225fc407d
Revises: 38712229ca10
Create Date: 2025-08-18 21:01:24.459282

"""
from typing import Sequence, Union
from datetime import datetime
import uuid

from alembic import op
import sqlalchemy as sa
from passlib.context import CryptContext


# revision identifiers, used by Alembic.
revision: str = '466225fc407d'
down_revision: Union[str, None] = '38712229ca10'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def upgrade() -> None:
    """Create comprehensive seed data for MVP testing."""
    
    # Generate UUIDs for all entities
    account_id = str(uuid.uuid4())
    workspace_id = str(uuid.uuid4())
    
    # Department IDs
    dept_finance_id = str(uuid.uuid4())
    dept_it_id = str(uuid.uuid4())
    dept_ops_id = str(uuid.uuid4())
    dept_hr_id = str(uuid.uuid4())
    
    # Permission IDs - IQ Modules
    perm_aop_view_id = str(uuid.uuid4())
    perm_aop_manage_id = str(uuid.uuid4())
    perm_projects_view_id = str(uuid.uuid4())
    perm_projects_manage_id = str(uuid.uuid4())
    perm_analytics_view_id = str(uuid.uuid4())
    perm_analytics_manage_id = str(uuid.uuid4())
    perm_proposal_view_id = str(uuid.uuid4())
    perm_proposal_create_id = str(uuid.uuid4())
    perm_proposal_manage_id = str(uuid.uuid4())
    perm_approval_view_id = str(uuid.uuid4())
    perm_approval_execute_id = str(uuid.uuid4())
    perm_rbac_view_id = str(uuid.uuid4())
    perm_rbac_manage_id = str(uuid.uuid4())
    
    # Role IDs - Business Roles
    role_admin_id = str(uuid.uuid4())
    role_spg_team_id = str(uuid.uuid4())
    role_initiator_id = str(uuid.uuid4())
    role_gm_id = str(uuid.uuid4())
    role_dy_ceo_id = str(uuid.uuid4())
    role_ceo_id = str(uuid.uuid4())
    
    # User IDs
    user_test_id = str(uuid.uuid4())  # Test user (Admin)
    user_spg_id = str(uuid.uuid4())   # SPG Team member
    user_initiator_id = str(uuid.uuid4())  # Initiator
    user_gm_id = str(uuid.uuid4())    # General Manager
    user_dy_ceo_id = str(uuid.uuid4())  # Deputy CEO
    user_ceo_id = str(uuid.uuid4())   # CEO
    
    now = datetime.utcnow()
    
    # 1. Create test account
    op.execute(f"""
        INSERT INTO accounts (
            id, created_at, updated_at, name, slug, display_name, 
            type, status, country, currency, timezone, language,
            subscription_tier, max_workspaces, max_users,
            ui_labels, settings, metadata, primary_email
        ) VALUES (
            '{account_id}', '{now}', '{now}', 'Example Corporation', 'example-corp', 'Example Corporation',
            'BUSINESS', 'ACTIVE', 'USA', 'USD', 'UTC', 'en-US',
            'enterprise', 50, 500,
            '{{}}', '{{"features": ["capex", "aop", "workflows", "analytics", "rbac"]}}', '{{}}', 'admin@example.com'
        );
    """)
    
    # 2. Create default workspace
    op.execute(f"""
        INSERT INTO workspaces (
            id, created_at, updated_at, account_id, name, slug, 
            description, type
        ) VALUES (
            '{workspace_id}', '{now}', '{now}', '{account_id}', 'Corporate Finance', 'corporate-finance',
            'Corporate Finance and CapEx Management Workspace', 'DEPARTMENT'
        );
    """)
    
    # 3. Create departments
    departments = [
        (dept_finance_id, 'Finance', 'FIN', 'Finance and Accounting Department'),
        (dept_it_id, 'IT', 'IT', 'Information Technology Department'),
        (dept_ops_id, 'Operations', 'OPS', 'Operations and Production Department'),
        (dept_hr_id, 'HR', 'HR', 'Human Resources Department')
    ]
    
    for dept_id, name, code, description in departments:
        op.execute(f"""
            INSERT INTO departments (
                id, created_at, updated_at, account_id, workspace_id, 
                name, code, description, is_active
            ) VALUES (
                '{dept_id}', '{now}', '{now}', '{account_id}', '{workspace_id}',
                '{name}', '{code}', '{description}', true
            );
        """)
    
    # 4. Create Permissions for IQ Modules
    permissions = [
        # AOP IQ Permissions
        (perm_aop_view_id, 'aop_iq.view', 'aop_iq', 'view', 'ACCOUNT', 'View AOP projects and data'),
        (perm_aop_manage_id, 'aop_iq.manage', 'aop_iq', 'manage', 'ACCOUNT', 'Manage AOP projects and uploads'),
        
        # Projects IQ Permissions
        (perm_projects_view_id, 'projects_iq.view', 'projects_iq', 'view', 'ACCOUNT', 'View project details and status'),
        (perm_projects_manage_id, 'projects_iq.manage', 'projects_iq', 'manage', 'ACCOUNT', 'Manage project lifecycle'),
        
        # Analytics IQ Permissions
        (perm_analytics_view_id, 'analytics_iq.view', 'analytics_iq', 'view', 'ACCOUNT', 'View analytics and reports'),
        (perm_analytics_manage_id, 'analytics_iq.manage', 'analytics_iq', 'manage', 'ACCOUNT', 'Configure analytics and dashboards'),
        
        # Proposal IQ Permissions  
        (perm_proposal_view_id, 'proposal_iq.view', 'proposal_iq', 'view', 'ACCOUNT', 'View CapEx proposals'),
        (perm_proposal_create_id, 'proposal_iq.create', 'proposal_iq', 'create', 'ACCOUNT', 'Create CapEx proposals'),
        (perm_proposal_manage_id, 'proposal_iq.manage', 'proposal_iq', 'manage', 'ACCOUNT', 'Manage all CapEx proposals'),
        
        # Approval IQ Permissions
        (perm_approval_view_id, 'approval_iq.view', 'approval_iq', 'view', 'ACCOUNT', 'View approval workflows'),
        (perm_approval_execute_id, 'approval_iq.execute', 'approval_iq', 'execute', 'ACCOUNT', 'Execute approvals and rejections'),
        
        # RBAC IQ Permissions
        (perm_rbac_view_id, 'rbac_iq.view', 'rbac_iq', 'view', 'ACCOUNT', 'View roles and permissions'),
        (perm_rbac_manage_id, 'rbac_iq.manage', 'rbac_iq', 'manage', 'ACCOUNT', 'Manage roles and permissions')
    ]
    
    for perm_id, name, resource, action, scope, description in permissions:
        op.execute(f"""
            INSERT INTO permissions (
                id, created_at, updated_at, name, resource, action, 
                scope, description, is_system, is_active
            ) VALUES (
                '{perm_id}', '{now}', '{now}', '{name}', '{resource}', '{action}',
                '{scope}', '{description}', false, true
            );
        """)
    
    # 5. Create Business Roles with Mapped Permissions
    roles = [
        # Admin - Full access to everything
        (role_admin_id, 'admin', 'Administrator', 'Full system access to all IQ modules', None, 5, True,
         f'["{perm_aop_view_id}", "{perm_aop_manage_id}", "{perm_projects_view_id}", "{perm_projects_manage_id}", '
         f'"{perm_analytics_view_id}", "{perm_analytics_manage_id}", "{perm_proposal_view_id}", "{perm_proposal_create_id}", '
         f'"{perm_proposal_manage_id}", "{perm_approval_view_id}", "{perm_approval_execute_id}", '
         f'"{perm_rbac_view_id}", "{perm_rbac_manage_id}"]'),
        
        # SPG Team - AOP IQ, RBAC IQ
        (role_spg_team_id, 'spg_team', 'SPG Team', 'Strategic Planning Group - AOP and RBAC management', account_id, 2, False,
         f'["{perm_aop_view_id}", "{perm_aop_manage_id}", "{perm_rbac_view_id}", "{perm_rbac_manage_id}"]'),
        
        # Initiator - Proposal IQ, Projects IQ
        (role_initiator_id, 'initiator', 'Proposal Initiator', 'Create and track proposals and projects', account_id, 1, False,
         f'["{perm_proposal_view_id}", "{perm_proposal_create_id}", "{perm_projects_view_id}", "{perm_projects_manage_id}"]'),
        
        # GM - Proposals, Approvals
        (role_gm_id, 'general_manager', 'General Manager', 'Review proposals and execute approvals', account_id, 3, False,
         f'["{perm_proposal_view_id}", "{perm_proposal_manage_id}", "{perm_approval_view_id}", "{perm_approval_execute_id}"]'),
        
        # Dy CEO - Approvals, Proposals
        (role_dy_ceo_id, 'deputy_ceo', 'Deputy CEO', 'Senior approval authority', account_id, 4, False,
         f'["{perm_proposal_view_id}", "{perm_proposal_manage_id}", "{perm_approval_view_id}", "{perm_approval_execute_id}", "{perm_analytics_view_id}"]'),
        
        # CEO - Approvals, Proposals
        (role_ceo_id, 'ceo', 'Chief Executive Officer', 'Final approval authority', account_id, 5, False,
         f'["{perm_proposal_view_id}", "{perm_proposal_manage_id}", "{perm_approval_view_id}", "{perm_approval_execute_id}", "{perm_analytics_view_id}"]')
    ]
    
    for role_id, name, display_name, description, acc_id, approval_level, is_system, perms in roles:
        op.execute(f"""
            INSERT INTO roles (
                id, created_at, updated_at, account_id, name, display_name, 
                description, permissions, approval_level, is_system, is_active
            ) VALUES (
                '{role_id}', '{now}', '{now}', {f"'{acc_id}'" if acc_id else 'NULL'}, '{name}', '{display_name}',
                '{description}', '{perms}', {approval_level}, {str(is_system).lower()}, true
            );
        """)
    
    # 6. Create users with appropriate roles
    users = [
        (user_test_id, 'test@example.com', 'Test', 'User', 'Test@123', role_admin_id, 'System test user'),
        (user_spg_id, 'spg.team@example.com', 'Sarah', 'Planning', 'SPG@123', role_spg_team_id, 'Strategic Planning Group'),
        (user_initiator_id, 'john.initiator@example.com', 'John', 'Smith', 'Init@123', role_initiator_id, 'Proposal Initiator'),
        (user_gm_id, 'robert.gm@example.com', 'Robert', 'Johnson', 'GM@123', role_gm_id, 'General Manager'),
        (user_dy_ceo_id, 'linda.dyceo@example.com', 'Linda', 'Williams', 'DyCEO@123', role_dy_ceo_id, 'Deputy CEO'),
        (user_ceo_id, 'michael.ceo@example.com', 'Michael', 'Brown', 'CEO@123', role_ceo_id, 'Chief Executive Officer')
    ]
    
    for user_id, email, first_name, last_name, password, role_id, title in users:
        password_hash = pwd_context.hash(password)
        op.execute(f"""
            INSERT INTO users (
                id, created_at, updated_at, account_id, email, first_name, last_name,
                password_hash, status, email_verified, failed_login_attempts, 
                preferences, notification_settings, metadata, display_name
            ) VALUES (
                '{user_id}', '{now}', '{now}', '{account_id}', '{email}', '{first_name}', '{last_name}',
                '{password_hash}', 'ACTIVE', true, 0, 
                '{{"timezone": "UTC", "language": "en", "title": "{title}"}}', 
                '{{"email": true, "push": true, "approvals": true}}', 
                '{{"department": "Finance", "employee_id": "{email.split("@")[0]}"}}',
                '{first_name} {last_name}'
            );
        """)
        
        # Create user role assignment
        user_role_id = str(uuid.uuid4())
        op.execute(f"""
            INSERT INTO user_roles (
                id, created_at, updated_at, user_id, role_id, scope, 
                account_id, workspace_id, assigned_by, granted_at, is_active
            ) VALUES (
                '{user_role_id}', '{now}', '{now}', '{user_id}', '{role_id}', 'WORKSPACE',
                '{account_id}', '{workspace_id}', '{user_test_id}', '{now}', true
            );
        """)
    
    # 7. Create approval thresholds aligned with roles
    thresholds = [
        ('initiator', 1, 0, 50000, 'Initiator Self-Approval', 24),
        ('general_manager', 3, 50001, 500000, 'General Manager Approval', 48),
        ('deputy_ceo', 4, 500001, 2000000, 'Deputy CEO Approval', 72),
        ('ceo', 5, 2000001, None, 'CEO Approval', 96)
    ]
    
    for approval_role, level, min_amt, max_amt, title, sla_hrs in thresholds:
        threshold_id = str(uuid.uuid4())
        max_amt_sql = f"'{max_amt}'" if max_amt else 'NULL'
        op.execute(f"""
            INSERT INTO approval_thresholds (
                id, created_at, updated_at, account_id, workspace_id,
                min_amount, max_amount, approval_role, approval_level, 
                approval_title, sla_hours, can_delegate, skip_if_budgeted, is_active
            ) VALUES (
                '{threshold_id}', '{now}', '{now}', '{account_id}', '{workspace_id}',
                {min_amt}, {max_amt_sql}, '{approval_role}', {level},
                '{title}', {sla_hrs}, true, false, true
            );
        """)
    
    # 8. Create sample AOP projects
    projects = [
        ('AOP-2025-001', 'ERP System Upgrade', 'Upgrade existing ERP system to latest version', 'IT Infrastructure', 'System Upgrade', dept_it_id, 'IT', 'approved'),
        ('AOP-2025-002', 'Factory Automation Phase 1', 'Automate production line A and B', 'Manufacturing', 'Automation', dept_ops_id, 'Operations', 'planning'),
        ('AOP-2025-003', 'Office Renovation', 'Renovate headquarters office space', 'Facilities', 'Infrastructure', dept_ops_id, 'Operations', 'draft'),
        ('AOP-2025-004', 'Data Center Expansion', 'Expand data center capacity by 50%', 'IT Infrastructure', 'Expansion', dept_it_id, 'IT', 'approved'),
        ('AOP-2025-005', 'HR System Implementation', 'Implement new HRMS system', 'Software', 'New Implementation', dept_hr_id, 'HR', 'planning')
    ]
    
    for project_no, name, description, proj_type, nature, dept_id, dept_name, status in projects:
        project_id = str(uuid.uuid4())
        op.execute(f"""
            INSERT INTO aop_projects (
                id, created_at, updated_at, account_id, workspace_id,
                project_no, name, description, type, nature, department, department_id,
                priority, status, covered_in_mytp, io_wbs_issued, fiscal_year, created_by, updated_by
            ) VALUES (
                '{project_id}', '{now}', '{now}', '{account_id}', '{workspace_id}',
                '{project_no}', '{name}', '{description}', '{proj_type}', '{nature}', '{dept_name}', '{dept_id}',
                'high', '{status}', true, false, 2025, '{user_test_id}', '{user_test_id}'
            );
        """)
        
        # Create project year allocations
        budgets = [
            (2025, 500000, 100000, 50000, 150000),  # FY2025
            (2026, 300000, 0, 200000, 100000),       # FY2026
        ]
        
        for fiscal_year, planned, actuals, estimate, likely in budgets:
            year_id = str(uuid.uuid4())
            op.execute(f"""
                INSERT INTO aop_project_years (
                    id, created_at, updated_at, account_id, project_id,
                    fiscal_year, currency, exchange_rate, planned, 
                    actuals_till_date, estimate, likely, approved
                ) VALUES (
                    '{year_id}', '{now}', '{now}', '{account_id}', '{project_id}',
                    {fiscal_year}, 'USD', 1.0, {planned},
                    {actuals}, {estimate}, {likely}, {planned}
                );
            """)
        
        # Create a sample CapEx proposal for the first project
        if project_no == 'AOP-2025-001':
            proposal_id = str(uuid.uuid4())
            op.execute(f"""
                INSERT INTO capex_proposals (
                    id, created_at, updated_at, account_id, workspace_id,
                    proposal_no, category, aop_project_id, name, description,
                    justification, status, submitted_by, submitted_at,
                    currency, budget_requested, exchange_rate, budget_base,
                    cost_breakdown, priority, vendor_details, workflow_state
                ) VALUES (
                    '{proposal_id}', '{now}', '{now}', '{account_id}', '{workspace_id}',
                    'CAPEX-2025-001', 'budgeted', '{project_id}', 'ERP System Upgrade - Phase 1',
                    'Initial phase of ERP system upgrade focusing on core modules',
                    'Current system is outdated and lacks critical features needed for business growth',
                    'PENDING_APPROVAL', '{user_initiator_id}', '{now}',
                    'USD', 250000, 1.0, 250000,
                    '{{"hardware": 100000, "software": 100000, "services": 50000}}',
                    'high',
                    '{{"primary": "TechCorp Solutions", "contact": "sales@techcorp.com"}}',
                    '{{"current_step": "gm_approval", "history": []}}'
                );
            """)


def downgrade() -> None:
    """Remove all seed data."""
    # Delete in reverse order of foreign key dependencies
    op.execute("DELETE FROM capex_proposals")
    op.execute("DELETE FROM aop_project_years")
    op.execute("DELETE FROM aop_projects")
    op.execute("DELETE FROM approval_thresholds")
    op.execute("DELETE FROM user_roles")
    op.execute("DELETE FROM users")
    op.execute("DELETE FROM roles")
    op.execute("DELETE FROM permissions")
    op.execute("DELETE FROM departments")
    op.execute("DELETE FROM workspaces")
    op.execute("DELETE FROM accounts")