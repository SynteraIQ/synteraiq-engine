"""add_step_waiting_for_event_to_tracking_event_type

Revision ID: 5f32d884a907
Revises: 03f61f881f90
Create Date: 2025-10-21 15:16:58.903861

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5f32d884a907'
down_revision: Union[str, None] = '03f61f881f90'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add step_waiting_for_event to tracking_event_type enum"""
    # Check if the enum value already exists
    connection = op.get_bind()
    result = connection.execute(sa.text("""
        SELECT EXISTS (
            SELECT 1 
            FROM pg_enum 
            WHERE enumlabel = 'step_waiting_for_event'
            AND enumtypid = (
                SELECT oid FROM pg_type WHERE typname = 'tracking_event_type'
            )
        );
    """))
    enum_value_exists = result.scalar()
    
    # Only add if it doesn't exist
    if not enum_value_exists:
        op.execute("ALTER TYPE tracking_event_type ADD VALUE 'step_waiting_for_event'")


def downgrade() -> None:
    """
    Note: PostgreSQL does not support removing enum values directly.
    To downgrade, you would need to:
    1. Create a new enum type without the value
    2. Convert all columns to the new type
    3. Drop the old type
    4. Rename the new type
    
    This is complex and risky, so we leave it as no-op.
    """
    pass
