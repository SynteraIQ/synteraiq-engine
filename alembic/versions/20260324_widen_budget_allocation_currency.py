"""Widen budget_allocations.currency from VARCHAR(3) to VARCHAR(10)

Revision ID: 20260324_ba_currency
Revises: 20250324_capex_status
Create Date: 2026-03-24

The currency column stores display unit codes like "LACS" (4 chars) and
"CRORES" (6 chars) in addition to ISO codes like "INR" (3 chars).
String(3) silently truncates these values.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260324_ba_currency"
down_revision: Union[str, None] = "20250324_capex_status"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "budget_allocations",
        "currency",
        existing_type=sa.String(3),
        type_=sa.String(10),
        existing_nullable=False,
        existing_server_default="INR",
    )


def downgrade() -> None:
    op.alter_column(
        "budget_allocations",
        "currency",
        existing_type=sa.String(10),
        type_=sa.String(3),
        existing_nullable=False,
        existing_server_default="INR",
    )
