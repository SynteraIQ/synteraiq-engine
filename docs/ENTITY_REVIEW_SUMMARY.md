# CapEx Entity Review - Summary & Action Plan

**Date:** October 29, 2024  
**Status:** Ready for Review  
**Purpose:** Complete entity review with specific change recommendations

---

## 🎯 Executive Summary

**Total Entities Reviewed:** 11  
**Changes Needed:** 6 entities  
**New Entities Required:** 3  
**Estimated Effort:** 2-3 PRs, ~6-8 hours total

---

## 📊 Entity Status Overview

| Entity | Status | Changes | Priority |
|--------|--------|---------|----------|
| CapExProposal | ✅ Good | Minor (add relationship) | Low |
| AOPProject | ✅ Good | None needed | - |
| AOPProjectYear | ✅ Good | None needed | - |
| BudgetAllocation | ⚠️ Needs Update | Add `reserved` field | **HIGH** |
| CrossUtilizationRequest | ⚠️ Needs Update | Add initiator HOD fields | **HIGH** |
| CrossUtilizationAllocation | ⚠️ Needs Update | Add donor HOD fields | **HIGH** |
| ApprovalMatrix | ✅ Good | None (separate entity) | - |
| ApprovalMatrixLevel | ⚠️ Needs Update | Add cross-util fields | **MEDIUM** |
| CapExAttachment | ✅ Good | None needed | - |
| CapExApprovalHistory | ✅ Good | None needed | - |
| AOPUploadHistory | ✅ Good | None needed | - |
| **BudgetReservation** | ❌ Missing | **Create new** | **HIGH** |
| **BudgetTransaction** | ❌ Missing | **Create new** | **HIGH** |
| **WorkflowDefinition** | ❌ Missing | Create new | MEDIUM |

---

## 🔍 Detailed Entity Reviews

---

### 1. CapExProposal ✅

**Status:** Mostly Complete  
**File:** `core_platform/entities/finance/capex/capex_proposal.py`

#### Current State:
- ✅ Has `cross_util_type` field
- ✅ Has `cross_util_initiator_selections` for internal
- ✅ Has `workflow_definition_id` for dry run
- ✅ All basic fields present

#### Recommended Changes:
```python
# Add relationship (viewonly, no database change)
cross_util_request = relationship(
    "CrossUtilizationRequest",
    foreign_keys="CrossUtilizationRequest.triggering_entity_id",
    primaryjoin="and_(CapExProposal.id==CrossUtilizationRequest.triggering_entity_id, "
                "CrossUtilizationRequest.triggering_entity_type=='CapExProposal')",
    uselist=False,
    viewonly=True
)

# Add computed property
@property
def needs_cross_util(self) -> bool:
    return self.cross_util_type in ['internal', 'external']
```

#### Migration: **NONE** (code changes only)

---

### 2. BudgetAllocation ⚠️

**Status:** Missing Critical Field  
**File:** `core_platform/entities/finance/budget_allocation.py`

#### Current State:
```python
total_budget: Decimal  # Total budget
allocated_amount: Decimal  # Used by approved proposals
committed_amount: Decimal  # Committed
spent_amount: Decimal  # Actually spent

@property
def available_budget(self) -> Decimal:
    return self.total_budget - self.allocated_amount  # ❌ WRONG!
```

#### Problem:
**Formula is WRONG!** It doesn't account for reserved budget (pending proposals).

#### Recommended Changes:
```python
class BudgetAllocation(BaseEntity, StandardEntityMixin):
    # ... existing fields ...
    
    # NEW: Track reserved budget
    reserved: Mapped[Decimal] = mapped_column(
        Numeric(20, 2),
        default=Decimal("0.00"),
        nullable=False,
        comment="Amount reserved by pending proposals/cross-util"
    )
    
    # Fix computed property
    @property
    def available_budget(self) -> Decimal:
        """Available = Total - Allocated - Reserved"""
        return self.total_budget - self.allocated_amount - self.reserved
```

#### Migration:
```sql
ALTER TABLE budget_allocations 
ADD COLUMN reserved NUMERIC(20,2) DEFAULT 0.00 NOT NULL;

-- Add comment
COMMENT ON COLUMN budget_allocations.reserved IS 
  'Amount reserved by pending proposals/cross-util';

-- Update existing records (set to 0)
UPDATE budget_allocations SET reserved = 0.00 WHERE reserved IS NULL;
```

#### PR: **#1 - Critical Budget Fix**

---

### 3. CrossUtilizationRequest ⚠️

**Status:** Missing Initiator HOD Approval Fields  
**File:** `core_platform/entities/finance/cross_utilization_request.py`

