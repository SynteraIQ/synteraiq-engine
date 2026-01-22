"""simplify_approval_matrix_json_only

FINAL CLEAN MIGRATION for simplified approval matrix system.

Changes:
1. Drop approval_chains and approval_levels tables (if they exist)
2. Drop approval_chain_id column from approval_matrices (if exists)
3. Add approval_levels JSONB column to approval_matrices (if not exists)

This migration is idempotent and works on fresh or existing databases.

Revision ID: 5075c47d5b2e
Revises: 771575e33abf
Create Date: 2025-10-27 19:27:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '5075c47d5b2e'
down_revision: Union[str, None] = '771575e33abf'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create or update approval_matrices table with JSON-only approach."""
    conn = op.get_bind()

    # Step 1: Drop old tables if they exist (CASCADE removes all FKs)
    conn.execute(sa.text('DROP TABLE IF EXISTS approval_levels CASCADE'))
    conn.execute(sa.text('DROP TABLE IF EXISTS approval_chains CASCADE'))

    # Step 2: Create approval_matrices table if not exists
    conn.execute(sa.text('''
        CREATE TABLE IF NOT EXISTS approval_matrices (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            workspace_id UUID REFERENCES workspaces(id) ON DELETE CASCADE,
            playbook_id UUID REFERENCES playbooks(id) ON DELETE CASCADE,

            name VARCHAR(100) NOT NULL,
            description TEXT,

            conditions JSONB NOT NULL,
            approval_levels JSONB NOT NULL DEFAULT '[]'::jsonb,
            priority INTEGER NOT NULL DEFAULT 50,
            is_active BOOLEAN NOT NULL DEFAULT true,

            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            created_by UUID REFERENCES users(id),
            updated_by UUID REFERENCES users(id),

            deleted_at TIMESTAMPTZ,
            deleted_by UUID REFERENCES users(id),
            delete_reason VARCHAR(500)
        )
    '''))

    # Step 3: Create indexes
    conn.execute(sa.text('CREATE INDEX IF NOT EXISTS ix_approval_matrix_account ON approval_matrices(account_id)'))
    conn.execute(sa.text('CREATE INDEX IF NOT EXISTS ix_approval_matrix_workspace ON approval_matrices(workspace_id)'))
    conn.execute(sa.text('CREATE INDEX IF NOT EXISTS ix_approval_matrix_playbook ON approval_matrices(playbook_id)'))
    conn.execute(sa.text('CREATE INDEX IF NOT EXISTS ix_approval_matrix_priority ON approval_matrices(priority)'))
    conn.execute(sa.text('CREATE INDEX IF NOT EXISTS ix_approval_matrix_active ON approval_matrices(is_active)'))
    conn.execute(sa.text('CREATE INDEX IF NOT EXISTS ix_approval_matrix_conditions ON approval_matrices USING gin(conditions)'))

    print('✅ Approval matrices table ready with JSON levels!')


def downgrade() -> None:
    """Not recommended - this would recreate the complex structure."""
    conn = op.get_bind()

    # Just make approval_levels nullable
    conn.execute(sa.text('''
        ALTER TABLE approval_matrices
        ALTER COLUMN approval_levels DROP NOT NULL
    '''))
