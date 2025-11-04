# Budget Movements for Unbudgeted Proposals

**Date:** 2025-11-04  
**Status:** 📋 Documented

---

## Overview

Budget movements (`capex_budget_movements` table) are created for **ALL** proposals - both budgeted AND unbudgeted. However, actual budget allocations are only updated for budgeted proposals.

---

## Budgeted vs Unbudgeted Comparison

### ✅ BUDGETED Proposals (Linked to AOP Project)

**Criteria:**
- `category = 'budgeted'`
- `aop_project_id IS NOT NULL`

**What Happens:**

1. **Budget Movements** (Audit Trail)
   - ✅ Created in `capex_budget_movements`
   - Records: create, adjust, submit, release
   - Purpose: Complete audit trail of proposal lifecycle

2. **Budget Allocations** (Department-Level Tracking)
   - ✅ Updated in `budget_allocations` table
   - `allocated_amount` += proposal amount
   - Purpose: Cross-utilization visibility, department budget tracking

3. **AOP Project Years** (Project-Level Tracking)
   - ✅ Updated in `aop_project_years` table
   - `allocated_amount` += proposal amount
   - Purpose: Project budget display, AOP management

**Example:**
```
Proposal: ₹2 Lakhs, budgeted, linked to AOP Project "Airport Expansion"

Budget Movement:
- movement_type: 'create'
- amount: 2.00 Lakhs
- from_entity: NULL
- to_entity: CapExProposal

budget_allocations:
- allocated_amount: 100 Lakhs → 102 Lakhs (+2)

aop_project_years:
- allocated_amount: 50 Lakhs → 52 Lakhs (+2)
```

---

### ✅ UNBUDGETED Proposals (No AOP Project)

**Criteria:**
- `category = 'unbudgeted'`
- OR `aop_project_id IS NULL`

**What Happens:**

1. **Budget Movements** (Audit Trail)
   - ✅ Created in `capex_budget_movements`
   - Records: create, adjust, submit, release
   - Purpose: Complete audit trail of proposal lifecycle
   - **Same as budgeted** - for consistency

2. **Budget Allocations** (Department-Level Tracking)
   - ❌ NOT updated
   - Log: "⏭️ Skipped: No AOP project linked (unbudgeted proposal)"
   - Reason: No budget to track (not from AOP)

3. **AOP Project Years** (Project-Level Tracking)
   - ❌ NOT updated
   - Log: "⏭️ Skipped: Category is 'unbudgeted' (not budgeted)"
   - Reason: No project budget to track

**Example:**
```
Proposal: ₹5 Lakhs, unbudgeted, no AOP project

Budget Movement:
- movement_type: 'create'
- amount: 5.00 Lakhs
- from_entity: NULL
- to_entity: CapExProposal
- before_allocated: 0
- after_allocated: 0  ⚠️ No impact (unbudgeted)

budget_allocations:
- (no update)

aop_project_years:
- (no update)
```

---

## Budget Movement Records for Unbudgeted

Even though budget allocations aren't updated, movements are still created:

### Movement Types for Unbudgeted Proposals

| Movement Type | When Created | Budget Impact | Purpose |
|---------------|--------------|---------------|---------|
| `create` | Draft saved | None | Audit: Proposal created |
| `adjust` | Amount changed | None | Audit: Amount adjusted |
| `submit` | Submitted for approval | None | Audit: Workflow started |
| `release` | Deleted/cancelled | None | Audit: Proposal removed |

**Key Point:** Movements show proposal lifecycle, but `before_allocated` and `after_allocated` are both `0` or `NULL`.

---

## Code Logic

### File: `proposal_service.py`

**Method:** `_update_budget_allocation_on_proposal_creation()`

```python
# Line 331-370:
if aop_project_id and category == 'budgeted':
    # Update aop_project_years
    project_year.allocated_amount += absolute_amount
    logger.info("✅ aop_project_years updated")
else:
    if not aop_project_id:
        logger.info("⏭️ Skipped: No AOP project linked (unbudgeted)")
    elif category != 'budgeted':
        logger.info(f"⏭️ Skipped: Category is '{category}' (not budgeted)")
```

**Method:** `_create_proposal_creation_audit_trail()`

```python
# Line 1807-1890:
# ALWAYS creates CapExBudgetMovement (both budgeted and unbudgeted)
movement = CapExBudgetMovement(
    movement_type='create',
    amount=proposal.amount,
    currency=proposal.currency,
    # Created regardless of category
)
```

---

## Why Budget Movements for Unbudgeted?

### Reasons

1. **Complete Audit Trail**
   - Track all proposals uniformly
   - Compliance and reporting
   - Answer "What happened to this proposal?"

2. **Consistent Data Model**
   - Same movement types for all proposals
   - Simplified queries (no category checks)
   - Uniform historical data

