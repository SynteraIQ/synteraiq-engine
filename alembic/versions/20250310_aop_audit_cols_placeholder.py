"""Placeholder for 20250310_aop_audit_cols (AOP columns merged into budget_audit)

Revision ID: 20250310_aop_audit_cols
Revises: 20250310_user_audit_cols
Create Date: 2025-03-10

No-op. Kept so DBs that have this revision in alembic_version can upgrade.
AOP project audit columns are added in 20250310_budget_audit.
"""
from typing import Sequence, Union

from alembic import op


revision: str = '20250310_aop_audit_cols'
down_revision: Union[str, None] = '20250310_user_audit_cols'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
