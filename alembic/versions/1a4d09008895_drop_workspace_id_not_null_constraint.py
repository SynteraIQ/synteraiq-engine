"""drop_workspace_id_not_null_constraint

Revision ID: 1a4d09008895
Revises: 96de0560e5a1
Create Date: 2025-10-28 13:06:28.944146

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1a4d09008895'
down_revision: Union[str, None] = '96de0560e5a1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Drop the CHECK constraint that prevents workspace_id from being nullable
    # Use try/except to handle case where constraint doesn't exist
    from sqlalchemy import inspect
    from sqlalchemy.engine import reflection

    conn = op.get_bind()
    inspector = inspect(conn)

    # Get all constraints on the table
    constraints = inspector.get_check_constraints('cross_utilization_requests')

    # Look for the constraint (it might have a different name or not exist)
    constraint_found = False
    for constraint in constraints:
        # Check if this is a workspace_id NOT NULL constraint
        if 'workspace_id' in str(constraint.get('sqltext', '')).lower() and 'not null' in str(constraint.get('sqltext', '')).lower():
            try:
                op.drop_constraint(constraint['name'], 'cross_utilization_requests', type_='check')
                constraint_found = True
                print(f"✓ Dropped constraint: {constraint['name']}")
                break
            except Exception as e:
                print(f"⚠️  Could not drop constraint {constraint['name']}: {e}")

    if not constraint_found:
        print("ℹ️  No workspace_id NOT NULL constraint found (already dropped or never existed)")

    # Now make workspace_id nullable (this is the important part)
    op.alter_column('cross_utilization_requests', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=True)


def downgrade() -> None:
    # Make workspace_id not nullable again
    op.alter_column('cross_utilization_requests', 'workspace_id',
                    existing_type=sa.UUID(),
                    nullable=False)

    # Re-add the CHECK constraint
    op.create_check_constraint('2200_18559_3_not_null', 'cross_utilization_requests',
                              'workspace_id IS NOT NULL')