3. **Future Extensibility**
   - If unbudgeted proposals later get budgets, history exists
   - Can track estimated vs actual costs
   - Supports cost analysis

4. **Operational Visibility**
   - Finance team can see all requests
   - Track demand vs supply
   - Budget planning insights

### Trade-offs

**Pros:**
- ✅ Complete history
- ✅ Consistent data model
- ✅ No special cases
- ✅ Future-proof

**Cons:**
- ⚠️ Extra database records (minimal cost)
- ⚠️ Movements show no budget impact (but documented)
- ⚠️ Queries need category filter to separate budgeted/unbudgeted

---

## Database Implications

### Storage

For **1000 unbudgeted proposals** with full lifecycle:

```
Movements per proposal:
- 1 create
- ~2 adjusts (average)
- 1 submit
- 1 release (if deleted)
= 5 movements avg

Total: 1000 × 5 = 5,000 movement records

Storage: ~5,000 rows × 1KB = ~5MB (negligible)
```

**Verdict:** Storage cost is minimal, audit value is high.

### Query Performance

**Good:**
```sql
-- Get budgeted proposal movements (with budget impact)
SELECT m.* FROM capex_budget_movements m
JOIN capex_proposals p ON m.proposal_id = p.id
WHERE p.category = 'budgeted'
  AND m.movement_type IN ('create', 'adjust', 'submit');
```

**Also Good:**
```sql
-- Get unbudgeted proposal movements (audit only)
SELECT m.* FROM capex_budget_movements m
JOIN capex_proposals p ON m.proposal_id = p.id
WHERE p.category = 'unbudgeted'
ORDER BY m.performed_at DESC;
```

Both queries are fast (indexed on proposal_id).

---

## UI/UX Implications

### Budget Movements Tab (Proposal Detail)

**For Budgeted Proposals:**
```
📊 Budget Movements
┌──────────────────────────────────────────────────────┐
│ Type     │ Date       │ Amount      │ Budget Impact  │
├──────────┼────────────┼─────────────┼────────────────┤
│ Create   │ 2025-11-01 │ ₹2.00 Lacs  │ Allocated: +2  │
│ Submit   │ 2025-11-02 │ ₹2.00 Lacs  │ Reserved: +2   │
└──────────────────────────────────────────────────────┘
```

**For Unbudgeted Proposals:**
```
📊 Budget Movements
┌──────────────────────────────────────────────────────┐
│ Type     │ Date       │ Amount      │ Budget Impact  │
├──────────┼────────────┼─────────────┼────────────────┤
│ Create   │ 2025-11-01 │ ₹5.00 Lacs  │ None (unbud.)  │
│ Submit   │ 2025-11-02 │ ₹5.00 Lacs  │ None (unbud.)  │
└──────────────────────────────────────────────────────┘
```

**Recommendation:** Add visual indicator for unbudgeted movements:
- Gray badge: "Unbudgeted - No Budget Impact"
- Tooltip: "This proposal is not linked to a budget"

---

## Reporting Queries

### Finance Dashboard: Total Budget Allocated

```sql
-- ✅ CORRECT: Only count budgeted proposals
SELECT 
    SUM(p.amount) as total_allocated
FROM capex_proposals p
WHERE p.category = 'budgeted'
  AND p.status NOT IN ('cancelled', 'rejected')
  AND p.deleted_at IS NULL;
```

### Audit Report: All Proposal Activity

```sql
-- ✅ CORRECT: Include both budgeted and unbudgeted
SELECT 
    m.*,
    p.category,
    p.proposal_no,
    CASE 
        WHEN p.category = 'budgeted' THEN 'Budget Impact'
        ELSE 'No Budget Impact'
    END as impact_type
FROM capex_budget_movements m
JOIN capex_proposals p ON m.proposal_id = p.id
ORDER BY m.performed_at DESC;
```

---

## Best Practices

### For Frontend Developers

1. **Display Movements for All Proposals**
   - Show movements tab for both budgeted and unbudgeted
   - Add visual indicator for unbudgeted (gray badge)

2. **Budget Impact Indicators**
   ```tsx
   {proposal.category === 'budgeted' ? (
     <Badge variant="success">Budget Tracked</Badge>
   ) : (
     <Badge variant="secondary">No Budget Impact</Badge>
   )}
   ```

3. **Filter Movements by Impact**
   - Allow filtering: "Show only budget-impacting movements"
   - Filters to `category = 'budgeted'`

### For Backend Developers

1. **Always Create Movements**
   - Don't skip movements for unbudgeted
   - Keep data model consistent

2. **Clear Logging**
   - Log "Skipped" for budget allocations
   - Explain why (unbudgeted)

3. **Budget Queries**
   - Always filter by `category = 'budgeted'` for budget reports
   - Include both categories for audit reports

