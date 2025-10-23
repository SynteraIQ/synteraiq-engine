"""Add domain classification to workflow_definitions

Revision ID: 001_domain_classification
Revises: 
Create Date: 2025-10-20 00:00:00.000000

This migration adds domain-agnostic fields to workflow_definitions table:
- domain: Business domain (finance, hr, procurement, etc.)
- entity_type: Type of entity this workflow operates on
- entity_schema: JSON Schema for entity validation

This is Step 1.1 of the enterprise architecture migration.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '001_domain_classification'
down_revision = '8760469399de'  # Current head
branch_labels = None
depends_on = None


def upgrade() -> None:
    """
    Add domain classification columns to workflow_definitions.
    This is backward compatible - existing workflows will continue to work.
    """
    
    # Add new columns with defaults for backward compatibility
    op.add_column('workflow_definitions', 
        sa.Column('domain', sa.String(100), nullable=True)
    )
    
    op.add_column('workflow_definitions', 
        sa.Column('entity_type', sa.String(100), nullable=False, server_default='capex_proposal')
    )
    
    op.add_column('workflow_definitions', 
        sa.Column('entity_schema', postgresql.JSONB, nullable=False, server_default='{}')
    )
    
    # Update existing records with finance domain and CapEx entity type
    op.execute("""
        UPDATE workflow_definitions
        SET 
            domain = 'finance',
            entity_type = 'capex_proposal',
            entity_schema = '{
                "type": "object",
                "required": ["amount", "category", "department_id"],
                "properties": {
                    "amount": {"type": "number", "minimum": 0, "description": "Proposal amount"},
                    "category": {
                        "type": "string", 
                        "enum": ["equipment", "software", "building", "infrastructure"],
                        "description": "Asset category"
                    },
                    "department_id": {"type": "string", "format": "uuid", "description": "Department ID"},
                    "justification": {"type": "string", "maxLength": 5000, "description": "Business justification"},
                    "roi_expected": {"type": "number", "description": "Expected ROI percentage"},
                    "payback_period_months": {"type": "integer", "minimum": 0, "description": "Expected payback period in months"}
                }
            }'::jsonb
        WHERE domain IS NULL;
    """)
    
    # Add comments for documentation
    op.execute("""
        COMMENT ON COLUMN workflow_definitions.domain IS 
            'Business domain: finance, hr, procurement, legal, operations, etc.';
    """)
    
    op.execute("""
        COMMENT ON COLUMN workflow_definitions.entity_type IS 
            'Type of entity this workflow operates on (e.g., capex_proposal, job_application, purchase_order)';
    """)
    
    op.execute("""
        COMMENT ON COLUMN workflow_definitions.entity_schema IS 
            'JSON Schema for validating entities before workflow execution';
    """)
    
    # Create index for domain filtering
    op.create_index(
        'idx_workflow_definitions_domain_entity',
        'workflow_definitions',
        ['domain', 'entity_type'],
        postgresql_where=sa.text('deleted_at IS NULL')
    )


def downgrade() -> None:
    """
    Rollback: Remove domain classification columns.
    This will restore the database to its previous state.
    """
    
    # Drop index
    op.drop_index('idx_workflow_definitions_domain_entity', table_name='workflow_definitions')
    
    # Drop columns
    op.drop_column('workflow_definitions', 'entity_schema')
    op.drop_column('workflow_definitions', 'entity_type')
    op.drop_column('workflow_definitions', 'domain')

