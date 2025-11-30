"""add_selection_tracking_to_cross_util_requests

Revision ID: 20251129162811
Revises: 743072513cd0
Create Date: 2025-11-29 16:28:11.000000

Add selection tracking fields to cross_utilization_requests table:
- current_selections: Current project selections state (single source of truth)
- selection_history: Audit trail of selection changes
- selections_updated_by: Last user who updated selections
- selections_updated_at: Last update timestamp
- selections_version: Version number for selection changes

This enables CrossUtilizationRequest to be the single source of truth for
allocation selections across the workflow lifecycle.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '20251129162811'
down_revision: Union[str, None] = '743072513cd0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    Add selection tracking fields to cross_utilization_requests table.

    These fields enable:
    - Tracking current selections state (single source of truth)
    - Full audit trail of changes
    - Version control for selection updates
    - Tracking who updated and when
    """

    # Add current_selections column (JSONB)
    try:
        op.add_column(
            'cross_utilization_requests',
            sa.Column(
                'current_selections',
                postgresql.JSONB,
                nullable=True,
                comment="Current project selections state (updated by each step - single source of truth)"
            )
        )
    except Exception:
        pass  # Column already exists

    # Add selection_history column (JSONB)
    try:
        op.add_column(
            'cross_utilization_requests',
            sa.Column(
                'selection_history',
                postgresql.JSONB,
                nullable=True,
                comment="History of selection changes with timestamps, actors, and resolver types"
            )
        )
    except Exception:
        pass  # Column already exists

    # Add selections_updated_by column (UUID)
    try:
        op.add_column(
            'cross_utilization_requests',
            sa.Column(
                'selections_updated_by',
                sa.UUID(),
                nullable=True,
                comment="Last user who updated selections"
            )
        )
    except Exception:
        pass  # Column already exists

    # Create ForeignKey constraint for selections_updated_by
    try:
        op.create_foreign_key(
            'fk_cross_util_requests_selections_updated_by',
            'cross_utilization_requests',
            'users',
            ['selections_updated_by'],
            ['id'],
            ondelete='SET NULL'
        )
    except Exception:
        pass  # Constraint already exists

    # Create index for selections_updated_by
    try:
        op.create_index(
            'ix_cross_util_requests_selections_updated_by',
            'cross_utilization_requests',
            ['selections_updated_by'],
            unique=False
        )
    except Exception:
        pass  # Index already exists

    # Add selections_updated_at column (datetime)
    try:
        op.add_column(
            'cross_utilization_requests',
            sa.Column(
                'selections_updated_at',
                sa.TIMESTAMP(timezone=True),
                nullable=True,
                comment="Last update timestamp for selections"
            )
        )
    except Exception:
        pass  # Column already exists

    # Create index for selections_updated_at
    try:
        op.create_index(
            'ix_cross_util_requests_selections_updated_at',
            'cross_utilization_requests',
            ['selections_updated_at'],
            unique=False
        )
    except Exception:
        pass  # Index already exists

    # Add selections_version column (Integer)
    try:
        op.add_column(
            'cross_utilization_requests',
            sa.Column(
                'selections_version',
                sa.Integer(),
                nullable=False,
                server_default='1',
                comment="Version number for selection changes (increments on each update)"
            )
        )
    except Exception:
        pass  # Column already exists

    # Create index for selections_version
    try:
        op.create_index(
            'ix_cross_util_requests_selections_version',
            'cross_utilization_requests',
            ['selections_version'],
            unique=False
        )
    except Exception:
        pass  # Index already exists


def downgrade() -> None:
    """
    Remove selection tracking fields from cross_utilization_requests table.
    """

    # Drop indexes first
    try:
        op.drop_index('ix_cross_util_requests_selections_version', 'cross_utilization_requests')
    except Exception:
        pass

    try:
        op.drop_index('ix_cross_util_requests_selections_updated_at', 'cross_utilization_requests')
    except Exception:
        pass

    try:
        op.drop_index('ix_cross_util_requests_selections_updated_by', 'cross_utilization_requests')
    except Exception:
        pass

    # Drop foreign key constraint
    try:
        op.drop_constraint('fk_cross_util_requests_selections_updated_by', 'cross_utilization_requests', type_='foreignkey')
    except Exception:
        pass

    # Drop columns
    try:
        op.drop_column('cross_utilization_requests', 'selections_version')
    except Exception:
        pass

    try:
        op.drop_column('cross_utilization_requests', 'selections_updated_at')
    except Exception:
        pass

    try:
        op.drop_column('cross_utilization_requests', 'selections_updated_by')
    except Exception:
        pass

    try:
        op.drop_column('cross_utilization_requests', 'selection_history')
    except Exception:
        pass

    try:
        op.drop_column('cross_utilization_requests', 'current_selections')
    except Exception:
        pass