---

## FAQs

### Q: Why create movements for unbudgeted if no budget impact?

**A:** Audit trail and consistency. We want to track all proposal lifecycle events uniformly, regardless of budget status. Storage cost is negligible, but audit value is high.

### Q: Should budget_allocations be updated for unbudgeted?

**A:** No. Unbudgeted proposals don't consume AOP budget, so `budget_allocations` and `aop_project_years` should NOT be updated.

### Q: What if unbudgeted proposal is later linked to AOP?

**A:** Currently not supported. If we add this feature:
1. Create new movement: 'convert_to_budgeted'
2. Update budget_allocations
3. Update aop_project_years
4. Historical movements remain (audit trail)

### Q: Can unbudgeted proposals use cross-utilization?

**A:** No. Cross-utilization requires AOP budget. Unbudgeted proposals cannot request cross-util.

### Q: How to identify unbudgeted movements in queries?

**A:** Join with `capex_proposals` and check `category`:
```sql
SELECT m.* 
FROM capex_budget_movements m
JOIN capex_proposals p ON m.proposal_id = p.id
WHERE p.category = 'unbudgeted';
```

---

## Testing Checklist

### Create Unbudgeted Proposal

- [ ] Create unbudgeted proposal (no AOP project)
- [ ] Verify: CapExBudgetMovement created (type='create')
- [ ] Verify: budget_allocations NOT updated
- [ ] Verify: aop_project_years NOT updated
- [ ] Check logs: "⏭️ Skipped: No AOP project linked"

### Update Unbudgeted Proposal

- [ ] Change amount of unbudgeted proposal
- [ ] Verify: CapExBudgetMovement created (type='adjust')
- [ ] Verify: budget_allocations still NOT updated
- [ ] Verify: Movement shows old_amount → new_amount

### Submit Unbudgeted Proposal

- [ ] Submit unbudgeted proposal
- [ ] Verify: CapExBudgetMovement created (type='submit')
- [ ] Verify: Workflow created successfully
- [ ] Verify: budget_allocations still NOT updated

### Delete Unbudgeted Proposal

- [ ] Delete unbudgeted proposal
- [ ] Verify: CapExBudgetMovement created (type='release')
- [ ] Verify: budget_allocations still NOT updated
- [ ] Verify: No budget release (nothing to release)

---

## Summary

| Operation | Budget Movement | budget_allocations | aop_project_years |
|-----------|----------------|-------------------|-------------------|
| Create Draft (budgeted) | ✅ Created | ✅ Updated (+) | ✅ Updated (+) |
| Create Draft (unbudgeted) | ✅ Created | ❌ Skipped | ❌ Skipped |
| Update Amount (budgeted) | ✅ Created | ✅ Updated (Δ) | ✅ Updated (Δ) |
| Update Amount (unbudgeted) | ✅ Created | ❌ Skipped | ❌ Skipped |
| Submit (budgeted) | ✅ Created | No change | No change |
| Submit (unbudgeted) | ✅ Created | ❌ Skipped | ❌ Skipped |
| Delete (budgeted) | ✅ Created | ✅ Updated (-) | ✅ Updated (-) |
| Delete (unbudgeted) | ✅ Created | ❌ Skipped | ❌ Skipped |

**Key Insight:** Budget movements are universal (all proposals), but budget impact is selective (budgeted only).

---

## Code References

**Budget Movement Creation:**
- `proposal_service.py:_create_proposal_creation_audit_trail()` (line 1807)
- `proposal_service.py:_create_proposal_update_audit_trail()` (line 1891)
- `proposal_service.py:_create_proposal_deletion_audit_trail()` (line 1976)
- `proposal_service.py:_create_submission_audit_trail()` (line 2057)

**Budget Allocation Updates:**
- `proposal_service.py:_update_budget_allocation_on_proposal_creation()` (line 210)
  - Skips if: `not aop_project_id` (line 367)
  - Skips if: `category != 'budgeted'` (line 368)
- `proposal_service.py:_update_budget_on_proposal_update()` (line 382)
- `proposal_service.py:_release_budget_on_proposal_deletion()` (line 522)

**Entity:**
- `core_platform/entities/finance/capex/budget_movement.py`

**Repository:**
- `core_platform/repositories/finance/capex/budget/capex_budget_movement.py`

---

## Related Documentation

- **BUDGET_LIFECYCLE_TODO.md** - Complete budget tracking
- **DRAFT_PROPOSAL_VERIFICATION.md** - Budget behavior verification
- **E2E_TESTING_CHECKLIST.md** - Testing unbudgeted flow

---

**Conclusion:** Budget movements provide audit trail for all proposals, but actual budget tracking only happens for budgeted proposals linked to AOP projects. This is by design and working as expected.

