# Execution Router Contracts Review

## Current State Analysis

### Local Contract Found (Lines 64-86)

```python
class WorkflowStepActionRequest(BaseModel):
    """Unified request for all workflow step actions"""
    action: Literal["approve", "reject", "hold", "release"] = Field(
        ...,
        description="Action to perform on the workflow step"
    )
    comment: Optional[str] = Field(
        None,
        description="Optional comment/reason for the action"
    )
    reason: Optional[str] = Field(
        None,
        description="Optional reason for the action (alias for comment)"
    )
```

**Location:** `api_gateway/routers/workflow/execution.py:64-86`

**Usage:** Single endpoint - `POST /{run_id}/steps/{step_id}/action`

---

## Issues with Current Approach

### 1. **Contract Living in Router** ❌
- Violates separation of concerns
- Not reusable across other routers
- Not visible in centralized contracts location
- Not accessible for OpenAPI-based client generation

### 2. **Inconsistent with Project Structure** ❌
- Other routers use contracts from `api_gateway/contracts/v1/`
- Execution router should follow same pattern

### 3. **Missing from Centralized Docs** ❌
- Contract not discoverable in contracts package
- Not part of API contract documentation
- Harder for external consumers to find

---

## Recommendation: Move to Centralized Contracts

### Target Location

**File:** `api_gateway/contracts/v1/workflow/execution.py`

**Current State:** Mostly empty (we cleaned it up earlier, keeping it as documentation placeholder)

**Should Contain:**
```python
"""
Workflow execution contracts for API endpoints.

Request/response models for workflow run execution and step actions.
"""

from typing import Literal, Optional
from pydantic import BaseModel, Field, ConfigDict

from api_gateway.contracts.v1.base import BaseRequest, BaseResponse


# ============================================================================
# Request Contracts
# ============================================================================

class WorkflowStepActionRequest(BaseRequest):
    """
    Unified request for all workflow step actions.

    Supports all step action types (approve, reject, hold, release) through
    a single endpoint with action-specific validation.
    """
    action: Literal["approve", "reject", "hold", "release"] = Field(
        ...,
        description="Action to perform on the workflow step"
    )

    comment: Optional[str] = Field(
        None,
        max_length=1000,
        description="Optional comment/reason for the action"
    )

    reason: Optional[str] = Field(
        None,
        max_length=1000,
        description="Optional reason for the action (alias for comment)"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "action": "approve",
                    "comment": "Approved - looks good"
                },
                {
                    "action": "reject",
                    "reason": "Missing required documentation"
                },
                {
                    "action": "hold",
                    "reason": "Pending additional review"
                },
                {
                    "action": "release",
                    "comment": "Review complete, releasing hold"
                }
            ]
        }
    )


# ============================================================================
# Response Contracts (Optional - Using Mappers Currently)
# ============================================================================

class WorkflowStepActionResponse(BaseResponse):
    """
    Response after executing a workflow step action.

    Indicates whether the signal was sent successfully to Temporal.
    Actual state changes happen asynchronously via Temporal activities.
    """
    action: str = Field(..., description="Action that was executed")
    workflow_run_id: str = Field(..., description="Workflow run ID")
    step_id: str = Field(..., description="Step ID")
    temporal_signal_sent: bool = Field(
        True,
        description="Whether the Temporal signal was sent successfully"
    )


# Note: Other response models use mappers directly (WorkflowRunMapper, StepRunMapper)
# This is intentional - mappers handle display formatting, contracts handle validation
```

---

## Changes Required

### 1. Update Execution Contracts File

**File:** `api_gateway/contracts/v1/workflow/execution.py`

**Action:** Replace placeholder with full contracts

**Changes:**
- Add `WorkflowStepActionRequest` (moved from router)
- Extend `BaseRequest` (inherits idempotency, validation)
- Add max_length validation (comment/reason)
- Add better examples for all 4 actions
- Optional: Add `WorkflowStepActionResponse` for consistency

---

### 2. Update Execution Router

**File:** `api_gateway/routers/workflow/execution.py`

**Changes:**

**Remove (lines 60-86):**
```python
# ============================================================================
# Request Models (for step actions)
# ============================================================================

class WorkflowStepActionRequest(BaseModel):
    # ... (entire class)
```

**Add (at top with imports):**
```python
from api_gateway.contracts.v1.workflow.execution import WorkflowStepActionRequest
```