#### Current State:
- ✅ Has all basic fields
- ✅ Has polymorphic design
- ❌ Missing initiator HOD approval tracking
- ❌ Missing `total_reserved` field

#### Recommended Changes:
```python
class CrossUtilizationRequest(BaseEntity, StandardEntityMixin):
    # ... existing fields ...
    
    # NEW: Track reserved vs allocated
    total_reserved: Mapped[Decimal] = mapped_column(
        Numeric(20, 2),
        default=Decimal("0.00"),
        nullable=False,
        comment="Amount reserved (pending donor HOD approval)"
    )
    
    # NEW: Initiator HOD approval
    approved_by_initiator_hod: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("users.id"),
        nullable=True,
        comment="Initiator's HOD who approved the cross-util request"
    )
    
    approved_by_initiator_hod_at: Mapped[Optional[datetime]] = mapped_column(
        nullable=True,
        comment="When initiator HOD approved"
    )
    
    initiator_hod_notes: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Notes from initiator HOD"
    )
    
    # Update status values
    # OLD: 'draft', 'submitted', 'allocated', 'approved', 'rejected', 'transferred'
    # NEW: Add more granular statuses:
    # - 'draft': Just created
    # - 'pending_initiator_hod': Waiting for initiator's HOD
    # - 'pending_spg': Waiting for SPG allocation
    # - 'pending_donor_hods': Waiting for donor HOD approvals
    # - 'pending_senior': Waiting for senior approvals
    # - 'allocated': All approvals done, budget transferred
    # - 'rejected': Rejected at any stage
    # - 'completed': Workflow complete
```

#### Migration:
```sql
ALTER TABLE cross_utilization_requests 
  ADD COLUMN total_reserved NUMERIC(20,2) DEFAULT 0.00 NOT NULL,
  ADD COLUMN approved_by_initiator_hod UUID REFERENCES users(id),
  ADD COLUMN approved_by_initiator_hod_at TIMESTAMP,
  ADD COLUMN initiator_hod_notes TEXT;

-- Add indexes
CREATE INDEX ix_cross_util_initiator_hod 
  ON cross_utilization_requests(approved_by_initiator_hod);
```

#### PR: **#1 - Core Entity Updates**

---

### 4. CrossUtilizationAllocation ⚠️

**Status:** Missing Donor HOD Approval Fields  
**File:** `core_platform/entities/finance/cross_utilization_allocation.py`

#### Recommended Changes:
```python
class CrossUtilizationAllocation(BaseEntity, StandardEntityMixin):
    # ... existing fields ...
    
    # NEW: Explicit donor department (for easy querying)
    donor_department_id: Mapped[UUID] = mapped_column(
        ForeignKey("departments.id"),
        nullable=False,
        comment="Donor department (explicit for querying)"
    )
    
    # NEW: Donor HOD approval
    approved_by_donor_hod: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("users.id"),
        nullable=True,
        comment="Donor department HOD who approved this transfer"
    )
    
    approved_by_donor_hod_at: Mapped[Optional[datetime]] = mapped_column(
        nullable=True,
        comment="When donor HOD approved"
    )
    
    donor_hod_notes: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Notes from donor HOD"
    )
    
    # Update status values
    # OLD: Might not have clear statuses
    # NEW: 'pending', 'approved', 'rejected', 'transferred'
```

#### Migration:
```sql
ALTER TABLE cross_utilization_allocations 
  ADD COLUMN donor_department_id UUID REFERENCES departments(id),
  ADD COLUMN approved_by_donor_hod UUID REFERENCES users(id),
  ADD COLUMN approved_by_donor_hod_at TIMESTAMP,
  ADD COLUMN donor_hod_notes TEXT;

-- Backfill donor_department_id from donor budget
UPDATE cross_utilization_allocations cua
SET donor_department_id = ba.department_id
FROM budget_allocations ba
WHERE cua.donor_budget_id = ba.id;

-- Make donor_department_id NOT NULL after backfill
ALTER TABLE cross_utilization_allocations 
  ALTER COLUMN donor_department_id SET NOT NULL;

-- Add indexes
CREATE INDEX ix_cross_util_alloc_donor_dept 
  ON cross_utilization_allocations(donor_department_id);
CREATE INDEX ix_cross_util_alloc_donor_hod 
  ON cross_utilization_allocations(approved_by_donor_hod);
```

#### PR: **#1 - Core Entity Updates**

---

### 5. ApprovalMatrixLevel ⚠️

**Status:** Missing Cross-Util Configuration  
**File:** `core_platform/entities/finance/capex/approval_matrix.py`

