"""Add initial test data

Revision ID: 17fac7b64786
Revises: 98fae84ceda5
Create Date: 2025-08-11 00:01:20.445889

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
    
    now = datetime.now(timezone.utc)
    
    # Create Example Corporation account
    conn.execute(
        text("""
            INSERT INTO accounts (
                id, name, slug, display_name, type, status,
                country, currency, timezone, locale, language, fiscal_year_start,
                created_at, updated_at, created_by, updated_by
            ) VALUES (
                :id, :name, :slug, :display_name, :type, :status,
                :country, :currency, :timezone, :locale, :language, :fiscal_year_start,
                :now, :now, :created_by, :updated_by
            )
        """),
        {
            "id": account_id,
            "name": "Example Corporation",
            "slug": "example-corp",
            "display_name": "Example Corporation",
            "type": "business",
            "status": "active",
            "country": "IND",
            "currency": "INR",
            "timezone": "Asia/Kolkata",
            "locale": "en-IN",
            "language": "en",
            "fiscal_year_start": 4,
            "now": now,
            "created_by": test_user_id,
            "updated_by": test_user_id
        }
    )
    print("  ✅ Created Example Corporation account")
    
    # Create test user
    conn.execute(
        text("""
            INSERT INTO users (
                id, account_id, email, username, first_name, last_name,
                password_hash, status, is_email_verified,
                created_at, updated_at, created_by, updated_by
            ) VALUES (
                :id, :account_id, :email, :username, :first_name, :last_name,
                :password_hash, :status, :is_email_verified,
                :now, :now, :created_by, :updated_by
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
            "status": "active",
            "is_email_verified": True,
            "now": now,
            "created_by": test_user_id,
            "updated_by": test_user_id
        }
    )
    print("  ✅ Created test user (test@example.com / Test@123)")
    
    # Create admin user
    conn.execute(
        text("""
            INSERT INTO users (
                id, account_id, email, username, first_name, last_name,
                password_hash, status, is_email_verified,
                created_at, updated_at, created_by, updated_by
            ) VALUES (
                :id, :account_id, :email, :username, :first_name, :last_name,
                :password_hash, :status, :is_email_verified,
                :now, :now, :created_by, :updated_by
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
            "status": "active",
            "is_email_verified": True,
            "now": now,
            "created_by": admin_user_id,
            "updated_by": admin_user_id
        }
    )
    print("  ✅ Created admin user (admin@example.com / Admin@123)")
    
    # Create roles
    roles = [
        {
            "id": admin_role_id,
            "account_id": account_id,
            "name": "Administrator",
            "description": "Full system access",
            "scope": "account",
            "permissions": ["*"]
        },
        {
            "id": manager_role_id,
            "account_id": account_id,
            "name": "Manager",
            "description": "Manage workflows and approvals",
            "scope": "workspace",
            "permissions": ["workflow:*", "approval:*", "capex:*"]
        },
        {
            "id": viewer_role_id,
            "account_id": account_id,
            "name": "Viewer",
            "description": "Read-only access",
            "scope": "workspace",
            "permissions": ["read:*"]
        }
    ]
    
    for role in roles:
        conn.execute(
            text("""
                INSERT INTO roles (
                    id, account_id, name, description, scope, permissions,
                    created_at, updated_at, created_by, updated_by
                ) VALUES (
                    :id, :account_id, :name, :description, :scope, :permissions,
                    :now, :now, :created_by, :updated_by
                )
            """),
            {
                **role,
                "permissions": sa.JSON.NULL if not role["permissions"] else role["permissions"],
                "now": now,
                "created_by": admin_user_id,
                "updated_by": admin_user_id
            }
        )
    print("  ✅ Created roles")
    
    # Assign roles to users
    user_roles = [
        {
            "id": str(uuid4()),
            "user_id": admin_user_id,
            "role_id": admin_role_id,
            "account_id": account_id
        },
        {
            "id": str(uuid4()),
            "user_id": test_user_id,
            "role_id": manager_role_id,
            "account_id": account_id
        }
    ]
    
    for user_role in user_roles:
        conn.execute(
            text("""
                INSERT INTO user_roles (
                    id, user_id, role_id, account_id,
                    created_at, updated_at, created_by, updated_by
                ) VALUES (
                    :id, :user_id, :role_id, :account_id,
                    :now, :now, :created_by, :updated_by
                )
            """),
            {
                **user_role,
                "now": now,
                "created_by": admin_user_id,
                "updated_by": admin_user_id
            }
        )
    print("  ✅ Assigned roles to users")
    
    # Create default workspace
    conn.execute(
        text("""
            INSERT INTO workspaces (
                id, account_id, name, slug, type, description,
                created_at, updated_at, created_by, updated_by
            ) VALUES (
                :id, :account_id, :name, :slug, :type, :description,
                :now, :now, :created_by, :updated_by
            )
        """),
        {
            "id": workspace_id,
            "account_id": account_id,
            "name": "Finance Department",
            "slug": "finance",
            "type": "department",
            "description": "Finance and Accounting Department",
            "now": now,
            "created_by": admin_user_id,
            "updated_by": admin_user_id
        }
    )
    print("  ✅ Created default workspace")
    
    print("""
🎉 MVP test data inserted successfully!
  Test credentials:
    - test@example.com / Test@123
    - admin@example.com / Admin@123
""")

def downgrade() -> None:
    """Remove test data"""
    conn = op.get_bind()
    
    # Delete in reverse order due to foreign keys
    conn.execute(text("DELETE FROM user_roles WHERE account_id IN (SELECT id FROM accounts WHERE slug = 'example-corp')"))
    conn.execute(text("DELETE FROM workspaces WHERE account_id IN (SELECT id FROM accounts WHERE slug = 'example-corp')"))
    conn.execute(text("DELETE FROM roles WHERE account_id IN (SELECT id FROM accounts WHERE slug = 'example-corp')"))
    conn.execute(text("DELETE FROM users WHERE account_id IN (SELECT id FROM accounts WHERE slug = 'example-corp')"))
    conn.execute(text("DELETE FROM accounts WHERE slug = 'example-corp'"))