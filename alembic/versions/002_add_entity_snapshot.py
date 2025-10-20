"""Add entity snapshot and SLA tracking to workflow_runs

Revision ID: 002_entity_snapshot
Revises: 001_domain_classification
Create Date: 2025-10-20 00:00:00.000000

This migration adds audit trail and SLA tracking to workflow_runs table:
- entity_snapshot: Immutable snapshot of entity at workflow start
- sla_deadline: SLA deadline for workflow completion
- sla_status: SLA tracking status (on_track, at_risk, breached)
- run_number: Human-readable workflow run number (WF-2025-001234)
- progress_percentage: Workflow completion progress (0-100)

This is Step 1.2 of the enterprise architecture migration.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '002_entity_snapshot'
down_revision = '001_domain_classification'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """
    Add entity snapshot and SLA tracking columns to workflow_runs.
    This enables complete audit trail and SLA monitoring.
    
    Note: Some columns may already exist from previous migrations.
    We check and only add missing columns.
    """
    
    # Get connection to check existing columns
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    existing_columns = {col['name'] for col in inspector.get_columns('workflow_runs')}
    
    # Add entity_snapshot column for immutable audit trail (if not exists)
    if 'entity_snapshot' not in existing_columns:
        op.add_column('workflow_runs', 
            sa.Column('entity_snapshot', postgresql.JSONB, nullable=False, server_default='{}')
        )
    
    # Add SLA tracking columns (if not exist)
    if 'sla_deadline' not in existing_columns:
        op.add_column('workflow_runs',
            sa.Column('sla_deadline', sa.TIMESTAMP(timezone=True), nullable=True)
        )
    
    if 'sla_status' not in existing_columns:
        op.add_column('workflow_runs',
            sa.Column('sla_status', sa.String(20), nullable=True)
        )
    
    # Add human-readable run number (if not exists)
    # Note: This column likely already exists in your schema
    run_number_exists = 'run_number' in existing_columns
    if not run_number_exists:
        op.add_column('workflow_runs',
            sa.Column('run_number', sa.String(50), nullable=True)
        )
    
    # Add progress tracking (if not exists)
    if 'progress_percentage' not in existing_columns:
        op.add_column('workflow_runs',
            sa.Column('progress_percentage', sa.Integer(), nullable=False, server_default='0')
        )
    
    # Add check constraint for progress_percentage (if column was added)
    if 'progress_percentage' not in existing_columns:
        op.create_check_constraint(
            'workflow_runs_progress_percentage_check',
            'workflow_runs',
            'progress_percentage >= 0 AND progress_percentage <= 100'
        )
    
    # Backfill entity_snapshot from context for existing runs (if column was added)
    if 'entity_snapshot' not in existing_columns:
        op.execute("""
            UPDATE workflow_runs
            SET entity_snapshot = COALESCE(context, '{}'::jsonb)
            WHERE entity_snapshot = '{}'::jsonb;
        """)
    
    # Generate run numbers for existing workflow runs (if column was added and needs backfill)
    # Format: WF-YYYY-NNNNNN (e.g., WF-2025-000001)
    if not run_number_exists:
        op.execute("""
            WITH numbered_runs AS (
                SELECT 
                    id,
                    'WF-' || 
                    EXTRACT(YEAR FROM COALESCE(created_at, NOW()))::TEXT || 
                    '-' || 
                    LPAD(
                        ROW_NUMBER() OVER (
                            PARTITION BY workspace_id, EXTRACT(YEAR FROM COALESCE(created_at, NOW()))
                            ORDER BY created_at
                        )::TEXT, 
                        6, 
                        '0'
                    ) as generated_run_number
                FROM workflow_runs
                WHERE run_number IS NULL
            )
            UPDATE workflow_runs
            SET run_number = numbered_runs.generated_run_number
            FROM numbered_runs
            WHERE workflow_runs.id = numbered_runs.id;
        """)
        
        # Make run_number NOT NULL after backfill
        op.alter_column('workflow_runs', 'run_number', nullable=False)
        
        # Add unique constraint on run_number per workspace
        try:
            op.create_unique_constraint(
                'workflow_runs_run_number_workspace_unique',
                'workflow_runs',
                ['workspace_id', 'run_number']
            )
        except:
            # Constraint may already exist
            pass
    
    # Create index for SLA monitoring (only for active workflows)
    op.create_index(
        'idx_workflow_runs_sla_monitoring',
        'workflow_runs',
        ['sla_status', 'sla_deadline'],
        postgresql_where=sa.text("status IN ('running', 'paused')")
    )
    
    # Add comments for documentation
    op.execute("""
        COMMENT ON COLUMN workflow_runs.entity_snapshot IS 
            'Immutable snapshot of entity at workflow start time - used for audit trail and historical reference';
    """)
    
    op.execute("""
        COMMENT ON COLUMN workflow_runs.sla_deadline IS 
            'Deadline for workflow completion based on SLA configuration';
    """)
    
    op.execute("""
        COMMENT ON COLUMN workflow_runs.sla_status IS 
            'SLA status: on_track (within SLA), at_risk (approaching deadline), breached (past deadline)';
    """)
    
    op.execute("""
        COMMENT ON COLUMN workflow_runs.run_number IS 
            'Human-readable workflow run number format: WF-YYYY-NNNNNN (e.g., WF-2025-000001)';
    """)
    
    op.execute("""
        COMMENT ON COLUMN workflow_runs.progress_percentage IS 
            'Workflow completion progress: 0 (not started) to 100 (completed)';
    """)


def downgrade() -> None:
    """
    Rollback: Remove entity snapshot and SLA tracking columns.
    This will restore the database to Step 1.1 state.
    """
    
    # Drop index
    op.drop_index('idx_workflow_runs_sla_monitoring', table_name='workflow_runs')
    
    # Drop unique constraint
    op.drop_constraint('workflow_runs_run_number_workspace_unique', 'workflow_runs', type_='unique')
    
    # Drop check constraint
    op.drop_constraint('workflow_runs_progress_percentage_check', 'workflow_runs', type_='check')
    
    # Drop columns
    op.drop_column('workflow_runs', 'progress_percentage')
    op.drop_column('workflow_runs', 'run_number')
    op.drop_column('workflow_runs', 'sla_status')
    op.drop_column('workflow_runs', 'sla_deadline')
    op.drop_column('workflow_runs', 'entity_snapshot')