**That's it!** No other changes needed - the endpoint already uses it.

---

## Benefits of Moving to Contracts

### 1. **Consistency** ✅
- All contracts in one place (`api_gateway/contracts/v1/`)
- Same pattern across all routers
- Easier to maintain

### 2. **Reusability** ✅
- Can be used by other routers if needed
- Can be extended for new action types
- Single source of truth

### 3. **Better Validation** ✅
- Extends `BaseRequest` (gets idempotency_key, client_version)
- Can add cross-field validation
- Better error messages

### 4. **OpenAPI Documentation** ✅
- Centralized contracts show up in OpenAPI
- External consumers can find all models
- Better API documentation

### 5. **Client Generation** ✅
- TypeScript/Java/Go clients can use this model
- All action types documented
- Examples included for each action

---

## Additional Improvements (While We're At It)

### 1. Add Validation

**Current:** No max length on comment/reason
**Improved:** Add max_length=1000

### 2. Better Examples

**Current:** Single example for approve
**Improved:** Examples for all 4 actions

### 3. Extend BaseRequest

**Current:** Extends BaseModel
**Improved:** Extend BaseRequest (gets idempotency!)

### 4. Add Response Contract (Optional)

**Current:** Returns generic dict
**Improved:** Type-safe response model

---

## Migration Steps

### Step 1: Update Execution Contracts (5 minutes)

```bash
# Edit this file
api_gateway/contracts/v1/workflow/execution.py
```

Add `WorkflowStepActionRequest` with improvements.

### Step 2: Update Execution Router (2 minutes)

```bash
# Edit this file
api_gateway/routers/workflow/execution.py
```

- Remove local contract (lines 60-86)
- Add import from contracts
- Done!

### Step 3: Test (5 minutes)

```bash
# Restart server
# Visit /docs
# Test POST /{run_id}/steps/{step_id}/action
# Should work exactly the same, but better OpenAPI docs
```

### Step 4: Commit (1 minute)

```bash
git add -A
git commit -m "refactor: move WorkflowStepActionRequest to centralized contracts"
```

**Total time:** ~15 minutes ✅

---

## Verification Checklist

After making changes:

- [ ] Router imports from contracts (not local model)
- [ ] No linter errors
- [ ] Server starts successfully
- [ ] `/docs` shows WorkflowStepActionRequest
- [ ] POST action endpoint works (test with curl/Postman)
- [ ] OpenAPI includes all 4 action examples
- [ ] Contract extends BaseRequest (has idempotency_key)
- [ ] Validation works (try invalid action type)
- [ ] Error messages clear (try missing required field)

---

## Files to Modify

### 1. Create/Update Contract

**File:** `api_gateway/contracts/v1/workflow/execution.py`

**Lines:** Replace entire file (~100 lines)

**Complexity:** Low (copy + improve)

### 2. Update Router Import

**File:** `api_gateway/routers/workflow/execution.py`

**Lines to remove:** 60-86 (27 lines)

**Lines to add:** 1 line (import statement)

**Complexity:** Very low (simple refactor)

---

## Summary

### Current:
```
Router has local contract → Not reusable, inconsistent
```

### After:
```
Centralized contract → Reusable, consistent, better docs
```

### Impact:
- ✅ Better structure
- ✅ Consistent with other routers
- ✅ Improved validation
- ✅ Better OpenAPI docs
- ✅ No breaking changes
- ✅ 15 minutes to implement

**Ready to implement when you're back!** ☕

---

## Optional: Future Enhancements

### 1. Add More Action Types

```python
action: Literal[
    "approve",
    "reject",
    "hold",
    "release",
    "delegate",  # Future
    "escalate",  # Future
    "comment"    # Future
]
```

### 2. Action-Specific Contracts

```python
class ApproveStepRequest(BaseRequest):
    comment: Optional[str]
    # approve-specific fields

class RejectStepRequest(BaseRequest):
    reason: str  # Required for reject!
    # reject-specific fields

WorkflowStepActionRequest = Union[
    ApproveStepRequest,
    RejectStepRequest,
    HoldStepRequest,
    ReleaseStepRequest
]
```

### 3. Add Response Validation

```python
class WorkflowStepActionResponse(BaseResponse):
    action: str
    workflow_run_id: str
    step_id: str
    temporal_signal_sent: bool
    signal_id: Optional[str]
```

**But these are optional!** The current refactor is already good. ✅

