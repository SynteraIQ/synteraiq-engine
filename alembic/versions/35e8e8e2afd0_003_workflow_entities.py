"""003_workflow_entities

Revision ID: 35e8e8e2afd0
Revises: 0ccc54c6c4cf
Create Date: 2025-08-23 21:47:27.467986

Workflow engine entities:
- workflow_templates: Reusable workflow patterns (global/account/workspace scope)
- workflow_definitions: Instantiated workflow configurations for specific workspaces
- workflow_runs: Runtime instances of workflow executions
- step_runs: Individual step execution records within workflows

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '35e8e8e2afd0'
down_revision: Union[str, None] = '0ccc54c6c4cf'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create workflow_templates table (for reusable workflow patterns)
    op.create_table('workflow_templates',
        # Identity
        sa.Column('slug', sa.String(length=100), nullable=False, comment='URL-friendly identifier'),
        sa.Column('name', sa.String(length=255), nullable=False, comment='Template name'),
        sa.Column('description', sa.Text(), nullable=True, comment='Template description'),
        
        # Categorization
        sa.Column('domain', sa.String(length=50), nullable=False, server_default=sa.text("'general'"), comment='Business domain'),
        sa.Column('category', sa.String(length=100), nullable=True, comment='Category within domain'),
        
        # Schema and configuration
        sa.Column('template_schema', postgresql.JSON(), nullable=False, comment='Template definition'),
        sa.Column('default_config', postgresql.JSON(), nullable=True, server_default=sa.text("'{}'::json"), comment='Default configuration'),
        sa.Column('tags', postgresql.JSON(), nullable=True, server_default=sa.text("'[]'::json"), comment='Tags for filtering'),
        
        # Publishing
        sa.Column('is_published', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('published_by', sa.UUID(), nullable=True),
        
        # Deprecation
        sa.Column('is_deprecated', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('deprecated_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('replacement_template_id', sa.UUID(), nullable=True),
        
        # Versioning support
        sa.Column('version', sa.Integer(), server_default=sa.text('1'), nullable=False, comment='Version number'),
        sa.Column('version_tag', sa.String(length=50), nullable=True, comment="Version tag (e.g., 'v1.0', 'draft', 'final')"),
        sa.Column('is_current', sa.Boolean(), server_default=sa.text('true'), nullable=False, comment='Is this the current version?'),
        sa.Column('is_draft', sa.Boolean(), server_default=sa.text('false'), nullable=False, comment='Is this a draft version?'),
        sa.Column('previous_version_id', sa.UUID(), nullable=True, comment='ID of previous version'),
        sa.Column('version_created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='When this version was created'),
        sa.Column('version_created_by', sa.UUID(), nullable=True, comment='User who created this version'),
        sa.Column('version_notes', sa.String(length=1000), nullable=True, comment='Notes about this version'),
        sa.Column('published_version_at', sa.DateTime(timezone=True), nullable=True, comment='When this version was published'),
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True, comment='When this version was archived'),
        sa.Column('archived_by', sa.UUID(), nullable=True, comment='User who archived this version'),
        sa.Column('archive_reason', sa.String(length=500), nullable=True, comment='Reason for archiving'),
        
        # Usage tracking
        sa.Column('usage_count', sa.Integer(), server_default=sa.text('0'), nullable=False),
        sa.Column('last_used_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_by', sa.UUID(), nullable=True, comment='User ID who created this record (no FK constraint)'),
        sa.Column('updated_by', sa.UUID(), nullable=True, comment='User ID who last updated this record (no FK constraint)'),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('account_id', sa.UUID(), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True, comment='Soft delete timestamp'),
        sa.Column('deleted_by', sa.UUID(), nullable=True, comment='User who deleted this record'),
        sa.Column('delete_reason', sa.String(length=500), nullable=True, comment='Reason for deletion'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name='fk_workflow_templates_account', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['deleted_by'], ['users.id'], name='fk_workflow_templates_deleted_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['published_by'], ['users.id'], name='fk_workflow_templates_published_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['replacement_template_id'], ['workflow_templates.id'], name='fk_workflow_templates_replacement', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['previous_version_id'], ['workflow_templates.id'], name='fk_workflow_templates_parent_version', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['archived_by'], ['users.id'], name='fk_workflow_templates_archived_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['version_created_by'], ['users.id'], name='fk_workflow_templates_version_created_by', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name='pk_workflow_templates'),
        sa.UniqueConstraint('account_id', 'slug', name='uq_workflow_templates_account_slug'),
        comment='Reusable workflow templates with versioning support'
    )
    op.create_index('ix_workflow_templates_account_id', 'workflow_templates', ['account_id'], unique=False)
    op.create_index('ix_workflow_templates_slug', 'workflow_templates', ['slug'], unique=False)
    op.create_index('ix_workflow_templates_domain', 'workflow_templates', ['domain'], unique=False)
    op.create_index('ix_workflow_templates_category', 'workflow_templates', ['category'], unique=False)
    op.create_index('ix_workflow_templates_created_at', 'workflow_templates', ['created_at'], unique=False)
    op.create_index('ix_workflow_templates_created_by', 'workflow_templates', ['created_by'], unique=False)
    op.create_index('ix_workflow_templates_deleted_at', 'workflow_templates', ['deleted_at'], unique=False)
    op.create_index('ix_workflow_templates_published', 'workflow_templates', ['account_id', 'is_published'], 
                   postgresql_where=sa.text("is_published = true"), unique=False)
    op.create_index('ix_workflow_templates_updated_by', 'workflow_templates', ['updated_by'], unique=False)
    
    # Create workflow_definitions table
    op.create_table('workflow_definitions',
        sa.Column('template_id', sa.UUID(), nullable=True),
        sa.Column('workspace_id', sa.UUID(), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('workflow_type', sa.String(length=100), nullable=False),
        sa.Column('definition', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('settings', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        
        # Versioning support
        sa.Column('version', sa.Integer(), server_default=sa.text('1'), nullable=False, comment='Version number'),
        sa.Column('version_tag', sa.String(length=50), nullable=True, comment="Version tag (e.g., 'v1.0', 'draft', 'final')"),
        sa.Column('is_current', sa.Boolean(), server_default=sa.text('true'), nullable=False, comment='Is this the current version?'),
        sa.Column('is_draft', sa.Boolean(), server_default=sa.text('false'), nullable=False, comment='Is this a draft version?'),
        sa.Column('previous_version_id', sa.UUID(), nullable=True, comment='ID of previous version'),
        sa.Column('version_created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='When this version was created'),
        sa.Column('version_created_by', sa.UUID(), nullable=True, comment='User who created this version'),
        sa.Column('version_notes', sa.String(length=1000), nullable=True, comment='Notes about this version'),
        sa.Column('published_version_at', sa.DateTime(timezone=True), nullable=True, comment='When this version was published'),
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True, comment='When this version was archived'),
        sa.Column('archived_by', sa.UUID(), nullable=True, comment='User who archived this version'),
        sa.Column('archive_reason', sa.String(length=500), nullable=True, comment='Reason for archiving'),
        
        sa.Column('created_by', sa.UUID(), nullable=True, comment='User ID who created this record (no FK constraint)'),
        sa.Column('updated_by', sa.UUID(), nullable=True, comment='User ID who last updated this record (no FK constraint)'),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('account_id', sa.UUID(), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True, comment='Soft delete timestamp'),
        sa.Column('deleted_by', sa.UUID(), nullable=True, comment='User who deleted this record'),
        sa.Column('delete_reason', sa.String(length=500), nullable=True, comment='Reason for deletion'),
        sa.CheckConstraint("workflow_type IN ('approval', 'notification', 'capex_approval', 'custom')", name='ck_workflow_type_valid'),
        sa.CheckConstraint('length(name) >= 3', name='ck_workflow_name_min_length'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name='fk_workflow_definitions_account', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['deleted_by'], ['users.id'], name='fk_workflow_definitions_deleted_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['template_id'], ['workflow_templates.id'], name='fk_workflow_definitions_template', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name='fk_workflow_definitions_workspace', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['previous_version_id'], ['workflow_definitions.id'], name='fk_workflow_definitions_parent_version', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['archived_by'], ['users.id'], name='fk_workflow_definitions_archived_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['version_created_by'], ['users.id'], name='fk_workflow_definitions_version_created_by', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name='pk_workflow_definitions'),
        sa.UniqueConstraint('workspace_id', 'name', name='uq_workflow_definitions_workspace_name'),
        comment='Workflow definitions and templates for business processes'
    )
    op.create_index('ix_workflow_definitions_account_id', 'workflow_definitions', ['account_id'], unique=False)
    op.create_index('ix_workflow_definitions_active', 'workflow_definitions', ['workspace_id', 'is_active', 'deleted_at'], unique=False)
    op.create_index('ix_workflow_definitions_created_at', 'workflow_definitions', ['created_at'], unique=False)
    op.create_index('ix_workflow_definitions_created_by', 'workflow_definitions', ['created_by'], unique=False)
    op.create_index('ix_workflow_definitions_deleted_at', 'workflow_definitions', ['deleted_at'], unique=False)
    op.create_index('ix_workflow_definitions_updated_by', 'workflow_definitions', ['updated_by'], unique=False)
    op.create_index('ix_workflow_definitions_workflow_type', 'workflow_definitions', ['workflow_type'], unique=False)
    op.create_index('ix_workflow_definitions_workspace_id', 'workflow_definitions', ['workspace_id'], unique=False)
    
    # Create workflow_runs table
    op.create_table('workflow_runs',
        sa.Column('workflow_definition_id', sa.UUID(), nullable=False),
        sa.Column('workspace_id', sa.UUID(), nullable=False),
        sa.Column('run_number', sa.String(length=50), nullable=False),
        sa.Column('entity_type', sa.String(length=50), nullable=False),
        sa.Column('entity_id', sa.UUID(), nullable=False),
        sa.Column('current_step', sa.String(length=100), nullable=True),
        sa.Column('status', sa.String(length=50), server_default=sa.text("'running'"), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('context', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('started_by', sa.UUID(), nullable=False),
        sa.Column('completed_by', sa.UUID(), nullable=True),
        sa.Column('cancelled_by', sa.UUID(), nullable=True),
        sa.Column('cancelled_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('cancel_reason', sa.Text(), nullable=True),
        sa.Column('created_by', sa.UUID(), nullable=True, comment='User ID who created this record (no FK constraint)'),
        sa.Column('updated_by', sa.UUID(), nullable=True, comment='User ID who last updated this record (no FK constraint)'),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('account_id', sa.UUID(), nullable=False),
        sa.CheckConstraint("status IN ('running', 'completed', 'failed', 'cancelled', 'paused')", name='ck_workflow_run_status_valid'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name='fk_workflow_runs_account', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['cancelled_by'], ['users.id'], name='fk_workflow_runs_cancelled_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['completed_by'], ['users.id'], name='fk_workflow_runs_completed_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['started_by'], ['users.id'], name='fk_workflow_runs_started_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['workflow_definition_id'], ['workflow_definitions.id'], name='fk_workflow_runs_definition', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name='fk_workflow_runs_workspace', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='pk_workflow_runs'),
        sa.UniqueConstraint('workspace_id', 'run_number', name='uq_workflow_runs_workspace_number'),
        comment='Runtime instances of workflow executions (immutable audit log)'
    )
    op.create_index('ix_workflow_runs_account_id', 'workflow_runs', ['account_id'], unique=False)
    op.create_index('ix_workflow_runs_active', 'workflow_runs', ['workspace_id', 'status'], 
                   postgresql_where=sa.text("status IN ('running', 'paused')"), unique=False)
    op.create_index('ix_workflow_runs_created_at', 'workflow_runs', ['created_at'], unique=False)
    op.create_index('ix_workflow_runs_created_by', 'workflow_runs', ['created_by'], unique=False)
    op.create_index('ix_workflow_runs_entity', 'workflow_runs', ['entity_type', 'entity_id'], unique=False)
    op.create_index('ix_workflow_runs_started_at', 'workflow_runs', ['started_at'], unique=False)
    op.create_index('ix_workflow_runs_status', 'workflow_runs', ['status'], unique=False)
    op.create_index('ix_workflow_runs_updated_by', 'workflow_runs', ['updated_by'], unique=False)
    op.create_index('ix_workflow_runs_workflow_definition_id', 'workflow_runs', ['workflow_definition_id'], unique=False)
    op.create_index('ix_workflow_runs_workspace_id', 'workflow_runs', ['workspace_id'], unique=False)
    
    # Create step_runs table
    op.create_table('step_runs',
        sa.Column('workflow_run_id', sa.UUID(), nullable=False),
        sa.Column('workspace_id', sa.UUID(), nullable=False),
        sa.Column('step_id', sa.String(length=100), nullable=False),
        sa.Column('step_type', sa.String(length=50), nullable=False),
        sa.Column('step_name', sa.String(length=255), nullable=False),
        sa.Column('status', sa.String(length=50), server_default=sa.text("'pending'"), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('actor_id', sa.UUID(), nullable=True),
        sa.Column('action', sa.String(length=100), nullable=True),
        sa.Column('result', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('context', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('created_by', sa.UUID(), nullable=True, comment='User ID who created this record (no FK constraint)'),
        sa.Column('updated_by', sa.UUID(), nullable=True, comment='User ID who last updated this record (no FK constraint)'),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('account_id', sa.UUID(), nullable=False),
        sa.CheckConstraint("status IN ('pending', 'running', 'completed', 'failed', 'skipped', 'cancelled', 'paused')", name='ck_step_run_status_valid'),
        sa.CheckConstraint("step_type IN ('approval', 'notification', 'action', 'condition', 'parallel', 'sequential')", name='ck_step_type_valid'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name='fk_step_runs_account', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['actor_id'], ['users.id'], name='fk_step_runs_actor', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['workflow_run_id'], ['workflow_runs.id'], name='fk_step_runs_workflow_run', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name='fk_step_runs_workspace', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='pk_step_runs'),
        sa.UniqueConstraint('workflow_run_id', 'step_id', name='uq_step_runs_workflow_step'),
        comment='Individual step execution records within workflow runs (immutable audit log)'
    )
    op.create_index('ix_step_runs_account_id', 'step_runs', ['account_id'], unique=False)
    op.create_index('ix_step_runs_active', 'step_runs', ['workflow_run_id', 'status'], 
                   postgresql_where=sa.text("status IN ('pending', 'running')"), unique=False)
    op.create_index('ix_step_runs_actor_id', 'step_runs', ['actor_id'], unique=False)
    op.create_index('ix_step_runs_created_at', 'step_runs', ['created_at'], unique=False)
    op.create_index('ix_step_runs_created_by', 'step_runs', ['created_by'], unique=False)
    op.create_index('ix_step_runs_started_at', 'step_runs', ['started_at'], unique=False)
    op.create_index('ix_step_runs_status', 'step_runs', ['status'], unique=False)
    op.create_index('ix_step_runs_step_type', 'step_runs', ['step_type'], unique=False)
    op.create_index('ix_step_runs_updated_by', 'step_runs', ['updated_by'], unique=False)
    op.create_index('ix_step_runs_workflow_run_id', 'step_runs', ['workflow_run_id'], unique=False)
    op.create_index('ix_step_runs_workspace_id', 'step_runs', ['workspace_id'], unique=False)


def downgrade() -> None:
    # Drop tables in reverse order of creation
    op.drop_table('step_runs')
    op.drop_table('workflow_runs')
    op.drop_table('workflow_definitions')
    op.drop_table('workflow_templates')
