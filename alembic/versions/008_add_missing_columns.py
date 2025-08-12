"""008_add_missing_columns - Add remaining entity columns

Revision ID: a3b4c5d6e7f8
Revises: 37d5984bed2a
Create Date: 2025-08-11 17:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'a3b4c5d6e7f8'
down_revision: Union[str, None] = '37d5984bed2a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Get connection to check existing columns
    conn = op.get_bind()
    
    # Check which workflow_definitions columns already exist
    result = conn.execute(sa.text("""
        SELECT column_name 
        FROM information_schema.columns 
        WHERE table_name = 'workflow_definitions'
    """))
    existing_cols = {row[0] for row in result}
    
    # Add missing columns to workflow_definitions
    if 'purpose' not in existing_cols:
        op.add_column('workflow_definitions', 
            sa.Column('purpose', sa.Text(), nullable=True))
    if 'schema_json' not in existing_cols:
        op.add_column('workflow_definitions', 
            sa.Column('schema_json', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")))
    if 'context_schema' not in existing_cols:
        op.add_column('workflow_definitions', 
            sa.Column('context_schema', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    if 'output_schema' not in existing_cols:
        op.add_column('workflow_definitions', 
            sa.Column('output_schema', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    if 'agents' not in existing_cols:
        op.add_column('workflow_definitions', 
            sa.Column('agents', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")))
    if 'config' not in existing_cols:
        op.add_column('workflow_definitions', 
            sa.Column('config', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")))
    if 'ui_config' not in existing_cols:
        op.add_column('workflow_definitions', 
            sa.Column('ui_config', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")))
    if 'rules_applied' not in existing_cols:
        op.add_column('workflow_definitions', 
            sa.Column('rules_applied', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    
    # Check step_runs columns
    result = conn.execute(sa.text("""
        SELECT column_name 
        FROM information_schema.columns 
        WHERE table_name = 'step_runs'
    """))
    step_runs_cols = {row[0] for row in result}
    
    # Add missing columns to step_runs
    if 'decisions' not in step_runs_cols:
        op.add_column('step_runs',
            sa.Column('decisions', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    if 'metadata' not in step_runs_cols:
        op.add_column('step_runs',
            sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")))
    
    # Remove old decision columns if they exist
    if 'decision' in step_runs_cols:
        op.drop_column('step_runs', 'decision')
    if 'decision_reason' in step_runs_cols:
        op.drop_column('step_runs', 'decision_reason')
    if 'decision_metadata' in step_runs_cols:
        op.drop_column('step_runs', 'decision_metadata')


def downgrade() -> None:
    # Re-add old decision columns
    op.add_column('step_runs',
        sa.Column('decision', sa.String(length=20), nullable=True))
    op.add_column('step_runs',
        sa.Column('decision_reason', sa.Text(), nullable=True))
    op.add_column('step_runs',
        sa.Column('decision_metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    
    # Remove new columns
    op.drop_column('step_runs', 'metadata')
    op.drop_column('step_runs', 'decisions')
    
    # Remove workflow_definitions columns
    op.drop_column('workflow_definitions', 'rules_applied')
    op.drop_column('workflow_definitions', 'ui_config')
    op.drop_column('workflow_definitions', 'config')
    op.drop_column('workflow_definitions', 'agents')
    op.drop_column('workflow_definitions', 'output_schema')
    op.drop_column('workflow_definitions', 'context_schema')
    op.drop_column('workflow_definitions', 'schema_json')
    op.drop_column('workflow_definitions', 'purpose')