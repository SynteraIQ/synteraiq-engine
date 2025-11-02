# Helper Refactoring Plan

**Goal:** Eliminate helper layer - use only Utils (pure functions), Mixins (reusable service patterns), or Services (business logic).

---

## Current Helper Inventory

| Helper File | Lines | Usage | Has DB Access? | Refactor To |
|-------------|-------|-------|----------------|-------------|
| `token_helpers.py` | 193 | 2 services | ❌ No | **Utils** |
| `approval_workflow_helper.py` | 595 | 0 direct uses | ✅ Yes | **Service** |
| `budget_check_helper.py` | 187 | 1 service | ✅ Yes | **Service** |
| `cross_util_workflow_helper.py` | 193 | 1 activity | ✅ Yes | **Service** |

---

## Detailed Refactoring Plan

### 1. `token_helpers.py` → `utils/token_utils.py` ✅

**Status:** Pure functions (JWT encoding/decoding)

**Action:**
```python
# Move to: utils/token_utils.py
- create_refresh_token()  # Pure JWT encoding
- verify_refresh_token()  # Pure JWT decoding
- create_access_token()   # Pure JWT encoding
- decode_token()          # Pure JWT decoding
```

**Impact:**
- Update imports in: `auth_service.py`, `azure_sso_service.py`

---

### 2. `budget_check_helper.py` → `services/finance/capex/budget_service.py` ⚠️

**Status:** Used by `ProposalService` only (1 usage)

**Functions:**
- `check_proposal_budget()` - Budget availability check
- `calculate_department_available_budget()` - Budget calculation
- `has_sufficient_budget()` - Validation

**Action:**
```python
# Create: services/finance/capex/budget_service.py
class BudgetService(BaseService):
    async def check_proposal_budget(self, proposal_id):
        # Move from BudgetCheckHelper
    async def calculate_available_budget(self, ...):
        # Move from BudgetCheckHelper

# Update ProposalService
# FROM: budget_checker = BudgetCheckHelper(self.session)
# TO:   budget_service = BudgetService(self.session)
```

**Impact:**
- Update imports in: `proposal_service.py` (lines 1265, 1405, 1416)

---

### 3. `approval_workflow_helper.py` → `services/workflow/execution/workflow_submission_service.py` ✅

**Status:** NOT USED! Dead code.

**Action:**
- ❌ **DELETE** - This helper is already replaced by `WorkflowSubmissionService`

**Verification:**
```bash
grep -r "ApprovalWorkflowHelper" core_platform/ --exclude-dir=helpers
# Only shows its own definition - no imports!
```

---

### 4. `cross_util_workflow_helper.py` → `services/finance/capex/cross_utilization_service.py` ⚠️

**Status:** Used by Temporal activities (workflow layer)

**Functions:**
- `approve_with_edits()` - HOD approval with edits
- `execute_budget_transfer()` - Budget transfer logic
- `get_request_details()` - Request validation

**Current Usage:**
```
flow/temporal/activities/cross_util_activities.py
  → from core_platform.services.finance.helpers import CrossUtilWorkflowHelper
  → Helper is used by workflow layer, not service layer
```

**Two Options:**

**Option A:** Keep helper as-is (workflow-specific)
- Workflow layer has different needs than service layer
- Temporal activities need thin wrappers
- ✅ Keep `CrossUtilWorkflowHelper` for workflow activities

**Option B:** Merge into CrossUtilizationService
- Move methods to `CrossUtilizationService`
- Update Temporal activities to call service

**Recommendation:** **Option A** - Keep for workflow layer (it's a different concern)

---

## Implementation Priority

1. ✅ **HIGH:** Delete `approval_workflow_helper.py` (dead code)
2. ✅ **HIGH:** Move `token_helpers.py` → `utils/token_utils.py`
3. ⚠️ **MEDIUM:** Move `budget_check_helper.py` → `BudgetService` or `ProposalService`
4. ⏳ **LOW:** Re-evaluate `cross_util_workflow_helper.py` (workflow-specific, may be OK as-is)

---

## Success Metrics

- [ ] No more `helpers/` directory under services
- [ ] All pure functions in `utils/`
- [ ] All business logic in `services/`
- [ ] No duplicate functionality

---

## Notes

- `cross_util_workflow_helper.py` is used by **workflow layer** (Temporal), not service layer
- This is architecturally different from service helpers
- May want to keep or rename to make workflow-specific purpose clear

