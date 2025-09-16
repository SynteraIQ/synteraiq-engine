"""006_seed_data

Revision ID: fee16c338fec
Revises: 88247f6dfc40
Create Date: 2025-08-24 22:25:00.734511

Initial seed data for bootstrap:
- Test account and workspace
- Default permissions
- Default roles
- Test user for development (test@example.com / Test@123)
  NOTE: Test user has SUPER ADMIN role with FULL ACCESS to all features
        This is for development convenience - developers don't need to worry about RBAC

"""
from typing import Sequence, Union
from uuid import uuid4
from datetime import datetime
import json

from alembic import op
import sqlalchemy as sa
from sqlalchemy import text
from sqlalchemy.sql import table, column
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'fee16c338fec'
down_revision: Union[str, None] = '88247f6dfc40'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Generate consistent UUIDs for references
SYSTEM_USER_ID = '00000000-0000-0000-0000-000000000000'
TEST_USER_ID = str(uuid4())
TEST_ACCOUNT_ID = str(uuid4())
TEST_WORKSPACE_ID = str(uuid4())
TEST_DEPT_ID = str(uuid4())

# Role IDs
SUPER_ADMIN_ROLE_ID = str(uuid4())
ACCOUNT_ADMIN_ROLE_ID = str(uuid4())
WORKSPACE_ADMIN_ROLE_ID = str(uuid4())
FINANCE_MANAGER_ROLE_ID = str(uuid4())
EMPLOYEE_ROLE_ID = str(uuid4())
VIEWER_ROLE_ID = str(uuid4())

# Permission IDs
PERM_ACCOUNT_CREATE = str(uuid4())
PERM_ACCOUNT_READ = str(uuid4())
PERM_ACCOUNT_UPDATE = str(uuid4())
PERM_ACCOUNT_DELETE = str(uuid4())

PERM_USER_CREATE = str(uuid4())
PERM_USER_READ = str(uuid4())
PERM_USER_UPDATE = str(uuid4())
PERM_USER_DELETE = str(uuid4())

PERM_WORKSPACE_CREATE = str(uuid4())
PERM_WORKSPACE_READ = str(uuid4())
PERM_WORKSPACE_UPDATE = str(uuid4())
PERM_WORKSPACE_DELETE = str(uuid4())

PERM_CAPEX_CREATE = str(uuid4())
PERM_CAPEX_READ = str(uuid4())
PERM_CAPEX_UPDATE = str(uuid4())
PERM_CAPEX_DELETE = str(uuid4())
PERM_CAPEX_APPROVE = str(uuid4())

PERM_WORKFLOW_CREATE = str(uuid4())
PERM_WORKFLOW_READ = str(uuid4())
PERM_WORKFLOW_EXECUTE = str(uuid4())

# AOP (Annual Operating Plan) permissions
PERM_AOP_CREATE = str(uuid4())
PERM_AOP_READ = str(uuid4())
PERM_AOP_UPDATE = str(uuid4())
PERM_AOP_DELETE = str(uuid4())
PERM_AOP_APPROVE = str(uuid4())

# Additional module permissions for frontend compatibility
PERM_APPROVAL_READ = str(uuid4())
PERM_APPROVAL_MANAGE = str(uuid4())
PERM_APPROVAL_CREATE = str(uuid4())
PERM_APPROVAL_UPDATE = str(uuid4())
PERM_APPROVAL_DELETE = str(uuid4())
PERM_APPROVAL_ADMIN = str(uuid4())
PERM_APPROVAL_ANALYTICS = str(uuid4())

# Attachment permissions
PERM_ATTACHMENT_CREATE = str(uuid4())
PERM_ATTACHMENT_READ = str(uuid4())
PERM_ATTACHMENT_UPDATE = str(uuid4())
PERM_ATTACHMENT_DELETE = str(uuid4())
PERM_ATTACHMENT_ADMIN = str(uuid4())

# Proposal permissions (generic proposal management)
PERM_PROPOSAL_CREATE = str(uuid4())
PERM_PROPOSAL_READ = str(uuid4())
PERM_PROPOSAL_UPDATE = str(uuid4())
PERM_PROPOSAL_DELETE = str(uuid4())
PERM_PROPOSAL_APPROVE = str(uuid4())
PERM_PROPOSAL_SUBMIT = str(uuid4())
PERM_PROPOSAL_REVIEW = str(uuid4())


