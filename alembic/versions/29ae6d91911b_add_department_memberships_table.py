"""Add department_memberships table

Revision ID: 29ae6d91911b
Revises: 4b7156cd6fc8
Create Date: 2025-09-20 04:00:02.025208

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '29ae6d91911b'
down_revision: Union[str, None] = '4b7156cd6fc8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create department_memberships table
    op.create_table('department_memberships',
        sa.Column('department_id', sa.UUID(), nullable=False),
        sa.Column('user_id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('joined_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.UUID(), nullable=True, comment='User ID who created this record (no FK constraint)'),
        sa.Column('updated_by', sa.UUID(), nullable=True, comment='User ID who updated this record (no FK constraint)'),
        sa.Column('role', sa.String(length=50), server_default=sa.text("'member'"), nullable=False, comment='Role within department (member, lead, coordinator)'),
        sa.Column('status', sa.String(length=32), server_default=sa.text("'active'"), nullable=False),
        sa.Column('attributes', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.CheckConstraint("role in ('member','lead','coordinator','viewer')", name='ck_dept_memberships_role_known'),
        sa.CheckConstraint("status in ('active','inactive','suspended')", name='ck_dept_memberships_status_known'),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('department_id', 'user_id'),
        comment='Maps users to departments for many-to-many relationship'
    )

    # Create indexes
    op.create_index('ix_dept_memberships_created_by', 'department_memberships', ['created_by'], unique=False)
    op.create_index('ix_dept_memberships_updated_by', 'department_memberships', ['updated_by'], unique=False)
    op.create_index('ix_dept_memberships_active', 'department_memberships', ['department_id', 'status'], unique=False)
    op.create_index('ix_dept_memberships_department_id', 'department_memberships', ['department_id'], unique=False)
    op.create_index('ix_dept_memberships_joined_at', 'department_memberships', ['joined_at'], unique=False)
    op.create_index('ix_dept_memberships_role', 'department_memberships', ['role'], unique=False)
    op.create_index('ix_dept_memberships_status', 'department_memberships', ['status'], unique=False)
    op.create_index('ix_dept_memberships_user_id', 'department_memberships', ['user_id'], unique=False)


def downgrade() -> None:
    # Drop indexes
    op.drop_index('ix_dept_memberships_user_id', table_name='department_memberships')
    op.drop_index('ix_dept_memberships_status', table_name='department_memberships')
    op.drop_index('ix_dept_memberships_role', table_name='department_memberships')
    op.drop_index('ix_dept_memberships_joined_at', table_name='department_memberships')
    op.drop_index('ix_dept_memberships_department_id', table_name='department_memberships')
    op.drop_index('ix_dept_memberships_active', table_name='department_memberships')
    op.drop_index('ix_dept_memberships_updated_by', table_name='department_memberships')
    op.drop_index('ix_dept_memberships_created_by', table_name='department_memberships')

    # Drop table
    op.drop_table('department_memberships')