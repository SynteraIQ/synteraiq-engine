"""Add initial test data

Revision ID: 17fac7b64786
Revises: 98fae84ceda5
Create Date: 2025-01-11 00:01:20.445889

"""
from typing import Sequence, Union
from datetime import datetime, timezone
from uuid import uuid4

from alembic import op
import sqlalchemy as sa
from sqlalchemy import text
from passlib.context import CryptContext

# revision identifiers, used by Alembic.
revision: str = '17fac7b64786'
down_revision: Union[str, None] = '98fae84ceda5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def upgrade() -> None:
    """Insert MVP test data (idempotent)"""
    conn = op.get_bind()
    
    # Check if test account already exists
    result = conn.execute(
        text("SELECT id FROM accounts WHERE slug = :slug"),
        {"slug": "example-corp"}
    ).fetchone()
    
    if result:
        print("📦 Test data already exists - skipping")
        return
    
    print("📦 Inserting MVP test data...")
    
    # Generate UUIDs
    account_id = str(uuid4())
    test_user_id = str(uuid4())
    admin_user_id = str(uuid4())
    admin_role_id = str(uuid4())
    manager_role_id = str(uuid4())
    viewer_role_id = str(uuid4())
    workspace_id = str(uuid4())
    
    # Create system permissions
    permission_ids = {}
    permissions = [
        {"code": "admin", "name": "Administrator", "scope": "global"},
        {"code": "workflow.create", "name": "Create Workflow", "scope": "workspace"},
        {"code": "workflow.edit", "name": "Edit Workflow", "scope": "workspace"},
        {"code": "workflow.delete", "name": "Delete Workflow", "scope": "workspace"},
        {"code": "workflow.execute", "name": "Execute Workflow", "scope": "workspace"},
        {"code": "capex.create", "name": "Create CapEx", "scope": "workspace"},
        {"code": "capex.approve", "name": "Approve CapEx", "scope": "workspace"},
        {"code": "capex.view", "name": "View CapEx", "scope": "workspace"},
    ]
    
    for perm in permissions:
        perm_id = str(uuid4())
        permission_ids[perm["code"]] = perm_id
        conn.execute(
            text("""
                INSERT INTO permissions (
                    id, name, code, scope, created_at, updated_at
                ) VALUES (
                    :id, :name, :code, CAST(:scope AS permission_scope), NOW(), NOW()
                )
            """),
            {
                "id": perm_id,
                "name": perm["name"],
                "code": perm["code"],
                "scope": perm["scope"]
            }
        )
    print("  ✅ Created permissions")
    
    now = datetime.now(timezone.utc)
    
    # Create Example Corporation account
    conn.execute(
        text("""
            INSERT INTO accounts (
                id, name, slug, is_active, settings,
                created_at, updated_at
            ) VALUES (
                :id, :name, :slug, true, '{}',
                :now, :now
            )
        """),
        {
            "id": account_id,
            "name": "Example Corporation",
            "slug": "example-corp",
            "now": now
        }
    )
    print("  ✅ Created Example Corporation account")
    
    # Create test user
    conn.execute(
        text("""
            INSERT INTO users (
                id, account_id, email, username, first_name, last_name,
                password_hash, status, email_verified,
                created_at, updated_at
            ) VALUES (
                :id, :account_id, :email, :username, :first_name, :last_name,
                :password_hash, 'active', true,
                :now, :now
            )
        """),
        {
            "id": test_user_id,
            "account_id": account_id,
            "email": "test@example.com",
            "username": "testuser",
            "first_name": "Test",
            "last_name": "User",
            "password_hash": pwd_context.hash("Test@123"),
            "now": now
        }
    )
    print("  ✅ Created test user (test@example.com / Test@123)")
    
    # Create admin user
    conn.execute(
        text("""
            INSERT INTO users (
                id, account_id, email, username, first_name, last_name,
                password_hash, status, email_verified,
                created_at, updated_at
            ) VALUES (
                :id, :account_id, :email, :username, :first_name, :last_name,
                :password_hash, 'active', true,
                :now, :now
            )
        """),
        {
            "id": admin_user_id,
            "account_id": account_id,
            "email": "admin@example.com",
            "username": "adminuser",
            "first_name": "Admin",
            "last_name": "User",
            "password_hash": pwd_context.hash("Admin@123"),
            "now": now
        }
    )
    print("  ✅ Created admin user (admin@example.com / Admin@123)")
    
    # Create roles
    roles = [
        {
            "id": admin_role_id,
            "account_id": account_id,
            "name": "Administrator",
            "code": "admin",
            "description": "Full system access",
            "scope": "account",
            "is_system": False
        },
        {
            "id": manager_role_id,
            "account_id": account_id,
            "name": "Manager",
            "code": "manager",
            "description": "Manage workflows and approvals",
            "scope": "workspace",
            "is_system": False
        },
        {
            "id": viewer_role_id,
            "account_id": account_id,
            "name": "Viewer",
            "code": "viewer",
            "description": "Read-only access",
            "scope": "workspace",
            "is_system": False
        }
    ]
    
    for role in roles:
        conn.execute(
            text("""
                INSERT INTO roles (
                    id, account_id, name, code, description, scope, is_system,
                    created_at, updated_at
                ) VALUES (
                    :id, :account_id, :name, :code, :description, CAST(:scope AS role_scope), :is_system,
                    :now, :now
                )
            """),
            {
                **role,
                "now": now
            }
        )
    print("  ✅ Created roles")
    
    # Assign permissions to roles
    role_permissions = [
        # Admin gets all permissions
        (admin_role_id, permission_ids["admin"]),
        # Manager gets workflow and capex permissions
        (manager_role_id, permission_ids["workflow.create"]),
        (manager_role_id, permission_ids["workflow.edit"]),
        (manager_role_id, permission_ids["workflow.execute"]),
        (manager_role_id, permission_ids["capex.create"]),
        (manager_role_id, permission_ids["capex.approve"]),
        (manager_role_id, permission_ids["capex.view"]),
        # Viewer gets view permissions
        (viewer_role_id, permission_ids["capex.view"]),
    ]
    
    for role_id, permission_id in role_permissions:
        conn.execute(
            text("""
                INSERT INTO role_permissions (role_id, permission_id)
                VALUES (:role_id, :permission_id)
            """),
            {"role_id": role_id, "permission_id": permission_id}
        )
    print("  ✅ Assigned permissions to roles")
    
    # Create default workspace
    conn.execute(
        text("""
            INSERT INTO workspaces (
                id, account_id, name, slug, description, is_active,
                created_at, updated_at
            ) VALUES (
                :id, :account_id, :name, :slug, :description, true,
                :now, :now
            )
        """),
        {
            "id": workspace_id,
            "account_id": account_id,
            "name": "Finance Department",
            "slug": "finance",
            "description": "Finance and Accounting Department",
            "now": now
        }
    )
    print("  ✅ Created default workspace")
    
    # Assign roles to users
    user_roles = [
        {
            "id": str(uuid4()),
            "user_id": admin_user_id,
            "role_id": admin_role_id,
            "scope": "account",
            "account_id": account_id,
            "workspace_id": None,
            "assigned_by": admin_user_id,
            "granted_at": now,
            "is_active": True
        },
        {
            "id": str(uuid4()),
            "user_id": test_user_id,
            "role_id": manager_role_id,
            "scope": "workspace",
            "account_id": account_id,
            "workspace_id": workspace_id,
            "assigned_by": admin_user_id,
            "granted_at": now,
            "is_active": True
        }
    ]
    
    for user_role in user_roles:
        conn.execute(
            text("""
                INSERT INTO user_roles (
                    id, user_id, role_id, scope, account_id, workspace_id,
                    assigned_by, granted_at, is_active,
                    created_at, updated_at
                )
                VALUES (
                    :id, :user_id, :role_id, :scope, :account_id, :workspace_id,
                    :assigned_by, :granted_at, :is_active,
                    :now, :now
                )
            """),
            {**user_role, "now": now}
        )
    print("  ✅ Assigned roles to users")
    
    print("""
🎉 MVP test data inserted successfully!
  Test credentials:
    - test@example.com / Test@123 (Manager in Finance workspace)
    - admin@example.com / Admin@123 (Administrator)
""")

def downgrade() -> None:
    """Remove test data"""
    conn = op.get_bind()
    
    # Delete in reverse order due to foreign keys
    conn.execute(text("DELETE FROM user_roles WHERE user_id IN (SELECT id FROM users WHERE account_id IN (SELECT id FROM accounts WHERE slug = 'example-corp'))"))
    conn.execute(text("DELETE FROM role_permissions WHERE role_id IN (SELECT id FROM roles WHERE account_id IN (SELECT id FROM accounts WHERE slug = 'example-corp'))"))
    conn.execute(text("DELETE FROM workspaces WHERE account_id IN (SELECT id FROM accounts WHERE slug = 'example-corp')"))
    conn.execute(text("DELETE FROM roles WHERE account_id IN (SELECT id FROM accounts WHERE slug = 'example-corp')"))
    conn.execute(text("DELETE FROM users WHERE account_id IN (SELECT id FROM accounts WHERE slug = 'example-corp')"))
    conn.execute(text("DELETE FROM accounts WHERE slug = 'example-corp'"))
    conn.execute(text("DELETE FROM permissions WHERE code LIKE 'workflow.%' OR code LIKE 'capex.%' OR code = 'admin'"))