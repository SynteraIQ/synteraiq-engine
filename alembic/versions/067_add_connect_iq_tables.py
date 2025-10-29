"""add Connect IQ integration tables

Revision ID: 067_add_connect_iq_tables
Revises: (previous revision - will be auto-generated)
Create Date: 2024-01-15 10:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '067_add_connect_iq_tables'
down_revision = None  # Will be updated by alembic when run
branch_labels = None
depends_on = None


def upgrade():
    # Create integration_providers table
    op.create_table(
        'integration_providers',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('created_by_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by_id', postgresql.UUID(as_uuid=True), nullable=True),
        
        # Provider identification
        sa.Column('name', sa.String(100), nullable=False, unique=True),
        sa.Column('display_name', sa.String(255), nullable=False),
        
        # Provider configuration
        sa.Column('provider_type', sa.String(50), nullable=False, server_default='oauth2'),
        sa.Column('status', sa.String(50), nullable=False, server_default='active'),
        
        # Provider settings
        sa.Column('config', postgresql.JSONB, nullable=False, server_default='{}'),
        sa.Column('capabilities', postgresql.JSONB, nullable=False, server_default='[]'),
    )
    
    # Create indexes for integration_providers
    op.create_index('ix_integration_providers_name', 'integration_providers', ['name'])
    op.create_index('ix_integration_providers_status', 'integration_providers', ['status'])
    
    # Create user_integrations table
    op.create_table(
        'user_integrations',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('created_by_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by_id', postgresql.UUID(as_uuid=True), nullable=True),
        
        # Tenant scoping
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('workspace_id', postgresql.UUID(as_uuid=True), nullable=True),
        
        # Relationships
        sa.Column('user_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('provider_id', postgresql.UUID(as_uuid=True), nullable=False),
        
        # Connection details
        sa.Column('status', sa.String(50), nullable=False, server_default='connected'),
        sa.Column('scopes', postgresql.JSONB, nullable=False, server_default='[]'),
        sa.Column('consent_granted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_sync_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('metadata', postgresql.JSONB, nullable=False, server_default='{}'),
        
        # Foreign keys
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['provider_id'], ['integration_providers.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='SET NULL'),
    )
    
    # Create indexes for user_integrations
    op.create_index('ix_user_integrations_user_id', 'user_integrations', ['user_id'])
    op.create_index('ix_user_integrations_provider_id', 'user_integrations', ['provider_id'])
    op.create_index('ix_user_integrations_account_id', 'user_integrations', ['account_id'])
    op.create_index('ix_user_integrations_status', 'user_integrations', ['status'])
    
    # Create integration_tokens table
    op.create_table(
        'integration_tokens',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('created_by_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by_id', postgresql.UUID(as_uuid=True), nullable=True),
        
        # Tenant scoping
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('workspace_id', postgresql.UUID(as_uuid=True), nullable=True),
        
        # Relationships
        sa.Column('user_integration_id', postgresql.UUID(as_uuid=True), nullable=False),
        
        # Token details
        sa.Column('token_type', sa.String(50), nullable=False, server_default='refresh'),
        sa.Column('encrypted_token', sa.Text, nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('scopes', postgresql.JSONB, nullable=False, server_default='[]'),
        sa.Column('token_metadata', postgresql.JSONB, nullable=False, server_default='{}'),
        
        # Foreign keys
        sa.ForeignKeyConstraint(['user_integration_id'], ['user_integrations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='SET NULL'),
    )
    
    # Create indexes for integration_tokens
    op.create_index('ix_integration_tokens_user_integration_id', 'integration_tokens', ['user_integration_id'])
    op.create_index('ix_integration_tokens_token_type', 'integration_tokens', ['token_type'])
    op.create_index('ix_integration_tokens_expires_at', 'integration_tokens', ['expires_at'])
    
    # Create integration_audit_logs table
    op.create_table(
        'integration_audit_logs',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('created_by_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by_id', postgresql.UUID(as_uuid=True), nullable=True),
        
        # Tenant scoping
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('workspace_id', postgresql.UUID(as_uuid=True), nullable=True),
        
        # Relationships
        sa.Column('user_integration_id', postgresql.UUID(as_uuid=True), nullable=False),
        
        # Operation details
        sa.Column('operation', sa.String(255), nullable=False),
        sa.Column('http_method', sa.String(10), nullable=False),
        sa.Column('endpoint', sa.String(500), nullable=False),
        
        # Response details
        sa.Column('status_code', sa.Integer, nullable=True),
        sa.Column('response_time_ms', sa.Integer, nullable=True),
        sa.Column('error_message', sa.Text, nullable=True),
        sa.Column('request_metadata', postgresql.JSONB, nullable=False, server_default='{}'),
        
        # Foreign keys
        sa.ForeignKeyConstraint(['user_integration_id'], ['user_integrations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='SET NULL'),
    )
    
    # Create indexes for integration_audit_logs
    op.create_index('ix_integration_audit_logs_user_integration_id', 'integration_audit_logs', ['user_integration_id'])
    op.create_index('ix_integration_audit_logs_operation', 'integration_audit_logs', ['operation'])
    op.create_index('ix_integration_audit_logs_status_code', 'integration_audit_logs', ['status_code'])
    op.create_index('ix_integration_audit_logs_created_at', 'integration_audit_logs', ['created_at'])


def downgrade():
    # Drop tables in reverse order (due to foreign key constraints)
    op.drop_table('integration_audit_logs')
    op.drop_table('integration_tokens')
    op.drop_table('user_integrations')
    op.drop_table('integration_providers')

