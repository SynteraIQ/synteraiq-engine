"""Rename CapEx proposal multi-currency fields for cleaner API

Revision ID: rename_capex_currency_fields
Revises: 
Create Date: 2025-08-07

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'rename_capex_currency_fields'
down_revision = '272a1ddf6e8d'  # Previous migration
branch_labels = None
depends_on = None


def upgrade() -> None:
    """
    Rename columns in capex_proposals table:
    - budget_requested_currency -> currency
    - budget_requested_in_currency -> budget_requested
    - budget_requested_in_base -> budget_base
    """
    
    # Rename budget_requested_currency to currency
    op.alter_column(
        'capex_proposals',
        'budget_requested_currency',
        new_column_name='currency',
        existing_type=sa.String(3),
        existing_nullable=False,
        existing_server_default='USD'
    )
    
    # Rename budget_requested_in_currency to budget_requested
    op.alter_column(
        'capex_proposals',
        'budget_requested_in_currency',
        new_column_name='budget_requested',
        existing_type=sa.DECIMAL(15, 2),
        existing_nullable=False
    )
    
    # Rename budget_requested_in_base to budget_base
    op.alter_column(
        'capex_proposals',
        'budget_requested_in_base',
        new_column_name='budget_base',
        existing_type=sa.DECIMAL(15, 2),
        existing_nullable=False
    )


def downgrade() -> None:
    """
    Revert column renames in capex_proposals table:
    - currency -> budget_requested_currency
    - budget_requested -> budget_requested_in_currency
    - budget_base -> budget_requested_in_base
    """
    
    # Revert currency to budget_requested_currency
    op.alter_column(
        'capex_proposals',
        'currency',
        new_column_name='budget_requested_currency',
        existing_type=sa.String(3),
        existing_nullable=False,
        existing_server_default='USD'
    )
    
    # Revert budget_requested to budget_requested_in_currency
    op.alter_column(
        'capex_proposals',
        'budget_requested',
        new_column_name='budget_requested_in_currency',
        existing_type=sa.DECIMAL(15, 2),
        existing_nullable=False
    )
    
    # Revert budget_base to budget_requested_in_base
    op.alter_column(
        'capex_proposals',
        'budget_base',
        new_column_name='budget_requested_in_base',
        existing_type=sa.DECIMAL(15, 2),
        existing_nullable=False
    )