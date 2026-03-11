"""rename capex_proposal_audit to capex_proposal_audits

Revision ID: 20250310_capex_audit
Revises: 20250224_budget_type
Create Date: 2025-03-10

Aligns table name with ORM entity __tablename__ = "capex_proposal_audits".
If capex_proposal_audit exists (from migration 004), renames it and adds
proposal_id (backfilled from entity_id) so version history queries work.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = '20250310_capex_audit'
down_revision: Union[str, None] = '20250224_budget_type'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    if conn.dialect.has_table(conn, 'capex_proposal_audits'):
        return  # already aligned
    if conn.dialect.has_table(conn, 'capex_proposal_audit'):
        # Rename so ORM (capex_proposal_audits) finds the table
        op.rename_table('capex_proposal_audit', 'capex_proposal_audits')
        # Add proposal_id so version history entity_id_field works (registry uses proposal_id)
        op.add_column(
            'capex_proposal_audits',
            sa.Column('proposal_id', postgresql.UUID(as_uuid=True), nullable=True)
        )
        op.execute(
            "UPDATE capex_proposal_audits SET proposal_id = entity_id WHERE proposal_id IS NULL"
        )
        op.alter_column(
            'capex_proposal_audits',
            'proposal_id',
            existing_type=postgresql.UUID(as_uuid=True),
            nullable=False
        )
        op.create_index('ix_capex_audit_proposal', 'capex_proposal_audits', ['proposal_id'], unique=False)
        op.add_column(
            'capex_proposal_audits',
            sa.Column('proposal_no', sa.String(50), nullable=True)
        )
        op.add_column(
            'capex_proposal_audits',
            sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=True)
        )
        op.add_column(
            'capex_proposal_audits',
            sa.Column('workspace_id', postgresql.UUID(as_uuid=True), nullable=True)
        )
    # If neither table exists, run full migrations from start so 004 creates capex_proposal_audit, then re-run this.


def downgrade() -> None:
    conn = op.get_bind()
    if conn.dialect.has_table(conn, 'capex_proposal_audits') and not conn.dialect.has_table(conn, 'capex_proposal_audit'):
        op.drop_index('ix_capex_audit_proposal', table_name='capex_proposal_audits')
        op.drop_column('capex_proposal_audits', 'workspace_id')
        op.drop_column('capex_proposal_audits', 'account_id')
        op.drop_column('capex_proposal_audits', 'proposal_no')
        op.drop_column('capex_proposal_audits', 'proposal_id')
        op.rename_table('capex_proposal_audits', 'capex_proposal_audit')
