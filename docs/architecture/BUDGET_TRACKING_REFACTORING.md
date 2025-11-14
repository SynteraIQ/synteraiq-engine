# Budget Tracking Refactoring Plan

## Executive Summary

This document outlines the technical debt and refactoring plan for budget tracking in the CapEx system. Currently, budget data is tracked in two places (`budget_allocations` and `aop_project_years`), creating synchronization issues and constraint conflicts that block cross-utilization functionality.

**Status**: Constraint temporarily removed (Migration `f70c72f800f8`)
**Target**: Single source of truth for budget tracking
**Priority**: Medium (unblocks cross-util, but creates tech debt)

---

## Current Architecture Issues

### Problem 1: Dual Budget Tracking

We maintain budget state in TWO tables:

#### Table 1: `budget_allocations` (Transactional/Operational Layer)
- **Purpose**: Core budget tracking for all budget types
- **Fields**: `total_budget`, `allocated_amount`, `reserved`, `available_budget`
- **Scope**: Polymorphic - supports Departments, Projects, Workspaces, Proposals
- **Updates**: Via `BudgetMutationService` methods
- **No Constraints**: Flexible, can handle over-reservation for cross-util

#### Table 2: `aop_project_years` (Reporting/Display Layer)
- **Purpose**: AOP project budget status for dashboards/reports
- **Fields**: `planned`, `approved`, `reserved_amount`, `allocated_amount`, `actuals_till_date`
- **Scope**: Only AOP Projects
- **Updates**: Via `AOPProjectPortAdapter.adjust_*_amount()` methods
- **Had Constraint**: `(allocated_amount + reserved_amount + actuals_till_date) <= planned`

### Problem 2: Synchronization Burden

Every budget mutation must update BOTH tables:

```python
# In mutation_service.py - This pattern repeated 4 times!
allocation.reserved += amount  # Update budget_allocations

if allocation.aop_project_id:
    await self.project_service.adjust_reserved_amount(
        allocation.aop_project_id,
        allocation.fiscal_year,
        amount
    )  # ALSO update aop_project_years
```

**Locations in `mutation_service.py`**:
1. Line 112-117: `reserve_proposal_budget()`
2. Line 178-183: `adjust_reserved_proposal_budget()`
3. Line 317-326: `allocate_proposal_budget()`
4. Line 419-430: `record_transfer()`

### Problem 3: Constraint Conflicts

The constraint in `aop_project_years` prevented cross-util proposals:

```sql
CHECK (allocated_amount + reserved_amount + actuals_till_date) <= planned
```

**Why it fails for cross-util**:
- Requesting dept needs ₹100L (FULL proposal amount)
- Has only ₹30L available in budget
- Constraint blocks reserving ₹100L because ₹100L > ₹50L planned
- BUT we NEED to track ₹100L reservation (₹30L from dept + ₹70L shortfall from donors)

**Temporary fix**: Dropped the constraint (migration `f70c72f800f8`)
**Problem**: Now we have dual updates with no constraint protection

---

## Target Architecture

### Single Source of Truth: `budget_allocations`

```
┌─────────────────────────────────────────────────┐
│          budget_allocations (Source)            │
│  ┌──────────────────────────────────────────┐   │
│  │ Operational Budget Tracking              │   │
│  │ - total_budget                          │   │
│  │ - allocated_amount ◄─ WRITE HERE        │   │
│  │ - reserved         ◄─ WRITE HERE        │   │
│  │ - available_budget (computed)            │   │
│  │                                          │   │
│  │ Supports: Departments, Projects,         │   │
│  │          Workspaces, Proposals           │   │
│  └──────────────────────────────────────────┘   │
└─────────────────────────────────────────────────┘
                    │
                    │ Aggregates/Computes
                    ▼
┌─────────────────────────────────────────────────┐
│      aop_project_years (Derived/View)           │
│  ┌──────────────────────────────────────────┐   │
│  │ Reporting & Display Layer                │   │
│  │ - planned (from AOP upload)              │   │
│  │ - approved (from AOP upload)             │   │
│  │ - reserved_amount   ◄─ COMPUTED/READ     │   │
│  │ - allocated_amount  ◄─ COMPUTED/READ     │   │
│  │ - actuals_till_date (from accounting)    │   │
│  │                                          │   │
│  │ Used by: Dashboards, Reports, UI         │   │
│  └──────────────────────────────────────────┘   │
└─────────────────────────────────────────────────┘
```

