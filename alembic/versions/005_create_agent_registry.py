"""Create agent registry

Revision ID: 005_agent_registry
Revises: 004_domain_registry
Create Date: 2025-10-20 00:00:00.000000

This migration creates the agent registry:
- agent_registry: Registry of all workflow agents (core, domain, custom)
- Supports three types: core (built-in), domain (domain-specific), custom (workspace-specific)
- Includes input/output schemas for type safety
- Seeds with core and finance domain agents

This is Step 1.5 of the enterprise architecture migration.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '005_agent_registry'
down_revision = '004_domain_registry'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """
    Create agent registry table for dynamic agent resolution.
    This enables extensible workflow step execution.
    """
    
    # Check if table and enum already exist
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    
    # Check if enum exists
    result = connection.execute(sa.text("""
        SELECT EXISTS (
            SELECT 1 
            FROM pg_type 
            WHERE typname = 'agent_type_enum'
        );
    """))
    enum_exists = result.scalar()
    
    # Create enum for agent types only if it doesn't exist
    if not enum_exists:
        agent_type_enum = postgresql.ENUM(
            'core', 'domain', 'custom',
            name='agent_type_enum',
            create_type=True
        )
        agent_type_enum.create(op.get_bind(), checkfirst=False)
    
    # Check if table exists
    if 'agent_registry' not in inspector.get_table_names():
        # Use existing enum
        agent_type_column = postgresql.ENUM(
            'core', 'domain', 'custom',
            name='agent_type_enum',
            create_type=False
        )
        
        op.create_table(
            'agent_registry',
            sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
            sa.Column('agent_id', sa.String(100), nullable=False),
            sa.Column('name', sa.String(200), nullable=False),
            sa.Column('description', sa.Text, nullable=True),
            sa.Column('agent_type', agent_type_column, nullable=False),
            sa.Column('domain', sa.String(100), nullable=True),
            
            # Schema
            sa.Column('input_schema', postgresql.JSONB, nullable=False),
            sa.Column('output_schema', postgresql.JSONB, nullable=False),
            sa.Column('config_schema', postgresql.JSONB, nullable=False, server_default='{}'),
            
            # Implementation
            sa.Column('handler_class', sa.String(500), nullable=False),
            sa.Column('handler_config', postgresql.JSONB, nullable=False, server_default='{}'),
            
            # Status
            sa.Column('is_active', sa.Boolean, nullable=False, server_default='true'),
            sa.Column('version', sa.String(20), nullable=False, server_default='1.0.0'),
            
            # Multi-tenancy (NULL for global agents)
            sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column('workspace_id', postgresql.UUID(as_uuid=True), nullable=True),
            
            # Audit
            sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column('created_at', sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text('now()')),
            sa.Column('updated_at', sa.TIMESTAMP(timezone=True), nullable=True),
            
            # Foreign keys
            sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
            
            # Unique constraint
            sa.UniqueConstraint('agent_id', 'workspace_id', 'version', name='agent_registry_unique'),
        )
        
        # Create indexes
        op.create_index(
            'idx_agent_registry_type_domain',
            'agent_registry',
            ['agent_type', 'domain'],
            postgresql_where=sa.text('is_active = true')
        )
        
        op.create_index(
            'idx_agent_registry_workspace',
            'agent_registry',
            ['workspace_id'],
            postgresql_where=sa.text('workspace_id IS NOT NULL')
        )
        
        # Add comments
        op.execute("""
            COMMENT ON TABLE agent_registry IS 
                'Registry of all available workflow agents - core (built-in), domain (domain-specific), and custom (workspace-specific)';
        """)
        
        op.execute("""
            COMMENT ON COLUMN agent_registry.input_schema IS 
                'JSON Schema for validating agent inputs';
        """)
        
        op.execute("""
            COMMENT ON COLUMN agent_registry.output_schema IS 
                'JSON Schema for validating agent outputs';
        """)
        
        op.execute("""
            COMMENT ON COLUMN agent_registry.handler_class IS 
                'Python class path for the agent implementation (e.g., agents.approval.approval_agent.ApprovalAgent)';
        """)
        
        # Seed with core agents
        op.execute("""
            INSERT INTO agent_registry (agent_id, name, description, agent_type, input_schema, output_schema, handler_class) VALUES
            ('approval_agent', 'Approval Agent', 'Human approval step with configurable approvers and timeout', 'core', 
             '{"type": "object", "required": ["approvers"], "properties": {"approvers": {"type": "array", "items": {"type": "string", "format": "uuid"}}, "title": {"type": "string"}, "description": {"type": "string"}, "timeout_hours": {"type": "integer", "default": 48}, "approval_type": {"type": "string", "enum": ["any", "all", "threshold"], "default": "all"}}}'::jsonb,
             '{"type": "object", "required": ["decision"], "properties": {"decision": {"type": "string", "enum": ["approved", "rejected"]}, "decided_by": {"type": "string", "format": "uuid"}, "decided_at": {"type": "string", "format": "date-time"}, "comment": {"type": "string"}}}'::jsonb,
             'agents.approval.approval_agent.ApprovalAgent'),
            
            ('notification_agent', 'Notification Agent', 'Send notifications via email, SMS, or Slack', 'core',
             '{"type": "object", "required": ["recipients", "message"], "properties": {"recipients": {"type": "array", "items": {"type": "string"}}, "message": {"type": "string"}, "subject": {"type": "string"}, "channel": {"type": "string", "enum": ["email", "sms", "slack"], "default": "email"}}}'::jsonb,
             '{"type": "object", "properties": {"sent": {"type": "boolean"}, "sent_at": {"type": "string", "format": "date-time"}, "message_id": {"type": "string"}}}'::jsonb,
             'agents.common.notification_agent.NotificationAgent'),
            
            ('validation_agent', 'Validation Agent', 'Validate data against JSON schema or custom rules', 'core',
             '{"type": "object", "required": ["validation_type"], "properties": {"validation_type": {"type": "string", "enum": ["schema", "custom"]}, "schema": {"type": "object"}, "rules": {"type": "array"}}}'::jsonb,
             '{"type": "object", "required": ["valid"], "properties": {"valid": {"type": "boolean"}, "errors": {"type": "array"}}}'::jsonb,
             'agents.common.validation_agent.ValidationAgent');
        """)
        
        # Seed with finance domain agents
        op.execute("""
            INSERT INTO agent_registry (agent_id, name, description, agent_type, domain, input_schema, output_schema, handler_class) VALUES
            ('budget_check_agent', 'Budget Check', 'Check budget availability for a department', 'domain', 'finance',
             '{"type": "object", "required": ["amount", "department_id"], "properties": {"amount": {"type": "number", "minimum": 0}, "department_id": {"type": "string", "format": "uuid"}, "budget_period": {"type": "string", "pattern": "^\\\\d{4}-\\\\d{2}$"}}}'::jsonb,
             '{"type": "object", "required": ["available", "remaining"], "properties": {"available": {"type": "boolean"}, "current_budget": {"type": "number"}, "utilized": {"type": "number"}, "remaining": {"type": "number"}}}'::jsonb,
             'agents.finance.budget_check_agent.BudgetCheckAgent'),
            
            ('roi_calculator_agent', 'ROI Calculator', 'Calculate return on investment', 'domain', 'finance',
             '{"type": "object", "required": ["initial_investment", "expected_return"], "properties": {"initial_investment": {"type": "number"}, "expected_return": {"type": "number"}, "time_period_months": {"type": "integer"}}}'::jsonb,
             '{"type": "object", "required": ["roi_percentage", "payback_period_months"], "properties": {"roi_percentage": {"type": "number"}, "payback_period_months": {"type": "number"}, "net_present_value": {"type": "number"}}}'::jsonb,
             'agents.finance.roi_calculator_agent.RoiCalculatorAgent');
        """)


def downgrade() -> None:
    """
    Rollback: Remove agent registry table.
    This will restore the database to Step 1.4 state.
    """
    
    # Drop indexes
    op.drop_index('idx_agent_registry_workspace', table_name='agent_registry', if_exists=True)
    op.drop_index('idx_agent_registry_type_domain', table_name='agent_registry', if_exists=True)
    
    # Drop table
    op.drop_table('agent_registry', if_exists=True)
    
    # Drop enum type
    agent_type_enum = postgresql.ENUM(name='agent_type_enum')
    agent_type_enum.drop(op.get_bind(), checkfirst=True)

