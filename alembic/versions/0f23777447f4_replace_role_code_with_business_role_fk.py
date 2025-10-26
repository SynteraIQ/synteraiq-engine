"""replace_role_code_with_business_role_fk

Replace string-based role_code/role_title with FK to business_roles.

ARCHITECTURAL CHANGE:
- ApprovalLevel now references BusinessRole (FK)
- Approval chains use business roles, not platform roles
- Clear separation: Platform = RBAC, Business = Workflows

Revision ID: 0f23777447f4
Revises: dedb20e441f4
Create Date: 2025-10-26 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0f23777447f4'
down_revision: Union[str, None] = 'dedb20e441f4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Step 1: Add business_role_id column (nullable initially)
    op.add_column('approval_levels',
        sa.Column('business_role_id', postgresql.UUID(as_uuid=True), nullable=True)
    )

    # Step 2: Add FK constraint to business_roles
    op.create_foreign_key(
        'fk_approval_levels_business_role',
        'approval_levels',
        'business_roles',
        ['business_role_id'],
        ['id'],
        ondelete='RESTRICT'
    )

    # Step 3: Create index
    op.create_index(
        'ix_approval_level_business_role',
        'approval_levels',
        ['business_role_id']
    )

    # Step 4: Update unique constraint (chain_id, business_role_id instead of chain_id, role_code)
    op.drop_constraint('uq_approval_level_role', 'approval_levels', type_='unique')
    op.create_unique_constraint(
        'uq_approval_level_business_role',
        'approval_levels',
        ['chain_id', 'business_role_id']
    )

    # Step 5: Make business_role_id NOT NULL (after data migration if any)
    # NOTE: This assumes no existing data or data has been migrated
    op.alter_column('approval_levels', 'business_role_id',
        nullable=False
    )

    # Step 6: Drop old columns
    op.drop_column('approval_levels', 'role_code')
    op.drop_column('approval_levels', 'role_title')


def downgrade() -> None:
    # Add back old columns
    op.add_column('approval_levels',
        sa.Column('role_code', sa.String(50), nullable=True)
    )
    op.add_column('approval_levels',
        sa.Column('role_title', sa.String(100), nullable=True)
    )

    # Make them NOT NULL
    op.alter_column('approval_levels', 'role_code', nullable=False)
    op.alter_column('approval_levels', 'role_title', nullable=False)

    # Drop new constraint
    op.drop_constraint('uq_approval_level_business_role', 'approval_levels', type_='unique')

    # Recreate old constraint
    op.create_unique_constraint(
        'uq_approval_level_role',
        'approval_levels',
        ['chain_id', 'role_code']
    )

    # Drop index
    op.drop_index('ix_approval_level_business_role', 'approval_levels')

    # Drop FK
    op.drop_constraint('fk_approval_levels_business_role', 'approval_levels', type_='foreignkey')

    # Drop column
    op.drop_column('approval_levels', 'business_role_id')
