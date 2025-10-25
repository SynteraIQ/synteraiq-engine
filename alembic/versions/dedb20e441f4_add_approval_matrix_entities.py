"""add_approval_matrix_entities

Creates generic approval system with:
- ApprovalMatrix (condition-based routing)
- ApprovalChain (reusable approval sequences)
- ApprovalLevel (individual approvers)

Revision ID: dedb20e441f4
Revises: a5c9b20f3b10
Create Date: 2025-10-25 16:48:41.513883

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'dedb20e441f4'
down_revision: Union[str, None] = 'a5c9b20f3b10'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create approval_chains table
    op.create_table(
        'approval_chains',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('deleted_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('delete_reason', sa.String(500), nullable=True),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], name='fk_approval_chains_created_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name='fk_approval_chains_updated_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['deleted_by'], ['users.id'], name='fk_approval_chains_deleted_by', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('account_id', 'name', name='uq_approval_chain_name')
    )
    op.create_index('ix_approval_chain_active', 'approval_chains', ['is_active'])
    op.create_index(op.f('ix_approval_chains_account_id'), 'approval_chains', ['account_id'])
    
    # Create approval_levels table
    op.create_table(
        'approval_levels',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('chain_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('level_order', sa.Integer(), nullable=False),
        sa.Column('role_code', sa.String(50), nullable=False),
        sa.Column('role_title', sa.String(100), nullable=False),
        sa.Column('sla_hours', sa.Integer(), nullable=True),
        sa.Column('can_delegate', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('is_parallel', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('deleted_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('delete_reason', sa.String(500), nullable=True),
        sa.ForeignKeyConstraint(['chain_id'], ['approval_chains.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], name='fk_approval_levels_created_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name='fk_approval_levels_updated_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['deleted_by'], ['users.id'], name='fk_approval_levels_deleted_by', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('chain_id', 'level_order', name='uq_approval_level_order'),
        sa.UniqueConstraint('chain_id', 'role_code', name='uq_approval_level_role'),
        sa.CheckConstraint('level_order >= 1 AND level_order <= 20', name='ck_valid_level_order')
    )
    op.create_index('ix_approval_level_chain', 'approval_levels', ['chain_id'])
    op.create_index('ix_approval_level_order', 'approval_levels', ['chain_id', 'level_order'])
    
    # Create approval_matrices table
    op.create_table(
        'approval_matrices',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('workspace_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('playbook_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('conditions', postgresql.JSONB(), nullable=False),
        sa.Column('priority', sa.Integer(), nullable=False, server_default='50'),
        sa.Column('approval_chain_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('deleted_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('delete_reason', sa.String(500), nullable=True),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['playbook_id'], ['playbooks.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['approval_chain_id'], ['approval_chains.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], name='fk_approval_matrices_created_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name='fk_approval_matrices_updated_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['deleted_by'], ['users.id'], name='fk_approval_matrices_deleted_by', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_approval_matrix_priority', 'approval_matrices', ['priority'])
    op.create_index('ix_approval_matrix_active', 'approval_matrices', ['is_active'])
    op.create_index('ix_approval_matrix_workspace_active', 'approval_matrices', ['workspace_id', 'is_active'])
    op.create_index('ix_approval_matrix_conditions', 'approval_matrices', ['conditions'], postgresql_using='gin')
    op.create_index(op.f('ix_approval_matrices_account_id'), 'approval_matrices', ['account_id'])
    op.create_index(op.f('ix_approval_matrices_workspace_id'), 'approval_matrices', ['workspace_id'])
    op.create_index(op.f('ix_approval_matrices_playbook_id'), 'approval_matrices', ['playbook_id'])
    op.create_index(op.f('ix_approval_matrices_approval_chain_id'), 'approval_matrices', ['approval_chain_id'])


def downgrade() -> None:
    # Drop approval_matrices table
    op.drop_index(op.f('ix_approval_matrices_approval_chain_id'), table_name='approval_matrices')
    op.drop_index(op.f('ix_approval_matrices_playbook_id'), table_name='approval_matrices')
    op.drop_index(op.f('ix_approval_matrices_workspace_id'), table_name='approval_matrices')
    op.drop_index(op.f('ix_approval_matrices_account_id'), table_name='approval_matrices')
    op.drop_index('ix_approval_matrix_conditions', table_name='approval_matrices', postgresql_using='gin')
    op.drop_index('ix_approval_matrix_workspace_active', table_name='approval_matrices')
    op.drop_index('ix_approval_matrix_active', table_name='approval_matrices')
    op.drop_index('ix_approval_matrix_priority', table_name='approval_matrices')
    op.drop_table('approval_matrices')
    
    # Drop approval_levels table
    op.drop_index('ix_approval_level_order', table_name='approval_levels')
    op.drop_index('ix_approval_level_chain', table_name='approval_levels')
    op.drop_table('approval_levels')
    
    # Drop approval_chains table
    op.drop_index(op.f('ix_approval_chains_account_id'), table_name='approval_chains')
    op.drop_index('ix_approval_chain_active', table_name='approval_chains')
    op.drop_table('approval_chains')

