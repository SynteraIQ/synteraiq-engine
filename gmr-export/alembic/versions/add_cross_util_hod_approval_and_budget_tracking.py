"""add_cross_util_hod_approval_and_budget_tracking

Revision ID: add_cross_util_hod
Revises: 1a4d09008895
Create Date: 2024-10-29 10:00:00.000000

PR #1: Core Entity Updates for Cross-Utilization

Changes:
1. BudgetAllocation: Add 'reserved' field for budget tracking
2. CrossUtilizationRequest: Add initiator HOD approval fields
3. CrossUtilizationAllocation: Add donor HOD approval + versioning + dept tracking

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'add_cross_util_hod'
down_revision: Union[str, None] = '1a4d09008895'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    PR #1: Core Entity Updates

    Add fields for:
    - Budget reservation tracking
    - Initiator HOD approval
    - Donor HOD approval with role tracking
    - Allocation versioning
    """

    # ========== 1. BudgetAllocation Updates ==========
    print("1/4: Updating budget_allocations table...")

    # Add reserved field
    op.add_column(
        'budget_allocations',
        sa.Column(
            'reserved',
            sa.Numeric(precision=20, scale=2),
            nullable=False,
            server_default='0.00',
            comment='Amount reserved by pending proposals/cross-util requests'
        )
    )

    # Add AOP project link
    op.add_column(
        'budget_allocations',
        sa.Column(
            'aop_project_id',
            postgresql.UUID(as_uuid=True),
            nullable=True,
            comment='Link to AOP project if this budget comes from AOP'
        )
    )

    # Add foreign key for AOP project
    op.create_foreign_key(
        'fk_budget_allocations_aop_project',
        'budget_allocations',
        'aop_projects',
        ['aop_project_id'],
        ['id'],
        ondelete='SET NULL'
    )

    # Add comments to existing fields
    op.alter_column(
        'budget_allocations',
        'total_budget',
        existing_type=sa.Numeric(precision=20, scale=2),
        comment='Total budget allocated from AOP or other source',
        existing_nullable=False
    )

    op.alter_column(
        'budget_allocations',
        'allocated_amount',
        existing_type=sa.Numeric(precision=20, scale=2),
        comment='Amount confirmed allocated (approved proposals)',
        existing_nullable=False
    )

    print("  ✓ BudgetAllocation updated with 'reserved' field")

    # ========== 2. CrossUtilizationRequest Updates ==========
    print("2/4: Updating cross_utilization_requests table...")

    # Add total_reserved field
    op.add_column(
        'cross_utilization_requests',
        sa.Column(
            'total_reserved',
            sa.Numeric(precision=20, scale=2),
            nullable=False,
            server_default='0.00',
            comment='Amount reserved (pending donor HOD approval)'
        )
    )

    # Add initiator HOD approval fields
    op.add_column(
        'cross_utilization_requests',
        sa.Column(
            'approved_by_initiator_hod',
            postgresql.UUID(as_uuid=True),
            nullable=True,
            comment='User who approved the cross-util request (typically initiator HOD)'
        )
    )

    op.add_column(
        'cross_utilization_requests',
        sa.Column(
            'approved_by_initiator_hod_role',
            sa.String(50),
            nullable=True,
            comment='Business role of approver: HOD, ACTING_HOD, DELEGATED'
        )
    )

    op.add_column(
        'cross_utilization_requests',
        sa.Column(
            'approved_by_initiator_hod_at',
            sa.DateTime(),
            nullable=True,
            comment='When initiator HOD approved'
        )
    )

    op.add_column(
        'cross_utilization_requests',
        sa.Column(
            'initiator_hod_notes',
            sa.Text(),
            nullable=True,
            comment='Notes from initiator HOD'
        )
    )
    
    op.add_column(
        'cross_utilization_requests',
        sa.Column(
            'initiator_hod_context',
            postgresql.JSONB(),
            nullable=True,
            comment='Additional approval context (delegation, conditions, metadata)'
        )
    )

    # Add foreign key
    op.create_foreign_key(
        'fk_cross_util_requests_initiator_hod',
        'cross_utilization_requests',
        'users',
        ['approved_by_initiator_hod'],
        ['id'],
        ondelete='SET NULL'
    )

    # Add index
    op.create_index(
        'ix_cross_util_requests_initiator_hod',
        'cross_utilization_requests',
        ['approved_by_initiator_hod']
    )

    print("  ✓ CrossUtilizationRequest updated with initiator HOD fields")

    # ========== 3. CrossUtilizationAllocation Updates ==========
    print("3/4: Updating cross_utilization_allocations table...")

    # Add donor department ID (explicit)
    op.add_column(
        'cross_utilization_allocations',
        sa.Column(
            'donor_department_id',
            postgresql.UUID(as_uuid=True),
            nullable=True,  # Nullable initially for backfill
            comment='Department providing the budget (explicit for easy querying)'
        )
    )

    # Add donor project ID
    op.add_column(
        'cross_utilization_allocations',
        sa.Column(
            'donor_project_id',
            postgresql.UUID(as_uuid=True),
            nullable=True,
            comment='AOP Project providing the budget (if applicable)'
        )
    )

    # Add allocated_by_role
    op.add_column(
        'cross_utilization_allocations',
        sa.Column(
            'allocated_by_role',
            sa.String(50),
            nullable=False,
            server_default='spg',
            comment='Role of allocator: initiator, hod, spg'
        )
    )

    # Add versioning fields
    op.add_column(
        'cross_utilization_allocations',
        sa.Column(
            'version',
            sa.Integer(),
            nullable=False,
            server_default='1',
            comment='Version number (increments when allocation is modified)'
        )
    )

    op.add_column(
        'cross_utilization_allocations',
        sa.Column(
            'superseded_by',
            postgresql.UUID(as_uuid=True),
            nullable=True,
            comment='If this allocation was replaced, points to newer allocation'
        )
    )

    op.add_column(
        'cross_utilization_allocations',
        sa.Column(
            'is_current',
            sa.Boolean(),
            nullable=False,
            server_default='true',
            comment='True if this is the current active allocation (not superseded)'
        )
    )

    op.add_column(
        'cross_utilization_allocations',
        sa.Column(
            'modification_reason',
            sa.Text(),
            nullable=True,
            comment='Reason for creating/modifying this allocation'
        )
    )

    # Add donor HOD approval fields
    op.add_column(
        'cross_utilization_allocations',
        sa.Column(
            'approved_by_donor_hod',
            postgresql.UUID(as_uuid=True),
            nullable=True,
            comment='User who approved this transfer (typically donor department HOD)'
        )
    )

    op.add_column(
        'cross_utilization_allocations',
        sa.Column(
            'approved_by_donor_hod_role',
            sa.String(50),
            nullable=True,
            comment='Business role of approver: HOD, ACTING_HOD, DELEGATED'
        )
    )

    op.add_column(
        'cross_utilization_allocations',
        sa.Column(
            'approved_by_donor_hod_at',
            sa.DateTime(),
            nullable=True,
            comment='When donor HOD approved'
        )
    )

    op.add_column(
        'cross_utilization_allocations',
        sa.Column(
            'donor_hod_notes',
            sa.Text(),
            nullable=True,
            comment='Notes from donor HOD'
        )
    )
    
    op.add_column(
        'cross_utilization_allocations',
        sa.Column(
            'donor_hod_context',
            postgresql.JSONB(),
            nullable=True,
            comment='Additional approval context (delegation, conditions, IP address, etc.)'
        )
    )

    # Backfill donor_department_id from budget_allocations
    print("  → Backfilling donor_department_id from budget_allocations...")
    op.execute("""
        UPDATE cross_utilization_allocations cua
        SET donor_department_id = ba.department_id
        FROM budget_allocations ba
        WHERE cua.donor_budget_id = ba.id
          AND cua.donor_department_id IS NULL
    """)

    # Now make donor_department_id NOT NULL
    op.alter_column(
        'cross_utilization_allocations',
        'donor_department_id',
        nullable=False
    )

    # Add foreign keys
    op.create_foreign_key(
        'fk_cross_util_alloc_donor_dept',
        'cross_utilization_allocations',
        'departments',
        ['donor_department_id'],
        ['id'],
        ondelete='RESTRICT'
    )

    op.create_foreign_key(
        'fk_cross_util_alloc_donor_project',
        'cross_utilization_allocations',
        'aop_projects',
        ['donor_project_id'],
        ['id'],
        ondelete='SET NULL'
    )

    op.create_foreign_key(
        'fk_cross_util_alloc_superseded_by',
        'cross_utilization_allocations',
        'cross_utilization_allocations',
        ['superseded_by'],
        ['id'],
        ondelete='SET NULL'
    )

    op.create_foreign_key(
        'fk_cross_util_alloc_donor_hod',
        'cross_utilization_allocations',
        'users',
        ['approved_by_donor_hod'],
        ['id'],
        ondelete='SET NULL'
    )

    # Add indexes
    op.create_index(
        'ix_cross_util_alloc_donor_dept',
        'cross_utilization_allocations',
        ['donor_department_id']
    )

    op.create_index(
        'ix_cross_util_alloc_donor_project',
        'cross_utilization_allocations',
        ['donor_project_id']
    )

    op.create_index(
        'ix_cross_util_alloc_donor_hod',
        'cross_utilization_allocations',
        ['approved_by_donor_hod']
    )

    op.create_index(
        'ix_cross_util_alloc_current',
        'cross_utilization_allocations',
        ['request_id', 'is_current']
    )

    op.create_index(
        'ix_cross_util_alloc_version',
        'cross_utilization_allocations',
        ['request_id', 'version']
    )

    # Add check constraint for allocated_by_role
    op.create_check_constraint(
        'chk_allocated_by_role',
        'cross_utilization_allocations',
        "allocated_by_role IN ('initiator', 'hod', 'spg')"
    )

    print("  ✓ CrossUtilizationAllocation updated with donor HOD fields and versioning")

    # ========== 4. Summary ==========
    print("\n" + "="*60)
    print("✅ Migration Complete!")
    print("="*60)
    print("\nChanges Applied:")
    print("  1. budget_allocations:")
    print("     - reserved (Numeric)")
    print("     - aop_project_id (UUID FK)")
    print("  2. cross_utilization_requests:")
    print("     - total_reserved (Numeric)")
    print("     - approved_by_initiator_hod (UUID FK)")
    print("     - approved_by_initiator_hod_role (String)")
    print("     - approved_by_initiator_hod_at (DateTime)")
    print("     - initiator_hod_notes (Text)")
    print("     - initiator_hod_context (JSONB)")
    print("  3. cross_utilization_allocations:")
    print("     - donor_department_id (UUID FK)")
    print("     - donor_project_id (UUID FK)")
    print("     - allocated_by_role (String)")
    print("     - version (Integer)")
    print("     - superseded_by (UUID FK)")
    print("     - is_current (Boolean)")
    print("     - modification_reason (Text)")
    print("     - approved_by_donor_hod (UUID FK)")
    print("     - approved_by_donor_hod_role (String)")
    print("     - approved_by_donor_hod_at (DateTime)")
    print("     - donor_hod_notes (Text)")
    print("     - donor_hod_context (JSONB)")
    print("\nTotal new fields: 19")
    print("Total new indexes: 7")
    print("Total new foreign keys: 6")
    print("Total new constraints: 1")
    print("="*60)


