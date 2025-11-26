"""add_playbook_id_to_budget_allocations

Revision ID: 743072513cd0
Revises: 84c03463be62
Create Date: 2025-11-26 10:36:32.533684

Add playbook_id column to budget_allocations table.
This column was defined in the entity but missing from the database migration.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy import text


# revision identifiers, used by Alembic.
revision: str = '743072513cd0'
down_revision: Union[str, None] = '84c03463be62'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Check if column already exists (idempotent migration)
    conn = op.get_bind()
    result = conn.execute(text("""
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema='public' AND table_name='budget_allocations' AND column_name='playbook_id'
    """))

    column_exists = result.fetchone() is not None

    if not column_exists:
        # Add playbook_id column (nullable, matches entity definition)
        op.add_column(
            'budget_allocations',
            sa.Column(
                'playbook_id',
                postgresql.UUID(as_uuid=True),
                nullable=True,
                comment="Playbook ID for unbudgeted pools (required for entity_type='Playbook')"
            )
        )

        # Create foreign key constraint
        op.create_foreign_key(
            'fk_budget_allocations_playbook_id',
            'budget_allocations',
            'playbooks',
            ['playbook_id'],
            ['id'],
            ondelete='CASCADE'
        )

        # Create index for performance
        op.create_index(
            'ix_budget_allocations_playbook_id',
            'budget_allocations',
            ['playbook_id']
        )

        # Backfill playbook_id from aop_projects for existing budget allocations
        op.execute(text("""
            UPDATE budget_allocations ba
            SET playbook_id = ap.playbook_id
            FROM aop_projects ap
            WHERE ba.aop_project_id = ap.id
            AND ba.playbook_id IS NULL
            AND ap.playbook_id IS NOT NULL
        """))

        # Log successful addition
        print("Added playbook_id column to budget_allocations and backfilled from aop_projects")


def downgrade() -> None:
    # Drop index
    op.drop_index('ix_budget_allocations_playbook_id', table_name='budget_allocations')

    # Drop foreign key
    op.drop_constraint('fk_budget_allocations_playbook_id', 'budget_allocations', type_='foreignkey')

    # Drop column
    op.drop_column('budget_allocations', 'playbook_id')