def upgrade() -> None:
    # Create test user with pre-hashed password for Test@123
    op.execute(f"""
        INSERT INTO users (id, email, password_hash, first_name, last_name, display_name, 
                          status, email_verified, created_by, updated_by)
        VALUES (
            '{TEST_USER_ID}',
            'test@example.com',
            '$2b$12$Oo/PBTKfglb0Ur0NyBOPuO/Y1gh2YusFwtlWZr.Q/1v41mgIl2I8y',
            'Test',
            'User',
            'Test User',
            'active',
            true,
            '{SYSTEM_USER_ID}',
            '{SYSTEM_USER_ID}'
        )
    """)
    
    # Create test account
    op.execute(f"""
        INSERT INTO accounts (id, name, slug, display_name, description, type, status,
                             country, currency, timezone, language, subscription_tier,
                             max_workspaces, max_users, created_by, updated_by)
        VALUES (
            '{TEST_ACCOUNT_ID}',
            'Example Corporation',
            'example-corp',
            'Example Corporation',
            'Test account for development and testing',
            'BUSINESS',
            'active',
            'IND',
            'INR',
            'Asia/Kolkata',
            'en-IN',
            'enterprise',
            100,
            500,
            '{TEST_USER_ID}',
            '{TEST_USER_ID}'
        )
    """)
    
    # Create default workspace
    op.execute(f"""
        INSERT INTO workspaces (id, account_id, name, slug, description, is_default,
                               created_by, updated_by)
        VALUES (
            '{TEST_WORKSPACE_ID}',
            '{TEST_ACCOUNT_ID}',
            'Default Workspace',
            'default',
            'Default workspace for Example Corporation',
            true,
            '{TEST_USER_ID}',
            '{TEST_USER_ID}'
        )
    """)
    
    # Create test department
    op.execute(f"""
        INSERT INTO departments (id, account_id, code, name, description, currency, 
                               is_active, created_by, updated_by)
        VALUES (
            '{TEST_DEPT_ID}',
            '{TEST_ACCOUNT_ID}',
            'IT',
            'Information Technology',
            'IT Department',
            'INR',
            true,
            '{TEST_USER_ID}',
            '{TEST_USER_ID}'
        )
    """)
    
    # === Create Permissions ===
    
    # Account permissions
    op.execute(f"""
        INSERT INTO permissions (id, key, description, account_id, created_by, updated_by)
        VALUES 
        ('{PERM_ACCOUNT_CREATE}', 'account.create', 'Create new accounts', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_ACCOUNT_READ}', 'account.read', 'View account details', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_ACCOUNT_UPDATE}', 'account.update', 'Update account information', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_ACCOUNT_DELETE}', 'account.delete', 'Delete accounts', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}')
    """)
    
    # User permissions
    op.execute(f"""
        INSERT INTO permissions (id, key, description, account_id, created_by, updated_by)
        VALUES 
        ('{PERM_USER_CREATE}', 'user.create', 'Create new users', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_USER_READ}', 'user.read', 'View user details', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_USER_UPDATE}', 'user.update', 'Update user information', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_USER_DELETE}', 'user.delete', 'Delete users', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}')
    """)
    
    # Workspace permissions
    op.execute(f"""
        INSERT INTO permissions (id, key, description, account_id, created_by, updated_by)
        VALUES 
        ('{PERM_WORKSPACE_CREATE}', 'workspace.create', 'Create new workspaces', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_WORKSPACE_READ}', 'workspace.read', 'View workspace details', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_WORKSPACE_UPDATE}', 'workspace.update', 'Update workspace information', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_WORKSPACE_DELETE}', 'workspace.delete', 'Delete workspaces', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}')
    """)
    
    # CapEx permissions
    op.execute(f"""
        INSERT INTO permissions (id, key, description, account_id, created_by, updated_by)
        VALUES 
        ('{PERM_CAPEX_CREATE}', 'capex.create', 'Create CapEx proposals', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_CAPEX_READ}', 'capex.read', 'View CapEx proposals', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_CAPEX_UPDATE}', 'capex.update', 'Update CapEx proposals', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_CAPEX_DELETE}', 'capex.delete', 'Delete CapEx proposals', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_CAPEX_APPROVE}', 'capex.approve', 'Approve CapEx proposals', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}')
    """)
    
    # Workflow permissions
    op.execute(f"""
        INSERT INTO permissions (id, key, description, account_id, created_by, updated_by)
        VALUES 
        ('{PERM_WORKFLOW_CREATE}', 'workflow.create', 'Create workflow definitions', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_WORKFLOW_READ}', 'workflow.read', 'View workflow definitions', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_WORKFLOW_EXECUTE}', 'workflow.execute', 'Execute workflows', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}')
    """)
    
    # CapEx Project (AOP) permissions
    op.execute(f"""
        INSERT INTO permissions (id, key, description, account_id, created_by, updated_by)
        VALUES
        ('{PERM_AOP_CREATE}', 'capex.project.create', 'Create CapEx projects', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_AOP_READ}', 'capex.project.read', 'View CapEx projects', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_AOP_UPDATE}', 'capex.project.update', 'Update CapEx projects', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_AOP_DELETE}', 'capex.project.delete', 'Delete CapEx projects', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_AOP_APPROVE}', 'capex.project.approve', 'Approve CapEx projects', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}')
    """)
    
    # CapEx Approval permissions
    op.execute(f"""
        INSERT INTO permissions (id, key, description, account_id, created_by, updated_by)
        VALUES
        ('{PERM_APPROVAL_READ}', 'capex.approval.read', 'View CapEx approval workflows', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_APPROVAL_MANAGE}', 'capex.approval.manage', 'Manage CapEx approval workflows', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_APPROVAL_CREATE}', 'capex.approval.create', 'Create CapEx approval workflows', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_APPROVAL_UPDATE}', 'capex.approval.update', 'Update CapEx approval workflows', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_APPROVAL_DELETE}', 'capex.approval.delete', 'Delete CapEx approval workflows', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_APPROVAL_ADMIN}', 'capex.approval.admin', 'Administer CapEx approval workflows', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_APPROVAL_ANALYTICS}', 'capex.approval.analytics', 'View CapEx approval analytics', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}')
    """)

    # CapEx Attachment permissions
    op.execute(f"""
        INSERT INTO permissions (id, key, description, account_id, created_by, updated_by)
        VALUES
        ('{PERM_ATTACHMENT_CREATE}', 'capex.attachment.create', 'Upload CapEx attachments', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_ATTACHMENT_READ}', 'capex.attachment.read', 'View CapEx attachments', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_ATTACHMENT_UPDATE}', 'capex.attachment.update', 'Update CapEx attachments', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_ATTACHMENT_DELETE}', 'capex.attachment.delete', 'Delete CapEx attachments', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_ATTACHMENT_ADMIN}', 'capex.attachment.admin', 'Administer CapEx attachments', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}')
    """)
    
    # CapEx Proposal permissions
    op.execute(f"""
        INSERT INTO permissions (id, key, description, account_id, created_by, updated_by)
        VALUES
        ('{PERM_PROPOSAL_CREATE}', 'capex.proposal.create', 'Create CapEx proposals', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_PROPOSAL_READ}', 'capex.proposal.read', 'View CapEx proposals', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_PROPOSAL_UPDATE}', 'capex.proposal.update', 'Update CapEx proposals', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_PROPOSAL_DELETE}', 'capex.proposal.delete', 'Delete CapEx proposals', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_PROPOSAL_APPROVE}', 'capex.proposal.approve', 'Approve CapEx proposals', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_PROPOSAL_SUBMIT}', 'capex.proposal.submit', 'Submit CapEx proposals for approval', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{PERM_PROPOSAL_REVIEW}', 'capex.proposal.review', 'Review and comment on CapEx proposals', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}')
    """)
    
    # === Create Roles ===
    
    op.execute(f"""
        INSERT INTO roles (id, name, slug, description, account_id, created_by, updated_by)
        VALUES 
        ('{SUPER_ADMIN_ROLE_ID}', 'Super Admin', 'super-admin', 'Full system access', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{ACCOUNT_ADMIN_ROLE_ID}', 'Account Admin', 'account-admin', 'Account-level administration', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{WORKSPACE_ADMIN_ROLE_ID}', 'Workspace Admin', 'workspace-admin', 'Workspace-level administration', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{FINANCE_MANAGER_ROLE_ID}', 'Finance Manager', 'finance-manager', 'Finance and CapEx management', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{EMPLOYEE_ROLE_ID}', 'Employee', 'employee', 'Standard employee access', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}'),
        ('{VIEWER_ROLE_ID}', 'Viewer', 'viewer', 'Read-only access', '{TEST_ACCOUNT_ID}', '{SYSTEM_USER_ID}', '{SYSTEM_USER_ID}')
    """)
    
    # === Assign Permissions to Roles ===
    
    # Super Admin gets everything
    op.execute(f"""
        INSERT INTO role_permissions (role_id, permission_id, created_by)
        SELECT '{SUPER_ADMIN_ROLE_ID}', id, '{SYSTEM_USER_ID}'
        FROM permissions
    """)
    
    # Account Admin gets account/user/workspace management
    op.execute(f"""
        INSERT INTO role_permissions (role_id, permission_id, created_by)
        VALUES 
        ('{ACCOUNT_ADMIN_ROLE_ID}', '{PERM_ACCOUNT_READ}', '{SYSTEM_USER_ID}'),
        ('{ACCOUNT_ADMIN_ROLE_ID}', '{PERM_ACCOUNT_UPDATE}', '{SYSTEM_USER_ID}'),
        ('{ACCOUNT_ADMIN_ROLE_ID}', '{PERM_USER_CREATE}', '{SYSTEM_USER_ID}'),
        ('{ACCOUNT_ADMIN_ROLE_ID}', '{PERM_USER_READ}', '{SYSTEM_USER_ID}'),
        ('{ACCOUNT_ADMIN_ROLE_ID}', '{PERM_USER_UPDATE}', '{SYSTEM_USER_ID}'),
        ('{ACCOUNT_ADMIN_ROLE_ID}', '{PERM_USER_DELETE}', '{SYSTEM_USER_ID}'),
        ('{ACCOUNT_ADMIN_ROLE_ID}', '{PERM_WORKSPACE_CREATE}', '{SYSTEM_USER_ID}'),
        ('{ACCOUNT_ADMIN_ROLE_ID}', '{PERM_WORKSPACE_READ}', '{SYSTEM_USER_ID}'),
        ('{ACCOUNT_ADMIN_ROLE_ID}', '{PERM_WORKSPACE_UPDATE}', '{SYSTEM_USER_ID}'),
        ('{ACCOUNT_ADMIN_ROLE_ID}', '{PERM_WORKSPACE_DELETE}', '{SYSTEM_USER_ID}')
    """)
    
    # Finance Manager gets CapEx, AOP, Proposal, and workflow permissions
    op.execute(f"""
        INSERT INTO role_permissions (role_id, permission_id, created_by)
        VALUES 
        ('{FINANCE_MANAGER_ROLE_ID}', '{PERM_CAPEX_CREATE}', '{SYSTEM_USER_ID}'),
        ('{FINANCE_MANAGER_ROLE_ID}', '{PERM_CAPEX_READ}', '{SYSTEM_USER_ID}'),
        ('{FINANCE_MANAGER_ROLE_ID}', '{PERM_CAPEX_UPDATE}', '{SYSTEM_USER_ID}'),
        ('{FINANCE_MANAGER_ROLE_ID}', '{PERM_CAPEX_DELETE}', '{SYSTEM_USER_ID}'),
        ('{FINANCE_MANAGER_ROLE_ID}', '{PERM_CAPEX_APPROVE}', '{SYSTEM_USER_ID}'),
        ('{FINANCE_MANAGER_ROLE_ID}', '{PERM_AOP_CREATE}', '{SYSTEM_USER_ID}'),
        ('{FINANCE_MANAGER_ROLE_ID}', '{PERM_AOP_READ}', '{SYSTEM_USER_ID}'),
        ('{FINANCE_MANAGER_ROLE_ID}', '{PERM_AOP_UPDATE}', '{SYSTEM_USER_ID}'),
        ('{FINANCE_MANAGER_ROLE_ID}', '{PERM_AOP_DELETE}', '{SYSTEM_USER_ID}'),
        ('{FINANCE_MANAGER_ROLE_ID}', '{PERM_AOP_APPROVE}', '{SYSTEM_USER_ID}'),
        ('{FINANCE_MANAGER_ROLE_ID}', '{PERM_PROPOSAL_CREATE}', '{SYSTEM_USER_ID}'),
        ('{FINANCE_MANAGER_ROLE_ID}', '{PERM_PROPOSAL_READ}', '{SYSTEM_USER_ID}'),
        ('{FINANCE_MANAGER_ROLE_ID}', '{PERM_PROPOSAL_UPDATE}', '{SYSTEM_USER_ID}'),
        ('{FINANCE_MANAGER_ROLE_ID}', '{PERM_PROPOSAL_DELETE}', '{SYSTEM_USER_ID}'),
        ('{FINANCE_MANAGER_ROLE_ID}', '{PERM_PROPOSAL_APPROVE}', '{SYSTEM_USER_ID}'),
        ('{FINANCE_MANAGER_ROLE_ID}', '{PERM_PROPOSAL_SUBMIT}', '{SYSTEM_USER_ID}'),
        ('{FINANCE_MANAGER_ROLE_ID}', '{PERM_PROPOSAL_REVIEW}', '{SYSTEM_USER_ID}'),
        ('{FINANCE_MANAGER_ROLE_ID}', '{PERM_WORKFLOW_READ}', '{SYSTEM_USER_ID}'),
        ('{FINANCE_MANAGER_ROLE_ID}', '{PERM_WORKFLOW_EXECUTE}', '{SYSTEM_USER_ID}'),
        ('{FINANCE_MANAGER_ROLE_ID}', '{PERM_APPROVAL_READ}', '{SYSTEM_USER_ID}'),
        ('{FINANCE_MANAGER_ROLE_ID}', '{PERM_APPROVAL_MANAGE}', '{SYSTEM_USER_ID}')
    """)
    
    # Employee gets basic CapEx, AOP, and Proposal permissions
    op.execute(f"""
        INSERT INTO role_permissions (role_id, permission_id, created_by)
        VALUES 
        ('{EMPLOYEE_ROLE_ID}', '{PERM_CAPEX_CREATE}', '{SYSTEM_USER_ID}'),
        ('{EMPLOYEE_ROLE_ID}', '{PERM_CAPEX_READ}', '{SYSTEM_USER_ID}'),
        ('{EMPLOYEE_ROLE_ID}', '{PERM_CAPEX_UPDATE}', '{SYSTEM_USER_ID}'),
        ('{EMPLOYEE_ROLE_ID}', '{PERM_AOP_CREATE}', '{SYSTEM_USER_ID}'),
        ('{EMPLOYEE_ROLE_ID}', '{PERM_AOP_READ}', '{SYSTEM_USER_ID}'),
        ('{EMPLOYEE_ROLE_ID}', '{PERM_AOP_UPDATE}', '{SYSTEM_USER_ID}'),
        ('{EMPLOYEE_ROLE_ID}', '{PERM_PROPOSAL_CREATE}', '{SYSTEM_USER_ID}'),
        ('{EMPLOYEE_ROLE_ID}', '{PERM_PROPOSAL_READ}', '{SYSTEM_USER_ID}'),
        ('{EMPLOYEE_ROLE_ID}', '{PERM_PROPOSAL_UPDATE}', '{SYSTEM_USER_ID}'),
        ('{EMPLOYEE_ROLE_ID}', '{PERM_PROPOSAL_SUBMIT}', '{SYSTEM_USER_ID}'),
        ('{EMPLOYEE_ROLE_ID}', '{PERM_WORKFLOW_READ}', '{SYSTEM_USER_ID}'),
        ('{EMPLOYEE_ROLE_ID}', '{PERM_WORKFLOW_EXECUTE}', '{SYSTEM_USER_ID}'),
        ('{EMPLOYEE_ROLE_ID}', '{PERM_APPROVAL_READ}', '{SYSTEM_USER_ID}')
    """)
    
    # Viewer gets read-only permissions
    op.execute(f"""
        INSERT INTO role_permissions (role_id, permission_id, created_by)
        VALUES 
        ('{VIEWER_ROLE_ID}', '{PERM_ACCOUNT_READ}', '{SYSTEM_USER_ID}'),
        ('{VIEWER_ROLE_ID}', '{PERM_USER_READ}', '{SYSTEM_USER_ID}'),
        ('{VIEWER_ROLE_ID}', '{PERM_WORKSPACE_READ}', '{SYSTEM_USER_ID}'),
        ('{VIEWER_ROLE_ID}', '{PERM_CAPEX_READ}', '{SYSTEM_USER_ID}'),
        ('{VIEWER_ROLE_ID}', '{PERM_AOP_READ}', '{SYSTEM_USER_ID}'),
        ('{VIEWER_ROLE_ID}', '{PERM_PROPOSAL_READ}', '{SYSTEM_USER_ID}'),
        ('{VIEWER_ROLE_ID}', '{PERM_WORKFLOW_READ}', '{SYSTEM_USER_ID}'),
        ('{VIEWER_ROLE_ID}', '{PERM_APPROVAL_READ}', '{SYSTEM_USER_ID}')
    """)
    
    # === Create Memberships ===
    
    # Add test user to account
    op.execute(f"""
        INSERT INTO account_memberships (id, account_id, user_id, username, status, created_by, updated_by)
        VALUES (
            '{uuid4()}',
            '{TEST_ACCOUNT_ID}',
            '{TEST_USER_ID}',
            'test',
            'active',
            '{SYSTEM_USER_ID}',
            '{SYSTEM_USER_ID}'
        )
    """)
    
    # Add test user to workspace
    op.execute(f"""
        INSERT INTO workspace_memberships (workspace_id, user_id, status, created_by, updated_by)
        VALUES (
            '{TEST_WORKSPACE_ID}',
            '{TEST_USER_ID}',
            'active',
            '{SYSTEM_USER_ID}',
            '{SYSTEM_USER_ID}'
        )
    """)
    
    # === Assign Roles to Test User ===
    
    # Make test user SUPER ADMIN - full access to everything for development
    op.execute(f"""
        INSERT INTO user_roles (id, user_id, role_id, account_id, created_by, updated_by)
        VALUES (
            '{uuid4()}',
            '{TEST_USER_ID}',
            '{SUPER_ADMIN_ROLE_ID}',
            '{TEST_ACCOUNT_ID}',
            '{SYSTEM_USER_ID}',
            '{SYSTEM_USER_ID}'
        )
    """)
    
    # Also keep Account Admin role for backwards compatibility
    op.execute(f"""
        INSERT INTO user_roles (id, user_id, role_id, account_id, created_by, updated_by)
        VALUES (
            '{uuid4()}',
            '{TEST_USER_ID}',
            '{ACCOUNT_ADMIN_ROLE_ID}',
            '{TEST_ACCOUNT_ID}',
            '{SYSTEM_USER_ID}',
            '{SYSTEM_USER_ID}'
        )
    """)
    
    # And Finance Manager for CapEx operations
    op.execute(f"""
        INSERT INTO user_roles (id, user_id, role_id, account_id, created_by, updated_by)
        VALUES (
            '{uuid4()}',
            '{TEST_USER_ID}',
            '{FINANCE_MANAGER_ROLE_ID}',
            '{TEST_ACCOUNT_ID}',
            '{SYSTEM_USER_ID}',
            '{SYSTEM_USER_ID}'
        )
    """)
    
    # === Create Sample Approval Thresholds ===
    
    op.execute(f"""
        INSERT INTO approval_thresholds (id, workspace_id, min_amount, max_amount,
                                        approval_role, approval_level, approval_title,
                                        auto_approve_below, skip_if_budgeted, skip_if_recurring,
                                        is_active, description,
                                        created_by, updated_by, account_id)
        VALUES 
        ('{uuid4()}', '{TEST_WORKSPACE_ID}', 0, 100000,
         'manager', 1, 'Manager Approval',
         10000, false, false,
         true, 'Small purchases requiring manager approval',
         '{TEST_USER_ID}', '{TEST_USER_ID}', '{TEST_ACCOUNT_ID}'),
        
        ('{uuid4()}', '{TEST_WORKSPACE_ID}', 100001, 500000,
         'director', 2, 'Director Approval',
         NULL, false, false,
         true, 'Medium purchases requiring director approval',
         '{TEST_USER_ID}', '{TEST_USER_ID}', '{TEST_ACCOUNT_ID}'),
        
        ('{uuid4()}', '{TEST_WORKSPACE_ID}', 500001, NULL,
         'vp', 3, 'VP Approval',
         NULL, true, false,
         true, 'Large purchases requiring VP approval',
         '{TEST_USER_ID}', '{TEST_USER_ID}', '{TEST_ACCOUNT_ID}')
    """)
    
    # === Create Workflow Templates ===
    
    # Create Budgeted CapEx Template
    BUDGETED_TEMPLATE_ID = uuid4()
    budgeted_template_schema = {
        "name": "Budgeted CapEx Approval Template",
        "description": "Standard approval workflow template for budgeted capital expenditures",
        "category": "budgeted",
        "version": "1.0.0",
        "approval_matrix": [
            {
                "min_amount": 0,
                "max_amount": 5,
                "levels": [
                    {"level": 1, "name": "General Manager", "role": "GM", "timeout_hours": 48}
                ]
            },
            {
                "min_amount": 5,
                "max_amount": 10,
                "levels": [
                    {"level": 1, "name": "General Manager", "role": "GM", "timeout_hours": 48},
                    {"level": 2, "name": "Vice President", "role": "VP", "timeout_hours": 72}
                ]
            },
            {
                "min_amount": 10,
                "max_amount": 15,
                "levels": [
                    {"level": 1, "name": "General Manager", "role": "GM", "timeout_hours": 48},
                    {"level": 2, "name": "Vice President", "role": "VP", "timeout_hours": 72},
                    {"level": 3, "name": "Executive VP", "role": "EVP", "timeout_hours": 96}
                ]
            },
            {
                "min_amount": 15,
                "max_amount": 20,
                "levels": [
                    {"level": 1, "name": "General Manager", "role": "GM", "timeout_hours": 48},
                    {"level": 2, "name": "Vice President", "role": "VP", "timeout_hours": 72},
                    {"level": 3, "name": "Executive VP", "role": "EVP", "timeout_hours": 96},
                    {"level": 4, "name": "Deputy CEO", "role": "DCEO", "timeout_hours": 120}
                ]
            },
            {
                "min_amount": 20,
                "max_amount": None,
                "levels": [
                    {"level": 1, "name": "General Manager", "role": "GM", "timeout_hours": 48},
                    {"level": 2, "name": "Vice President", "role": "VP", "timeout_hours": 72},
                    {"level": 3, "name": "Executive VP", "role": "EVP", "timeout_hours": 96},
                    {"level": 4, "name": "Deputy CEO", "role": "DCEO", "timeout_hours": 120},
                    {"level": 5, "name": "Chief Executive Officer", "role": "CEO", "timeout_hours": 168}
                ]
            }
        ],
        "rules": {
            "auto_approve_below": 5,
            "escalation_days": 3,
            "allow_delegation": True,
            "require_all_approvals": True
        }
    }
    
    # Insert Budgeted Template
    op.execute(f"""
        INSERT INTO workflow_templates (
            id, slug, name, description, domain, category, 
            template_schema, account_id, is_published,
            version, version_tag, is_current, is_draft,
            created_by, updated_by
        )
        VALUES (
            '{BUDGETED_TEMPLATE_ID}',
            'wf-capex-budgeted',
            'Budgeted CapEx Approval Template',
            'Reusable template for budgeted capital expenditure approval workflows',
            'finance',
            'capex',
            '{json.dumps(budgeted_template_schema)}'::json,
            '{TEST_ACCOUNT_ID}',
            true,
            1, 'v1.0.0', true, false,
            '{SYSTEM_USER_ID}',
            '{SYSTEM_USER_ID}'
        )
    """)
    
    # Create Unbudgeted CapEx Template
    UNBUDGETED_TEMPLATE_ID = uuid4()
    unbudgeted_template_schema = {
        "name": "Unbudgeted CapEx Approval Template",
        "description": "Enhanced approval workflow template for unbudgeted capital expenditures",
        "category": "unbudgeted",
        "version": "1.0.0",
        "approval_matrix": [
            {
                "min_amount": 0,
                "max_amount": 20,
                "levels": [
                    {"level": 1, "name": "General Manager", "role": "GM", "timeout_hours": 48},
                    {"level": 2, "name": "Vice President", "role": "VP", "timeout_hours": 72},
                    {"level": 3, "name": "Executive VP", "role": "EVP", "timeout_hours": 96},
                    {"level": 4, "name": "Deputy CEO", "role": "DCEO", "timeout_hours": 120}
                ]
            },
            {
                "min_amount": 20,
                "max_amount": 50,
                "levels": [
                    {"level": 1, "name": "General Manager", "role": "GM", "timeout_hours": 48},
                    {"level": 2, "name": "Vice President", "role": "VP", "timeout_hours": 72},
                    {"level": 3, "name": "Executive VP", "role": "EVP", "timeout_hours": 96},
                    {"level": 4, "name": "Deputy CEO", "role": "DCEO", "timeout_hours": 120},
                    {"level": 5, "name": "CEO", "role": "CEO", "timeout_hours": 144}
                ]
            },
            {
                "min_amount": 50,
                "max_amount": None,
                "levels": [
                    {"level": 1, "name": "General Manager", "role": "GM", "timeout_hours": 48},
                    {"level": 2, "name": "Vice President", "role": "VP", "timeout_hours": 72},
                    {"level": 3, "name": "Executive VP", "role": "EVP", "timeout_hours": 96},
                    {"level": 4, "name": "Deputy CEO", "role": "DCEO", "timeout_hours": 120},
                    {"level": 5, "name": "CEO", "role": "CEO", "timeout_hours": 144},
                    {"level": 6, "name": "Managing Director/Committee", "role": "MD", "timeout_hours": 168}
                ]
            }
        ],
        "rules": {
            "auto_approve_below": 0,
            "escalation_days": 2,
            "allow_delegation": True,
            "require_all_approvals": True,
            "additional_scrutiny": True
        }
    }
    
    # Insert Unbudgeted Template
    op.execute(f"""
        INSERT INTO workflow_templates (
            id, slug, name, description, domain, category,
            template_schema, account_id, is_published,
            version, version_tag, is_current, is_draft,
            created_by, updated_by
        )
        VALUES (
            '{UNBUDGETED_TEMPLATE_ID}',
            'wf-capex-unbudgeted',
            'Unbudgeted CapEx Approval Template',
            'Reusable template for unbudgeted capital expenditure approval workflows',
            'finance',
            'capex',
            '{json.dumps(unbudgeted_template_schema)}'::json,
            '{TEST_ACCOUNT_ID}',
            true,
            1, 'v1.0.0', true, false,
            '{SYSTEM_USER_ID}',
            '{SYSTEM_USER_ID}'
        )
    """)
    
    # Create Cross-Utilization Template
    XUTIL_TEMPLATE_ID = uuid4()
    xutil_template_schema = {
        "name": "Cross-Utilization Activity",
        "description": "Reusable activity for budget reallocation",
        "category": "budget",
        "version": "1.0.0",
        "type": "subprocess",
        "activity": {
            "phases": [
                {
                    "name": "Phase 1 - Same Department",
                    "max_projects": 5,
                    "approvers": ["HOD", "VP"]
                },
                {
                    "name": "Phase 2 - Cross Department",
                    "max_projects": 5,
                    "approvers": ["HOD", "VP", "CFO", "CEO"]
                }
            ]
        }
    }
    
    # Insert Cross-Utilization Template
    op.execute(f"""
        INSERT INTO workflow_templates (
            id, slug, name, description, domain, category,
            template_schema, account_id, is_published,
            version, version_tag, is_current, is_draft,
            created_by, updated_by
        )
        VALUES (
            '{XUTIL_TEMPLATE_ID}',
            'act-xutil',
            'Cross-Utilization Activity',
            'Cross-utilization subprocess for budget reallocation',
            'finance',
            'budget',
            '{json.dumps(xutil_template_schema)}'::json,
            '{TEST_ACCOUNT_ID}',
            true,
            1, 'v1.0.0', true, false,
            '{SYSTEM_USER_ID}',
            '{SYSTEM_USER_ID}'
        )
    """)
    
    # === Create Workflow Definitions from Templates ===
    
    # Create Budgeted CapEx Workflow Definition
    BUDGETED_WORKFLOW_ID = uuid4()
    op.execute(f"""
        INSERT INTO workflow_definitions (
            id, template_id, account_id, workspace_id, name, description,
            workflow_type, definition, settings, is_active,
            version, version_tag, is_current, is_draft,
            created_by, updated_by
        )
        VALUES (
            '{BUDGETED_WORKFLOW_ID}',
            '{BUDGETED_TEMPLATE_ID}',
            '{TEST_ACCOUNT_ID}',
            '{TEST_WORKSPACE_ID}',
            'Budgeted CapEx Approval',
            'Instance of budgeted approval workflow for this workspace',
            'capex_approval',
            '{json.dumps(budgeted_template_schema)}'::jsonb,
            '{{"notifications_enabled": true}}'::jsonb,
            true,
            1, 'v1.0.0', true, false,
            '{SYSTEM_USER_ID}',
            '{SYSTEM_USER_ID}'
        )
    """)
    
    # Create Unbudgeted CapEx Workflow Definition
    UNBUDGETED_WORKFLOW_ID = uuid4()
    op.execute(f"""
        INSERT INTO workflow_definitions (
            id, template_id, account_id, workspace_id, name, description,
            workflow_type, definition, settings, is_active,
            version, version_tag, is_current, is_draft,
            created_by, updated_by
        )
        VALUES (
            '{UNBUDGETED_WORKFLOW_ID}',
            '{UNBUDGETED_TEMPLATE_ID}',
            '{TEST_ACCOUNT_ID}',
            '{TEST_WORKSPACE_ID}',
            'Unbudgeted CapEx Approval',
            'Instance of unbudgeted approval workflow for this workspace',
            'capex_approval',
            '{json.dumps(unbudgeted_template_schema)}'::jsonb,
            '{{"notifications_enabled": true, "strict_mode": true}}'::jsonb,
            true,
            1, 'v1.0.0', true, false,
            '{SYSTEM_USER_ID}',
            '{SYSTEM_USER_ID}'
        )
    """)
    
    # Create Cross-Utilization Workflow Definition
    XUTIL_WORKFLOW_ID = uuid4()
    op.execute(f"""
        INSERT INTO workflow_definitions (
            id, template_id, account_id, workspace_id, name, description,
            workflow_type, definition, settings, is_active,
            version, version_tag, is_current, is_draft,
            created_by, updated_by
        )
        VALUES (
            '{XUTIL_WORKFLOW_ID}',
            '{XUTIL_TEMPLATE_ID}',
            '{TEST_ACCOUNT_ID}',
            '{TEST_WORKSPACE_ID}',
            'Cross-Utilization Approval',
            'Budget reallocation workflow for this workspace',
            'custom',
            '{json.dumps(xutil_template_schema)}'::jsonb,
            '{{"notifications_enabled": true}}'::jsonb,
            true,
            1, 'v1.0.0', true, false,
            '{SYSTEM_USER_ID}',
            '{SYSTEM_USER_ID}'
        )
    """)


