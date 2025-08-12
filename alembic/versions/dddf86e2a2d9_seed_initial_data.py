"""Insert MVP test data (idempotent)

Revision ID: dddf86e2a2d9
Revises: a615d600e3e1
Create Date: 2025-08-09 22:47:52.607798

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import text
from uuid import uuid4
from datetime import datetime, timezone


# revision identifiers, used by Alembic.
revision: str = 'dddf86e2a2d9'
down_revision: Union[str, None] = 'a615d600e3e1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Precomputed bcrypt hashes to avoid runtime dependency
# Test@123 and Admin@123
# Password hashes for Test@123 and Admin@123
TEST_USER_HASH = "$2b$12$udbWzYM2ilDkBhAt.b5SVuSWm9mefIEbVH1iDkNWrmmnSeGjtEvg6"
ADMIN_USER_HASH = "$2b$12$r/jc3wpKTYDXa9CcJRj0FOPGlWDGGPCo6rfjhheJXiQfB0UTnr8yG"


def upgrade() -> None:
    """
    Insert MVP test data for initial deployment.
    This is idempotent - can be run multiple times safely.
    """
    connection = op.get_bind()

    # Check if accounts table exists first (for fresh deployments)
    result = connection.execute(
        text("""
            SELECT EXISTS (
                SELECT FROM information_schema.tables
                WHERE table_schema = 'public'
                AND table_name = 'accounts'
            )
        """)
    )
    table_exists = result.scalar()

    if not table_exists:
        print("⚠️  Accounts table doesn't exist yet - skipping test data insertion")
        print("    (Will be created by schema migration)")
        return

    # Check if test data already exists
    result = connection.execute(
        text("SELECT id FROM accounts WHERE slug = :slug"),
        {"slug": "example-corp"}
    )
    existing_account = result.fetchone()

    if existing_account:
        print("✅ Test data already exists - skipping insertion")
        return

    print("📦 Inserting MVP test data...")

    # Generate UUIDs
    account_id = str(uuid4())
    test_user_id = str(uuid4())
    admin_user_id = str(uuid4())
    owner_role_id = str(uuid4())
    admin_role_id = str(uuid4())
    test_user_role_id = str(uuid4())
    admin_user_role_id = str(uuid4())
    workspace_id = str(uuid4())

    # Current timestamp
    now = datetime.now(timezone.utc)

    # 1. Insert Example Corporation account
    connection.execute(
        text("""
            INSERT INTO accounts (
                id, name, slug, display_name, type, status,
                country, currency, timezone, language,
                primary_email, subscription_tier, max_workspaces, max_users,
                ui_labels, settings, metadata,
                created_at, updated_at
            ) VALUES (
                :id, :name, :slug, :display_name, :type, :status,
                :country, :currency, :timezone, :language,
                :primary_email, :subscription_tier, :max_workspaces, :max_users,
                :ui_labels, :settings, :metadata,
                :created_at, :updated_at
            )
        """),
        {
            "id": account_id,
            "name": "Example Corporation",
            "slug": "example-corp",
            "display_name": "Example Corp",
            "type": "BUSINESS",
            "status": "ACTIVE",
            "country": "USA",
            "currency": "USD",
            "timezone": "America/New_York",
            "language": "en-IN",
            "primary_email": "contact@example.com",
            "subscription_tier": "trial",
            "max_workspaces": 10,
            "max_users": 50,
            "ui_labels": "{}",
            "settings": '{"timezone": "America/New_York", "language": "en", "currency": "USD", "date_format": "MM/DD/YYYY"}',
            "metadata": '{"description": "Test account for MVP development", "created_by": "migration"}',
            "created_at": now,
            "updated_at": now
        }
    )
    print("  ✅ Created Example Corporation account")

    # 2. Insert test user
    connection.execute(
        text("""
            INSERT INTO users (
                id, email, username, password_hash,
                first_name, last_name, display_name,
                status, email_verified, account_id,
                failed_login_attempts, preferences, notification_settings, metadata,
                created_at, updated_at
            ) VALUES (
                :id, :email, :username, :password_hash,
                :first_name, :last_name, :display_name,
                :status, :email_verified, :account_id,
                :failed_login_attempts, :preferences, :notification_settings, :metadata,
                :created_at, :updated_at
            )
        """),
        {
            "id": test_user_id,
            "email": "test@example.com",
            "username": "testuser",
            "password_hash": TEST_USER_HASH,
            "first_name": "Test",
            "last_name": "User",
            "display_name": "Test User",
            "status": "active",
            "email_verified": True,
            "account_id": account_id,
            "failed_login_attempts": 0,
            "preferences": "{}",
            "notification_settings": "{}",
            "metadata": "{}",
            "created_at": now,
            "updated_at": now
        }
    )
    print("  ✅ Created test user (test@example.com / Test@123)")

    # 3. Insert admin user
    connection.execute(
        text("""
            INSERT INTO users (
                id, email, username, password_hash,
                first_name, last_name, display_name,
                status, email_verified, account_id,
                failed_login_attempts, preferences, notification_settings, metadata,
                created_at, updated_at
            ) VALUES (
                :id, :email, :username, :password_hash,
                :first_name, :last_name, :display_name,
                :status, :email_verified, :account_id,
                :failed_login_attempts, :preferences, :notification_settings, :metadata,
                :created_at, :updated_at
            )
        """),
        {
            "id": admin_user_id,
            "email": "admin@example.com",
            "username": "admin",
            "password_hash": ADMIN_USER_HASH,
            "first_name": "Admin",
            "last_name": "User",
            "display_name": "Administrator",
            "status": "active",
            "email_verified": True,
            "account_id": account_id,
            "failed_login_attempts": 0,
            "preferences": "{}",
            "notification_settings": "{}",
            "metadata": "{}",
            "created_at": now,
            "updated_at": now
        }
    )
    print("  ✅ Created admin user (admin@example.com / Admin@123)")

    # 4. Insert roles
    # Account Owner role
    connection.execute(
        text("""
            INSERT INTO roles (
                id, name, display_name, description,
                account_id, permissions, is_system, is_active,
                created_at, updated_at
            ) VALUES (
                :id, :name, :display_name, :description,
                :account_id, :permissions, :is_system, :is_active,
                :created_at, :updated_at
            )
        """),
        {
            "id": owner_role_id,
            "name": "Account Owner",
            "display_name": "Account Owner",
            "description": "Full access to all account resources",
            "account_id": account_id,
            "permissions": '["*"]',
            "is_system": False,
            "is_active": True,
            "created_at": now,
            "updated_at": now
        }
    )

    # System Admin role
    connection.execute(
        text("""
            INSERT INTO roles (
                id, name, display_name, description,
                account_id, permissions, is_system, is_active,
                created_at, updated_at
            ) VALUES (
                :id, :name, :display_name, :description,
                :account_id, :permissions, :is_system, :is_active,
                :created_at, :updated_at
            )
        """),
        {
            "id": admin_role_id,
            "name": "System Admin",
            "display_name": "System Administrator",
            "description": "System-level administrative access",
            "account_id": account_id,
            "permissions": '["*"]',
            "is_system": True,
            "is_active": True,
            "created_at": now,
            "updated_at": now
        }
    )
    print("  ✅ Created roles")

    # 5. Insert user-role mappings
    # Test user -> Account Owner
    connection.execute(
        text("""
            INSERT INTO user_roles (
                id, user_id, role_id, scope,
                account_id, is_active,
                created_at, updated_at
            ) VALUES (
                :id, :user_id, :role_id, :scope,
                :account_id, :is_active,
                :created_at, :updated_at
            )
        """),
        {
            "id": test_user_role_id,
            "user_id": test_user_id,
            "role_id": owner_role_id,
            "scope": "account",
            "account_id": account_id,
            "is_active": True,
            "created_at": now,
            "updated_at": now
        }
    )

    # Admin user -> System Admin
    connection.execute(
        text("""
            INSERT INTO user_roles (
                id, user_id, role_id, scope,
                account_id, is_active,
                created_at, updated_at
            ) VALUES (
                :id, :user_id, :role_id, :scope,
                :account_id, :is_active,
                :created_at, :updated_at
            )
        """),
        {
            "id": admin_user_role_id,
            "user_id": admin_user_id,
            "role_id": admin_role_id,
            "scope": "account",
            "account_id": account_id,
            "is_active": True,
            "created_at": now,
            "updated_at": now
        }
    )
    print("  ✅ Assigned roles to users")

    # 6. Insert default workspace
    connection.execute(
        text("""
            INSERT INTO workspaces (
                id, account_id, name, slug,
                description, type,
                created_at, updated_at
            ) VALUES (
                :id, :account_id, :name, :slug,
                :description, :type,
                :created_at, :updated_at
            )
        """),
        {
            "id": workspace_id,
            "account_id": account_id,
            "name": "Default Workspace",
            "slug": "default",
            "description": "Default workspace for Example Corporation",
            "type": "DEPARTMENT",
            "created_at": now,
            "updated_at": now
        }
    )
    print("  ✅ Created default workspace")

    print("\n🎉 MVP test data inserted successfully!")
    print("  Test credentials:")
    print("    - test@example.com / Test@123")
    print("    - admin@example.com / Admin@123")


def downgrade() -> None:
    """
    Remove MVP test data.
    Be careful - this will delete the test account and all related data!
    """
    connection = op.get_bind()

    # Get account ID
    result = connection.execute(
        text("SELECT id FROM accounts WHERE slug = :slug"),
        {"slug": "example-corp"}
    )
    account = result.fetchone()

    if not account:
        print("No test data to remove")
        return

    account_id = account[0]

    print("🗑️  Removing MVP test data...")

    # Delete in reverse order of foreign key dependencies
    # 1. Delete user_roles
    connection.execute(
        text("DELETE FROM user_roles WHERE account_id = :account_id"),
        {"account_id": account_id}
    )

    # 2. Delete roles
    connection.execute(
        text("DELETE FROM roles WHERE account_id = :account_id"),
        {"account_id": account_id}
    )

    # 3. Delete workspaces
    connection.execute(
        text("DELETE FROM workspaces WHERE account_id = :account_id"),
        {"account_id": account_id}
    )

    # 4. Delete users
    connection.execute(
        text("DELETE FROM users WHERE account_id = :account_id"),
        {"account_id": account_id}
    )

    # 5. Delete account
    connection.execute(
        text("DELETE FROM accounts WHERE id = :account_id"),
        {"account_id": account_id}
    )

    print("✅ MVP test data removed")
