"""Replace dept_id with department text field in AOPProject

Revision ID: 46d0670a2be3
Revises: 43eb179f598d
Create Date: 2025-08-08 04:57:41.722107

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '46d0670a2be3'
down_revision: Union[str, None] = '43eb179f598d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Drop the old index on dept_id
    op.drop_index('ix_aop_project_dept', table_name='aop_projects')
    
    # Drop the dept_id column
    op.drop_column('aop_projects', 'dept_id')
    
    # Add the new department column
    op.add_column('aop_projects', sa.Column('department', sa.String(length=255), nullable=False, server_default='Unknown'))
    
    # Remove the server default after adding the column
    op.alter_column('aop_projects', 'department', server_default=None)
    
    # Create a new index on department
    op.create_index('ix_aop_project_dept', 'aop_projects', ['department'], unique=False)


def downgrade() -> None:
    # Drop the index on department
    op.drop_index('ix_aop_project_dept', table_name='aop_projects')
    
    # Drop the department column
    op.drop_column('aop_projects', 'department')
    
    # Add back the dept_id column
    op.add_column('aop_projects', sa.Column('dept_id', sa.UUID(), nullable=False))
    
    # Create the index on dept_id
    op.create_index('ix_aop_project_dept', 'aop_projects', ['dept_id'], unique=False)