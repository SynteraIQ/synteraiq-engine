# Cross-Utilization Budget Allocation - Long-Term Solution

## Current Implementation (Temporary for Demo)

### What We're Doing Now:
1. **On-the-fly Budget Allocation Creation**: When SPG allocates from AOP projects, we create `budget_allocation` records on-the-fly if they don't exist
2. **Zero Budget Values**: Creating budget allocations with `allocated_amount=0`, `available_amount=0`
3. **No Budget Tracking**: Not properly tracking how much budget is actually available in each AOP project

### Current Code Location:
- File: `core_platform/services/finance/cross_utilization_service.py`
- Method: `allocate_from_projects()`
- Lines: ~410-447

### Issues with Current Approach:
1. ❌ **Incomplete Budget Tracking**: Budget allocations created don't reflect actual AOP project budgets
2. ❌ **No Validation**: Can't validate if AOP project actually has sufficient budget
3. ❌ **Data Inconsistency**: Budget allocations exist without proper initialization
4. ❌ **No Audit Trail**: Don't track budget movements properly
5. ❌ **UI Shows 0.0L**: Projects show (0.0L) in dropdown instead of actual available budget

---

## Long-Term Solution: Proper Budget Allocation System

### Phase 1: Budget Initialization from AOP

#### 1.1 Automated Budget Allocation Creation
**When:** During AOP project upload or creation
**What:** Automatically create corresponding `budget_allocation` records

```python
# In: core_platform/services/finance/capex/aop_project_service.py
# Method: create_project() or after AOP upload

async def _create_budget_allocations_for_project(
    self,
    project: AOPProject,
    user_id: UUID
) -> List[BudgetAllocation]:
    """
    Create budget allocation records for each year allocation in the AOP project.

    This ensures that budget_allocations table is always in sync with AOP data.
    """
    budget_allocations = []

    for year_alloc in project.years:
        budget_alloc = BudgetAllocation(
            id=uuid4(),
            account_id=project.account_id,
            workspace_id=project.workspace_id,
            department_id=project.department_id,
            entity_type='Project',
            entity_id=project.id,
            entity_name=project.name,
            entity_code=project.project_no,
            budget_type='capex',
            allocated_amount=year_alloc.planned,  # Initial allocation
            spent_amount=Decimal(0),
            available_amount=year_alloc.planned,  # Initially, all planned budget is available
            year=year_alloc.fiscal_year,
            status='allocated',
            created_by=user_id,
            updated_by=user_id
        )

        self.session.add(budget_alloc)
        budget_allocations.append(budget_alloc)

    await self.session.flush()
    return budget_allocations
```

#### 1.2 Sync Budget Allocations on Update
**When:** AOP project year allocations are updated
**What:** Update corresponding budget_allocation records

```python
async def _sync_budget_allocations(
    self,
    project: AOPProject,
    user_id: UUID
) -> None:
    """
    Sync budget allocations when AOP project budgets are updated.

    - Update existing allocations if amounts changed
    - Create new allocations for new fiscal years
    - Mark old allocations as closed if removed
    """
    # Implementation details...
```

---

### Phase 2: Budget Tracking and Validation

#### 2.1 Track Budget Movements
**Purpose:** Keep `budget_allocations.available_amount` accurate

**Update on:**
1. **Proposal Creation**: Deduct from `available_amount` when proposal links to AOP project
2. **Cross-Util Transfer**: Deduct when budget is transferred out
3. **Proposal Rejection**: Return to `available_amount`
4. **Proposal Completion**: Move from `allocated` to `spent`

```python
# In: core_platform/services/finance/budget/budget_service.py

async def allocate_budget_to_proposal(
    self,
    budget_allocation_id: UUID,
    proposal_id: UUID,
    amount: Decimal
) -> BudgetAllocation:
    """
    Allocate budget from a budget_allocation to a proposal.

    Updates:
    - available_amount: Decreases
    - spent_amount: Increases (when proposal completes)

    Tracks the movement in budget_transactions table for audit.
    """
    budget = await self.budget_repo.get_by_id(budget_allocation_id)

    if budget.available_amount < amount:
        raise InsufficientBudgetException(
            f"Insufficient budget: Available={budget.available_amount}, Requested={amount}"
        )

    # Update amounts
    budget.available_amount -= amount
    budget.updated_by = current_user_id
    budget.updated_at = datetime.utcnow()

    # Create transaction record for audit trail
    await self._create_budget_transaction(
        budget_id=budget_allocation_id,
        transaction_type='allocation',
        amount=amount,
        reference_type='CapExProposal',
        reference_id=proposal_id
    )

    return budget
```