### Key Changes

1. **`budget_allocations`** becomes THE ONLY place where `allocated_amount` and `reserved` are written
2. **`aop_project_years.reserved_amount`** and **`allocated_amount`** become:
   - Option A: Computed columns (database view or generated column)
   - Option B: Materialized values updated via trigger
   - Option C: Application-computed fields refreshed periodically

3. **Remove all `project_service.adjust_*_amount()` calls** from `mutation_service.py`

---

## Migration Plan

### Phase 1: ✅ DONE - Remove Constraint

- [x] Create migration to drop `ck_aop_year_budget_not_exceeded`
- [x] Document reasoning and future plan
- [x] Unblock cross-util functionality

**Migration**: `f70c72f800f8_drop_aop_budget_constraint_for_crossutil.py`

### Phase 2: TODO - Add Computation Logic

Choose implementation approach:

#### Option A: Database View (Recommended)
```sql
CREATE OR REPLACE VIEW aop_project_years_budget_status AS
SELECT
    apy.id,
    apy.planned,
    apy.approved,
    apy.actuals_till_date,
    COALESCE(SUM(CASE WHEN ba.entity_type = 'CapExProposal'
                      THEN ba.reserved ELSE 0 END), 0) as reserved_amount,
    COALESCE(SUM(ba.allocated_amount), 0) as allocated_amount
FROM aop_project_years apy
LEFT JOIN budget_allocations ba
    ON ba.aop_project_id = apy.aop_project_id
    AND ba.fiscal_year = apy.fiscal_year
GROUP BY apy.id;
```

**Pros**:
- Always consistent (no sync needed)
- Clear separation: source vs derived
- Easy to understand

**Cons**:
- Slower queries (needs JOIN + GROUP BY)
- May need materialized view for performance

#### Option B: Database Trigger
```sql
CREATE TRIGGER update_aop_budget_on_allocation_change
AFTER INSERT OR UPDATE OR DELETE ON budget_allocations
FOR EACH ROW
WHEN (NEW.aop_project_id IS NOT NULL)
EXECUTE FUNCTION refresh_aop_project_budget();
```

**Pros**:
- Fast reads (pre-computed)
- Automatic sync

**Cons**:
- Complex trigger logic
- Harder to debug
- Can cause cascade issues

#### Option C: Application-Level Refresh
```python
async def refresh_aop_project_budget(project_id: UUID, fiscal_year: int):
    """Recalculate and update aop_project_years budget fields."""
    totals = await session.execute(
        select(
            func.sum(BudgetAllocation.reserved),
            func.sum(BudgetAllocation.allocated_amount)
        )
        .where(
            BudgetAllocation.aop_project_id == project_id,
            BudgetAllocation.fiscal_year == fiscal_year
        )
    )
    # Update aop_project_years...
```

**Pros**:
- Full control in Python
- Easy to test
- Can batch updates

**Cons**:
- Requires explicit calls
- Risk of missing updates
- Eventual consistency

### Phase 3: TODO - Remove Dual Updates

Remove all calls to `project_service.adjust_*_amount()`:

1. **File**: `mutation_service.py` **Line 112-117**
   - Method: `reserve_proposal_budget()`
   - Remove: `await self.project_service.adjust_reserved_amount(...)`

