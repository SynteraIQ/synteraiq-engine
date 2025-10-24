"""Add playbooks table

Revision ID: f18ba5bdc6d1
Revises: 54fecc5e1697
Create Date: 2025-10-23 20:30:28.134894

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'f18ba5bdc6d1'
down_revision: Union[str, None] = '54fecc5e1697'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create playbooks table
    op.create_table(
        'playbooks',
        # Primary key and timestamps (from BaseEntity)
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),

        # Audit fields (from BaseEntity)
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),

        # Tenant scoping (from StandardEntityMixin)
        sa.Column('account_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('accounts.id', ondelete='CASCADE'), nullable=False, index=True),

        # Soft delete (from StandardEntityMixin)
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True, index=True),
        sa.Column('deleted_by', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('delete_reason', sa.String(500), nullable=True),

        # Scoping fields
        sa.Column('workspace_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('workspaces.id', ondelete='CASCADE'), nullable=True),
        sa.Column('department_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('departments.id', ondelete='SET NULL'), nullable=True),

        # Identity fields
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('code', sa.String(50), nullable=False, unique=True),
        sa.Column('version', sa.String(20), nullable=False, server_default='1.0.0'),

        # Classification
        sa.Column('domain', sa.String(50), nullable=True),
        sa.Column('description', sa.Text, nullable=True),

        # Status
        sa.Column('is_custom', sa.Boolean, nullable=False, server_default='false'),
        sa.Column('status', sa.String(20), nullable=False, server_default='active'),

        # Configuration
        sa.Column('manifest', postgresql.JSONB, nullable=False, server_default='{}'),
    )

    # Create indexes (account_id, workspace_id, deleted_at already indexed via column definition)
    op.create_index('ix_playbooks_code', 'playbooks', ['code'])
    op.create_index('ix_playbooks_domain', 'playbooks', ['domain'])
    op.create_index('ix_playbooks_status', 'playbooks', ['status'])


def downgrade() -> None:
    # Drop indexes
    op.drop_index('ix_playbooks_status', 'playbooks')
    op.drop_index('ix_playbooks_domain', 'playbooks')
    op.drop_index('ix_playbooks_code', 'playbooks')

    # Drop table
    op.drop_table('playbooks')