#### 2.2 Validation During Cross-Util Allocation
**Purpose:** Ensure AOP project actually has available budget

```python
# In: core_platform/services/finance/cross_utilization_service.py
# Method: allocate_from_projects()

# Before creating allocation, validate budget availability
if budget_alloc.available_amount < allocated_amount:
    raise ValidationException(
        f"Insufficient budget in {aop_project.name}: "
        f"Available={budget_alloc.available_amount}L, "
        f"Requested={allocated_amount}L"
    )

# Deduct from available budget (reserve it)
budget_alloc.available_amount -= allocated_amount
budget_alloc.updated_by = allocated_by
```

---

### Phase 3: Budget Transaction Ledger

#### 3.1 Create Budget Transactions Table
**Purpose:** Complete audit trail of all budget movements

```sql
CREATE TABLE budget_transactions (
    id UUID PRIMARY KEY,
    account_id UUID NOT NULL,
    budget_allocation_id UUID REFERENCES budget_allocations(id),
    transaction_type VARCHAR(50) NOT NULL,  -- 'allocation', 'transfer', 'return', 'spend'
    amount DECIMAL(20,2) NOT NULL,
    balance_after DECIMAL(20,2) NOT NULL,
    reference_type VARCHAR(50),  -- 'CapExProposal', 'CrossUtilAllocation', etc.
    reference_id UUID,
    notes TEXT,
    created_by UUID REFERENCES users(id),
    created_at TIMESTAMP DEFAULT NOW(),

    INDEX idx_budget_trans_allocation (budget_allocation_id),
    INDEX idx_budget_trans_reference (reference_type, reference_id),
    INDEX idx_budget_trans_created (created_at)
);
```

#### 3.2 Record Every Movement
```python
async def _create_budget_transaction(
    self,
    budget_id: UUID,
    transaction_type: str,
    amount: Decimal,
    reference_type: str,
    reference_id: UUID,
    notes: Optional[str] = None
) -> BudgetTransaction:
    """
    Record every budget movement for complete audit trail.

    This enables:
    - Historical tracking of budget usage
    - Rollback capability
    - Detailed reporting
    - Compliance and audit requirements
    """
    # Implementation...
```

---

### Phase 4: Advanced Budget Features

#### 4.1 Multi-Level Budget Hierarchy
```
Account Budget
  └─ Workspace Budget
      └─ Department Budget
          └─ Project Budget
              └─ Proposal Budget
```

**Benefits:**
- Cascade budget allocation from top to bottom
- Consolidated views at any level
- Flexible budget pooling

#### 4.2 Budget Reservations
**Purpose:** Reserve budget during proposal workflow, release if rejected

```python
class BudgetReservation:
    """
    Temporary hold on budget during approval workflow.

    - Created when proposal submitted
    - Converted to allocation when approved
    - Released when rejected/cancelled
    """
    budget_allocation_id: UUID
    reserved_amount: Decimal
    reserved_for_type: str  # 'CapExProposal'
    reserved_for_id: UUID
    expires_at: datetime  # Auto-release if workflow takes too long
```

#### 4.3 Budget Forecasting
```python
async def get_budget_forecast(
    department_id: UUID,
    fiscal_year: int
) -> BudgetForecast:
    """
    Predict budget utilization based on:
    - Current allocations
    - Pending proposals
    - Historical spending patterns
    - Seasonal trends
    """
```

---

## Implementation Roadmap

### Priority 1: Critical (Before Production)
- [ ] **Budget Initialization**: Auto-create budget_allocations from AOP uploads
- [ ] **Budget Sync**: Keep allocations in sync with AOP updates
- [ ] **Validation**: Check available budget before allowing allocations
- [ ] **Transaction Ledger**: Track all budget movements

### Priority 2: Important (Post-Launch)
- [ ] **Budget Reservations**: Hold budget during approval workflows
- [ ] **Rollback Capability**: Return budget on rejection/cancellation
- [ ] **Advanced Reporting**: Budget utilization dashboards
- [ ] **Budget Alerts**: Notify when budgets running low

### Priority 3: Nice-to-Have (Future Enhancement)
- [ ] **Multi-level Hierarchy**: Cascade budgets across org structure
- [ ] **Forecasting**: Predict budget needs and availability
- [ ] **Budget Pooling**: Allow departments to share budgets flexibly
- [ ] **Historical Analytics**: Trend analysis and insights

