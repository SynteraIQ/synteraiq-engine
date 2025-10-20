"""Create domain and entity type registry

Revision ID: 004_domain_registry
Revises: 003_tracking_events
Create Date: 2025-10-20 00:00:00.000000

This migration creates domain and entity type registries:
- domain_registry: Business domains (finance, hr, procurement, legal, operations)
- entity_type_registry: Entity types within each domain with JSON schemas

This enables the workflow engine to support multiple business domains.

This is Step 1.4 of the enterprise architecture migration.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '004_domain_registry'
down_revision = '003_tracking_events'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """
    Create domain and entity type registry tables.
    This enables multi-domain workflow support.
    """
    
    # Check if tables already exist
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    existing_tables = inspector.get_table_names()
    
    # Create domain_registry table
    if 'domain_registry' not in existing_tables:
        op.create_table(
            'domain_registry',
            sa.Column('id', sa.String(100), primary_key=True),
            sa.Column('name', sa.String(200), nullable=False),
            sa.Column('description', sa.Text, nullable=True),
            sa.Column('icon', sa.String(50), nullable=True),
            sa.Column('is_active', sa.Boolean, nullable=False, server_default='true'),
            sa.Column('sort_order', sa.Integer, nullable=False, server_default='0'),
            sa.Column('created_at', sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text('now()')),
            sa.Column('updated_at', sa.TIMESTAMP(timezone=True), nullable=True),
        )
        
        # Add comment
        op.execute("""
            COMMENT ON TABLE domain_registry IS 
                'Registry of business domains supported by the workflow engine (finance, hr, procurement, etc.)';
        """)
        
        # Seed with initial domains
        op.execute("""
            INSERT INTO domain_registry (id, name, description, icon, sort_order) VALUES
            ('finance', 'Finance & Accounting', 'Financial workflows including approvals, reconciliation, payments', '💰', 1),
            ('hr', 'Human Resources', 'HR workflows including hiring, onboarding, performance reviews', '👥', 2),
            ('procurement', 'Procurement & Purchasing', 'Procurement workflows including RFQs, POs, vendor management', '🛒', 3),
            ('legal', 'Legal & Compliance', 'Legal workflows including contract reviews, compliance checks', '⚖️', 4),
            ('operations', 'Operations & Facilities', 'Operational workflows including maintenance, facility requests', '🏢', 5);
        """)
    
    # Create entity_type_registry table
    if 'entity_type_registry' not in existing_tables:
        op.create_table(
            'entity_type_registry',
            sa.Column('id', sa.String(100), primary_key=True),
            sa.Column('domain_id', sa.String(100), nullable=False),
            sa.Column('name', sa.String(200), nullable=False),
            sa.Column('description', sa.Text, nullable=True),
            sa.Column('entity_schema', postgresql.JSONB, nullable=False),
            sa.Column('is_active', sa.Boolean, nullable=False, server_default='true'),
            sa.Column('created_at', sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text('now()')),
            sa.Column('updated_at', sa.TIMESTAMP(timezone=True), nullable=True),
            
            # Foreign key
            sa.ForeignKeyConstraint(['domain_id'], ['domain_registry.id'], ondelete='CASCADE'),
            
            # Unique constraint
            sa.UniqueConstraint('domain_id', 'id', name='entity_type_domain_unique'),
        )
        
        # Create index
        op.create_index(
            'idx_entity_types_domain',
            'entity_type_registry',
            ['domain_id'],
            postgresql_where=sa.text('is_active = true')
        )
        
        # Add comments
        op.execute("""
            COMMENT ON TABLE entity_type_registry IS 
                'Registry of entity types within each domain with their JSON schemas for validation';
        """)
        
        op.execute("""
            COMMENT ON COLUMN entity_type_registry.entity_schema IS 
                'JSON Schema defining the structure and validation rules for this entity type';
        """)
        
        # Seed with CapEx entity type
        op.execute("""
            INSERT INTO entity_type_registry (id, domain_id, name, description, entity_schema) VALUES
            ('capex_proposal', 'finance', 'CapEx Proposal', 'Capital expenditure proposal', '{
                "type": "object",
                "required": ["amount", "category", "department_id", "justification"],
                "properties": {
                    "amount": {
                        "type": "number", 
                        "minimum": 0, 
                        "description": "Proposal amount"
                    },
                    "category": {
                        "type": "string", 
                        "enum": ["equipment", "software", "building", "infrastructure"],
                        "description": "Asset category"
                    },
                    "department_id": {
                        "type": "string", 
                        "format": "uuid", 
                        "description": "Department ID"
                    },
                    "justification": {
                        "type": "string", 
                        "maxLength": 5000, 
                        "description": "Business justification"
                    },
                    "roi_expected": {
                        "type": "number", 
                        "description": "Expected ROI percentage"
                    },
                    "payback_period_months": {
                        "type": "integer", 
                        "minimum": 0, 
                        "description": "Expected payback period in months"
                    }
                }
            }'::jsonb);
        """)


def downgrade() -> None:
    """
    Rollback: Remove domain and entity type registry tables.
    This will restore the database to Step 1.3 state.
    """
    
    # Drop index
    op.drop_index('idx_entity_types_domain', table_name='entity_type_registry', if_exists=True)
    
    # Drop tables (entity_type_registry first due to foreign key)
    op.drop_table('entity_type_registry', if_exists=True)
    op.drop_table('domain_registry', if_exists=True)