def downgrade() -> None:
    """Rollback changes"""

    print("\n⚠️  Rolling back PR #1 changes...")

    # CrossUtilizationAllocation - drop in reverse order
    op.drop_constraint('chk_allocated_by_role', 'cross_utilization_allocations', type_='check')
    op.drop_index('ix_cross_util_alloc_version', 'cross_utilization_allocations')
    op.drop_index('ix_cross_util_alloc_current', 'cross_utilization_allocations')
    op.drop_index('ix_cross_util_alloc_donor_hod', 'cross_utilization_allocations')
    op.drop_index('ix_cross_util_alloc_donor_project', 'cross_utilization_allocations')
    op.drop_index('ix_cross_util_alloc_donor_dept', 'cross_utilization_allocations')

    op.drop_constraint('fk_cross_util_alloc_donor_hod', 'cross_utilization_allocations', type_='foreignkey')
    op.drop_constraint('fk_cross_util_alloc_superseded_by', 'cross_utilization_allocations', type_='foreignkey')
    op.drop_constraint('fk_cross_util_alloc_donor_project', 'cross_utilization_allocations', type_='foreignkey')
    op.drop_constraint('fk_cross_util_alloc_donor_dept', 'cross_utilization_allocations', type_='foreignkey')

    op.drop_column('cross_utilization_allocations', 'donor_hod_context')
    op.drop_column('cross_utilization_allocations', 'donor_hod_notes')
    op.drop_column('cross_utilization_allocations', 'approved_by_donor_hod_at')
    op.drop_column('cross_utilization_allocations', 'approved_by_donor_hod_role')
    op.drop_column('cross_utilization_allocations', 'approved_by_donor_hod')
    op.drop_column('cross_utilization_allocations', 'modification_reason')
    op.drop_column('cross_utilization_allocations', 'is_current')
    op.drop_column('cross_utilization_allocations', 'superseded_by')
    op.drop_column('cross_utilization_allocations', 'version')
    op.drop_column('cross_utilization_allocations', 'allocated_by_role')
    op.drop_column('cross_utilization_allocations', 'donor_project_id')
    op.drop_column('cross_utilization_allocations', 'donor_department_id')

    # CrossUtilizationRequest
    op.drop_index('ix_cross_util_requests_initiator_hod', 'cross_utilization_requests')
    op.drop_constraint('fk_cross_util_requests_initiator_hod', 'cross_utilization_requests', type_='foreignkey')
    
    op.drop_column('cross_utilization_requests', 'initiator_hod_context')
    op.drop_column('cross_utilization_requests', 'initiator_hod_notes')
    op.drop_column('cross_utilization_requests', 'approved_by_initiator_hod_at')
    op.drop_column('cross_utilization_requests', 'approved_by_initiator_hod_role')
    op.drop_column('cross_utilization_requests', 'approved_by_initiator_hod')
    op.drop_column('cross_utilization_requests', 'total_reserved')

    # BudgetAllocation
    op.drop_constraint('fk_budget_allocations_aop_project', 'budget_allocations', type_='foreignkey')
    op.drop_column('budget_allocations', 'aop_project_id')
    op.drop_column('budget_allocations', 'reserved')

    print("✓ Rollback complete")

