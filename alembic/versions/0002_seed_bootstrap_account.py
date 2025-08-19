"""Bootstrap: create base RBAC roles, permissions, and seed synteraiq.com account with admin user

Revision ID: 0002_seed_bootstrap
Revises: 18da78ac77ec
Create Date: 2025-08-19 15:45:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as psql
import uuid
from datetime import datetime
import bcrypt

# revision identifiers, used by Alembic.
revision = '0002_seed_bootstrap'
down_revision = '18da78ac77ec'
branch_labels = None
depends_on = None


def _slugify(value: str) -> str:
    """Convert string to slug format"""
    import re
    return re.sub(r"[^A-Za-z0-9-]+", "-", (value or "").strip()).strip("-").lower()


def _hash_password(password: str) -> str:
    """Hash password using bcrypt"""
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')


def upgrade():
    conn = op.get_bind()
    now = datetime.utcnow()

    # ------------------------
    # Seed base roles
    # ------------------------
    roles = [
        {"slug": "owner",  "name": "Owner",  "description": "Full control over account and all workspaces"},
        {"slug": "admin",  "name": "Admin",  "description": "Manage users, workspaces, and settings"},
        {"slug": "member", "name": "Member", "description": "Standard user access to workspaces"},
        {"slug": "viewer", "name": "Viewer", "description": "Read-only access"},
    ]

    role_ids = {}
    for role in roles:
        row = conn.execute(sa.text("SELECT id FROM roles WHERE slug=:slug"), {"slug": role["slug"]}).first()
        if not row:
            role_id = str(uuid.uuid4())
            conn.execute(sa.text("""
                INSERT INTO roles (id, created_at, updated_at, slug, name, description)
                VALUES (:id, :created_at, :updated_at, :slug, :name, :desc)
            """), {
                "id": role_id, "created_at": now, "updated_at": now,
                "slug": role["slug"], "name": role["name"], "desc": role["description"]
            })
            role_ids[role["slug"]] = role_id
        else:
            role_ids[role["slug"]] = row[0]

    # ------------------------
    # Seed base permissions (optional, for common permissions)
    # ------------------------
    permissions = [
        # Account permissions
        {"key": "account.view", "description": "View account information"},
        {"key": "account.edit", "description": "Edit account settings"},
        {"key": "account.delete", "description": "Delete account"},
        
        # User management
        {"key": "users.view", "description": "View users"},
        {"key": "users.create", "description": "Create new users"},
        {"key": "users.edit", "description": "Edit user information"},
        {"key": "users.delete", "description": "Delete users"},
        
        # Workspace management
        {"key": "workspaces.view", "description": "View workspaces"},
        {"key": "workspaces.create", "description": "Create new workspaces"},
        {"key": "workspaces.edit", "description": "Edit workspace settings"},
        {"key": "workspaces.delete", "description": "Delete workspaces"},
        
        # Finance permissions
        {"key": "capex.view", "description": "View CapEx proposals"},
        {"key": "capex.create", "description": "Create CapEx proposals"},
        {"key": "capex.edit", "description": "Edit CapEx proposals"},
        {"key": "capex.approve", "description": "Approve CapEx proposals"},
        {"key": "capex.delete", "description": "Delete CapEx proposals"},
    ]

    permission_ids = {}
    for perm in permissions:
        row = conn.execute(sa.text("SELECT id FROM permissions WHERE key=:key"), {"key": perm["key"]}).first()
        if not row:
            perm_id = str(uuid.uuid4())
            conn.execute(sa.text("""
                INSERT INTO permissions (id, created_at, updated_at, key, description)
                VALUES (:id, :created_at, :updated_at, :key, :desc)
            """), {
                "id": perm_id, "created_at": now, "updated_at": now,
                "key": perm["key"], "desc": perm["description"]
            })
            permission_ids[perm["key"]] = perm_id
        else:
            permission_ids[perm["key"]] = row[0]

    # ------------------------
    # Map permissions to roles
    # ------------------------
    role_permissions = {
        "owner": [  # All permissions
            "account.view", "account.edit", "account.delete",
            "users.view", "users.create", "users.edit", "users.delete",
            "workspaces.view", "workspaces.create", "workspaces.edit", "workspaces.delete",
            "capex.view", "capex.create", "capex.edit", "capex.approve", "capex.delete",
        ],
        "admin": [  # Most permissions except account deletion
            "account.view", "account.edit",
            "users.view", "users.create", "users.edit", "users.delete",
            "workspaces.view", "workspaces.create", "workspaces.edit",
            "capex.view", "capex.create", "capex.edit", "capex.approve",
        ],
        "member": [  # Standard user permissions
            "account.view",
            "users.view",
            "workspaces.view",
            "capex.view", "capex.create", "capex.edit",
        ],
        "viewer": [  # Read-only permissions
            "account.view",
            "users.view",
            "workspaces.view",
            "capex.view",
        ],
    }

    for role_slug, perm_keys in role_permissions.items():
        if role_slug in role_ids:
            role_id = role_ids[role_slug]
            for perm_key in perm_keys:
                if perm_key in permission_ids:
                    perm_id = permission_ids[perm_key]
                    # Check if mapping exists
                    existing = conn.execute(sa.text("""
                        SELECT 1 FROM role_permissions 
                        WHERE role_id=:rid AND permission_id=:pid
                    """), {"rid": role_id, "pid": perm_id}).first()
                    
                    if not existing:
                        conn.execute(sa.text("""
                            INSERT INTO role_permissions (role_id, permission_id, created_at, updated_at)
                            VALUES (:rid, :pid, :created_at, :updated_at)
                        """), {
                            "rid": role_id, "pid": perm_id,
                            "created_at": now, "updated_at": now
                        })

    # ------------------------
    # Seed synteraiq.com account
    # ------------------------
    acct_name = "SynteraIQ"
    acct_slug = "synteraiq"
    acct_display = "SynteraIQ Platform"
    
    # Check if account exists
    account_id = conn.execute(sa.text("SELECT id FROM accounts WHERE slug=:slug"), {"slug": acct_slug}).scalar()
    if not account_id:
        account_id = str(uuid.uuid4())
        conn.execute(sa.text("""
            INSERT INTO accounts (id, created_at, updated_at, name, slug, display_name, 
                                  description, status, type,
                                  primary_email, primary_phone,
                                  country, currency, timezone, language, 
                                  subscription_tier, max_workspaces, max_users,
                                  ui_labels, settings, metadata)
            VALUES (:id, :created_at, :updated_at, :name, :slug, :display_name, 
                    :description, 'ACTIVE', 'ENTERPRISE',
                    :email, :phone,
                    'IND', 'INR', 'Asia/Kolkata', 'en-IN', 
                    'enterprise', 100, 1000,
                    '{}'::jsonb, '{}'::jsonb, '{}'::jsonb)
        """), {
            "id": account_id, "created_at": now, "updated_at": now,
            "name": acct_name, "slug": acct_slug, "display_name": acct_display,
            "description": "Main SynteraIQ platform account",
            "email": "admin@synteraiq.com",
            "phone": "+91-1234567890"
        })

    # ------------------------
    # Create default workspace
    # ------------------------
    ws_name = "Headquarters"
    ws_slug = "hq"
    
    workspace_id = conn.execute(sa.text("""
        SELECT id FROM workspaces WHERE slug=:slug AND account_id=:aid
    """), {"slug": ws_slug, "aid": account_id}).scalar()
    
    if not workspace_id:
        workspace_id = str(uuid.uuid4())
        conn.execute(sa.text("""
            INSERT INTO workspaces (id, created_at, updated_at, account_id, name, slug, description, is_default)
            VALUES (:id, :created_at, :updated_at, :aid, :name, :slug, :desc, true)
        """), {
            "id": workspace_id, "created_at": now, "updated_at": now,
            "aid": account_id, "name": ws_name, "slug": ws_slug,
            "desc": "Main headquarters workspace"
        })

    # ------------------------
    # Create admin user
    # ------------------------
    admin_email = "admin@synteraiq.com"
    admin_first = "System"
    admin_last = "Administrator"
    admin_pwd = "Admin@123"  # Default password - should be changed on first login
    admin_pwd_hash = _hash_password(admin_pwd)
    
    user_id = conn.execute(sa.text("SELECT id FROM users WHERE email=:email"), {"email": admin_email}).scalar()
    if not user_id:
        user_id = str(uuid.uuid4())
        conn.execute(sa.text("""
            INSERT INTO users (id, created_at, updated_at, email, password_hash,
                               first_name, last_name, display_name,
                               status, email_verified, metadata)
            VALUES (:id, :created_at, :updated_at, :email, :password_hash,
                    :first_name, :last_name, :display_name,
                    'ACTIVE', true, '{}'::jsonb)
        """), {
            "id": user_id, "created_at": now, "updated_at": now,
            "email": admin_email, "password_hash": admin_pwd_hash,
            "first_name": admin_first, "last_name": admin_last,
            "display_name": f"{admin_first} {admin_last}"
        })

    # ------------------------
    # Create account membership
    # ------------------------
    existing_membership = conn.execute(sa.text("""
        SELECT 1 FROM account_memberships WHERE account_id=:aid AND user_id=:uid
    """), {"aid": account_id, "uid": user_id}).first()
    
    if not existing_membership:
        am_id = str(uuid.uuid4())
        conn.execute(sa.text("""
            INSERT INTO account_memberships (id, created_at, updated_at, account_id, user_id, status, meta)
            VALUES (:id, :created_at, :updated_at, :aid, :uid, 'ACTIVE', '{}'::jsonb)
        """), {"id": am_id, "created_at": now, "updated_at": now, "aid": account_id, "uid": user_id})

    # ------------------------
    # Create workspace membership
    # ------------------------
    existing_ws_membership = conn.execute(sa.text("""
        SELECT 1 FROM workspace_memberships WHERE workspace_id=:wid AND user_id=:uid
    """), {"wid": workspace_id, "uid": user_id}).first()
    
    if not existing_ws_membership:
        conn.execute(sa.text("""
            INSERT INTO workspace_memberships (workspace_id, user_id, created_at, updated_at, joined_at, status, meta)
            VALUES (:wid, :uid, :created_at, :updated_at, :joined_at, 'ACTIVE', '{}'::jsonb)
        """), {"wid": workspace_id, "uid": user_id,
               "created_at": now, "updated_at": now, "joined_at": now})

    # ------------------------
    # Assign owner role to admin user
    # ------------------------
    owner_role_id = role_ids.get("owner")
    if owner_role_id:
        existing_role = conn.execute(sa.text("""
            SELECT 1 FROM user_roles
            WHERE user_id=:uid AND role_id=:rid AND account_id=:aid AND workspace_id IS NULL
        """), {"uid": user_id, "rid": owner_role_id, "aid": account_id}).first()
        
        if not existing_role:
            ur_id = str(uuid.uuid4())
            conn.execute(sa.text("""
                INSERT INTO user_roles (id, created_at, updated_at, user_id, role_id, account_id, workspace_id)
                VALUES (:id, :created_at, :updated_at, :uid, :rid, :aid, NULL)
            """), {"id": ur_id, "created_at": now, "updated_at": now,
                   "uid": user_id, "rid": owner_role_id, "aid": account_id})

    # ------------------------
    # Create test user (from CLAUDE.md)
    # ------------------------
    test_email = "test@example.com"
    test_pwd = "Test@123"
    test_pwd_hash = _hash_password(test_pwd)
    
    test_user_id = conn.execute(sa.text("SELECT id FROM users WHERE email=:email"), {"email": test_email}).scalar()
    if not test_user_id:
        test_user_id = str(uuid.uuid4())
        conn.execute(sa.text("""
            INSERT INTO users (id, created_at, updated_at, email, password_hash,
                               first_name, last_name, display_name,
                               status, email_verified, metadata)
            VALUES (:id, :created_at, :updated_at, :email, :password_hash,
                    :first_name, :last_name, :display_name,
                    'ACTIVE', true, '{}'::jsonb)
        """), {
            "id": test_user_id, "created_at": now, "updated_at": now,
            "email": test_email, "password_hash": test_pwd_hash,
            "first_name": "Test", "last_name": "User",
            "display_name": "Test User"
        })

    # Create test account (Example Corporation)
    test_acct_slug = "example-corp"
    test_account_id = conn.execute(sa.text("SELECT id FROM accounts WHERE slug=:slug"), {"slug": test_acct_slug}).scalar()
    if not test_account_id:
        test_account_id = str(uuid.uuid4())
        conn.execute(sa.text("""
            INSERT INTO accounts (id, created_at, updated_at, name, slug, display_name, 
                                  description, status, type,
                                  country, currency, timezone, language, 
                                  subscription_tier, max_workspaces, max_users,
                                  ui_labels, settings, metadata)
            VALUES (:id, :created_at, :updated_at, :name, :slug, :display_name, 
                    :description, 'ACTIVE', 'DEMO',
                    'IND', 'INR', 'Asia/Kolkata', 'en-IN', 
                    'trial', 10, 50,
                    '{}'::jsonb, '{}'::jsonb, '{}'::jsonb)
        """), {
            "id": test_account_id, "created_at": now, "updated_at": now,
            "name": "Example Corporation", "slug": test_acct_slug, 
            "display_name": "Example Corporation",
            "description": "Test account for development"
        })

    # Create test workspace
    test_ws_id = conn.execute(sa.text("""
        SELECT id FROM workspaces WHERE slug='default' AND account_id=:aid
    """), {"aid": test_account_id}).scalar()
    
    if not test_ws_id:
        test_ws_id = str(uuid.uuid4())
        conn.execute(sa.text("""
            INSERT INTO workspaces (id, created_at, updated_at, account_id, name, slug, description, is_default)
            VALUES (:id, :created_at, :updated_at, :aid, :name, :slug, :desc, true)
        """), {
            "id": test_ws_id, "created_at": now, "updated_at": now,
            "aid": test_account_id, "name": "Default", "slug": "default",
            "desc": "Default workspace for Example Corporation"
        })

    # Add test user to test account
    if not conn.execute(sa.text("""
        SELECT 1 FROM account_memberships WHERE account_id=:aid AND user_id=:uid
    """), {"aid": test_account_id, "uid": test_user_id}).first():
        test_am_id = str(uuid.uuid4())
        conn.execute(sa.text("""
            INSERT INTO account_memberships (id, created_at, updated_at, account_id, user_id, status, meta)
            VALUES (:id, :created_at, :updated_at, :aid, :uid, 'ACTIVE', '{}'::jsonb)
        """), {"id": test_am_id, "created_at": now, "updated_at": now, 
               "aid": test_account_id, "uid": test_user_id})

    # Add test user to test workspace
    if not conn.execute(sa.text("""
        SELECT 1 FROM workspace_memberships WHERE workspace_id=:wid AND user_id=:uid
    """), {"wid": test_ws_id, "uid": test_user_id}).first():
        conn.execute(sa.text("""
            INSERT INTO workspace_memberships (workspace_id, user_id, created_at, updated_at, joined_at, status, meta)
            VALUES (:wid, :uid, :created_at, :updated_at, :joined_at, 'ACTIVE', '{}'::jsonb)
        """), {"wid": test_ws_id, "uid": test_user_id,
               "created_at": now, "updated_at": now, "joined_at": now})

    # Assign admin role to test user in test account
    admin_role_id = role_ids.get("admin")
    if admin_role_id:
        if not conn.execute(sa.text("""
            SELECT 1 FROM user_roles
            WHERE user_id=:uid AND role_id=:rid AND account_id=:aid AND workspace_id IS NULL
        """), {"uid": test_user_id, "rid": admin_role_id, "aid": test_account_id}).first():
            test_ur_id = str(uuid.uuid4())
            conn.execute(sa.text("""
                INSERT INTO user_roles (id, created_at, updated_at, user_id, role_id, account_id, workspace_id)
                VALUES (:id, :created_at, :updated_at, :uid, :rid, :aid, NULL)
            """), {"id": test_ur_id, "created_at": now, "updated_at": now,
                   "uid": test_user_id, "rid": admin_role_id, "aid": test_account_id})

    print("✅ Bootstrap seed data created successfully!")
    print("=" * 60)
    print("🏢 Accounts created:")
    print(f"   - SynteraIQ (synteraiq) - Enterprise account")
    print(f"   - Example Corporation (example-corp) - Test account")
    print("")
    print("👤 Users created:")
    print(f"   - admin@synteraiq.com / Admin@123 (Owner role)")
    print(f"   - test@example.com / Test@123 (Admin role)")
    print("")
    print("🔐 Roles created:")
    print(f"   - Owner: Full control")
    print(f"   - Admin: Manage users and settings")
    print(f"   - Member: Standard user access")
    print(f"   - Viewer: Read-only access")
    print("=" * 60)


def downgrade():
    """
    Careful cleanup in reverse order, preserving referential integrity.
    This is a destructive operation and should be used with caution.
    """
    conn = op.get_bind()
    
    # Remove test data first (in reverse order of creation)
    test_email = "test@example.com"
    test_user_id = conn.execute(sa.text("SELECT id FROM users WHERE email=:email"), {"email": test_email}).scalar()
    test_acct_slug = "example-corp"
    test_account_id = conn.execute(sa.text("SELECT id FROM accounts WHERE slug=:slug"), {"slug": test_acct_slug}).scalar()
    
    if test_user_id and test_account_id:
        # Remove user roles
        conn.execute(sa.text("DELETE FROM user_roles WHERE user_id=:uid AND account_id=:aid"), 
                    {"uid": test_user_id, "aid": test_account_id})
        # Remove workspace memberships
        conn.execute(sa.text("DELETE FROM workspace_memberships WHERE user_id=:uid"), {"uid": test_user_id})
        # Remove account memberships
        conn.execute(sa.text("DELETE FROM account_memberships WHERE user_id=:uid"), {"uid": test_user_id})
    
    # Remove test workspace and account
    if test_account_id:
        conn.execute(sa.text("DELETE FROM workspaces WHERE account_id=:aid"), {"aid": test_account_id})
        conn.execute(sa.text("DELETE FROM accounts WHERE id=:id"), {"id": test_account_id})
    
    # Remove test user
    if test_user_id:
        conn.execute(sa.text("DELETE FROM users WHERE id=:id"), {"id": test_user_id})
    
    # Remove synteraiq data
    admin_email = "admin@synteraiq.com"
    admin_user_id = conn.execute(sa.text("SELECT id FROM users WHERE email=:email"), {"email": admin_email}).scalar()
    acct_slug = "synteraiq"
    account_id = conn.execute(sa.text("SELECT id FROM accounts WHERE slug=:slug"), {"slug": acct_slug}).scalar()
    
    if admin_user_id and account_id:
        # Remove user roles
        conn.execute(sa.text("DELETE FROM user_roles WHERE user_id=:uid AND account_id=:aid"), 
                    {"uid": admin_user_id, "aid": account_id})
        # Remove workspace memberships
        conn.execute(sa.text("DELETE FROM workspace_memberships WHERE user_id=:uid"), {"uid": admin_user_id})
        # Remove account memberships
        conn.execute(sa.text("DELETE FROM account_memberships WHERE user_id=:uid"), {"uid": admin_user_id})
    
    # Remove synteraiq workspace and account
    if account_id:
        conn.execute(sa.text("DELETE FROM workspaces WHERE account_id=:aid"), {"aid": account_id})
        conn.execute(sa.text("DELETE FROM accounts WHERE id=:id"), {"id": account_id})
    
    # Remove admin user
    if admin_user_id:
        conn.execute(sa.text("DELETE FROM users WHERE id=:id"), {"id": admin_user_id})
    
    # Remove role-permission mappings
    conn.execute(sa.text("DELETE FROM role_permissions"))
    
    # Remove permissions
    conn.execute(sa.text("DELETE FROM permissions"))
    
    # Remove roles
    conn.execute(sa.text("DELETE FROM roles"))
    
    print("✅ Bootstrap seed data removed successfully!")