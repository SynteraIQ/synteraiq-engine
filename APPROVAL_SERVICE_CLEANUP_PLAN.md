# ApprovalService Cleanup Plan

## 📊 Current State
- **Total Methods:** 47
- **Total Lines:** 2,686
- **Methods Actually Used:** 14

## ✅ Methods ACTUALLY Called from Router

### Core Approval Operations (5)
1. `list_user_approvals` - Line 194
2. `list_approvals` - Line 63
3. `approve_workflow_step` - Line 1668
4. `reject_workflow_step` - Line 1596
5. `approve_proposal` - Line 1758

### Workflow Control (2)
6. `pause_workflow` - Line 1977
7. `resume_workflow` - Line 2086

### Query Operations (3)
8. `get_approval_history` - Line 1931
9. `get_user_approval` - Line 535 (mentioned in router)
10. `delegate_approval` - Line 1896

### Analytics/Metrics (4)
11. `get_approval_stats` - Line 643 (mentioned in router)
12. `get_approval_trends` - Line 656 (mentioned in router)
13. `identify_bottlenecks` - Line 669 (mentioned in router)
14. `get_approval_metadata` - Line 2377

## ❌ Potentially Unused Methods (33)

Based on method list, these are NOT called from router:
- `should_user_see_approval` - Line 854
- `reject_proposal` - Line 1803
- `return_proposal` - Line 1849
- `hold_proposal` - Line 2054
- `release_proposal` - Line 2168
- `escalate_approval` - Line 2186
- `get_approval_details` - Line 1544
- `get_pending_approvals` - Line 1474
- `approve_step` - Line 377
- `reject_step` - Line 626
- Plus ~23 more helper/utility methods

## 🎯 Cleanup Strategy

### Step 1: Simplify list_approvals()
**Current:** 80+ lines with direct DB access
**New:** 5 lines delegating to WorkflowQueryService

```python
async def list_approvals(...) -> ServiceResult:
    """List workflow runs - minimal data"""
    return await self.workflow_query.list_workflow_runs(
        account_id=account_id,
        entity_type="capex_proposal",
        ...
    )
```

### Step 2: Remove Direct DB Access
- Move query from `list_approvals()` to `WorkflowRunRepository`
- Service just delegates to WorkflowQueryService

### Step 3: Keep Only Used Methods (14)
Delete 33 unused methods:
- Validation helpers that are never called
- Duplicate proposal operations
- Unused metrics/display helpers

### Step 4: Extract Pure Utils
Move to utils:
- `_get_status_display` → `display_utils.py`
- `_get_priority_display` → `display_utils.py`
- `_calculate_tat_metrics` → `metrics_utils.py`
- All count/format helpers → `metrics_utils.py`

## 📉 Expected Impact
- **Before:** 2,686 lines, 47 methods
- **After:** ~800-1,000 lines, 14 methods
- **Reduction:** ~1,700 lines (63% reduction!)

## 🚀 Benefits
✅ Cleaner, focused service
✅ No direct DB access
✅ Easier to test and maintain
✅ Clear delegation to workflow services
✅ UI fetches details separately (better performance)