---

## Migration Plan

### Step 1: Backfill Missing Budget Allocations
```sql
-- One-time script to create budget_allocations for all existing AOP projects
INSERT INTO budget_allocations (
    id, account_id, workspace_id, department_id,
    entity_type, entity_id, entity_name, entity_code,
    budget_type, allocated_amount, spent_amount, available_amount,
    year, status, created_by, updated_by
)
SELECT
    gen_random_uuid() as id,
    p.account_id,
    p.workspace_id,
    p.department_id,
    'Project' as entity_type,
    p.id as entity_id,
    p.name as entity_name,
    p.project_no as entity_code,
    'capex' as budget_type,
    y.planned as allocated_amount,
    COALESCE(y.actuals_till_date, 0) as spent_amount,
    (y.planned - COALESCE(y.actuals_till_date, 0)) as available_amount,
    y.fiscal_year as year,
    'allocated' as status,
    p.created_by,
    p.updated_by
FROM aop_projects p
JOIN aop_project_years y ON y.project_id = p.id
WHERE NOT EXISTS (
    SELECT 1 FROM budget_allocations ba
    WHERE ba.entity_type = 'Project'
    AND ba.entity_id = p.id
    AND ba.year = y.fiscal_year
)
AND p.deleted_at IS NULL;
```

### Step 2: Add Triggers for Auto-Sync
```sql
-- Trigger to auto-create budget_allocation when AOP project year is created
CREATE OR REPLACE FUNCTION sync_aop_to_budget_allocation()
RETURNS TRIGGER AS $$
BEGIN
    INSERT INTO budget_allocations (...)
    VALUES (...);
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_aop_year_create_budget
AFTER INSERT ON aop_project_years
FOR EACH ROW
EXECUTE FUNCTION sync_aop_to_budget_allocation();
```

### Step 3: Update Services to Use Budget Allocations
- Modify proposal creation to check and deduct from budget_allocations
- Update cross-util service to validate available_amount
- Add budget return logic for rejected proposals

---

## Testing Requirements

### Unit Tests
- [ ] Budget allocation creation from AOP projects
- [ ] Budget deduction and return logic
- [ ] Cross-util allocation with validation
- [ ] Transaction ledger recording

### Integration Tests
- [ ] Complete proposal workflow with budget tracking
- [ ] Cross-utilization flow with multiple allocations
- [ ] Budget sync when AOP updated
- [ ] Concurrent allocation scenarios

### Performance Tests
- [ ] Budget calculations with 10,000+ projects
- [ ] Transaction ledger queries
- [ ] Budget hierarchy rollups

---

## Database Schema Changes Required

### New Tables

#### 1. budget_transactions
```sql
CREATE TABLE budget_transactions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id UUID NOT NULL REFERENCES accounts(id),
    budget_allocation_id UUID REFERENCES budget_allocations(id),
    transaction_type VARCHAR(50) NOT NULL,  -- 'allocation', 'transfer', 'return', 'spend', 'reserve', 'release'
    amount DECIMAL(20,2) NOT NULL,
    balance_before DECIMAL(20,2) NOT NULL,
    balance_after DECIMAL(20,2) NOT NULL,
    reference_type VARCHAR(50),
    reference_id UUID,
    notes TEXT,
    metadata JSONB,
    created_by UUID REFERENCES users(id),
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),

    -- Indexes
    INDEX idx_budget_trans_allocation (budget_allocation_id, created_at DESC),
    INDEX idx_budget_trans_reference (reference_type, reference_id),
    INDEX idx_budget_trans_type (transaction_type, created_at DESC),
    INDEX idx_budget_trans_account (account_id, created_at DESC)
);
```

#### 2. budget_reservations
```sql
CREATE TABLE budget_reservations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id UUID NOT NULL REFERENCES accounts(id),
    budget_allocation_id UUID REFERENCES budget_allocations(id),
    reserved_amount DECIMAL(20,2) NOT NULL,
    reserved_for_type VARCHAR(50) NOT NULL,  -- 'CapExProposal'
    reserved_for_id UUID NOT NULL,
    status VARCHAR(20) DEFAULT 'active',  -- 'active', 'released', 'converted'
    expires_at TIMESTAMP,
    created_by UUID REFERENCES users(id),
    released_by UUID REFERENCES users(id),
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    released_at TIMESTAMP,

    -- Indexes
    INDEX idx_budget_res_allocation (budget_allocation_id, status),
    INDEX idx_budget_res_reference (reserved_for_type, reserved_for_id),
    INDEX idx_budget_res_expiry (expires_at) WHERE status = 'active'
);
```

