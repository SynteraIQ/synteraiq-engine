
# Service Placement Analysis

## Question: Why are these at finance/ level instead of finance/capex/?

---

## 1. ApproverResolutionService (217 lines)

### What It Does:
- Resolves business roles → actual users
- Scope-aware: department/workspace/account
- Example: "GM" → [John Doe, Jane Smith]

### Current Location:
`services/finance/approver_resolution_service.py`

### Used By:
- ✅ `workflow_resolution_service.py` (CapEx only)
- ✅ `flow/temporal/activities/cross_util_activities.py` (CapEx)
- ✅ `flow/agents/core/resolve_approvers.py` (CapEx?)

### Analysis:
```
Logic: Generic (works for ANY business role resolution)
Usage: ONLY CapEx workflows currently
Future: Could be used for OpEx, other approval workflows

Decision: GENERIC (but only CapEx uses it today)
```

### Recommendation:
**Option A: Keep at finance/ level** ✅
- Generic logic (not CapEx-specific)
- Could be reused for OpEx, HR approvals, etc.
- Just happens to be used by CapEx today

**Option B: Move to workflow/ level** 🤔
- It's really workflow/approval logic, not finance
- Could go in: `services/workflow/approver_resolution_service.py`

**Option C: Move to capex/** ❌
- Logic is too generic for capex/

---

## 2. BudgetTrackingService (704 lines)

### What It Does:
- Reserve budget (for pending proposals)
- Release reservations (when rejected)
- Convert reservation → allocation (when approved)
- Transfer budget (cross-utilization)
- Complete audit trail

### Current Location:
`services/finance/budget_tracking_service.py`

### Used By:
- ✅ `cross_utilization_service.py` (CapEx)
- ✅ `proposal_service.py` (CapEx)

### Analysis:
```
Logic: Generic budget operations
Usage: ONLY CapEx currently
Future: Could be used for OpEx budgets, other finance

Decision: GENERIC finance logic
```

### Functions:
- `reserve_budget(entity_type, entity_id, ...)` ← Entity-agnostic!
- `release_reservation(reservation_id)` ← Generic
- `transfer_budget(from, to, ...)` ← Generic

### Recommendation:
**Keep at finance/ level** ✅
- Generic budget tracking (not CapEx-specific)
- Entity-agnostic (works with any entity_type)
- Could be used for OpEx, procurement, etc.

---

## 3. CapExBudgetService (798 lines)

### What It Does:
- List budget allocations (CapEx-specific views)
- List budget movements (CapEx audit trail)
- Check proposal budget (CapEx validation)
- Transfer budget (CapEx cross-util)

### Current Location:
`services/finance/capex/capex_budget_service.py` ✅

### Analysis:
```
Logic: CapEx-specific (works with CapExProposal)
Usage: ONLY CapEx
Decision: CORRECTLY PLACED ✅
```

---

## Summary & Recommendations

| Service | Current Location | Recommendation | Reason |
|---------|------------------|----------------|--------|
| `ApproverResolutionService` | `finance/` | **Keep** or move to `workflow/` | Generic logic, could move to workflow layer |
| `BudgetTrackingService` | `finance/` | **Keep** ✅ | Generic finance, entity-agnostic |
| `CapExBudgetService` | `finance/capex/` | **Keep** ✅ | CapEx-specific |

---

## Action Plan

### Immediate (MUST DO):
✅ No changes needed - placement is correct

### Future Consideration (OPTIONAL):
🤔 Move `ApproverResolutionService` to `workflow/` 
- It's really workflow/approval logic
- Not finance-specific
- Low priority - works fine where it is

### Keep as-is:
✅ `BudgetTrackingService` at finance/ ← Generic, reusable
✅ `CapExBudgetService` at finance/capex/ ← CapEx-specific

---

## Conclusion

**Both services are correctly placed:**
- Generic finance operations → `services/finance/`
- CapEx-specific operations → `services/finance/capex/`

**No refactoring needed!** ✅

