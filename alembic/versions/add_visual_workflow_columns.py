"""add visual workflow columns

Revision ID: visual_workflow_001
Revises: 
Create Date: 2025-10-16

Add columns to workflow_definitions table to support visual workflow builder:
- ui_definition: JSONB column to store React Flow JSON
- workflow_flavor: VARCHAR to indicate how workflow was created
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'visual_workflow_001'
down_revision = None  # Will be updated manually based on current head
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add visual workflow columns to workflow_definitions table."""
    
    # Add workflow_flavor column
    op.add_column(
        'workflow_definitions',
        sa.Column(
            'workflow_flavor',
            sa.String(length=50),
            nullable=True,
            comment="How workflow was created: 'visual' (React Flow), 'code' (programmatic), 'template' (from template)"
        )
    )
    
    # Add ui_definition column
    op.add_column(
        'workflow_definitions',
        sa.Column(
            'ui_definition',
            postgresql.JSON(astext_type=sa.Text()),
            nullable=True,
            comment="React Flow JSON for visual workflow builder (nodes, edges, viewport)"
        )
    )
    
    # Add index on workflow_flavor
    op.create_index(
        'ix_workflow_def_flavor',
        'workflow_definitions',
        ['workflow_flavor'],
        unique=False
    )
    
    # Set default value for existing rows
    op.execute(
        """
        UPDATE workflow_definitions 
        SET workflow_flavor = 'code' 
        WHERE workflow_flavor IS NULL
        """
    )


def downgrade() -> None:
    """Remove visual workflow columns from workflow_definitions table."""
    
    # Drop index
    op.drop_index('ix_workflow_def_flavor', table_name='workflow_definitions')
    
    # Drop columns
    op.drop_column('workflow_definitions', 'ui_definition')
    op.drop_column('workflow_definitions', 'workflow_flavor')

