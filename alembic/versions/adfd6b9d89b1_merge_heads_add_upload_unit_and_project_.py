"""merge heads: add_upload_unit and project_management_fields

Revision ID: adfd6b9d89b1
Revises: 2473310f8d30, 5a02321a33bb
Create Date: 2025-10-30 10:37:51.527780

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'adfd6b9d89b1'
down_revision: Union[str, None] = ('2473310f8d30', '5a02321a33bb')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
