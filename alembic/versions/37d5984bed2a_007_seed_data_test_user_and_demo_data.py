"""007_seed_data - test user and demo data

Revision ID: 37d5984bed2a
Revises: 4bc484f975d9
Create Date: 2025-08-11 11:13:42.599436

"""
from typing import Sequence, Union
from alembic import op
from sqlalchemy import text
from uuid import uuid4

# revision identifiers, used by Alembic.
revision: str = '37d5984bed2a'
down_revision: Union[str, None] = '4bc484f975d9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Seed minimal demo data: 1 account, 1 user, 1 workspace (idempotent)"""
    conn = op.get_bind()

    # Enable pgcrypto extension for password hashing
    conn.execute(text("CREATE EXTENSION IF NOT EXISTS pgcrypto;"))

    # 1. Upsert account (Example Corporation)
    account_slug = "example-corp"
    account_id = conn.execute(
        text("SELECT id FROM accounts WHERE slug = :slug"),
        {"slug": account_slug}
    ).scalar()
    
    if account_id is None:
        account_id = str(uuid4())
        conn.execute(text("""
            INSERT INTO accounts (
                id, name, slug, display_name, type, status,
                country, currency, timezone, language,
                subscription_tier, max_workspaces, max_users,
                ui_labels, settings, metadata,
                created_at, updated_at
            ) VALUES (
                :id, 'Example Corporation', :slug, 'Example Corporation', 'BUSINESS', 'ACTIVE',
                'USA', 'USD', 'America/New_York', 'en-US',
                'trial', 10, 50,
                '{}', '{}', '{}',
                NOW(), NOW()
            )
        """), {"id": account_id, "slug": account_slug})
        print(f"Created account: {account_slug}")

    # 2. Upsert test user (test@example.com)
    user_email = "test@example.com"
    user_id = conn.execute(
        text("SELECT id FROM users WHERE account_id = :account_id AND email = :email"),
        {"account_id": account_id, "email": user_email}
    ).scalar()
    
    if user_id is None:
        user_id = str(uuid4())
        # Password: Test@123 (hashed using pgcrypto)
        conn.execute(text("""
            INSERT INTO users (
                id, account_id, email, username, password_hash,
                first_name, last_name, display_name,
                status, email_verified, failed_login_attempts,
                preferences, notification_settings, metadata,
                created_at, updated_at
            ) VALUES (
                :id, :account_id, :email, 'testuser', crypt('Test@123', gen_salt('bf')),
                'Test', 'User', 'Test User',
                'ACTIVE', true, 0,
                '{}', '{}', '{}',
                NOW(), NOW()
            )
        """), {"id": user_id, "account_id": account_id, "email": user_email})
        print(f"Created user: {user_email}")

    # 3. Upsert default workspace (General)
    workspace_slug = "general"
    workspace_exists = conn.execute(
        text("SELECT 1 FROM workspaces WHERE account_id = :account_id AND slug = :slug"),
        {"account_id": account_id, "slug": workspace_slug}
    ).scalar()
    
    if not workspace_exists:
        workspace_id = str(uuid4())
        conn.execute(text("""
            INSERT INTO workspaces (
                id, account_id, name, slug, description, type,
                created_by, created_at, updated_at
            ) VALUES (
                :id, :account_id, 'General', :slug, 'Default workspace', 'TEAM',
                :user_id, NOW(), NOW()
            )
        """), {"id": workspace_id, "account_id": account_id, "slug": workspace_slug, "user_id": user_id})
        print(f"Created workspace: {workspace_slug}")

    # 4. Create Admin role for the account (if not exists)
    admin_role_exists = conn.execute(
        text("SELECT 1 FROM roles WHERE account_id = :account_id AND name = 'Admin'"),
        {"account_id": account_id}
    ).scalar()
    
    if not admin_role_exists:
        role_id = str(uuid4())
        conn.execute(text("""
            INSERT INTO roles (
                id, name, display_name, description,
                account_id, permissions, is_system, is_active,
                created_at, updated_at
            ) VALUES (
                :id, 'Admin', 'Administrator', 'Full system access',
                :account_id, '["*"]', false, true,
                NOW(), NOW()
            )
        """), {"id": role_id, "account_id": account_id})
        
        # Assign Admin role to test user
        conn.execute(text("""
            INSERT INTO user_roles (
                id, user_id, role_id, scope,
                account_id, is_active,
                created_at, updated_at
            ) VALUES (
                :id, :user_id, :role_id, 'ACCOUNT',
                :account_id, true,
                NOW(), NOW()
            )
        """), {
            "id": str(uuid4()),
            "user_id": user_id,
            "role_id": role_id,
            "account_id": account_id
        })
        print("Created Admin role and assigned to test user")

    print("\n✅ Seed data complete!")
    print("   Account: example-corp")
    print("   User: test@example.com / Test@123")
    print("   Workspace: general")


def downgrade() -> None:
    """Remove only the demo data we added"""
    conn = op.get_bind()
    
    # Remove user roles for test user
    conn.execute(text("""
        DELETE FROM user_roles
        WHERE user_id IN (
            SELECT id FROM users 
            WHERE email = 'test@example.com' 
            AND account_id IN (SELECT id FROM accounts WHERE slug = 'example-corp')
        )
    """))
    
    # Remove roles for the account
    conn.execute(text("""
        DELETE FROM roles
        WHERE account_id IN (SELECT id FROM accounts WHERE slug = 'example-corp')
    """))
    
    # Remove workspaces
    conn.execute(text("""
        DELETE FROM workspaces
        WHERE account_id IN (SELECT id FROM accounts WHERE slug = 'example-corp')
    """))
    
    # Remove users
    conn.execute(text("""
        DELETE FROM users
        WHERE email = 'test@example.com' 
        AND account_id IN (SELECT id FROM accounts WHERE slug = 'example-corp')
    """))
    
    # Remove account
    conn.execute(text("DELETE FROM accounts WHERE slug = 'example-corp'"))
