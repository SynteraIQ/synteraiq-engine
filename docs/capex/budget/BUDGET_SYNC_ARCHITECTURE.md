# Budget Allocation and AOPProjectYear Synchronization

## Overview

**AOPProjectYear** is the **source of truth** for budgeted projects. **BudgetAllocation** and **BudgetMovement** are kept **in sync** with AOPProjectYear for historical tracking and audit purposes.

## Architecture

### Source of Truth: AOPProjectYear

```
AOPProjectYear (Source of Truth):
  - planned: Decimal (absolute rupees) - From Excel/manual entry
  - allocated_amount: Decimal (absolute rupees) - Updated by proposal approvals
  - reserved_amount: Decimal (absolute rupees) - Updated by proposal submissions
  - available_amount: computed property (planned - allocated - reserved)
```

### Historical Tracking: BudgetAllocation

```
BudgetAllocation (Historical/Audit):
  - total_budget: Decimal (account currency units, e.g., Lacs)
  - allocated_amount: Decimal (account currency units) - SYNCED from AOPProjectYear
  - reserved: Decimal (account currency units) - SYNCED from AOPProjectYear
  - available_budget: computed property (total - allocated - reserved)
```

### Audit Trail: BudgetMovement

```
BudgetMovement (Immutable Audit Trail):
  - movement_type: str (reserve, allocate, release, sync_from_aop, etc.)
  - before_* / after_*: Decimal values showing state changes
  - context: Dict with additional metadata
  - performed_by: UUID
  - performed_at: datetime
```

## Synchronization Points

### 1. AOP Import/Update (`aop_project_service.py`)

When AOP projects are imported or updated:

**Method**: `_create_budget_allocation_for_project_year()`

**Sync Logic**:
- Reads `allocated_amount` and `reserved_amount` from AOPProjectYear (source of truth)
- Converts from absolute rupees to account currency units
- Updates BudgetAllocation to match AOPProjectYear
- Creates BudgetMovement record with `movement_type="sync_from_aop"` for audit trail

**Key Code**:
```python
# Convert AOPProjectYear amounts (absolute rupees) to account currency units
allocated_from_aop = to_display(
    Decimal(str(year_entity.allocated_amount or 0)),
    currency_unit
)
reserved_from_aop = to_display(
    Decimal(str(year_entity.reserved_amount or 0)),
    currency_unit
)

# Update BudgetAllocation to match AOPProjectYear
allocation.allocated_amount = allocated_from_aop
allocation.reserved = reserved_from_aop
```

### 2. Proposal Operations (`mutation_service.py`)

When proposals reserve/allocate budget:

**Methods**:
- `reserve_proposal_budget()` - Updates AOPProjectYear FIRST, then BudgetAllocation
- `allocate_proposal_budget()` - Updates AOPProjectYear FIRST, then BudgetAllocation
- `release_proposal_budget()` - Updates AOPProjectYear FIRST, then BudgetAllocation

**Sync Logic**:
1. **STEP 1**: Update AOPProjectYear (source of truth) in absolute rupees
2. **STEP 2**: Update BudgetAllocation (historical tracking) in account currency units
3. **STEP 3**: Create BudgetMovement record for audit trail

**Key Code**:
```python
# STEP 1: Update AOPProjectYear FIRST (source of truth)
await self._update_aop_year_reserved(
    aop_project_id=aop_project_id,
    fiscal_year=fiscal_year,
    delta=amount_abs,  # Converted to absolute rupees
)

# STEP 2: Update BudgetAllocation SECOND (for tracking/audit)
allocation.reserved += amount  # In account currency units
```

### 3. Manual Sync (`mutation_service.py`)

For data migration, corrections, or ensuring consistency:

**Method**: `sync_budget_allocation_from_aop()`

**Usage**:
```python
await budget_mutation_service.sync_budget_allocation_from_aop(
    aop_project_id=project_id,
    fiscal_year=2025,
    synced_by=user_id,
    reason="Data migration - ensuring consistency"
)
```

## Currency Conversion

**AOPProjectYear** stores amounts in **absolute rupees** (e.g., 10,000,000).

**BudgetAllocation** stores amounts in **account currency units** (e.g., 100 Lacs).

**Conversion**:
- Use `to_display(absolute_amount, currency_unit)` to convert absolute → display units
- Use `to_absolute(display_amount, currency_unit)` to convert display → absolute units

**Example**:
```python
# AOPProjectYear: 10,000,000 (absolute rupees)
# BudgetAllocation: 100 (Lacs)
allocated_from_aop = to_display(Decimal("10000000"), "Lacs")  # Returns 100
```

## Audit Trail

Every change creates a **BudgetMovement** record:

1. **Proposal Operations**: `reserve`, `allocate`, `release`, `adjust`
2. **AOP Sync**: `sync_from_aop` (when BudgetAllocation is synced from AOPProjectYear)
3. **Transfers**: `transfer_out`, `transfer_in` (cross-utilization)

**Movement Context**:
```python
{
    "before_reserved": "0",
    "after_reserved": "40",
    "before_allocated": "200",
    "after_allocated": "200",
    "before_available": "300",
    "after_available": "260",
    "sync_source": "AOPProjectYear",  # For sync operations
    "aop_allocated_abs": "20000000",   # Absolute value from AOP
    "aop_reserved_abs": "4000000",     # Absolute value from AOP
}
```

## Ensuring Consistency

### Automatic Sync

1. **AOP Import/Update**: Automatically syncs BudgetAllocation from AOPProjectYear
2. **Proposal Operations**: BudgetMutationService updates both in sync

### Manual Sync

If BudgetAllocation gets out of sync (e.g., manual database changes):

```python
# Sync a specific project year
await budget_mutation_service.sync_budget_allocation_from_aop(
    aop_project_id=project_id,
    fiscal_year=2025,
    synced_by=user_id,
    reason="Manual correction"
)

# Or sync all projects (batch operation)
# TODO: Add batch sync method if needed
```

## Key Principles

1. **AOPProjectYear is ALWAYS the source of truth** for `allocated_amount` and `reserved_amount`
2. **BudgetAllocation mirrors AOPProjectYear** for historical tracking
3. **BudgetMovement records ALL changes** for audit trail
4. **Currency conversion** is handled automatically (absolute ↔ display units)
5. **Sync happens automatically** during AOP import/update and proposal operations
6. **Manual sync available** for corrections and data migration

## Verification

To verify BudgetAllocation is in sync with AOPProjectYear:

```python
# Get AOPProjectYear (source of truth)
aop_year = await aop_year_repo.find_by_project_and_year(project_id, fiscal_year)

# Get BudgetAllocation (should match)
allocation = await allocation_repo.find_by_aop_project_and_year(project_id, fiscal_year)

# Convert and compare
allocated_aop_abs = aop_year.allocated_amount
allocated_ba_display = allocation.allocated_amount
allocated_ba_abs = to_absolute(allocated_ba_display, allocation.currency)

# Should match (within rounding tolerance)
assert abs(allocated_aop_abs - allocated_ba_abs) < Decimal("0.01")
```

