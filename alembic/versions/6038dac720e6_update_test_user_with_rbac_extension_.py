"""Update test user with RBAC extension fields

Revision ID: 6038dac720e6
Revises: rbac_extensions
Create Date: 2025-09-03 12:55:00.000000

Update existing user role assignments with new RBAC extension fields.
This migration ensures test user has proper scope, assignment tracking, etc.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '6038dac720e6'
down_revision: Union[str, None] = 'rbac_extensions'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Update existing user roles with RBAC extension fields"""
    
    # Update all existing user_roles records to set default values for new fields
    op.execute("""
        UPDATE user_roles 
        SET 
            scope = 'account',
            assigned_by = NULL,
            assigned_at = COALESCE(created_at, now())
        WHERE 
            scope IS NULL 
            OR assigned_by IS NULL 
            OR assigned_at IS NULL
    """)


def downgrade() -> None:
    """Downgrade not needed as this only updates existing data with sensible defaults"""
    pass