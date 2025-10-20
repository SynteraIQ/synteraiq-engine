"""add_sequence_to_step_runs

Revision ID: d711fef86e5b
Revises: 2db704d588f7
Create Date: 2025-10-20 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd711fef86e5b'
down_revision: Union[str, None] = '2db704d588f7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add sequence column to step_runs table
    op.add_column('step_runs', sa.Column('sequence', sa.Integer(), nullable=False, server_default='0'))
    
    # Update existing records with sequence numbers based on created_at order
    op.execute("""
        UPDATE step_runs 
        SET sequence = subquery.row_number - 1
        FROM (
            SELECT id, ROW_NUMBER() OVER (PARTITION BY workflow_run_id ORDER BY created_at) as row_number
            FROM step_runs
        ) AS subquery
        WHERE step_runs.id = subquery.id
    """)


def downgrade() -> None:
    # Remove sequence column
    op.drop_column('step_runs', 'sequence')