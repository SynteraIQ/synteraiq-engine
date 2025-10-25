"""add cross utilization entities

Revision ID: c9a4b5e3f2d1
Revises: f18ba5bdc6d1
Create Date: 2025-01-15 14:43:49.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'c9a4b5e3f2d1'
down_revision = 'f18ba5bdc6d1'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create business_roles table
    op.create_table(
        'business_roles',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('playbook_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('code', sa.String(length=50), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('category', sa.String(length=50), nullable=True),
        sa.Column('scope', sa.String(length=20), nullable=False, server_default='account'),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('deleted_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('delete_reason', sa.String(length=500), nullable=True),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name='fk_business_roles_account_id', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], name='fk_business_roles_created_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name='fk_business_roles_updated_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['deleted_by'], ['users.id'], name='fk_business_roles_deleted_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['playbook_id'], ['playbooks.id'], name='fk_business_roles_playbook_id', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )

    # Create indexes for business_roles
    op.create_index('uq_business_role_code', 'business_roles', ['account_id', 'code', 'playbook_id'], unique=True)
    op.create_index('ix_business_role_account_scope', 'business_roles', ['account_id', 'scope'])
    op.create_index('ix_business_role_playbook', 'business_roles', ['playbook_id'])
    op.create_index(op.f('ix_business_roles_account_id'), 'business_roles', ['account_id'])

    # Create role_maps table
    op.create_table(
        'role_maps',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('workspace_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('department_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('playbook_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('business_role_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('valid_from', sa.DateTime(timezone=True), nullable=True),
        sa.Column('valid_to', sa.DateTime(timezone=True), nullable=True),
        sa.Column('is_primary', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('notes', sa.String(length=500), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('deleted_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('delete_reason', sa.String(length=500), nullable=True),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name='fk_role_maps_account_id', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], name='fk_role_maps_created_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name='fk_role_maps_updated_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['deleted_by'], ['users.id'], name='fk_role_maps_deleted_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name='fk_role_maps_workspace_id', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id'], name='fk_role_maps_department_id', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['playbook_id'], ['playbooks.id'], name='fk_role_maps_playbook_id', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['business_role_id'], ['business_roles.id'], name='fk_role_maps_business_role_id', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_role_maps_user_id', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )

    # Create indexes for role_maps
    op.create_index(
        'uq_role_map_primary',
        'role_maps',
        ['account_id', 'business_role_id', 'workspace_id', 'department_id', 'playbook_id', 'is_primary'],
        unique=True,
        postgresql_where=sa.text('is_primary = true')
    )
    op.create_index(
        'ix_role_map_resolution',
        'role_maps',
        ['account_id', 'business_role_id', 'workspace_id', 'department_id', 'playbook_id', 'is_primary']
    )
    op.create_index('ix_role_map_user', 'role_maps', ['user_id'])
    op.create_index('ix_role_map_validity', 'role_maps', ['valid_from', 'valid_to'])
    op.create_index(op.f('ix_role_maps_account_id'), 'role_maps', ['account_id'])
    op.create_index(op.f('ix_role_maps_workspace_id'), 'role_maps', ['workspace_id'])
    op.create_index(op.f('ix_role_maps_department_id'), 'role_maps', ['department_id'])
    op.create_index(op.f('ix_role_maps_playbook_id'), 'role_maps', ['playbook_id'])
    op.create_index(op.f('ix_role_maps_business_role_id'), 'role_maps', ['business_role_id'])

    # Add polymorphic entity fields to budget_allocations
    op.add_column('budget_allocations', sa.Column('entity_type', sa.String(length=50), nullable=True))
    op.add_column('budget_allocations', sa.Column('entity_id', postgresql.UUID(as_uuid=True), nullable=True))

    # Create cross_utilization_requests table
    op.create_table(
        'cross_utilization_requests',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('workspace_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('playbook_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('triggering_entity_type', sa.String(length=50), nullable=False),
        sa.Column('triggering_entity_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('requesting_entity_type', sa.String(length=50), nullable=False),
        sa.Column('requesting_entity_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('type', sa.String(length=20), nullable=False),
        sa.Column('requested_amount', sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column('total_allocated', sa.Numeric(precision=20, scale=2), nullable=False, server_default='0.00'),
        sa.Column('justification', sa.Text(), nullable=True),
        sa.Column('status', sa.String(length=20), nullable=False, server_default='draft'),
        sa.Column('initiated_by', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['playbook_id'], ['playbooks.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['initiated_by'], ['users.id']),
        sa.PrimaryKeyConstraint('id')
    )

    # Create indexes for cross_utilization_requests
    op.create_index('ix_cross_util_request_trigger', 'cross_utilization_requests', ['triggering_entity_type', 'triggering_entity_id'])
    op.create_index('ix_cross_util_request_requester', 'cross_utilization_requests', ['requesting_entity_type', 'requesting_entity_id'])
    op.create_index('ix_cross_util_request_status', 'cross_utilization_requests', ['status'])
    op.create_index('ix_cross_util_request_playbook', 'cross_utilization_requests', ['playbook_id', 'status'])
    op.create_index(op.f('ix_cross_utilization_requests_account_id'), 'cross_utilization_requests', ['account_id'])
    op.create_index(op.f('ix_cross_utilization_requests_workspace_id'), 'cross_utilization_requests', ['workspace_id'])
    op.create_index(op.f('ix_cross_utilization_requests_playbook_id'), 'cross_utilization_requests', ['playbook_id'])

    # Create cross_utilization_allocations table
    op.create_table(
        'cross_utilization_allocations',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('request_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('donor_budget_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('allocated_amount', sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False, server_default='pending'),
        sa.Column('allocated_by', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('donor_name', sa.String(length=200), nullable=True),
        sa.Column('donor_code', sa.String(length=100), nullable=True),
        sa.Column('donor_available_budget', sa.Numeric(precision=20, scale=2), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['request_id'], ['cross_utilization_requests.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['donor_budget_id'], ['budget_allocations.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['allocated_by'], ['users.id']),
        sa.PrimaryKeyConstraint('id')
    )

    # Create indexes for cross_utilization_allocations
    op.create_index('ix_cross_util_alloc_request', 'cross_utilization_allocations', ['request_id', 'status'])
    op.create_index('ix_cross_util_alloc_donor', 'cross_utilization_allocations', ['donor_budget_id'])
    op.create_index('ix_cross_util_alloc_allocator', 'cross_utilization_allocations', ['allocated_by'])
    op.create_index(op.f('ix_cross_utilization_allocations_request_id'), 'cross_utilization_allocations', ['request_id'])


def downgrade() -> None:
    # Drop cross_utilization_allocations
    op.drop_index(op.f('ix_cross_utilization_allocations_request_id'), table_name='cross_utilization_allocations')
    op.drop_index('ix_cross_util_alloc_allocator', table_name='cross_utilization_allocations')
    op.drop_index('ix_cross_util_alloc_donor', table_name='cross_utilization_allocations')
    op.drop_index('ix_cross_util_alloc_request', table_name='cross_utilization_allocations')
    op.drop_table('cross_utilization_allocations')

    # Drop cross_utilization_requests
    op.drop_index(op.f('ix_cross_utilization_requests_playbook_id'), table_name='cross_utilization_requests')
    op.drop_index(op.f('ix_cross_utilization_requests_workspace_id'), table_name='cross_utilization_requests')
    op.drop_index(op.f('ix_cross_utilization_requests_account_id'), table_name='cross_utilization_requests')
    op.drop_index('ix_cross_util_request_playbook', table_name='cross_utilization_requests')
    op.drop_index('ix_cross_util_request_status', table_name='cross_utilization_requests')
    op.drop_index('ix_cross_util_request_requester', table_name='cross_utilization_requests')
    op.drop_index('ix_cross_util_request_trigger', table_name='cross_utilization_requests')
    op.drop_table('cross_utilization_requests')

    # Remove polymorphic entity fields from budget_allocations
    op.drop_column('budget_allocations', 'entity_id')
    op.drop_column('budget_allocations', 'entity_type')

    # Drop role_maps
    op.drop_index(op.f('ix_role_maps_business_role_id'), table_name='role_maps')
    op.drop_index(op.f('ix_role_maps_playbook_id'), table_name='role_maps')
    op.drop_index(op.f('ix_role_maps_department_id'), table_name='role_maps')
    op.drop_index(op.f('ix_role_maps_workspace_id'), table_name='role_maps')
    op.drop_index(op.f('ix_role_maps_account_id'), table_name='role_maps')
    op.drop_index('ix_role_map_validity', table_name='role_maps')
    op.drop_index('ix_role_map_user', table_name='role_maps')
    op.drop_index('ix_role_map_resolution', table_name='role_maps')
    op.drop_index('uq_role_map_primary', table_name='role_maps')
    op.drop_table('role_maps')

    # Drop business_roles
    op.drop_index(op.f('ix_business_roles_account_id'), table_name='business_roles')
    op.drop_index('ix_business_role_playbook', table_name='business_roles')
    op.drop_index('ix_business_role_account_scope', table_name='business_roles')
    op.drop_index('uq_business_role_code', table_name='business_roles')
    op.drop_table('business_roles')