### Modified Tables

#### budget_allocations - Add Calculated Fields
```sql
ALTER TABLE budget_allocations
ADD COLUMN reserved_amount DECIMAL(20,2) DEFAULT 0 NOT NULL,
ADD COLUMN truly_available_amount DECIMAL(20,2) GENERATED ALWAYS AS
    (available_amount - reserved_amount) STORED;

-- Index on calculated field
CREATE INDEX idx_budget_alloc_truly_available
ON budget_allocations(truly_available_amount)
WHERE truly_available_amount > 0;
```

---

## Service Layer Refactoring

### 1. BudgetAllocationService (New)
**Location:** `core_platform/services/finance/budget/budget_allocation_service.py`

```python
class BudgetAllocationService(BaseService):
    """
    Centralized service for managing budget allocations.

    Responsibilities:
    - CRUD for budget allocations
    - Budget reservation and release
    - Transaction recording
    - Validation and constraints
    - Sync with AOP projects
    """

    async def allocate_from_aop_project(
        self,
        aop_project_id: UUID,
        fiscal_year: int,
        user_id: UUID
    ) -> BudgetAllocation:
        """Create budget allocation from AOP project year."""

    async def reserve_budget(
        self,
        budget_allocation_id: UUID,
        amount: Decimal,
        reserved_for_type: str,
        reserved_for_id: UUID,
        user_id: UUID
    ) -> BudgetReservation:
        """Reserve budget for a proposal during workflow."""

    async def release_reservation(
        self,
        reservation_id: UUID,
        reason: str,
        user_id: UUID
    ) -> None:
        """Release reserved budget (e.g., proposal rejected)."""

    async def convert_reservation_to_allocation(
        self,
        reservation_id: UUID,
        user_id: UUID
    ) -> None:
        """Convert reservation to actual allocation (proposal approved)."""

    async def transfer_budget(
        self,
        from_budget_id: UUID,
        to_budget_id: UUID,
        amount: Decimal,
        user_id: UUID,
        notes: Optional[str] = None
    ) -> BudgetTransaction:
        """Transfer budget between allocations (cross-utilization)."""

    async def get_available_budget(
        self,
        budget_allocation_id: UUID
    ) -> Decimal:
        """Get truly available budget (excluding reservations)."""

    async def get_budget_history(
        self,
        budget_allocation_id: UUID,
        limit: int = 100
    ) -> List[BudgetTransaction]:
        """Get transaction history for a budget allocation."""
```

### 2. Update CrossUtilizationService
**Method:** `allocate_from_projects()`

```python
async def allocate_from_projects(
    self,
    request_id: UUID,
    account_id: UUID,
    project_allocations: List[Dict[str, Any]],
    allocated_by: UUID
) -> Dict[str, Any]:
    """
    LONG-TERM VERSION: Proper budget validation and tracking.
    """
    budget_service = BudgetAllocationService(self.session)

    for alloc_data in project_allocations:
        aop_project_id = UUID(alloc_data['aop_project_id'])
        allocated_amount = Decimal(str(alloc_data['allocated_amount']))

        # Get budget allocation for this AOP project
        budget_alloc = await budget_service.get_budget_for_project(
            aop_project_id=aop_project_id,
            fiscal_year=fiscal_year
        )

        if not budget_alloc:
            raise ResourceNotFoundException(
                f"No budget allocation found for project {aop_project_id}"
            )

        # VALIDATE available budget
        available = await budget_service.get_available_budget(budget_alloc.id)
        if available < allocated_amount:
            raise InsufficientBudgetException(
                f"Insufficient budget in {budget_alloc.entity_name}: "
                f"Available={available}L, Requested={allocated_amount}L"
            )

        # Create cross-util allocation
        allocation = CrossUtilizationAllocation(
            donor_budget_id=budget_alloc.id,
            allocated_amount=allocated_amount,
            # ... other fields
        )

        # RESERVE the budget (reduce available_amount)
        await budget_service.reserve_budget(
            budget_allocation_id=budget_alloc.id,
            amount=allocated_amount,
            reserved_for_type='CrossUtilAllocation',
            reserved_for_id=allocation.id,
            user_id=allocated_by
        )
```

---

## API Changes

### GET /finance/aop/projects/with-budget
**Current:** Returns all projects with dummy budget values
**Future:** Returns projects with actual available budget from budget_allocations