#### Recommended Changes:
```python
class ApprovalMatrixLevel(BaseEntity, StandardEntityMixin):
    # ... existing fields ...
    
    # NEW: Apply to which approval type
    applies_to: Mapped[str] = mapped_column(
        String(50),
        default="both",
        nullable=False,
        comment="'both', 'proposal_only', or 'cross_util_only'"
    )
    
    # NEW: Different thresholds for cross-util (optional)
    cross_util_min_amount: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(20, 2),
        nullable=True,
        comment="Override min_amount for cross-util approvals"
    )
    
    cross_util_max_amount: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(20, 2),
        nullable=True,
        comment="Override max_amount for cross-util approvals"
    )
```

#### Migration:
```sql
ALTER TABLE approval_matrix_levels 
  ADD COLUMN applies_to VARCHAR(50) DEFAULT 'both' NOT NULL,
  ADD COLUMN cross_util_min_amount NUMERIC(20,2),
  ADD COLUMN cross_util_max_amount NUMERIC(20,2);

-- Add check constraint
ALTER TABLE approval_matrix_levels 
  ADD CONSTRAINT chk_applies_to 
  CHECK (applies_to IN ('both', 'proposal_only', 'cross_util_only'));

-- Add index
CREATE INDEX ix_approval_matrix_level_applies_to 
  ON approval_matrix_levels(applies_to);
```

#### PR: **#2 - Approval Matrix Enhancement**

---

### 6. BudgetReservation ❌ NEW

**Status:** Must Create  
**Priority:** HIGH

#### Entity Definition:
```python
class BudgetReservation(BaseEntity, StandardEntityMixin):
    """Track budget reservations for pending proposals/requests"""
    
    __tablename__ = "budget_reservations"
    
    budget_allocation_id: Mapped[UUID] = mapped_column(
        ForeignKey("budget_allocations.id"),
        nullable=False
    )
    
    reservation_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        comment="'proposal' or 'cross_util_allocation'"
    )
    
    entity_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        comment="'CapExProposal' or 'CrossUtilizationAllocation'"
    )
    
    entity_id: Mapped[UUID] = mapped_column(nullable=False)
    
    amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 2),
        nullable=False
    )
    
    status: Mapped[str] = mapped_column(
        String(50),
        default="active",
        comment="'active', 'released', 'converted'"
    )
    
    reserved_at: Mapped[datetime] = mapped_column(default=datetime.now)
    released_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(
        nullable=True,
        comment="Auto-release after this time"
    )
    
    reserved_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Relationships
    budget_allocation: Mapped["BudgetAllocation"] = relationship()
    
    __table_args__ = (
        Index("ix_budget_reservations_budget", "budget_allocation_id"),
        Index("ix_budget_reservations_entity", "entity_type", "entity_id"),
        Index("ix_budget_reservations_status", "status"),
    )
```

#### Migration:
```sql
CREATE TABLE budget_reservations (
    id UUID PRIMARY KEY,
    account_id UUID REFERENCES accounts(id) NOT NULL,
    budget_allocation_id UUID REFERENCES budget_allocations(id) NOT NULL,
    reservation_type VARCHAR(50) NOT NULL,
    entity_type VARCHAR(50) NOT NULL,
    entity_id UUID NOT NULL,
    amount NUMERIC(20,2) NOT NULL,
    status VARCHAR(50) DEFAULT 'active' NOT NULL,
    reserved_at TIMESTAMP DEFAULT NOW() NOT NULL,
    released_at TIMESTAMP,
    expires_at TIMESTAMP,
    reserved_by UUID REFERENCES users(id) NOT NULL,
    notes TEXT,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    created_by UUID REFERENCES users(id),
    updated_by UUID REFERENCES users(id)
);

CREATE INDEX ix_budget_reservations_budget ON budget_reservations(budget_allocation_id);
CREATE INDEX ix_budget_reservations_entity ON budget_reservations(entity_type, entity_id);
CREATE INDEX ix_budget_reservations_status ON budget_reservations(status);
```

#### PR: **#2 - Budget Tracking Tables**

---

### 7. BudgetTransaction ❌ NEW

**Status:** Must Create  
**Priority:** HIGH (Audit Trail)

