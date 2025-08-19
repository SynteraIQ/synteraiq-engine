# alembic/versions/0001_core.py
"""Core v1 schema: accounts, users, workspaces, memberships, and RBAC."""

# Alembic identifiers
revision = "0001_core"
down_revision = None
branch_labels = None
depends_on = None

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as psql


def upgrade():
    # =========================
    # ACCOUNTS
    # =========================
    op.create_table(
        "accounts",
        sa.Column("id", psql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", psql.UUID(as_uuid=True), nullable=True),

        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("slug", sa.String(100), nullable=False),
        sa.Column("display_name", sa.String(255), nullable=False),
        sa.Column("description", sa.String(500)),

        sa.Column("type", sa.String(50), nullable=False, server_default=sa.text("'BUSINESS'")),
        sa.Column("status", sa.String(50), nullable=False, server_default=sa.text("'ACTIVE'")),

        sa.Column("tax_id", sa.String(50), unique=True),
        sa.Column("industry", sa.String(50)),
        sa.Column("company_size", sa.String(20)),
        sa.Column("regulatory_region", sa.String(50)),

        sa.Column("primary_email", sa.String(255)),
        sa.Column("primary_phone", sa.String(50)),

        sa.Column("country", sa.String(3),  nullable=False, server_default=sa.text("'IND'")),
        sa.Column("currency", sa.String(10), nullable=False, server_default=sa.text("'INR'")),
        sa.Column("timezone", sa.String(50), nullable=False, server_default=sa.text("'Asia/Kolkata'")),
        sa.Column("language", sa.String(10), nullable=False, server_default=sa.text("'en-IN'")),

        sa.Column("subscription_tier", sa.String(50), nullable=False, server_default=sa.text("'trial'")),
        sa.Column("max_workspaces", sa.Integer(), nullable=False, server_default=sa.text("10")),
        sa.Column("max_users", sa.Integer(), nullable=False, server_default=sa.text("50")),

        sa.Column("ui_labels", psql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("settings",  psql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("metadata",  psql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),

        sa.CheckConstraint("max_workspaces >= 0", name="ck_accounts_max_workspaces_nonneg"),
        sa.CheckConstraint("max_users >= 0",      name="ck_accounts_max_users_nonneg"),
        sa.CheckConstraint(
            "lower(slug) NOT IN ('www','admin','api','app','static')",
            name="ck_accounts_slug_not_reserved",
        ),
    )
    op.create_index("ix_accounts_name", "accounts", ["name"])
    op.create_index("ix_accounts_status", "accounts", ["status"])
    op.create_index("ix_accounts_type", "accounts", ["type"])
    op.create_index("ix_accounts_status_type", "accounts", ["status", "type"])
    op.create_index("ix_accounts_primary_email", "accounts", ["primary_email"])
    op.create_index("ux_accounts_lower_slug", "accounts", [sa.text("lower(slug)")], unique=True)
    op.create_index("ix_accounts_created_by", "accounts", ["created_by"])
    op.create_index("ix_accounts_updated_by", "accounts", ["updated_by"])

    # =========================
    # USERS (GLOBAL)
    # =========================
    op.create_table(
        "users",
        sa.Column("id", psql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", psql.UUID(as_uuid=True), nullable=True),

        # Auth (global)
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=True),

        # Profile (global)
        sa.Column("first_name", sa.String(100), nullable=False),
        sa.Column("last_name", sa.String(100), nullable=False),
        sa.Column("display_name", sa.String(255), nullable=True),
        sa.Column("avatar_url", sa.String(500), nullable=True),

        # Status / tracking
        sa.Column("status", sa.String(20), nullable=False, server_default=sa.text("'ACTIVE'")),
        sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),

        # Bag
        sa.Column("metadata", psql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
    )
    op.create_index("ix_users_status", "users", ["status"])
    op.create_index("ux_users_lower_email", "users", [sa.text("lower(email)")], unique=True)
    op.create_index("ix_users_created_by", "users", ["created_by"])
    op.create_index("ix_users_updated_by", "users", ["updated_by"])

    # =========================
    # WORKSPACES (1‑N accounts)
    # =========================
    op.create_table(
        "workspaces",
        sa.Column("id", psql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", psql.UUID(as_uuid=True), nullable=True),

        sa.Column("account_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("slug", sa.String(100), nullable=False),
        sa.Column("description", sa.String(500)),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),

        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], name="fk_workspaces_account", ondelete="CASCADE"),
        sa.UniqueConstraint("account_id", "slug", name="uq_workspaces_account_slug"),
    )
    op.create_index("ix_workspaces_account_id", "workspaces", ["account_id"])
    op.create_index("ix_workspaces_name", "workspaces", ["name"])
    op.create_index(
        "ux_workspaces_account_lower_slug",
        "workspaces",
        [sa.text("account_id"), sa.text("lower(slug)")],
        unique=True,
    )
    op.create_index("ix_workspaces_created_by", "workspaces", ["created_by"])
    op.create_index("ix_workspaces_updated_by", "workspaces", ["updated_by"])

    # =========================
    # ACCOUNT MEMBERSHIPS (accounts ↔ users)
    # =========================
    op.create_table(
        "account_memberships",
        sa.Column("id", psql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", psql.UUID(as_uuid=True), nullable=True),

        sa.Column("account_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id",    psql.UUID(as_uuid=True), nullable=False),

        # per-account identity knobs
        sa.Column("username", sa.String(100), nullable=True),
        sa.Column("display_name_override", sa.String(255), nullable=True),

        sa.Column("role_hint", sa.String(64)),
        sa.Column("status", sa.String(32), nullable=False, server_default=sa.text("'ACTIVE'")),
        sa.Column("meta", psql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),

        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], name="fk_account_memberships_account", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"],    ["users.id"],    name="fk_account_memberships_user",    ondelete="CASCADE"),
        sa.UniqueConstraint("account_id", "user_id", name="uq_account_memberships_account_user"),
        sa.CheckConstraint("status in ('ACTIVE','INVITED','SUSPENDED')", name="ck_account_memberships_status_known"),
    )
    op.create_index("ix_account_memberships_account_id", "account_memberships", ["account_id"])
    op.create_index("ix_account_memberships_user_id", "account_memberships", ["user_id"])
    op.create_index("ix_account_memberships_status", "account_memberships", ["status"])
    op.create_index("ix_account_memberships_created_by", "account_memberships", ["created_by"])
    op.create_index("ix_account_memberships_updated_by", "account_memberships", ["updated_by"])
    # case-insensitive per-account username uniqueness, when username is not null
    op.create_index(
        "ux_account_memberships_account_lower_username",
        "account_memberships",
        [sa.text("account_id"), sa.text("lower(username)")],
        unique=True,
        postgresql_where=sa.text("username IS NOT NULL"),
    )

    # =========================
    # WORKSPACE MEMBERSHIPS (workspaces ↔ users)  [composite PK]
    # =========================
    op.create_table(
        "workspace_memberships",
        sa.Column("workspace_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", psql.UUID(as_uuid=True), nullable=False),

        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("joined_at",  sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),

        sa.Column("status", sa.String(32), nullable=False, server_default=sa.text("'ACTIVE'")),
        sa.Column("meta",   psql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),

        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_ws_memberships_workspace", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"],      ["users.id"],      name="fk_ws_memberships_user",      ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("workspace_id", "user_id", name="pk_workspace_memberships"),
    )
    op.create_index("ix_ws_memberships_workspace_id", "workspace_memberships", ["workspace_id"])
    op.create_index("ix_ws_memberships_user_id", "workspace_memberships", ["user_id"])
    op.create_index("ix_ws_memberships_status", "workspace_memberships", ["status"])
    op.create_index("ix_ws_memberships_created_by", "workspace_memberships", ["created_by"])
    op.create_index("ix_ws_memberships_updated_by", "workspace_memberships", ["updated_by"])

    # =========================
    # RBAC: ROLES, PERMISSIONS, MAPPINGS
    # =========================
    op.create_table(
        "roles",
        sa.Column("id", psql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", psql.UUID(as_uuid=True), nullable=True),

        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("slug", sa.String(64), nullable=False),
        sa.Column("description", sa.String(255)),
        sa.UniqueConstraint("slug", name="uq_roles_slug"),
        sa.UniqueConstraint("name", name="uq_roles_name"),
    )
    op.create_index("ux_roles_lower_slug", "roles", [sa.text("lower(slug)")], unique=True)
    op.create_index("ix_roles_created_by", "roles", ["created_by"])
    op.create_index("ix_roles_updated_by", "roles", ["updated_by"])

    op.create_table(
        "permissions",
        sa.Column("id", psql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", psql.UUID(as_uuid=True), nullable=True),

        sa.Column("key", sa.String(128), nullable=False),   # e.g., "capex.request.create"
        sa.Column("description", sa.String(255)),
        sa.UniqueConstraint("key", name="uq_permissions_key"),
    )
    op.create_index("ux_permissions_lower_key", "permissions", [sa.text("lower(key)")], unique=True)
    op.create_index("ix_permissions_created_by", "permissions", ["created_by"])
    op.create_index("ix_permissions_updated_by", "permissions", ["updated_by"])

    op.create_table(
        "role_permissions",
        sa.Column("role_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("permission_id", psql.UUID(as_uuid=True), nullable=False),

        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", psql.UUID(as_uuid=True), nullable=True),

        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], name="fk_role_permissions_role", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["permission_id"], ["permissions.id"], name="fk_role_permissions_permission", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("role_id", "permission_id", name="pk_role_permissions"),
    )
    op.create_index("ix_role_permissions_role_id", "role_permissions", ["role_id"])
    op.create_index("ix_role_permissions_permission_id", "role_permissions", ["permission_id"])
    op.create_index("ix_role_permissions_created_by", "role_permissions", ["created_by"])
    op.create_index("ix_role_permissions_updated_by", "role_permissions", ["updated_by"])

    # user_roles with scope (global/account/workspace)
    op.create_table(
        "user_roles",
        sa.Column("id", psql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", psql.UUID(as_uuid=True), nullable=True),

        sa.Column("user_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("role_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("account_id", psql.UUID(as_uuid=True), nullable=True),   # NULL => global or workspace-scoped
        sa.Column("workspace_id", psql.UUID(as_uuid=True), nullable=True), # NULL => global or account-scoped

        sa.ForeignKeyConstraint(["user_id"], ["users.id"],         name="fk_user_roles_user",      ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"],         name="fk_user_roles_role",      ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"],   name="fk_user_roles_account",   ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_user_roles_workspace", ondelete="CASCADE"),

        sa.CheckConstraint("(account_id IS NULL) OR (workspace_id IS NULL)", name="ck_user_roles_single_scope"),
    )
    op.create_index("ix_user_roles_user_id", "user_roles", ["user_id"])
    op.create_index("ix_user_roles_role_id", "user_roles", ["role_id"])
    op.create_index("ix_user_roles_account_id", "user_roles", ["account_id"])
    op.create_index("ix_user_roles_workspace_id", "user_roles", ["workspace_id"])
    op.create_index("ix_user_roles_created_by", "user_roles", ["created_by"])
    op.create_index("ix_user_roles_updated_by", "user_roles", ["updated_by"])

    # Partial unique indexes to prevent duplicates at each scope “shape”
    op.create_index(
        "uq_user_roles_global",
        "user_roles",
        ["user_id", "role_id"],
        unique=True,
        postgresql_where=sa.text("account_id IS NULL AND workspace_id IS NULL"),
    )
    op.create_index(
        "uq_user_roles_account",
        "user_roles",
        ["user_id", "role_id", "account_id"],
        unique=True,
        postgresql_where=sa.text("workspace_id IS NULL"),
    )
    op.create_index(
        "uq_user_roles_workspace",
        "user_roles",
        ["user_id", "role_id", "workspace_id"],
        unique=True,
        postgresql_where=sa.text("account_id IS NULL"),
    )


def downgrade():
    # RBAC (reverse order)
    op.drop_index("uq_user_roles_workspace", table_name="user_roles")
    op.drop_index("uq_user_roles_account", table_name="user_roles")
    op.drop_index("uq_user_roles_global", table_name="user_roles")
    op.drop_index("ix_user_roles_updated_by", table_name="user_roles")
    op.drop_index("ix_user_roles_created_by", table_name="user_roles")
    op.drop_index("ix_user_roles_workspace_id", table_name="user_roles")
    op.drop_index("ix_user_roles_account_id", table_name="user_roles")
    op.drop_index("ix_user_roles_role_id", table_name="user_roles")
    op.drop_index("ix_user_roles_user_id", table_name="user_roles")
    op.drop_table("user_roles")

    op.drop_index("ix_role_permissions_updated_by", table_name="role_permissions")
    op.drop_index("ix_role_permissions_created_by", table_name="role_permissions")
    op.drop_index("ix_role_permissions_permission_id", table_name="role_permissions")
    op.drop_index("ix_role_permissions_role_id", table_name="role_permissions")
    op.drop_table("role_permissions")

    op.drop_index("ix_permissions_updated_by", table_name="permissions")
    op.drop_index("ix_permissions_created_by", table_name="permissions")
    op.drop_index("ux_permissions_lower_key", table_name="permissions")
    op.drop_table("permissions")

    op.drop_index("ix_roles_updated_by", table_name="roles")
    op.drop_index("ix_roles_created_by", table_name="roles")
    op.drop_index("ux_roles_lower_slug", table_name="roles")
    op.drop_table("roles")

    # Memberships
    op.drop_index("ix_ws_memberships_updated_by", table_name="workspace_memberships")
    op.drop_index("ix_ws_memberships_created_by", table_name="workspace_memberships")
    op.drop_index("ix_ws_memberships_status", table_name="workspace_memberships")
    op.drop_index("ix_ws_memberships_user_id", table_name="workspace_memberships")
    op.drop_index("ix_ws_memberships_workspace_id", table_name="workspace_memberships")
    op.drop_table("workspace_memberships")

    op.drop_index("ux_account_memberships_account_lower_username", table_name="account_memberships")
    op.drop_index("ix_account_memberships_updated_by", table_name="account_memberships")
    op.drop_index("ix_account_memberships_created_by", table_name="account_memberships")
    op.drop_index("ix_account_memberships_status", table_name="account_memberships")
    op.drop_index("ix_account_memberships_user_id", table_name="account_memberships")
    op.drop_index("ix_account_memberships_account_id", table_name="account_memberships")
    op.drop_table("account_memberships")

    # Workspaces
    op.drop_index("ix_workspaces_updated_by", table_name="workspaces")
    op.drop_index("ix_workspaces_created_by", table_name="workspaces")
    op.drop_index("ux_workspaces_account_lower_slug", table_name="workspaces")
    op.drop_index("ix_workspaces_name", table_name="workspaces")
    op.drop_index("ix_workspaces_account_id", table_name="workspaces")
    op.drop_table("workspaces")

    # Users
    op.drop_index("ix_users_updated_by", table_name="users")
    op.drop_index("ix_users_created_by", table_name="users")
    op.drop_index("ux_users_lower_email", table_name="users")
    op.drop_index("ix_users_status", table_name="users")
    op.drop_table("users")

    # Accounts
    op.drop_index("ix_accounts_updated_by", table_name="accounts")
    op.drop_index("ix_accounts_created_by", table_name="accounts")
    op.drop_index("ux_accounts_lower_slug", table_name="accounts")
    op.drop_index("ix_accounts_primary_email", table_name="accounts")
    op.drop_index("ix_accounts_status_type", table_name="accounts")
    op.drop_index("ix_accounts_type", table_name="accounts")
    op.drop_index("ix_accounts_status", table_name="accounts")
    op.drop_index("ix_accounts_name", table_name="accounts")
    op.drop_table("accounts")
