"""Simplify RBAC: remove workspace scoping and role inheritance (manual)

Revision ID: 9194e9b48e93
Revises: 54cc5209aa55
Create Date: 2025-10-18 15:37:30.664619

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9194e9b48e93'
down_revision: Union[str, None] = 'd100a715b6a3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Remove workspace scoping and role inheritance from roles table
    op.execute("ALTER TABLE roles DROP CONSTRAINT IF EXISTS uq_roles_workspace_slug")
    op.execute("ALTER TABLE roles DROP CONSTRAINT IF EXISTS uq_roles_workspace_name")
    op.execute("ALTER TABLE roles DROP CONSTRAINT IF EXISTS fk_roles_workspace_id")
    op.execute("ALTER TABLE roles DROP CONSTRAINT IF EXISTS fk_roles_parent_role_id")
    op.execute("DROP INDEX IF EXISTS ix_roles_workspace_id")
    op.execute("DROP INDEX IF EXISTS ix_roles_parent_role_id")
    op.execute("DROP INDEX IF EXISTS ix_roles_role_level")

    # Drop existing check constraints that reference removed columns
    op.execute("ALTER TABLE roles DROP CONSTRAINT IF EXISTS ck_roles_ck_roles_no_self_parent")
    op.execute("ALTER TABLE roles DROP CONSTRAINT IF EXISTS ck_roles_ck_roles_valid_level")

    op.drop_column('roles', 'workspace_id')
    op.drop_column('roles', 'parent_role_id')
    op.drop_column('roles', 'role_level')

    # Remove workspace scoping from user_roles table
    op.execute("ALTER TABLE user_roles DROP CONSTRAINT IF EXISTS uq_user_roles_user_role_scope")
    op.execute("ALTER TABLE user_roles DROP CONSTRAINT IF EXISTS fk_user_roles_workspace")
    op.execute("DROP INDEX IF EXISTS ix_user_roles_workspace_id")
    op.execute("DROP INDEX IF EXISTS ix_user_roles_scope")
    op.execute("DROP INDEX IF EXISTS ix_user_roles_resource_type")
    op.execute("DROP INDEX IF EXISTS ix_user_roles_resource_id")
    op.execute("DROP INDEX IF EXISTS ix_user_permissions")

    # Drop existing check constraints
    op.execute("ALTER TABLE user_roles DROP CONSTRAINT IF EXISTS ck_user_roles_ck_user_roles_scope_type")
    op.execute("ALTER TABLE user_roles DROP CONSTRAINT IF EXISTS ck_user_roles_ck_user_roles_single_scope")

    op.drop_column('user_roles', 'workspace_id')
    op.drop_column('user_roles', 'scope_type')
    op.drop_column('user_roles', 'scope_id')
    op.drop_column('user_roles', 'scope')
    op.drop_column('user_roles', 'resource_type')
    op.drop_column('user_roles', 'resource_id')

    # Create new unique constraint for account-scoped user roles
    op.create_unique_constraint('uq_user_roles_assignment', 'user_roles', ['user_id', 'role_id', 'account_id'])


def downgrade() -> None:
    # This downgrade is complex and would require restoring the full schema
    # For now, raise an error to prevent accidental downgrades
    raise NotImplementedError("Downgrade not implemented - this would require restoring complex workspace scoping")