```python
# Current (temporary):
"available_budget": float(project_budget),  # From AOP year.planned

# Long-term:
"available_budget": float(budget_alloc.available_amount),  # From budget_allocations
"reserved_amount": float(budget_alloc.reserved_amount),
"truly_available": float(budget_alloc.truly_available_amount),
```

---

## UI Enhancements

### 1. Project Dropdown - Show Actual Available Budget
```typescript
// Current:
"Body Scanners for PESC Area (0.0L)"

// Future:
"Body Scanners for PESC Area (125.5L available, 10.0L reserved)"
```

### 2. Budget Validation in Form
```typescript
// Add real-time validation
const selectedProject = projects.find(p => p.id === allocation.aop_project_id);
if (allocation.allocated_amount > selectedProject.available_budget) {
    // Show error: "Exceeds available budget"
}
```

### 3. Budget Movement Timeline
**Show in cross-util detail page:**
- When budget was allocated from each project
- When budget was transferred
- Current status of each allocation

---

## Benefits of Long-Term Solution

### Data Integrity
- ✅ **Referential Integrity**: No orphaned allocations
- ✅ **Budget Conservation**: Can't over-allocate
- ✅ **Consistent State**: All tables stay in sync

### User Experience
- ✅ **Real-time Validation**: Immediate feedback on budget availability
- ✅ **Accurate Display**: Shows actual available amounts
- ✅ **Transparency**: Users see where budget comes from and goes to

### Compliance & Audit
- ✅ **Complete Trail**: Every budget movement is recorded
- ✅ **Rollback**: Can undo/reverse transactions if needed
- ✅ **Reporting**: Detailed budget utilization reports
- ✅ **Accountability**: Track who allocated/transferred budget

### Performance
- ✅ **Indexed Queries**: Fast budget lookups
- ✅ **Cached Calculations**: Pre-calculated available amounts
- ✅ **Efficient Rollups**: Aggregate budget views

---

## Risks of Current Temporary Approach

### Data Risks
- ⚠️ **Over-allocation**: No validation prevents allocating more than available
- ⚠️ **Inconsistent State**: budget_allocations don't reflect reality
- ⚠️ **Missing Audit Trail**: Can't track budget movements properly

### User Experience Risks
- ⚠️ **Confusing UI**: Shows 0.0L when projects have budgets
- ⚠️ **No Validation**: Users can allocate unlimited amounts
- ⚠️ **Poor Visibility**: Can't see actual budget availability

### Technical Debt
- ⚠️ **Cleanup Required**: Need to fix/remove on-the-fly creation logic
- ⚠️ **Data Migration**: Need to backfill proper budget allocations
- ⚠️ **Refactoring**: Multiple services need updates

---

## Recommended Timeline

### Immediate (This Week)
1. ✅ Current temporary fix for demo
2. Document this plan (this file)
3. Add TODO comments in code pointing to this doc

### Post-Demo (Next Sprint)
1. Implement Phase 1: Budget initialization from AOP
2. Backfill existing data
3. Add validation in allocation service

### Within 1 Month
1. Implement Phase 2: Budget tracking
2. Add transaction ledger
3. Update UI to show real budgets

### Within 2 Months
1. Implement Phase 3: Advanced features
2. Complete testing
3. Production deployment

---

## Code Markers for Future Work

Search codebase for these markers to find temporary code:

```bash
# Find all temporary budget allocation code
grep -r "TEMPORARY\|FIXME.*budget\|TODO.*budget.*allocation" core_platform/

# Find on-the-fly budget creation
grep -r "Creating budget allocation for AOP project" core_platform/

# Find validation bypasses
grep -r "Not checking budget allocations\|show all projects regardless" core_platform/
```

---

## References

- **Current Implementation**: `core_platform/services/finance/cross_utilization_service.py:410-447`
- **Budget Check Helper**: `core_platform/services/finance/capex/helpers/budget_check_helper.py`
- **AOP Project Service**: `core_platform/services/finance/capex/aop_project_service.py:1225-1323`
- **Entity Definitions**:
  - `core_platform/entities/finance/budget_allocation.py`
  - `core_platform/entities/finance/cross_utilization_allocation.py`

---

## Contact & Questions

For questions about this implementation plan:
- Review this document with the team
- Discuss priority and timeline
- Estimate effort for each phase
- Plan sprint allocation

**Document Version**: 1.0
**Created**: October 28, 2025
**Last Updated**: October 28, 2025
**Status**: Draft for Team Review

