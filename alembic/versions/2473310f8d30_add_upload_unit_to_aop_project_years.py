"""add_upload_unit_to_aop_project_years

Revision ID: 2473310f8d30
Revises: 20448def0816
Create Date: 2025-10-30 10:15:04.105769

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '2473310f8d30'
down_revision: Union[str, None] = '20448def0816'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add upload_unit column to aop_project_years
    op.add_column('aop_project_years', 
        sa.Column('upload_unit', sa.String(length=10), nullable=False, server_default='L',
                  comment="Unit used during upload: L (Lakhs) or Cr (Crores)")
    )
    
    # Update comments on existing columns to clarify they store absolute values
    op.alter_column('aop_project_years', 'planned',
                    comment="Planned budget (absolute value in ₹, uploaded in Lakhs)")
    op.alter_column('aop_project_years', 'actuals_till_date',
                    comment="Actual spend (absolute value in ₹, uploaded in Lakhs)")
    op.alter_column('aop_project_years', 'estimate',
                    comment="Estimated remaining (absolute value in ₹, uploaded in Lakhs)")
    op.alter_column('aop_project_years', 'likely',
                    comment="Likely total (absolute value in ₹, uploaded in Lakhs)")
    op.alter_column('aop_project_years', 'approved',
                    comment="Approved amount (absolute value in ₹, uploaded in Lakhs)")


def downgrade() -> None:
    # Remove upload_unit column
    op.drop_column('aop_project_years', 'upload_unit')
    
    # Revert column comments (optional - can skip for downgrade)
    op.alter_column('aop_project_years', 'planned', comment="Planned budget")
    op.alter_column('aop_project_years', 'actuals_till_date', comment="Actual spend")
    op.alter_column('aop_project_years', 'estimate', comment="Estimated remaining")
    op.alter_column('aop_project_years', 'likely', comment="Likely total")
    op.alter_column('aop_project_years', 'approved', comment="Approved amount")