def downgrade() -> None:
    # Delete in reverse order due to foreign key constraints
    
    # Delete workflow definitions
    op.execute(f"DELETE FROM workflow_definitions WHERE workspace_id = '{TEST_WORKSPACE_ID}'")
    
    # Delete workflow templates
    op.execute(f"DELETE FROM workflow_templates WHERE account_id = '{TEST_ACCOUNT_ID}'")
    
    # Delete approval thresholds
    op.execute(f"DELETE FROM approval_thresholds WHERE workspace_id = '{TEST_WORKSPACE_ID}'")
    
    # Delete user roles
    op.execute(f"DELETE FROM user_roles WHERE user_id = '{TEST_USER_ID}'")
    
    # Delete memberships
    op.execute(f"DELETE FROM workspace_memberships WHERE user_id = '{TEST_USER_ID}'")
    op.execute(f"DELETE FROM account_memberships WHERE user_id = '{TEST_USER_ID}'")
    
    # Delete role permissions
    op.execute(f"""
        DELETE FROM role_permissions 
        WHERE role_id IN ('{SUPER_ADMIN_ROLE_ID}', '{ACCOUNT_ADMIN_ROLE_ID}', 
                         '{WORKSPACE_ADMIN_ROLE_ID}', '{FINANCE_MANAGER_ROLE_ID}',
                         '{EMPLOYEE_ROLE_ID}', '{VIEWER_ROLE_ID}')
    """)
    
    # Delete roles
    op.execute(f"""
        DELETE FROM roles 
        WHERE id IN ('{SUPER_ADMIN_ROLE_ID}', '{ACCOUNT_ADMIN_ROLE_ID}', 
                    '{WORKSPACE_ADMIN_ROLE_ID}', '{FINANCE_MANAGER_ROLE_ID}',
                    '{EMPLOYEE_ROLE_ID}', '{VIEWER_ROLE_ID}')
    """)
    
    # Delete permissions
    op.execute("DELETE FROM permissions WHERE created_by = '{}'".format(SYSTEM_USER_ID))
    
    # Delete test data
    op.execute(f"DELETE FROM departments WHERE id = '{TEST_DEPT_ID}'")
    op.execute(f"DELETE FROM workspaces WHERE id = '{TEST_WORKSPACE_ID}'")
    op.execute(f"DELETE FROM accounts WHERE id = '{TEST_ACCOUNT_ID}'")
    op.execute(f"DELETE FROM users WHERE id = '{TEST_USER_ID}'")