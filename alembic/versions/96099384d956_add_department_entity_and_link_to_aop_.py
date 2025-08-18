"""Add Department entity and link to AOP projects

Revision ID: 96099384d956
Revises: 1cb7b4494928
Create Date: 2025-01-18 18:25:03.234000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '96099384d956'
down_revision: Union[str, None] = '1cb7b4494928'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create departments table
    op.create_table('departments',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('code', sa.String(length=50), nullable=False, comment='Unique department code (e.g., IT, FIN, OPS)'),
        sa.Column('name', sa.String(length=255), nullable=False, comment='Full department name'),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('parent_department_id', postgresql.UUID(as_uuid=True), nullable=True, comment='Parent department for hierarchical structure'),
        sa.Column('workspace_id', postgresql.UUID(as_uuid=True), nullable=True, comment='Associated workspace if department has one'),
        sa.Column('cost_center', sa.String(length=100), nullable=True, comment='Cost center code for accounting'),
        sa.Column('budget_owner_email', sa.String(length=255), nullable=True, comment='Primary budget owner email'),
        sa.Column('budget_approver_email', sa.String(length=255), nullable=True, comment='Budget approver email'),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('requires_approval', sa.Boolean(), nullable=False, server_default='true', comment='Whether dept requires approval workflow'),
        sa.Column('max_auto_approval_amount', sa.Integer(), nullable=True, comment='Max amount for auto-approval in base currency'),
        sa.Column('external_id', sa.String(length=100), nullable=True, comment='ID from external system (ERP, etc.)'),
        sa.Column('custom_metadata', sa.Text(), nullable=True, comment='JSON metadata for custom fields'),
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('deleted_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['parent_department_id'], ['departments.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['deleted_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('account_id', 'code', name='uq_department_code_per_account')
    )
    
    # Create indexes
    op.create_index('ix_department_account_name', 'departments', ['account_id', 'name'])
    op.create_index('ix_department_workspace', 'departments', ['workspace_id'])
    
    # Add department_id column to aop_projects table
    op.add_column('aop_projects', 
        sa.Column('department_id', postgresql.UUID(as_uuid=True), nullable=True, comment='Link to Department entity')
    )
    
    # Create foreign key constraint
    op.create_foreign_key(
        'fk_aop_projects_department',
        'aop_projects', 
        'departments',
        ['department_id'], 
        ['id'],
        ondelete='SET NULL'
    )
    
    # Create index on department_id
    op.create_index('ix_aop_projects_department', 'aop_projects', ['department_id'])
    
    # Migration script to create departments from existing AOP data
    # This will be executed after the schema changes
    op.execute("""
        -- Create departments from existing AOP projects
        INSERT INTO departments (id, code, name, account_id, is_active, requires_approval, created_at, updated_at)
        SELECT DISTINCT ON (ap.account_id, ap.department)
            gen_random_uuid() as id,
            UPPER(LEFT(ap.department, 50)) as code,
            ap.department as name,
            ap.account_id,
            true as is_active,
            true as requires_approval,
            NOW() as created_at,
            NOW() as updated_at
        FROM aop_projects ap
        WHERE ap.department IS NOT NULL 
        AND ap.deleted_at IS NULL
        AND NOT EXISTS (
            SELECT 1 FROM departments d 
            WHERE d.account_id = ap.account_id 
            AND d.code = UPPER(LEFT(ap.department, 50))
        );
        
        -- Update AOP projects to link to departments
        UPDATE aop_projects ap
        SET department_id = d.id
        FROM departments d
        WHERE ap.account_id = d.account_id
        AND UPPER(LEFT(ap.department, 50)) = d.code
        AND ap.deleted_at IS NULL;
    """)


def downgrade() -> None:
    # Remove foreign key and index
    op.drop_index('ix_aop_projects_department', table_name='aop_projects')
    op.drop_constraint('fk_aop_projects_department', 'aop_projects', type_='foreignkey')
    
    # Remove column from aop_projects
    op.drop_column('aop_projects', 'department_id')
    
    # Drop indexes
    op.drop_index('ix_department_workspace', table_name='departments')
    op.drop_index('ix_department_account_name', table_name='departments')
    
    # Drop departments table
    op.drop_table('departments')