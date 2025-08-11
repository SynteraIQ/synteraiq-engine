"""MVP Staging Schema - Complete Database Setup

Revision ID: 001_mvp_staging
Revises: 
Create Date: 2025-01-11 00:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from datetime import datetime
import uuid

# revision identifiers, used by Alembic.
revision: str = '001_mvp_staging'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create all MVP tables and initial data for staging environment"""
    
    # Create enum types first (with existence checks)
    op.execute("""
        DO $$ BEGIN
            CREATE TYPE accountstatus AS ENUM ('active', 'inactive', 'suspended', 'trial', 'pending');
        EXCEPTION
            WHEN duplicate_object THEN null;
        END $$;
    """)
    
    op.execute("""
        DO $$ BEGIN
            CREATE TYPE accounttype AS ENUM ('enterprise', 'business', 'startup', 'trial', 'partner');
        EXCEPTION
            WHEN duplicate_object THEN null;
        END $$;
    """)
    
    op.execute("""
        DO $$ BEGIN
            CREATE TYPE workspacetype AS ENUM ('default', 'custom', 'team', 'department', 'project');
        EXCEPTION
            WHEN duplicate_object THEN null;
        END $$;
    """)
    
    op.execute("""
        DO $$ BEGIN
            CREATE TYPE proposalstatus AS ENUM ('draft', 'submitted', 'pending_approval', 'approved', 'rejected', 'on_hold', 'cancelled');
        EXCEPTION
            WHEN duplicate_object THEN null;
        END $$;
    """)
    
    op.execute("""
        DO $$ BEGIN
            CREATE TYPE proposalcategory AS ENUM ('capex', 'opex', 'strategic', 'compliance', 'maintenance');
        EXCEPTION
            WHEN duplicate_object THEN null;
        END $$;
    """)
    
    op.execute("""
        DO $$ BEGIN
            CREATE TYPE projectstatus AS ENUM ('draft', 'active', 'on_hold', 'completed', 'cancelled');
        EXCEPTION
            WHEN duplicate_object THEN null;
        END $$;
    """)
    
    op.execute("""
        DO $$ BEGIN
            CREATE TYPE projectpriority AS ENUM ('low', 'medium', 'high', 'critical');
        EXCEPTION
            WHEN duplicate_object THEN null;
        END $$;
    """)
    
    # ======================
    # CORE ENTITIES
    # ======================
    
    # 1. Accounts table
    op.create_table('accounts',
        sa.Column('id', sa.UUID(), nullable=False, server_default=sa.text('gen_random_uuid()')),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('created_by', sa.UUID(), nullable=True),
        sa.Column('updated_by', sa.UUID(), nullable=True),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('deleted_by', sa.UUID(), nullable=True),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('slug', sa.String(100), nullable=False),
        sa.Column('status', postgresql.ENUM('active', 'inactive', 'suspended', 'trial', 'pending', name='accountstatus', create_type=False), nullable=False, server_default='active'),
        sa.Column('type', postgresql.ENUM('enterprise', 'business', 'startup', 'trial', 'partner', name='accounttype', create_type=False), nullable=False, server_default='business'),
        sa.Column('settings', sa.JSON(), nullable=True),
        sa.Column('metadata', sa.JSON(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('slug')
    )
    op.create_index('ix_accounts_slug', 'accounts', ['slug'])
    op.create_index('ix_accounts_status', 'accounts', ['status'])
    
    # 2. Users table
    op.create_table('users',
        sa.Column('id', sa.UUID(), nullable=False, server_default=sa.text('gen_random_uuid()')),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('created_by', sa.UUID(), nullable=True),
        sa.Column('updated_by', sa.UUID(), nullable=True),
        sa.Column('account_id', sa.UUID(), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('deleted_by', sa.UUID(), nullable=True),
        sa.Column('email', sa.String(255), nullable=False),
        sa.Column('username', sa.String(100), nullable=False),
        sa.Column('hashed_password', sa.String(255), nullable=False),
        sa.Column('first_name', sa.String(100), nullable=True),
        sa.Column('last_name', sa.String(100), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('is_verified', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('is_superuser', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('last_login', sa.DateTime(timezone=True), nullable=True),
        sa.Column('settings', sa.JSON(), nullable=True),
        sa.Column('metadata', sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_users_email', 'users', ['email'])
    op.create_index('ix_users_account_email', 'users', ['account_id', 'email'], unique=True)
    
    # 3. Workspaces table
    op.create_table('workspaces',
        sa.Column('id', sa.UUID(), nullable=False, server_default=sa.text('gen_random_uuid()')),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('created_by', sa.UUID(), nullable=True),
        sa.Column('updated_by', sa.UUID(), nullable=True),
        sa.Column('account_id', sa.UUID(), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('deleted_by', sa.UUID(), nullable=True),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('slug', sa.String(100), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('type', postgresql.ENUM('default', 'custom', 'team', 'department', 'project', name='workspacetype', create_type=False), nullable=False, server_default='default'),
        sa.Column('is_default', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('settings', sa.JSON(), nullable=True),
        sa.Column('metadata', sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_workspaces_account_slug', 'workspaces', ['account_id', 'slug'], unique=True)
    
    # 4. Roles table
    op.create_table('roles',
        sa.Column('id', sa.UUID(), nullable=False, server_default=sa.text('gen_random_uuid()')),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('created_by', sa.UUID(), nullable=True),
        sa.Column('updated_by', sa.UUID(), nullable=True),
        sa.Column('account_id', sa.UUID(), nullable=True),  # NULL for system roles
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('deleted_by', sa.UUID(), nullable=True),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('is_system', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('permissions', sa.JSON(), nullable=True),
        sa.Column('metadata', sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_roles_name', 'roles', ['name'])
    op.create_index('ix_roles_account_name', 'roles', ['account_id', 'name'], unique=True)
    
    # 5. User-Roles junction table
    op.create_table('user_roles',
        sa.Column('user_id', sa.UUID(), nullable=False),
        sa.Column('role_id', sa.UUID(), nullable=False),
        sa.Column('workspace_id', sa.UUID(), nullable=True),
        sa.Column('assigned_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('assigned_by', sa.UUID(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['role_id'], ['roles.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id', 'role_id', 'workspace_id')
    )
    
    # ======================
    # FINANCE ENTITIES
    # ======================
    
    # 6. CapEx Proposals table
    op.create_table('capex_proposals',
        sa.Column('id', sa.UUID(), nullable=False, server_default=sa.text('gen_random_uuid()')),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('created_by', sa.UUID(), nullable=True),
        sa.Column('updated_by', sa.UUID(), nullable=True),
        sa.Column('account_id', sa.UUID(), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('deleted_by', sa.UUID(), nullable=True),
        sa.Column('proposal_no', sa.String(50), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('category', postgresql.ENUM('capex', 'opex', 'strategic', 'compliance', 'maintenance', name='proposalcategory', create_type=False), nullable=False, server_default='capex'),
        sa.Column('department', sa.String(100), nullable=True),
        sa.Column('project_type', sa.String(100), nullable=True),
        sa.Column('priority', sa.String(50), nullable=True),
        sa.Column('budget_requested', sa.Numeric(15, 2), nullable=False),
        sa.Column('currency', sa.String(3), nullable=False, server_default='USD'),
        sa.Column('justification', sa.Text(), nullable=True),
        sa.Column('vendor_details', sa.JSON(), nullable=True),
        sa.Column('cost_breakdown', sa.JSON(), nullable=True),
        sa.Column('payback_roi', sa.JSON(), nullable=True),
        sa.Column('status', postgresql.ENUM('draft', 'submitted', 'pending_approval', 'approved', 'rejected', 'on_hold', 'cancelled', name='proposalstatus', create_type=False), nullable=False, server_default='draft'),
        sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('approved_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('approved_by', sa.UUID(), nullable=True),
        sa.Column('rejection_reason', sa.Text(), nullable=True),
        sa.Column('metadata', sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['approved_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_capex_proposals_account_proposal_no', 'capex_proposals', ['account_id', 'proposal_no'], unique=True)
    op.create_index('ix_capex_proposals_status', 'capex_proposals', ['status'])
    
    # 7. AOP Projects table
    op.create_table('aop_projects',
        sa.Column('id', sa.UUID(), nullable=False, server_default=sa.text('gen_random_uuid()')),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('created_by', sa.UUID(), nullable=True),
        sa.Column('updated_by', sa.UUID(), nullable=True),
        sa.Column('account_id', sa.UUID(), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('deleted_by', sa.UUID(), nullable=True),
        sa.Column('code', sa.String(50), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('fiscal_year', sa.Integer(), nullable=False),
        sa.Column('department', sa.String(100), nullable=True),
        sa.Column('status', postgresql.ENUM('draft', 'active', 'on_hold', 'completed', 'cancelled', name='projectstatus', create_type=False), nullable=False, server_default='draft'),
        sa.Column('priority', postgresql.ENUM('low', 'medium', 'high', 'critical', name='projectpriority', create_type=False), nullable=False, server_default='medium'),
        sa.Column('budget_allocated', sa.Numeric(15, 2), nullable=False),
        sa.Column('budget_used', sa.Numeric(15, 2), nullable=False, server_default='0'),
        sa.Column('currency', sa.String(3), nullable=False, server_default='USD'),
        sa.Column('start_date', sa.Date(), nullable=True),
        sa.Column('end_date', sa.Date(), nullable=True),
        sa.Column('objectives', sa.JSON(), nullable=True),
        sa.Column('milestones', sa.JSON(), nullable=True),
        sa.Column('metadata', sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_aop_projects_account_code', 'aop_projects', ['account_id', 'code'], unique=True)
    op.create_index('ix_aop_projects_fiscal_year', 'aop_projects', ['fiscal_year'])
    
    # ======================
    # WORKFLOW ENTITIES
    # ======================
    
    # 8. Workflow Definitions table
    op.create_table('workflow_definitions',
        sa.Column('id', sa.UUID(), nullable=False, server_default=sa.text('gen_random_uuid()')),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('created_by', sa.UUID(), nullable=True),
        sa.Column('updated_by', sa.UUID(), nullable=True),
        sa.Column('account_id', sa.UUID(), nullable=False),
        sa.Column('workspace_id', sa.UUID(), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('deleted_by', sa.UUID(), nullable=True),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('workflow_type', sa.String(100), nullable=False),
        sa.Column('entity_type', sa.String(100), nullable=True),
        sa.Column('steps', sa.JSON(), nullable=False),
        sa.Column('conditions', sa.JSON(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('metadata', sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_workflow_definitions_workflow_type', 'workflow_definitions', ['workflow_type'])
    op.create_index('ix_workflow_definitions_entity_type', 'workflow_definitions', ['entity_type'])
    
    # 9. Workflow Runs table
    op.create_table('workflow_runs',
        sa.Column('id', sa.UUID(), nullable=False, server_default=sa.text('gen_random_uuid()')),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('created_by', sa.UUID(), nullable=True),
        sa.Column('updated_by', sa.UUID(), nullable=True),
        sa.Column('account_id', sa.UUID(), nullable=False),
        sa.Column('workspace_id', sa.UUID(), nullable=False),
        sa.Column('workflow_definition_id', sa.UUID(), nullable=False),
        sa.Column('entity_id', sa.UUID(), nullable=False),
        sa.Column('entity_type', sa.String(100), nullable=False),
        sa.Column('status', sa.String(50), nullable=False, server_default='pending'),
        sa.Column('current_step', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('context', sa.JSON(), nullable=True),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('metadata', sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workflow_definition_id'], ['workflow_definitions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_workflow_runs_entity', 'workflow_runs', ['entity_id', 'entity_type'])
    op.create_index('ix_workflow_runs_status', 'workflow_runs', ['status'])
    
    # 10. Step Runs table
    op.create_table('step_runs',
        sa.Column('id', sa.UUID(), nullable=False, server_default=sa.text('gen_random_uuid()')),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('workflow_run_id', sa.UUID(), nullable=False),
        sa.Column('step_number', sa.Integer(), nullable=False),
        sa.Column('step_name', sa.String(255), nullable=False),
        sa.Column('step_type', sa.String(100), nullable=False),
        sa.Column('status', sa.String(50), nullable=False, server_default='pending'),
        sa.Column('actor_id', sa.UUID(), nullable=True),
        sa.Column('action', sa.String(100), nullable=True),
        sa.Column('comments', sa.Text(), nullable=True),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('metadata', sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(['workflow_run_id'], ['workflow_runs.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['actor_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_step_runs_workflow_step', 'step_runs', ['workflow_run_id', 'step_number'])
    
    # ======================
    # INSERT TEST DATA
    # ======================
    
    # Generate UUIDs for test data
    account_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    admin_id = str(uuid.uuid4())
    workspace_id = str(uuid.uuid4())
    admin_role_id = str(uuid.uuid4())
    user_role_id = str(uuid.uuid4())
    
    # Insert test account
    op.execute(f"""
        INSERT INTO accounts (id, name, slug, status, type, settings)
        VALUES (
            '{account_id}',
            'Example Corporation',
            'example-corp',
            'active',
            'enterprise',
            '{{"theme": "light", "timezone": "UTC"}}'::jsonb
        )
    """)
    
    # Insert test users
    op.execute(f"""
        INSERT INTO users (id, account_id, email, username, hashed_password, first_name, last_name, is_active, is_verified)
        VALUES 
        (
            '{user_id}',
            '{account_id}',
            'test@example.com',
            'testuser',
            '$2b$12$Ov6k5.zmCvG9K4JvJvGSLO0YnxWzkANQh4dNGMP9Mmy0PW/nyYpMm',
            'Test',
            'User',
            true,
            true
        ),
        (
            '{admin_id}',
            '{account_id}',
            'admin@example.com',
            'adminuser',
            '$2b$12$A9bT7U6EDPaFGzPnD.HvHO2Bh9qNYGiKg0UYhKb/f1A6YCKiOCRJa',
            'Admin',
            'User',
            true,
            true
        )
    """)
    
    # Insert default workspace
    op.execute(f"""
        INSERT INTO workspaces (id, account_id, name, slug, type, is_default, created_by)
        VALUES (
            '{workspace_id}',
            '{account_id}',
            'Default Workspace',
            'default',
            'default',
            true,
            '{user_id}'
        )
    """)
    
    # Insert system roles
    op.execute(f"""
        INSERT INTO roles (id, name, description, is_system, permissions)
        VALUES 
        (
            '{admin_role_id}',
            'Admin',
            'Full system access',
            true,
            '{{"*": ["*"]}}'::jsonb
        ),
        (
            '{user_role_id}',
            'User',
            'Standard user access',
            true,
            '{{"capex": ["read", "create", "update"], "aop": ["read"]}}'::jsonb
        )
    """)
    
    # Assign roles to users
    op.execute(f"""
        INSERT INTO user_roles (user_id, role_id, workspace_id)
        VALUES 
        ('{admin_id}', '{admin_role_id}', '{workspace_id}'),
        ('{user_id}', '{user_role_id}', '{workspace_id}')
    """)
    
    # Insert sample CapEx proposals
    op.execute(f"""
        INSERT INTO capex_proposals (
            account_id, proposal_no, name, description, category, department,
            budget_requested, status, created_by, justification
        )
        VALUES 
        (
            '{account_id}',
            'CAPEX-2025-001',
            'Data Center Infrastructure Upgrade',
            'Upgrade primary data center with new servers and networking equipment',
            'capex',
            'IT',
            2500000.00,
            'pending_approval',
            '{user_id}',
            'Critical for supporting business growth and ensuring system reliability'
        ),
        (
            '{account_id}',
            'CAPEX-2025-002',
            'Manufacturing Equipment Replacement',
            'Replace aging production line equipment',
            'capex',
            'Operations',
            1800000.00,
            'draft',
            '{user_id}',
            'Required to maintain production capacity and quality standards'
        )
    """)
    
    # Insert sample AOP project
    op.execute(f"""
        INSERT INTO aop_projects (
            account_id, code, name, description, fiscal_year,
            department, budget_allocated, status, created_by
        )
        VALUES (
            '{account_id}',
            'AOP-2025-IT-001',
            'Digital Transformation Initiative',
            'Company-wide digital transformation program',
            2025,
            'IT',
            5000000.00,
            'active',
            '{admin_id}'
        )
    """)
    
    print("✅ MVP staging schema created successfully with test data")


def downgrade() -> None:
    """Drop all MVP tables"""
    
    # Drop tables in reverse order (respecting foreign keys)
    op.drop_table('step_runs')
    op.drop_table('workflow_runs')
    op.drop_table('workflow_definitions')
    op.drop_table('aop_projects')
    op.drop_table('capex_proposals')
    op.drop_table('user_roles')
    op.drop_table('roles')
    op.drop_table('workspaces')
    op.drop_table('users')
    op.drop_table('accounts')
    
    # Drop enum types
    op.execute('DROP TYPE IF EXISTS proposalstatus CASCADE')
    op.execute('DROP TYPE IF EXISTS proposalcategory CASCADE')
    op.execute('DROP TYPE IF EXISTS projectstatus CASCADE')
    op.execute('DROP TYPE IF EXISTS projectpriority CASCADE')
    op.execute('DROP TYPE IF EXISTS workspacetype CASCADE')
    op.execute('DROP TYPE IF EXISTS accountstatus CASCADE')
    op.execute('DROP TYPE IF EXISTS accounttype CASCADE')