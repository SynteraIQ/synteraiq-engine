"""add workspace_apps table

Revision ID: f9e8d7c6b5a4
Revises: 9402b1bb0d11
Create Date: 2025-01-16 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'f9e8d7c6b5a4'
down_revision = 'ec78f54e6cda'  # Merge head
branch_labels = None
depends_on = None


def upgrade():
    # Create workspace_apps table
    op.create_table(
        'workspace_apps',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),

        # Tenant scoping
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('workspace_id', postgresql.UUID(as_uuid=True), nullable=False),

        # App identification
        sa.Column('app_slug', sa.String(100), nullable=False),  # e.g., 'highlevel', 'googledrive', 'slack'

        # App status
        sa.Column('status', sa.String(50), nullable=False, server_default='disabled'),  # enabled, disabled, error

        # App configuration (per-app instance config)
        sa.Column('config', postgresql.JSONB, nullable=False, server_default='{}'),

        # Foreign keys
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),

        # Unique constraint: one app per workspace
        sa.UniqueConstraint('workspace_id', 'app_slug', name='uq_workspace_apps_workspace_app'),
    )

    # Create indexes for workspace_apps
    op.create_index('ix_workspace_apps_account_id', 'workspace_apps', ['account_id'])
    op.create_index('ix_workspace_apps_workspace_id', 'workspace_apps', ['workspace_id'])
    op.create_index('ix_workspace_apps_app_slug', 'workspace_apps', ['app_slug'])
    op.create_index('ix_workspace_apps_status', 'workspace_apps', ['status'])
    op.create_index('ix_workspace_apps_workspace_status', 'workspace_apps', ['workspace_id', 'status'])


def downgrade():
    op.drop_index('ix_workspace_apps_workspace_status', table_name='workspace_apps')
    op.drop_index('ix_workspace_apps_status', table_name='workspace_apps')
    op.drop_index('ix_workspace_apps_app_slug', table_name='workspace_apps')
    op.drop_index('ix_workspace_apps_workspace_id', table_name='workspace_apps')
    op.drop_index('ix_workspace_apps_account_id', table_name='workspace_apps')
    op.drop_table('workspace_apps')

