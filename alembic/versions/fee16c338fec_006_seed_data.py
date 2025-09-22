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
    """
    IMPORTANT: This migration has been made a no-op for production safety.

    Creating permissions dynamically per account is dangerous and violates
    the principle that permissions should be defined in configuration/permissions.json.

    The test account, user, and permissions should be created through proper
    application flows, not database migrations.
    """
    # NO-OP: Migration disabled for production safety
    pass


def downgrade() -> None:
    """
    NO-OP: Since upgrade is disabled, downgrade is also disabled.
    """
    # NO-OP: Migration disabled for production safety
    pass