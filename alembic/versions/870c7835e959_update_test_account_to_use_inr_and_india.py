"""Update test account to use INR and India

Revision ID: 870c7835e959
Revises: a3b4c5d6e7f8
Create Date: 2025-08-11 18:54:23.472224

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '870c7835e959'
down_revision: Union[str, None] = 'a3b4c5d6e7f8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Update test account to use INR currency and India country"""
    conn = op.get_bind()
    
    # Update the Example Corporation account to use INR and India
    conn.execute(sa.text("""
        UPDATE accounts 
        SET country = 'IND',
            currency = 'INR',
            timezone = 'Asia/Kolkata',
            updated_at = NOW()
        WHERE slug = 'example-corp'
    """))
    
    print("✅ Updated Example Corporation account to use INR and India")


def downgrade() -> None:
    """Revert test account back to USD and USA"""
    conn = op.get_bind()
    
    # Revert the Example Corporation account back to USD and USA
    conn.execute(sa.text("""
        UPDATE accounts 
        SET country = 'USA',
            currency = 'USD',
            timezone = 'America/New_York',
            updated_at = NOW()
        WHERE slug = 'example-corp'
    """))
    
    print("✅ Reverted Example Corporation account to use USD and USA")
