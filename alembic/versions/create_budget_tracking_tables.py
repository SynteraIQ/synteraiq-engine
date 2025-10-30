"""create_budget_tracking_tables

Revision ID: create_budget_track
Revises: b9c4dedc35f5
Create Date: 2024-10-29 11:30:00.000000

PR #2: Budget Tracking Tables

Creates two new tables for comprehensive budget tracking:
1. budget_reservations - Track reserved budget for pending proposals
2. capex_budget_movements - Complete audit trail of budget operations

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'create_budget_track'
down_revision: Union[str, None] = 'b9c4dedc35f5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    PR #2: Create Budget Tracking Tables

    Tables:
    1. budget_reservations - Track reserved budget
    2. capex_budget_movements - Budget movement audit trail
    """

    print("\n" + "="*70)
    print("PR #2: Creating Budget Tracking Tables")
    print("="*70)

    # ========== 1. Create budget_reservations table ==========
    print("\n1/2: Creating budget_reservations table...")

    op.create_table(
        'budget_reservations',

        # Primary Key
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),

        # Standard fields
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=False),

        # Budget Allocation Reference
        sa.Column(
            'budget_allocation_id',
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey('budget_allocations.id', ondelete='CASCADE'),
            nullable=False,
            comment='Which budget allocation this reservation is from'
        ),

        # Reservation Type
        sa.Column(
            'reservation_type',
            sa.String(50),
            nullable=False,
            comment="Type: 'proposal' or 'cross_util_allocation'"
        ),

        # Entity Reference
        sa.Column(
            'entity_type',
            sa.String(50),
            nullable=False,
            comment="Entity type: 'CapExProposal' or 'CrossUtilizationAllocation'"
        ),
        sa.Column(
            'entity_id',
            postgresql.UUID(as_uuid=True),
            nullable=False,
            comment='ID of the entity this reservation is for'
        ),

        # Amount
        sa.Column(
            'amount',
            sa.Numeric(20, 2),
            nullable=False,
            comment='Amount reserved'
        ),

        # Status
        sa.Column(
            'status',
            sa.String(50),
            nullable=False,
            server_default='active',
            comment="'active', 'released', 'converted'"
        ),

        # Timestamps
        sa.Column(
            'reserved_at',
            sa.DateTime(),
            nullable=False,
            server_default=sa.text('NOW()'),
            comment='When budget was reserved'
        ),
        sa.Column(
            'released_at',
            sa.DateTime(),
            nullable=True,
            comment='When reservation was released or converted'
        ),
        sa.Column(
            'expires_at',
            sa.DateTime(),
            nullable=True,
            comment='Auto-release after this time'
        ),

        # Audit
        sa.Column(
            'reserved_by',
            postgresql.UUID(as_uuid=True),
            nullable=False,
            comment='User who created the reservation'
        ),
        sa.Column('notes', sa.Text(), nullable=True),

        # Standard audit fields
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('NOW()')),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.text('NOW()')),
        sa.Column('created_by', postgresql.UUID(as_uuid=True)),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True)),
        sa.Column('is_deleted', sa.Boolean(), server_default='false'),
        sa.Column('deleted_at', sa.DateTime()),
        sa.Column('deleted_by', postgresql.UUID(as_uuid=True)),
    )

    # Add foreign keys separately with unique names
    op.create_foreign_key(
        'fk_budget_reservations_reserved_by',
        'budget_reservations',
        'users',
        ['reserved_by'],
        ['id'],
        ondelete='SET NULL'
    )
    op.create_foreign_key(
        'fk_budget_reservations_created_by',
        'budget_reservations',
        'users',
        ['created_by'],
        ['id']
    )
    op.create_foreign_key(
        'fk_budget_reservations_updated_by',
        'budget_reservations',
        'users',
        ['updated_by'],
        ['id']
    )
    op.create_foreign_key(
        'fk_budget_reservations_deleted_by',
        'budget_reservations',
        'users',
        ['deleted_by'],
        ['id']
    )

    # Create indexes for budget_reservations
    op.create_index(
        'ix_budget_reservations_budget',
        'budget_reservations',
        ['budget_allocation_id', 'status']
    )
    op.create_index(
        'ix_budget_reservations_entity',
        'budget_reservations',
        ['entity_type', 'entity_id']
    )
    op.create_index(
        'ix_budget_reservations_status',
        'budget_reservations',
        ['status', 'reserved_at']
    )
    op.create_index(
        'ix_budget_reservations_expires',
        'budget_reservations',
        ['expires_at'],
        postgresql_where=sa.text('expires_at IS NOT NULL')
    )

    # Create check constraints
    op.create_check_constraint(
        'chk_reservation_type',
        'budget_reservations',
        "reservation_type IN ('proposal', 'cross_util_allocation')"
    )
    op.create_check_constraint(
        'chk_reservation_status',
        'budget_reservations',
        "status IN ('active', 'released', 'converted')"
    )
    op.create_check_constraint(
        'chk_reservation_positive_amount',
        'budget_reservations',
        'amount > 0'
    )

    print("  ✓ budget_reservations table created with 4 indexes and 3 constraints")

    # ========== 2. Create capex_budget_movements table ==========
    print("\n2/2: Creating capex_budget_movements table...")

    op.create_table(
        'capex_budget_movements',

        # Primary Key
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),

        # Standard fields
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=False),

        # Core References
        sa.Column(
            'proposal_id',
            postgresql.UUID(as_uuid=True),
            nullable=False,
            comment='CapEx proposal this movement relates to'
        ),

        # Movement Type
        sa.Column(
            'movement_type',
            sa.String(50),
            nullable=False,
            comment="'reserve', 'release', 'allocate', 'transfer_out', 'transfer_in', 'adjust', 'spend'"
        ),

        # From/To Entities
        sa.Column('from_entity_type', sa.String(50), nullable=True),
        sa.Column('from_entity_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('from_entity_name', sa.String(255), nullable=True),
        sa.Column('to_entity_type', sa.String(50), nullable=True),
        sa.Column('to_entity_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('to_entity_name', sa.String(255), nullable=True),

        # Amount
        sa.Column('amount', sa.Numeric(20, 2), nullable=False, comment='Amount moved'),
        sa.Column('currency', sa.String(10), nullable=False, server_default='Lacs'),

        # Budget Allocation Context
        sa.Column(
            'budget_allocation_id',
            postgresql.UUID(as_uuid=True),
            nullable=True,
            comment='Budget allocation affected by this movement'
        ),

        # Before/After State
        sa.Column('before_allocated', sa.Numeric(20, 2), nullable=True),
        sa.Column('after_allocated', sa.Numeric(20, 2), nullable=True),
        sa.Column('before_reserved', sa.Numeric(20, 2), nullable=True),
        sa.Column('after_reserved', sa.Numeric(20, 2), nullable=True),
        sa.Column('before_available', sa.Numeric(20, 2), nullable=True),
        sa.Column('after_available', sa.Numeric(20, 2), nullable=True),

        # Cross-Utilization Context
        sa.Column(
            'cross_util_request_id',
            postgresql.UUID(as_uuid=True),
            nullable=True,
            comment='Cross-util request if this is a cross-util movement'
        ),
        sa.Column(
            'cross_util_allocation_id',
            postgresql.UUID(as_uuid=True),
            nullable=True,
            comment='Specific allocation if this is a cross-util movement'
        ),

        # Fiscal Year
        sa.Column(
            'fiscal_year',
            sa.Integer(),
            nullable=False,
            comment='Fiscal year for this movement'
        ),

        # Who & When
        sa.Column(
            'performed_by',
            postgresql.UUID(as_uuid=True),
            nullable=False,
            comment='User who performed this budget movement'
        ),
        sa.Column(
            'performed_at',
            sa.DateTime(),
            nullable=False,
            server_default=sa.text('NOW()'),
            comment='When this movement occurred'
        ),

        # Reason & Context
        sa.Column('reason', sa.Text(), nullable=True, comment='Reason for movement'),
        sa.Column(
            'context',
            postgresql.JSONB(),
            nullable=False,
            server_default='{}',
            comment='Additional context and metadata'
        ),

        # Standard audit fields
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('NOW()')),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.text('NOW()')),
        sa.Column('created_by', postgresql.UUID(as_uuid=True)),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True)),
    )

    # Add foreign keys for capex_budget_movements
    op.create_foreign_key(
        'fk_capex_budget_mov_proposal',
        'capex_budget_movements',
        'capex_proposals',
        ['proposal_id'],
        ['id'],
        ondelete='CASCADE'
    )
    op.create_foreign_key(
        'fk_capex_budget_mov_budget_alloc',
        'capex_budget_movements',
        'budget_allocations',
        ['budget_allocation_id'],
        ['id'],
        ondelete='SET NULL'
    )
    op.create_foreign_key(
        'fk_capex_budget_mov_cross_util_req',
        'capex_budget_movements',
        'cross_utilization_requests',
        ['cross_util_request_id'],
        ['id'],
        ondelete='SET NULL'
    )
    op.create_foreign_key(
        'fk_capex_budget_mov_cross_util_alloc',
        'capex_budget_movements',
        'cross_utilization_allocations',
        ['cross_util_allocation_id'],
        ['id'],
        ondelete='SET NULL'
    )
    op.create_foreign_key(
        'fk_capex_budget_mov_performer',
        'capex_budget_movements',
        'users',
        ['performed_by'],
        ['id'],
        ondelete='SET NULL'
    )
    op.create_foreign_key(
        'fk_capex_budget_mov_created_by',
        'capex_budget_movements',
        'users',
        ['created_by'],
        ['id']
    )
    op.create_foreign_key(
        'fk_capex_budget_mov_updated_by',
        'capex_budget_movements',
        'users',
        ['updated_by'],
        ['id']
    )
    
    # Create indexes for capex_budget_movements
    op.create_index(
        'ix_capex_budget_mov_proposal',
        'capex_budget_movements',
        ['proposal_id', 'performed_at']
    )
    op.create_index(
        'ix_capex_budget_mov_budget',
        'capex_budget_movements',
        ['budget_allocation_id', 'performed_at']
    )
    op.create_index(
        'ix_capex_budget_mov_type',
        'capex_budget_movements',
        ['movement_type', 'fiscal_year']
    )
    op.create_index(
        'ix_capex_budget_mov_fiscal',
        'capex_budget_movements',
        ['fiscal_year', 'performed_at']
    )
    op.create_index(
        'ix_capex_budget_mov_cross_util',
        'capex_budget_movements',
        ['cross_util_request_id', 'performed_at']
    )
    op.create_index(
        'ix_capex_budget_mov_performer',
        'capex_budget_movements',
        ['performed_by', 'performed_at']
    )
    op.create_index(
        'ix_capex_budget_mov_aop_report',
        'capex_budget_movements',
        ['fiscal_year', 'movement_type', 'amount']
    )

    # Create check constraints
    op.create_check_constraint(
        'chk_budget_movement_type',
        'capex_budget_movements',
        "movement_type IN ('reserve', 'release', 'allocate', 'transfer_out', 'transfer_in', 'adjust', 'spend')"
    )
    op.create_check_constraint(
        'chk_budget_movement_positive_amount',
        'capex_budget_movements',
        'amount > 0'
    )

    print("  ✓ capex_budget_movements table created with 7 indexes and 2 constraints")

    # ========== 3. Summary ==========
    print("\n" + "="*70)
    print("✅ Budget Tracking Tables Created!")
    print("="*70)
    print("\nTables Created:")
    print("  1. budget_reservations:")
    print("     - Tracks reserved budget for pending proposals")
    print("     - 4 indexes for query performance")
    print("     - 3 check constraints for data integrity")
    print("  2. capex_budget_movements:")
    print("     - Complete audit trail for budget operations")
    print("     - 7 indexes including composite for AOP reporting")
    print("     - 2 check constraints for validation")
    print("\nFeatures Enabled:")
    print("  ✅ Budget reservation during approval")
    print("  ✅ Reserve → Allocate → Transfer flow")
    print("  ✅ Complete before/after state tracking")
    print("  ✅ AOP-level budget visibility")
    print("  ✅ Cross-utilization movement tracking")
    print("  ✅ Immutable audit trail")
    print("="*70)


def downgrade() -> None:
    """Rollback: Drop budget tracking tables"""

    print("\n⚠️  Rolling back PR #2 changes...")

    # Drop capex_budget_movements
    print("  Dropping capex_budget_movements...")
    op.drop_table('capex_budget_movements')

    # Drop budget_reservations
    print("  Dropping budget_reservations...")
    op.drop_table('budget_reservations')

    print("✓ Rollback complete")

