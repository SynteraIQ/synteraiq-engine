"""add feature_flags table

Revision ID: cee4dbfb55e7
Revises: fee16c338fec
Create Date: 2025-10-14 09:30:00.000000

Feature flags table for runtime feature management:
- Global flags (workspace_id and account_id are NULL)
- Account-level overrides (workspace_id is NULL, account_id is set)
- Workspace-level overrides (both workspace_id and account_id are set)

Hierarchy: Workspace > Account > Global
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'cee4dbfb55e7'
down_revision: Union[str, None] = 'fee16c338fec'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create feature_flags table
    op.create_table('feature_flags',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('flag_name', sa.String(length=100), nullable=False, comment='Feature flag identifier (e.g., enable_email_notifications)'),
        sa.Column('enabled', sa.Boolean(), nullable=False, server_default=sa.text('false'), comment='Whether the feature is enabled'),
        sa.Column('description', sa.String(length=500), nullable=True, comment='Description of what this flag controls'),
        
        # Scope columns for hierarchy
        sa.Column('workspace_id', sa.UUID(), nullable=True, comment='Workspace-specific override (NULL = not workspace-specific)'),
        sa.Column('account_id', sa.UUID(), nullable=True, comment='Account-specific override (NULL = not account-specific)'),
        
        # Metadata
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False, comment='Additional metadata about the flag'),
        
        # Audit fields
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.UUID(), nullable=True, comment='User who created this flag override'),
        sa.Column('updated_by', sa.UUID(), nullable=True, comment='User who last updated this flag'),
        
        # Primary key
        sa.PrimaryKeyConstraint('id', name='pk_feature_flags'),
        
        # Unique constraint: one flag per scope combination
        # This ensures we can't have duplicate entries for the same flag at the same scope level
        sa.UniqueConstraint('flag_name', 'workspace_id', 'account_id', name='uq_feature_flags_scope'),
        
        # Foreign keys (optional, with ON DELETE CASCADE)
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name='fk_feature_flags_workspace_id', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name='fk_feature_flags_account_id', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], name='fk_feature_flags_created_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name='fk_feature_flags_updated_by', ondelete='SET NULL'),
        
        # Check constraint: if workspace_id is set, account_id must also be set
        sa.CheckConstraint(
            '(workspace_id IS NULL) OR (workspace_id IS NOT NULL AND account_id IS NOT NULL)',
            name='ck_feature_flags_workspace_requires_account'
        ),
        
        comment='Runtime feature flag configuration with workspace/account hierarchy'
    )
    
    # Create indexes for common queries
    op.create_index('ix_feature_flags_flag_name', 'feature_flags', ['flag_name'])
    op.create_index('ix_feature_flags_workspace_id', 'feature_flags', ['workspace_id'])
    op.create_index('ix_feature_flags_account_id', 'feature_flags', ['account_id'])
    op.create_index('ix_feature_flags_enabled', 'feature_flags', ['enabled'])
    
    # Composite index for hierarchy lookup (most common query)
    op.create_index(
        'ix_feature_flags_lookup',
        'feature_flags',
        ['flag_name', 'workspace_id', 'account_id'],
        unique=False
    )
    
    # Create audit log table for feature flag changes
    op.create_table('feature_flags_audit_log',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('feature_flag_id', sa.UUID(), nullable=False),
        sa.Column('flag_name', sa.String(length=100), nullable=False),
        sa.Column('action', sa.String(length=20), nullable=False, comment='Action: created, updated, deleted'),
        sa.Column('old_value', sa.Boolean(), nullable=True, comment='Previous enabled state'),
        sa.Column('new_value', sa.Boolean(), nullable=True, comment='New enabled state'),
        sa.Column('workspace_id', sa.UUID(), nullable=True),
        sa.Column('account_id', sa.UUID(), nullable=True),
        sa.Column('changed_by', sa.UUID(), nullable=True),
        sa.Column('changed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('change_reason', sa.String(length=500), nullable=True, comment='Optional reason for the change'),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        
        sa.PrimaryKeyConstraint('id', name='pk_feature_flags_audit_log'),
        sa.ForeignKeyConstraint(['changed_by'], ['users.id'], name='fk_feature_flags_audit_changed_by', ondelete='SET NULL'),
        
        sa.CheckConstraint(
            "action in ('created','updated','deleted','enabled','disabled')",
            name='ck_feature_flags_audit_action_known'
        ),
        
        comment='Audit trail for feature flag changes'
    )
    
    # Indexes for audit log
    op.create_index('ix_feature_flags_audit_flag_name', 'feature_flags_audit_log', ['flag_name'])
    op.create_index('ix_feature_flags_audit_changed_at', 'feature_flags_audit_log', ['changed_at'])
    op.create_index('ix_feature_flags_audit_feature_flag_id', 'feature_flags_audit_log', ['feature_flag_id'])


def downgrade() -> None:
    # Drop indexes first
    op.drop_index('ix_feature_flags_audit_feature_flag_id', table_name='feature_flags_audit_log')
    op.drop_index('ix_feature_flags_audit_changed_at', table_name='feature_flags_audit_log')
    op.drop_index('ix_feature_flags_audit_flag_name', table_name='feature_flags_audit_log')
    
    # Drop audit log table
    op.drop_table('feature_flags_audit_log')
    
    # Drop feature flags indexes
    op.drop_index('ix_feature_flags_lookup', table_name='feature_flags')
    op.drop_index('ix_feature_flags_enabled', table_name='feature_flags')
    op.drop_index('ix_feature_flags_account_id', table_name='feature_flags')
    op.drop_index('ix_feature_flags_workspace_id', table_name='feature_flags')
    op.drop_index('ix_feature_flags_flag_name', table_name='feature_flags')
    
    # Drop feature flags table
    op.drop_table('feature_flags')

