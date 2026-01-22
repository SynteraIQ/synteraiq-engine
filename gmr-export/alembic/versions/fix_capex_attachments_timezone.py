"""fix_capex_attachments_timezone

Revision ID: fix_capex_attachments_timezone
Revises: 7a440e1d5d10
Create Date: 2025-08-28 17:30:00.000000

Fix timezone issue in capex_attachments table by updating uploaded_at column to use timezone-aware datetime.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'fix_capex_attachments_timezone'
down_revision: Union[str, None] = '7a440e1d5d10'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Fix timezone issue in capex_attachments table"""
    
    # Update uploaded_at column to use timezone-aware datetime
    # First, create a new column with timezone support
    op.add_column('capex_attachments', sa.Column('uploaded_at_new', sa.DateTime(timezone=True), nullable=True))
    
    # Copy data from old column to new column (converting to UTC if needed)
    op.execute("""
        UPDATE capex_attachments 
        SET uploaded_at_new = uploaded_at AT TIME ZONE 'UTC'
        WHERE uploaded_at IS NOT NULL
    """)
    
    # Drop the old column
    op.drop_column('capex_attachments', 'uploaded_at')
    
    # Rename the new column to the original name
    op.alter_column('capex_attachments', 'uploaded_at_new', new_column_name='uploaded_at')
    
    # Make the column not nullable and add default
    op.alter_column('capex_attachments', 'uploaded_at', nullable=False, 
                    server_default=sa.text("now()"))


def downgrade() -> None:
    """Revert timezone fix in capex_attachments table"""
    
    # Add old column type
    op.add_column('capex_attachments', sa.Column('uploaded_at_old', sa.DateTime(), nullable=True))
    
    # Copy data back (removing timezone info)
    op.execute("""
        UPDATE capex_attachments 
        SET uploaded_at_old = uploaded_at
        WHERE uploaded_at IS NOT NULL
    """)
    
    # Drop the new column
    op.drop_column('capex_attachments', 'uploaded_at')
    
    # Rename the old column back
    op.alter_column('capex_attachments', 'uploaded_at_old', new_column_name='uploaded_at')
    
    # Make the column not nullable and add default
    op.alter_column('capex_attachments', 'uploaded_at', nullable=False, 
                    server_default=sa.text("now()"))
