# alembic/versions/0002_seed_rbac.py
"""Seed initial RBAC roles and permissions."""

revision = "0002_seed_rbac"
down_revision = "0001_core"
branch_labels = None
depends_on = None

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as psql
import uuid
from datetime import datetime


def upgrade():
    conn = op.get_bind()

    now = datetime.utcnow()

    # Seed roles
    roles = [
        {"id": str(uuid.uuid4()), "name": "Owner",  "slug": "owner",  "description": "Account owner with full control"},
        {"id": str(uuid.uuid4()), "name": "Admin",  "slug": "admin",  "description": "Administrator with elevated rights"},
        {"id": str(uuid.uuid4()), "name": "Member", "slug": "member", "description": "Standard user of the workspace"},
        {"id": str(uuid.uuid4()), "name": "Viewer", "slug": "viewer", "description": "Read-only access"},
    ]
    conn.execute(
        sa.text(
            """INSERT INTO roles (id, created_at, updated_at, name, slug, description)
               VALUES (:id, :created_at, :updated_at, :name, :slug, :description)"""
        ),
        [
            {
                "id": r["id"],
                "created_at": now,
                "updated_at": now,
                "name": r["name"],
                "slug": r["slug"],
                "description": r["description"],
            }
            for r in roles
        ],
    )

    # Seed permissions
    permissions = [
        {"id": str(uuid.uuid4()), "key": "workspace.manage",      "description": "Manage workspaces"},
        {"id": str(uuid.uuid4()), "key": "user.manage",           "description": "Manage users and memberships"},
        {"id": str(uuid.uuid4()), "key": "capex.request.create",  "description": "Create CapEx requests"},
        {"id": str(uuid.uuid4()), "key": "capex.request.approve", "description": "Approve CapEx requests"},
    ]
    conn.execute(
        sa.text(
            """INSERT INTO permissions (id, created_at, updated_at, key, description)
               VALUES (:id, :created_at, :updated_at, :key, :description)"""
        ),
        [
            {
                "id": p["id"],
                "created_at": now,
                "updated_at": now,
                "key": p["key"],
                "description": p["description"],
            }
            for p in permissions
        ],
    )

    # Attach permissions to roles
    role_map = {r["slug"]: r["id"] for r in roles}
    perm_map = {p["key"]: p["id"] for p in permissions}

    role_permissions = [
        # Owner: everything
        (role_map["owner"], perm_map["workspace.manage"]),
        (role_map["owner"], perm_map["user.manage"]),
        (role_map["owner"], perm_map["capex.request.create"]),
        (role_map["owner"], perm_map["capex.request.approve"]),

        # Admin: manage workspace + users
        (role_map["admin"], perm_map["workspace.manage"]),
        (role_map["admin"], perm_map["user.manage"]),

        # Member: can create requests
        (role_map["member"], perm_map["capex.request.create"]),

        # Viewer: no permissions
    ]

    conn.execute(
        sa.text(
            """INSERT INTO role_permissions (role_id, permission_id, created_at, updated_at)
               VALUES (:role_id, :permission_id, :created_at, :updated_at)"""
        ),
        [
            {
                "role_id": rp[0],
                "permission_id": rp[1],
                "created_at": now,
                "updated_at": now,
            }
            for rp in role_permissions
        ],
    )


def downgrade():
    conn = op.get_bind()

    # Delete role_permissions first
    conn.execute(sa.text("DELETE FROM role_permissions"))

    # Delete permissions
    conn.execute(sa.text("DELETE FROM permissions WHERE key IN ('workspace.manage','user.manage','capex.request.create','capex.request.approve')"))

    # Delete roles
    conn.execute(sa.text("DELETE FROM roles WHERE slug IN ('owner','admin','member','viewer')"))
