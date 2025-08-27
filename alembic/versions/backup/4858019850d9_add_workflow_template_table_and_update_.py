"""Add workflow_template table and update workflow_definition

Revision ID: 4858019850d9
Revises: fee16c338fec
Create Date: 2025-08-26 13:47:22.476685

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '4858019850d9'
down_revision: Union[str, None] = 'fee16c338fec'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create workflow_templates table
    op.create_table('workflow_templates',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('account_id', sa.UUID(), nullable=False, comment='Account that owns this template'),
        sa.Column('slug', sa.String(length=100), nullable=False, comment='URL-friendly identifier (e.g., wf-capex-budgeted)'),
        sa.Column('name', sa.String(length=255), nullable=False, comment='Template name (e.g., WF_CAPEX_BUDGETED)'),
        sa.Column('description', sa.Text(), nullable=True, comment='Detailed description of template purpose and usage'),
        sa.Column('domain', sa.String(length=50), nullable=False, comment='Business domain (finance, hr, operations, etc.)'),
        sa.Column('category', sa.String(length=100), nullable=True, comment='Specific category within domain (capex, budget, etc.)'),
        sa.Column('template_schema', sa.JSON(), nullable=False, comment='Complete template definition including workflow structure'),
        sa.Column('default_config', sa.JSON(), nullable=True, comment='Default configuration values for this template'),
        sa.Column('tags', sa.JSON(), nullable=True, comment='Tags for search and filtering'),
        sa.Column('is_published', sa.Boolean(), nullable=False, default=False, comment='Whether template is published for use'),
        sa.Column('published_at', sa.DateTime(timezone=True), nullable=True, comment='When template was published'),
        sa.Column('published_by', sa.UUID(), nullable=True, comment='User who published the template'),
        sa.Column('is_deprecated', sa.Boolean(), nullable=False, default=False, comment='Whether template is deprecated'),
        sa.Column('deprecated_at', sa.DateTime(timezone=True), nullable=True, comment='When template was deprecated'),
        sa.Column('replacement_template_id', sa.UUID(), nullable=True, comment='ID of template that replaces this one if deprecated'),
        sa.Column('usage_count', sa.Integer(), nullable=False, default=0, comment='Number of workflow definitions created from this template'),
        sa.Column('last_used_at', sa.DateTime(timezone=True), nullable=True, comment='Last time a definition was created from this template'),
        
        # VersionedBusinessEntityMixin fields
        sa.Column('version', sa.String(length=20), nullable=False, default='1.0.0', comment='Version number'),
        sa.Column('version_status', sa.String(length=20), nullable=False, default='draft', comment='Version status (draft/published/archived)'),
        sa.Column('is_current_version', sa.Boolean(), nullable=False, default=False, comment='Is this the current version'),
        sa.Column('parent_version_id', sa.UUID(), nullable=True, comment='Parent version for tracking history'),
        sa.Column('published_version_at', sa.DateTime(timezone=True), nullable=True, comment='When this version was published'),
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True, comment='When this version was archived'),
        sa.Column('archived_by', sa.UUID(), nullable=True, comment='Who archived this version'),
        sa.Column('archive_reason', sa.String(length=500), nullable=True, comment='Reason for archiving'),
        
        # BaseEntity fields
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.UUID(), nullable=True, comment='User ID who created this record'),
        sa.Column('updated_by', sa.UUID(), nullable=True, comment='User ID who last updated this record'),
        
        # Soft delete fields
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True, comment='Soft delete timestamp'),
        sa.Column('deleted_by', sa.UUID(), nullable=True, comment='User who deleted this record'),
        sa.Column('delete_reason', sa.String(length=500), nullable=True, comment='Reason for deletion'),
        sa.Column('is_active', sa.Boolean(), nullable=False, default=True, comment='Whether template is active'),
        
        # Constraints
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id']),
        sa.ForeignKeyConstraint(['published_by'], ['users.id']),
        sa.ForeignKeyConstraint(['replacement_template_id'], ['workflow_templates.id']),
    )
    
    # Create indexes for workflow_templates
    op.create_index('ix_workflow_templates_slug', 'workflow_templates', ['slug'])
    op.create_index('ix_workflow_templates_account_id', 'workflow_templates', ['account_id'])
    op.create_index('ix_workflow_templates_domain', 'workflow_templates', ['domain'])
    op.create_index('ix_workflow_templates_is_published', 'workflow_templates', ['is_published'])
    op.create_index('ix_workflow_templates_version', 'workflow_templates', ['version'])
    
    # Add template_id column to workflow_definitions
    op.add_column('workflow_definitions', 
        sa.Column('template_id', sa.UUID(), nullable=True, comment='Template this definition was created from')
    )
    
    # Add foreign key constraint
    op.create_foreign_key(
        'fk_workflow_definitions_template_id',
        'workflow_definitions', 
        'workflow_templates',
        ['template_id'], 
        ['id']
    )


def downgrade() -> None:
    # Remove foreign key and column from workflow_definitions
    op.drop_constraint('fk_workflow_definitions_template_id', 'workflow_definitions', type_='foreignkey')
    op.drop_column('workflow_definitions', 'template_id')
    
    # Drop indexes
    op.drop_index('ix_workflow_templates_version', table_name='workflow_templates')
    op.drop_index('ix_workflow_templates_is_published', table_name='workflow_templates')
    op.drop_index('ix_workflow_templates_domain', table_name='workflow_templates')
    op.drop_index('ix_workflow_templates_account_id', table_name='workflow_templates')
    op.drop_index('ix_workflow_templates_slug', table_name='workflow_templates')
    
    # Drop workflow_templates table
    op.drop_table('workflow_templates')