#### Entity Definition:
```python
class BudgetTransaction(BaseEntity):
    """Immutable audit trail for all budget changes"""
    
    __tablename__ = "budget_transactions"
    
    budget_allocation_id: Mapped[UUID] = mapped_column(
        ForeignKey("budget_allocations.id"),
        nullable=False
    )
    
    transaction_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        comment="'reserve', 'release', 'allocate', 'transfer_out', 'transfer_in', 'adjustment'"
    )
    
    amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 2),
        nullable=False
    )
    
    # Before/After State (for audit)
    before_allocated: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    after_allocated: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    before_reserved: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    after_reserved: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    before_available: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    after_available: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    
    # Related Entity
    entity_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    entity_id: Mapped[Optional[UUID]] = mapped_column(nullable=True)
    
    # Audit
    performed_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    performed_at: Mapped[datetime] = mapped_column(default=datetime.now)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Relationships
    budget_allocation: Mapped["BudgetAllocation"] = relationship()
    
    __table_args__ = (
        Index("ix_budget_transactions_budget", "budget_allocation_id"),
        Index("ix_budget_transactions_type", "transaction_type"),
        Index("ix_budget_transactions_performed_at", "performed_at", postgresql_using="btree"),
    )
```

#### Migration:
```sql
CREATE TABLE budget_transactions (
    id UUID PRIMARY KEY,
    account_id UUID REFERENCES accounts(id) NOT NULL,
    budget_allocation_id UUID REFERENCES budget_allocations(id) NOT NULL,
    transaction_type VARCHAR(50) NOT NULL,
    amount NUMERIC(20,2) NOT NULL,
    before_allocated NUMERIC(20,2) NOT NULL,
    after_allocated NUMERIC(20,2) NOT NULL,
    before_reserved NUMERIC(20,2) NOT NULL,
    after_reserved NUMERIC(20,2) NOT NULL,
    before_available NUMERIC(20,2) NOT NULL,
    after_available NUMERIC(20,2) NOT NULL,
    entity_type VARCHAR(50),
    entity_id UUID,
    performed_by UUID REFERENCES users(id) NOT NULL,
    performed_at TIMESTAMP DEFAULT NOW() NOT NULL,
    notes TEXT
);

CREATE INDEX ix_budget_transactions_budget ON budget_transactions(budget_allocation_id);
CREATE INDEX ix_budget_transactions_type ON budget_transactions(transaction_type);
CREATE INDEX ix_budget_transactions_performed_at ON budget_transactions(performed_at DESC);
```

#### PR: **#2 - Budget Tracking Tables**

---

## 📋 PR Breakdown

### PR #1: Core Entity Updates (4 hours)
**Files:**
- `core_platform/entities/finance/capex/capex_proposal.py` (relationship only)
- `core_platform/entities/finance/budget_allocation.py` (add `reserved`)
- `core_platform/entities/finance/cross_utilization_request.py` (add HOD fields)
- `core_platform/entities/finance/cross_utilization_allocation.py` (add HOD fields)
- `alembic/versions/XXXXX_cross_util_hod_approvals.py` (migration)

**Changes:**
- Add `reserved` to BudgetAllocation ✅
- Add initiator HOD fields to CrossUtilizationRequest ✅
- Add donor HOD fields to CrossUtilizationAllocation ✅
- Add relationship to CapExProposal ✅

### PR #2: Budget Tracking Tables (3 hours)
**Files:**
- `core_platform/entities/finance/budget_reservation.py` (NEW)
- `core_platform/entities/finance/budget_transaction.py` (NEW)
- `alembic/versions/XXXXX_budget_tracking_tables.py` (migration)

**Changes:**
- Create BudgetReservation entity ✅
- Create BudgetTransaction entity ✅

### PR #3: Approval Matrix Enhancement (2 hours)
**Files:**
- `core_platform/entities/finance/capex/approval_matrix.py` (update ApprovalMatrixLevel)
- `alembic/versions/XXXXX_approval_matrix_cross_util.py` (migration)

**Changes:**
- Add `applies_to` field ✅
- Add cross-util threshold overrides ✅

---

## ✅ Review Checklist

Please review and approve:

- [ ] **BudgetAllocation.reserved** - Correct field to add?
- [ ] **Initiator HOD fields** - Complete set of fields?
- [ ] **Donor HOD fields** - Complete set of fields?
- [ ] **BudgetReservation entity** - Design looks good?
- [ ] **BudgetTransaction entity** - Sufficient audit trail?
- [ ] **ApprovalMatrixLevel.applies_to** - Good approach?
- [ ] **Status values** - Do the new statuses make sense?

---

## 🎯 Next Steps (After Review)

1. **Review this document** - Mark any concerns
2. **Create PR #1** - Core entity updates
3. **Create PR #2** - Budget tracking tables
4. **Create PR #3** - Approval matrix
5. **Implement services** - Budget tracking, workflow resolution

---

**Total Implementation Time:** ~9-10 hours across 3 PRs

**Ready to proceed?** 🚀