2. **File**: `mutation_service.py` **Line 178-183**
   - Method: `adjust_reserved_proposal_budget()`
   - Remove: `await self.project_service.adjust_reserved_amount(...)`

3. **File**: `mutation_service.py` **Line 317-326**
   - Method: `allocate_proposal_budget()`
   - Remove: Both `adjust_reserved_amount()` and `adjust_allocated_amount()` calls

4. **File**: `mutation_service.py` **Line 419-430**
   - Method: `record_transfer()`
   - Remove: Both donor and recipient `adjust_allocated_amount()` calls

### Phase 4: TODO - Update Queries & Dashboards

1. Audit all queries that read from `aop_project_years.reserved_amount` or `allocated_amount`
2. Update to use view/computed value
3. Add tests to verify computed values match expectations

### Phase 5: TODO - Clean Up

1. **Deprecate** `AOPProjectPortAdapter.adjust_*_amount()` methods
2. **Remove** if no other callers found
3. Consider removing `reserved_amount` and `allocated_amount` columns from `aop_project_years` table entirely (if using view approach)

---

## Benefits After Refactoring

### For Developers
- ✅ **Simpler code**: Only update `budget_allocations`, no dual tracking
- ✅ **Fewer bugs**: No sync issues between tables
- ✅ **Clearer ownership**: Single source of truth
- ✅ **Easier testing**: Only test one update path

### For System
- ✅ **No constraint conflicts**: Can handle cross-util over-reservation
- ✅ **Data consistency**: Computed values always match source
- ✅ **Flexibility**: Easy to add new budget entity types
- ✅ **Scalability**: Can extend to cross-workspace, multi-currency, etc.

### For Business
- ✅ **Cross-util unblocked**: Can track shortfall scenarios
- ✅ **Accurate reporting**: Dashboard shows real-time budget status
- ✅ **Audit trail**: Clear lineage of budget changes

---

## Risks & Mitigations

### Risk 1: Performance Degradation
**If**: We use database view with complex JOIN
**Mitigation**: Use materialized view, refresh periodically

### Risk 2: Breaking Existing Queries
**If**: Code directly queries `aop_project_years` fields
**Mitigation**: Full audit + backwards-compatible view

### Risk 3: Missing Edge Cases
**If**: Computed logic doesn't handle all scenarios
**Mitigation**: Comprehensive test suite comparing old vs new values

---

## Success Criteria

- [ ] No dual updates - only `budget_allocations` is written to
- [ ] `aop_project_years` values computed/derived from `budget_allocations`
- [ ] All existing queries return same results
- [ ] Cross-util proposals work end-to-end (create → approve → transfer)
- [ ] Performance acceptable (< 100ms for budget queries)
- [ ] All tests passing
- [ ] Code cleanup complete (deprecated methods removed)

---

## Timeline Estimate

**Phase 1**: ✅ Complete (Constraint removed)
**Phase 2**: 2-3 days (Design + implement computation approach)
**Phase 3**: 1 day (Remove dual update calls)
**Phase 4**: 2-3 days (Audit + update queries)
**Phase 5**: 1 day (Cleanup)

**Total**: ~1-2 weeks

---

## References

- Migration: `/alembic/versions/f70c72f800f8_drop_aop_budget_constraint_for_crossutil.py`
- Code: `/core_platform/services/finance/capex/budget/mutation_service.py`
- Entity: `/core_platform/entities/finance/budget_allocation.py`
- Entity: `/core_platform/entities/finance/capex/aop_project.py`

---

## Decision Log

| Date | Decision | Rationale |
|------|----------|-----------|
| 2025-11-13 | Drop constraint temporarily | Unblock cross-util development |
| 2025-11-13 | Plan refactoring to single source | Address root cause of dual tracking |
| TBD | Choose computation approach | Performance vs simplicity tradeoff |

---

**Last Updated**: 2025-11-13
**Status**: Planning Phase
**Owner**: Development Team
