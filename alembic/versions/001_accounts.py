# alembic/versions/001_accounts.py
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg

revision = "001_accounts"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        "accounts",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("slug", sa.String(100), nullable=False),
        sa.Column("display_name", sa.String(255), nullable=False),
        sa.Column("description", sa.String(500)),
        sa.Column("type", sa.String(50), nullable=False, server_default="business"),
        sa.Column("status", sa.String(50), nullable=False, server_default="active"),
        sa.Column("tax_id", sa.String(50), unique=True),
        sa.Column("industry", sa.String(50)),
        sa.Column("company_size", sa.String(20)),
        sa.Column("regulatory_region", sa.String(50)),
        sa.Column("primary_email", sa.String(255)),
        sa.Column("primary_phone", sa.String(50)),
        sa.Column("country", sa.String(3),  nullable=False, server_default="IND"),
        sa.Column("currency", sa.String(10), nullable=False, server_default="INR"),
        sa.Column("timezone", sa.String(50), nullable=False, server_default="Asia/Kolkata"),
        sa.Column("language", sa.String(10), nullable=False, server_default="en-IN"),
        sa.Column("subscription_tier", sa.String(50), nullable=False, server_default="trial"),
        sa.Column("max_workspaces", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("max_users", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("ui_labels", sa.JSON(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("settings",  sa.JSON(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("metadata",  sa.JSON(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_accounts_name", "accounts", ["name"])
    op.create_index("ix_accounts_status", "accounts", ["status"])
    op.create_index("ix_accounts_type", "accounts", ["type"])
    op.create_index("ix_accounts_status_type", "accounts", ["status", "type"])
    op.create_index("ix_accounts_slug", "accounts", ["slug"])

    # Functional unique index for lower(slug)
    op.execute("CREATE UNIQUE INDEX ux_accounts_lower_slug ON accounts (lower(slug));")

    # Quota safety checks
    op.create_check_constraint("ck_accounts_max_workspaces_nonneg", "accounts", "max_workspaces >= 0")
    op.create_check_constraint("ck_accounts_max_users_nonneg", "accounts", "max_users >= 0")

def downgrade():
    op.drop_constraint("ck_accounts_max_users_nonneg", "accounts", type_="check")
    op.drop_constraint("ck_accounts_max_workspaces_nonneg", "accounts", type_="check")
    op.execute("DROP INDEX IF EXISTS ux_accounts_lower_slug;")
    op.drop_index("ix_accounts_status_type", table_name="accounts")
    op.drop_index("ix_accounts_type", table_name="accounts")
    op.drop_index("ix_accounts_status", table_name="accounts")
    op.drop_index("ix_accounts_name", table_name="accounts")
    op.drop_index("ix_accounts_slug", table_name="accounts")
    op.drop_table("accounts")
