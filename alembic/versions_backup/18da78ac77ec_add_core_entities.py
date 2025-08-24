"""Core v1 schema: accounts, users, workspaces, memberships, and RBAC

Revision ID: 18da78ac77ec
Revises:
Create Date: 2025-08-19 15:02:39.848068

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as psql

# revision identifiers, used by Alembic.
revision = '18da78ac77ec'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    # =========================
    # TRIGGER FUNCTION FOR updated_at
    # =========================
    op.execute("""
        CREATE OR REPLACE FUNCTION update_updated_at_column()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.updated_at = CURRENT_TIMESTAMP;
            RETURN NEW;
        END;
        $$ language 'plpgsql';
    """)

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

        # Soft delete columns
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("delete_reason", sa.String(500), nullable=True),

        sa.CheckConstraint("max_workspaces >= 0", name="ck_accounts_max_workspaces_nonneg"),
        sa.CheckConstraint("max_users >= 0",      name="ck_accounts_max_users_nonneg"),
        sa.CheckConstraint(
            "lower(slug) NOT IN ('www','admin','api','app','static')",
            name="ck_accounts_slug_not_reserved",
        ),
        sa.CheckConstraint(
            "type IN ('BUSINESS', 'ENTERPRISE', 'DEMO', 'INTERNAL')",
            name="ck_accounts_type_valid"
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'INACTIVE', 'SUSPENDED', 'TRIAL')",
            name="ck_accounts_status_valid"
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
    op.create_index("ix_accounts_deleted_at", "accounts", ["deleted_at"], postgresql_where=sa.text("deleted_at IS NULL"))

    # Add trigger for updated_at
    op.execute("""
        CREATE TRIGGER update_accounts_updated_at BEFORE UPDATE ON accounts
        FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
    """)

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

        # Soft delete columns
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("delete_reason", sa.String(500), nullable=True),

        sa.CheckConstraint(
            "status IN ('ACTIVE', 'INACTIVE', 'SUSPENDED', 'DELETED')",
            name="ck_users_status_valid"
        ),
    )
    op.create_index("ix_users_status", "users", ["status"])
    op.create_index("ux_users_lower_email", "users", [sa.text("lower(email)")], unique=True)
    op.create_index("ix_users_created_by", "users", ["created_by"])
    op.create_index("ix_users_updated_by", "users", ["updated_by"])
    op.create_index("ix_users_deleted_at", "users", ["deleted_at"], postgresql_where=sa.text("deleted_at IS NULL"))

    # Add trigger for updated_at
    op.execute("""
        CREATE TRIGGER update_users_updated_at BEFORE UPDATE ON users
        FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
    """)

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

        # Soft delete columns
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("delete_reason", sa.String(500), nullable=True),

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
    op.create_index("ix_workspaces_deleted_at", "workspaces", ["deleted_at"], postgresql_where=sa.text("deleted_at IS NULL"))

    # Add trigger for updated_at
    op.execute("""
        CREATE TRIGGER update_workspaces_updated_at BEFORE UPDATE ON workspaces
        FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
    """)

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

        # Soft delete columns (AccountMembership is important for compliance)
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("delete_reason", sa.String(500), nullable=True),

        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], name="fk_account_memberships_account", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"],    ["users.id"],    name="fk_account_memberships_user",    ondelete="CASCADE"),
        sa.UniqueConstraint("account_id", "user_id", name="uq_account_memberships_account_user"),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'INVITED', 'SUSPENDED')",
            name="ck_account_memberships_status_valid"
        ),
    )
    op.create_index("ix_account_memberships_account_id", "account_memberships", ["account_id"])
    op.create_index("ix_account_memberships_user_id", "account_memberships", ["user_id"])
    op.create_index("ix_account_memberships_status", "account_memberships", ["status"])
    op.create_index("ix_account_memberships_created_by", "account_memberships", ["created_by"])
    op.create_index("ix_account_memberships_updated_by", "account_memberships", ["updated_by"])
    op.create_index("ix_account_memberships_deleted_at", "account_memberships", ["deleted_at"], postgresql_where=sa.text("deleted_at IS NULL"))
    # case-insensitive per-account username uniqueness, when username is not null
    op.create_index(
        "ux_account_memberships_account_lower_username",
        "account_memberships",
        [sa.text("account_id"), sa.text("lower(username)")],
        unique=True,
        postgresql_where=sa.text("username IS NOT NULL"),
    )

    # Add trigger for updated_at
    op.execute("""
        CREATE TRIGGER update_account_memberships_updated_at BEFORE UPDATE ON account_memberships
        FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
    """)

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

        sa.CheckConstraint(
            "status IN ('ACTIVE', 'INVITED', 'SUSPENDED')",
            name="ck_workspace_memberships_status_valid"
        ),

        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_ws_memberships_workspace", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"],      ["users.id"],      name="fk_ws_memberships_user",      ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("workspace_id", "user_id", name="pk_workspace_memberships"),
    )
    op.create_index("ix_ws_memberships_workspace_id", "workspace_memberships", ["workspace_id"])
    op.create_index("ix_ws_memberships_user_id", "workspace_memberships", ["user_id"])
    op.create_index("ix_ws_memberships_status", "workspace_memberships", ["status"])
    op.create_index("ix_workspace_memberships_created_by", "workspace_memberships", ["created_by"])
    op.create_index("ix_workspace_memberships_updated_by", "workspace_memberships", ["updated_by"])

    # Add trigger for updated_at
    op.execute("""
        CREATE TRIGGER update_workspace_memberships_updated_at BEFORE UPDATE ON workspace_memberships
        FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
    """)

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

        # Soft delete columns
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("delete_reason", sa.String(500), nullable=True),

        sa.UniqueConstraint("slug", name="uq_roles_slug"),
        sa.UniqueConstraint("name", name="uq_roles_name"),
    )
    op.create_index("ux_roles_lower_slug", "roles", [sa.text("lower(slug)")], unique=True)
    op.create_index("ix_roles_created_by", "roles", ["created_by"])
    op.create_index("ix_roles_updated_by", "roles", ["updated_by"])
    op.create_index("ix_roles_deleted_at", "roles", ["deleted_at"], postgresql_where=sa.text("deleted_at IS NULL"))

    # Add trigger for updated_at
    op.execute("""
        CREATE TRIGGER update_roles_updated_at BEFORE UPDATE ON roles
        FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
    """)

    op.create_table(
        "permissions",
        sa.Column("id", psql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", psql.UUID(as_uuid=True), nullable=True),

        sa.Column("key", sa.String(128), nullable=False),   # e.g., "capex.request.create"
        sa.Column("description", sa.String(255)),

        # Soft delete columns
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("delete_reason", sa.String(500), nullable=True),

        sa.UniqueConstraint("key", name="uq_permissions_key"),
    )
    op.create_index("ux_permissions_lower_key", "permissions", [sa.text("lower(key)")], unique=True)
    op.create_index("ix_permissions_created_by", "permissions", ["created_by"])
    op.create_index("ix_permissions_updated_by", "permissions", ["updated_by"])
    op.create_index("ix_permissions_deleted_at", "permissions", ["deleted_at"], postgresql_where=sa.text("deleted_at IS NULL"))

    # Add trigger for updated_at
    op.execute("""
        CREATE TRIGGER update_permissions_updated_at BEFORE UPDATE ON permissions
        FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
    """)

    op.create_table(
        "role_permissions",
        sa.Column("role_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("permission_id", psql.UUID(as_uuid=True), nullable=False),

        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        # No updated_at for junction table - kept lean
        sa.Column("created_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", psql.UUID(as_uuid=True), nullable=True),

        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], name="fk_role_permissions_role", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["permission_id"], ["permissions.id"], name="fk_role_permissions_permission", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("role_id", "permission_id", name="pk_role_permissions"),
    )
    # Junction table - indexes on FKs are automatically created by PostgreSQL
    op.create_index("ix_role_permissions_created_by", "role_permissions", ["created_by"])
    op.create_index("ix_role_permissions_updated_by", "role_permissions", ["updated_by"])

    # No trigger for updated_at since junction table doesn't have that column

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

        # Soft delete columns (UserRole is an important association)
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("delete_reason", sa.String(500), nullable=True),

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
    op.create_index("ix_user_roles_deleted_at", "user_roles", ["deleted_at"], postgresql_where=sa.text("deleted_at IS NULL"))

    # Partial unique indexes to prevent duplicates at each scope "shape"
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

    # Add trigger for updated_at
    op.execute("""
        CREATE TRIGGER update_user_roles_updated_at BEFORE UPDATE ON user_roles
        FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
    """)

    # Add comments for complex constraints
    op.execute("""
        COMMENT ON INDEX uq_user_roles_global IS
        'Ensures user-role pairs are unique at global scope (no account or workspace)';
    """)
    op.execute("""
        COMMENT ON INDEX uq_user_roles_account IS
        'Ensures user-role pairs are unique within an account scope';
    """)
    op.execute("""
        COMMENT ON INDEX uq_user_roles_workspace IS
        'Ensures user-role pairs are unique within a workspace scope';
    """)

    # =========================
    # ENTITY-SPECIFIC AUDIT TABLES
    # =========================
    # Common audit columns used by all audit tables
    def create_audit_table(table_name, extra_columns=None):
        columns = [
            sa.Column("id", psql.UUID(as_uuid=True), primary_key=True, nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("created_by", psql.UUID(as_uuid=True), nullable=True),
            sa.Column("updated_by", psql.UUID(as_uuid=True), nullable=True),
            
            sa.Column("action", sa.String(50), nullable=False, comment="Action performed"),
            sa.Column("entity_id", psql.UUID(as_uuid=True), nullable=False, comment="ID of entity being audited"),
            sa.Column("user_id", psql.UUID(as_uuid=True), nullable=True, comment="User who performed the action"),
            sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False, comment="When the action occurred"),
            sa.Column("old_values", psql.JSONB(astext_type=sa.Text()), nullable=True, comment="State before change"),
            sa.Column("new_values", psql.JSONB(astext_type=sa.Text()), nullable=True, comment="State after change"),
            sa.Column("changed_fields", psql.JSONB(astext_type=sa.Text()), nullable=True, comment="List of changed fields"),
            sa.Column("reason", sa.String(500), nullable=True, comment="Reason for the change"),
            sa.Column("ip_address", sa.String(45), nullable=True, comment="IP address"),
            sa.Column("user_agent", sa.String(500), nullable=True, comment="User agent"),
            sa.Column("request_id", sa.String(100), nullable=True, comment="Request ID"),
            sa.Column("session_id", sa.String(100), nullable=True, comment="Session ID"),
        ]
        if extra_columns:
            columns.extend(extra_columns)
        
        op.create_table(table_name, *columns)
        
        # Standard indexes for all audit tables
        op.create_index(f"ix_{table_name}_entity_timestamp", table_name, ["entity_id", "timestamp"])
        op.create_index(f"ix_{table_name}_user_timestamp", table_name, ["user_id", "timestamp"])
        op.create_index(f"ix_{table_name}_action", table_name, ["action"])
        op.create_index(f"ix_{table_name}_timestamp", table_name, ["timestamp"])
        
        # Add trigger for updated_at
        op.execute(f"""
            CREATE TRIGGER update_{table_name}_updated_at BEFORE UPDATE ON {table_name}
            FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
        """)
    
    # Account audit logs
    create_audit_table("account_audit_logs", [
        sa.Column("account_slug", sa.String(100), nullable=True),
        sa.Column("account_name", sa.String(255), nullable=True),
        sa.Column("subscription_tier", sa.String(50), nullable=True),
    ])
    op.create_index("ix_account_audit_logs_slug", "account_audit_logs", ["account_slug"])
    
    # User audit logs
    create_audit_table("user_audit_logs", [
        sa.Column("affected_user_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("affected_email", sa.String(255), nullable=True),
        sa.Column("security_action", sa.Boolean(), nullable=True),
        sa.Column("permission_changes", psql.JSONB(astext_type=sa.Text()), nullable=True),
    ])
    op.create_index("ix_user_audit_logs_affected_user", "user_audit_logs", ["affected_user_id"])
    op.create_index("ix_user_audit_logs_email", "user_audit_logs", ["affected_email"])
    
    # Workspace audit logs
    create_audit_table("workspace_audit_logs", [
        sa.Column("account_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("workspace_slug", sa.String(100), nullable=True),
        sa.Column("workspace_name", sa.String(255), nullable=True),
        sa.Column("member_count", sa.Integer(), nullable=True),
    ])
    op.create_index("ix_workspace_audit_logs_account", "workspace_audit_logs", ["account_id"])
    
    # RBAC audit logs
    create_audit_table("role_audit_logs", [
        sa.Column("role_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("role_name", sa.String(64), nullable=True),
        sa.Column("affected_user_id", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("permission_grant", sa.Boolean(), nullable=True),
        sa.Column("permissions_affected", psql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("scope_type", sa.String(20), nullable=True),
        sa.Column("scope_id", psql.UUID(as_uuid=True), nullable=True),
    ])
    op.create_index("ix_role_audit_logs_role", "role_audit_logs", ["role_id"])
    
    # Finance and workflow audit logs will be added in a future migration
    # when the corresponding entities are implemented

    # Add foreign key constraints for soft delete columns
    # These need to be added after all tables are created
    op.create_foreign_key("fk_accounts_deleted_by", "accounts", "users", ["deleted_by"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_users_deleted_by", "users", "users", ["deleted_by"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_workspaces_deleted_by", "workspaces", "users", ["deleted_by"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_roles_deleted_by", "roles", "users", ["deleted_by"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_permissions_deleted_by", "permissions", "users", ["deleted_by"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_user_roles_deleted_by", "user_roles", "users", ["deleted_by"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_account_memberships_deleted_by", "account_memberships", "users", ["deleted_by"], ["id"], ondelete="SET NULL")

    # =========================
    # DEPARTMENTS
    # =========================
    op.create_table(
        "departments",
        sa.Column("id", psql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", psql.UUID(as_uuid=True), nullable=True),
        
        # StandardEntityMixin
        sa.Column("account_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by", psql.UUID(as_uuid=True), nullable=True),
        
        # Department fields
        sa.Column("code", sa.String(50), nullable=False, comment="Unique department code within account"),
        sa.Column("name", sa.String(255), nullable=False, comment="Department name"),
        sa.Column("description", sa.Text(), nullable=True, comment="Department description"),
        
        # Hierarchical Structure
        sa.Column("parent_id", psql.UUID(as_uuid=True), nullable=True, comment="Parent department for hierarchical structure"),
        
        # Department Head/Manager
        sa.Column("manager_id", psql.UUID(as_uuid=True), nullable=True, comment="Department manager/head"),
        
        # Cost Center Information
        sa.Column("cost_center", sa.String(50), nullable=True, comment="Cost center code for financial tracking"),
        
        # Budget Information
        sa.Column("annual_budget", sa.String(50), nullable=True, comment="Annual budget allocation"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="USD", comment="Default currency for department"),
        
        # Status
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true"), comment="Whether department is active"),
        
        # Contact Information
        sa.Column("email", sa.String(255), nullable=True, comment="Department contact email"),
        sa.Column("phone", sa.String(50), nullable=True, comment="Department contact phone"),
        
        # Location
        sa.Column("location", sa.String(255), nullable=True, comment="Physical location of department"),
        
        # Metadata
        sa.Column("metadata", sa.Text(), nullable=True, comment="Additional department metadata in JSON format"),
        
        # Constraints
        sa.UniqueConstraint("account_id", "code", name="uq_department_account_code"),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], name="fk_departments_account", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["parent_id"], ["departments.id"], name="fk_departments_parent", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["manager_id"], ["users.id"], name="fk_departments_manager", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_departments_created_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], name="fk_departments_updated_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["deleted_by"], ["users.id"], name="fk_departments_deleted_by", ondelete="SET NULL"),
    )
    
    # Indexes for departments
    op.create_index("ix_department_account_id", "departments", ["account_id"])
    op.create_index("ix_department_is_active", "departments", ["is_active"])
    op.create_index("ix_department_parent", "departments", ["parent_id"])
    
    # Trigger for updated_at
    op.execute("""
        CREATE TRIGGER update_departments_updated_at BEFORE UPDATE ON departments
        FOR EACH ROW EXECUTE PROCEDURE update_updated_at_column();
    """)


def downgrade():
    # Drop departments table
    op.drop_table("departments")
    
    # Drop foreign key constraints for soft delete columns
    op.drop_constraint("fk_accounts_deleted_by", "accounts", type_="foreignkey")
    op.drop_constraint("fk_users_deleted_by", "users", type_="foreignkey")
    op.drop_constraint("fk_workspaces_deleted_by", "workspaces", type_="foreignkey")
    op.drop_constraint("fk_roles_deleted_by", "roles", type_="foreignkey")
    op.drop_constraint("fk_permissions_deleted_by", "permissions", type_="foreignkey")
    op.drop_constraint("fk_user_roles_deleted_by", "user_roles", type_="foreignkey")
    op.drop_constraint("fk_account_memberships_deleted_by", "account_memberships", type_="foreignkey")

    # Drop entity-specific audit tables (reverse order)
    for table_name in ["role_audit_logs",
                       "workspace_audit_logs", "user_audit_logs", "account_audit_logs"]:
        op.execute(f"DROP TRIGGER IF EXISTS update_{table_name}_updated_at ON {table_name}")
        op.drop_table(table_name)
    op.execute("DROP TRIGGER IF EXISTS update_user_roles_updated_at ON user_roles")
    # No trigger to drop for role_permissions since we don't have updated_at
    op.execute("DROP TRIGGER IF EXISTS update_permissions_updated_at ON permissions")
    op.execute("DROP TRIGGER IF EXISTS update_roles_updated_at ON roles")
    op.execute("DROP TRIGGER IF EXISTS update_workspace_memberships_updated_at ON workspace_memberships")
    op.execute("DROP TRIGGER IF EXISTS update_account_memberships_updated_at ON account_memberships")
    op.execute("DROP TRIGGER IF EXISTS update_workspaces_updated_at ON workspaces")
    op.execute("DROP TRIGGER IF EXISTS update_users_updated_at ON users")
    op.execute("DROP TRIGGER IF EXISTS update_accounts_updated_at ON accounts")

    # RBAC (reverse order)
    op.drop_index("uq_user_roles_workspace", table_name="user_roles")
    op.drop_index("uq_user_roles_account", table_name="user_roles")
    op.drop_index("uq_user_roles_global", table_name="user_roles")
    op.drop_index("ix_user_roles_deleted_at", table_name="user_roles")
    op.drop_index("ix_user_roles_updated_by", table_name="user_roles")
    op.drop_index("ix_user_roles_created_by", table_name="user_roles")
    op.drop_index("ix_user_roles_workspace_id", table_name="user_roles")
    op.drop_index("ix_user_roles_account_id", table_name="user_roles")
    op.drop_index("ix_user_roles_role_id", table_name="user_roles")
    op.drop_index("ix_user_roles_user_id", table_name="user_roles")
    op.drop_table("user_roles")

    op.drop_index("ix_role_permissions_updated_by", table_name="role_permissions")
    op.drop_index("ix_role_permissions_created_by", table_name="role_permissions")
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
    op.drop_index("ix_workspace_memberships_updated_by", table_name="workspace_memberships")
    op.drop_index("ix_workspace_memberships_created_by", table_name="workspace_memberships")
    op.drop_index("ix_ws_memberships_status", table_name="workspace_memberships")
    op.drop_index("ix_ws_memberships_user_id", table_name="workspace_memberships")
    op.drop_index("ix_ws_memberships_workspace_id", table_name="workspace_memberships")
    op.drop_table("workspace_memberships")

    op.drop_index("ux_account_memberships_account_lower_username", table_name="account_memberships")
    op.drop_index("ix_account_memberships_deleted_at", table_name="account_memberships")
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

    # Drop the trigger function
    op.execute("DROP FUNCTION IF EXISTS update_updated_at_column()")
