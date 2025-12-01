# Cross-Utilization End-to-End Flow: UI → Backend → Database

## Overview

This document traces the complete flow of how selections are saved from UI, through API, Temporal workflow, and finally to the database.

## Current Flow Analysis

### Phase 1: UI Component (User Input)

**Location**: `apps/admin/src/features/playbooks/capex/cross-utilization/ui/CrossUtilAllocationDialog/CrossUtilAllocationDialog.tsx`

**What Happens**:
1. User opens dialog to approve/allocate budget
2. User selects projects and amounts (in display units, e.g., Lacs)
3. User clicks "Approve & Allocate"
4. Calls `onSubmit({ comment, selections })`

**Data Structure**:
```typescript
type CrossUtilSelection = {
  project_id: string;
  project_name: string;
  amount: number;  // Display units (e.g., 5.0 for ₹5L)
  is_initiator_selection?: boolean;
};
```

**Parent Component**: `ApprovalWithProjectsDialog.tsx`
- Wraps `CrossUtilAllocationDialog`
- Maps `selections` → `project_selections` in `onSubmit`

### Phase 2: Frontend API Call

**Location**: `apps/admin/src/features/playbooks/capex/approvals/api/useApprovalsApi.ts`

**Current Implementation** (Lines 316-326):
```typescript
const response = await fetchClient(
  `/workflows/runs/${workflow_run_id}/steps/${step_id}/action`,
  {
    method: 'POST',
    body: JSON.stringify({
      action: action,  // "approve"
      comment: comment || reason || '',
      reason: reason || comment || ''
      // ❌ project_selections NOT included!
    }),
  }
);
```

**🔴 ISSUE FOUND**: `project_selections` are NOT being sent in the API request body!

**Expected**: Should include `project_selections` in body:
```typescript
body: JSON.stringify({
  action: "approve",
  comment: comment,
  project_selections: project_selections  // ← MISSING!
})
```

### Phase 3: API Endpoint (Backend Receives)

**Location**: `api_gateway/routers/workflow/execution.py:299`

**Current Implementation**:
```python
@router.post("/{run_id}/steps/{step_id}/action")
async def execute_step_action(
    run_id: UUID,
    step_id: str,
    request: WorkflowStepActionRequest = Body(...),  # ← Contract doesn't include project_selections
    ...
):
```

**Contract**: `api_gateway/contracts/v1/workflow/execution.py:20`
```python
class WorkflowStepActionRequest(BaseRequest):
    action: Literal["approve", "reject", "hold", "release"]
    comment: Optional[str] = None
    reason: Optional[str] = None
    # ❌ project_selections NOT in contract!
```

**🔴 ISSUE FOUND**: API contract doesn't accept `project_selections`!

### Phase 4: Service Layer (Sends Signal)

**Location**: `core_platform/services/workflow/execution/step_orchestration_service.py:172`

**Current Implementation** (Lines 282-288):
```python
signal_data = {
    "step_id": target_step.step_definition_id,
    "decision": "approved",
    "user_id": str(user_id),
    "comment": comment,
    "timestamp": datetime.utcnow().isoformat()
    # ❌ project_selections NOT included!
}

await workflow_handle.signal("approval_decision", signal_data)
```

**🔴 ISSUE FOUND**: Signal doesn't include `project_selections`!

### Phase 5: Temporal Workflow (Receives Signal)

**Location**: `flow/temporal/workflows/helpers/approval_handler.py:19`

**Current Implementation** (Lines 72-89):
```python
decision = approval_decisions[step.id]

# Store project selections if provided
if decision.project_selections:  # ← Expects project_selections but signal doesn't send it!
    workflow_state.outputs[step.id]["project_selections"] = decision.project_selections
```

**ApprovalDecision Model**: `flow/temporal/models.py:169`
```python
class ApprovalDecision(BaseModel):
    step_id: str
    decision: str
    actor_id: Optional[UUID] = None
    comment: Optional[str] = None
    decided_at: Optional[datetime] = None
    project_selections: Optional[List[Dict[str, Any]]] = None  # ← Model supports it!
```

**✅ Model supports it, but signal doesn't send it!**

### Phase 6: Activity Call (Saves to Database)

**Location**: `flow/temporal/workflows/helpers/approval_handler.py:208-232`

**Current Implementation**:
```python
project_selections = decision.project_selections or []  # ← Empty if not in signal!

if is_cross_util_flow:
    allocation_result = await workflow.execute_activity(
        "save_cross_util_allocations",
        args=[{
            "step_id": step.id,
            "workflow_run_id": str(workflow_run_id),
            "project_selections": project_selections,  # ← Will be empty!
            "allocated_by": str(decision.actor_id),
            "context": workflow_state.context
        }],
        ...
    )
```

**🔴 ISSUE**: `project_selections` will be empty because signal doesn't send them!

### Phase 7: Activity Implementation (Updates Database)

**Location**: `flow/temporal/activities/capex_activities.py:20`

**Current Implementation** (Lines 48-268):
```python
@activity.defn(name="save_cross_util_allocations")
async def save_cross_util_allocations(params: Dict[str, Any]) -> Dict[str, Any]:
    project_selections = params.get("project_selections", []) or []

    # STEP 1: Determine resolver type
    resolver = 'source'  # or 'strategic'

    # STEP 2: Build enriched selections
    enriched_selections = []
    for selection in project_selections:
        # Enrich with project/department info
        ...

    # STEP 3: Update current_selections FIRST
    await selection_service.update_selections(
        request_id=cross_util_request_id,
        new_selections=enriched_selections,
        resolver=resolver,
        ...
    )

    # STEP 4: Create allocations from current_selections
    selections = cross_util_request.current_selections.get('selections', [])
    for selection in selections:
        allocation = CrossUtilizationAllocation(...)
        await allocation_repo.create(allocation)
```

**✅ This part is correct** - it updates `current_selections` first, then creates allocations.

## 🔴 CRITICAL GAPS IDENTIFIED

### Gap 1: Frontend Doesn't Send project_selections

**File**: `apps/admin/src/features/playbooks/capex/approvals/api/useApprovalsApi.ts`

**Issue**: `project_selections` are not included in API request body

**Fix Needed**:
```typescript
// In useApprovalAction mutation
body: JSON.stringify({
  action: action,
  comment: comment || reason || '',
  project_selections: additionalFields.project_selections || []  // ← ADD THIS
})
```

### Gap 2: API Contract Doesn't Accept project_selections

**File**: `api_gateway/contracts/v1/workflow/execution.py`

**Issue**: `WorkflowStepActionRequest` doesn't have `project_selections` field

**Fix Needed**:
```python
class WorkflowStepActionRequest(BaseRequest):
    action: Literal["approve", "reject", "hold", "release"]
    comment: Optional[str] = None
    reason: Optional[str] = None
    project_selections: Optional[List[Dict[str, Any]]] = None  # ← ADD THIS
```

### Gap 3: Service Doesn't Pass project_selections to Signal

**File**: `core_platform/services/workflow/execution/step_orchestration_service.py`

**Issue**: `approve_step()` method doesn't accept `project_selections` parameter

**Fix Needed**:
```python
async def approve_step(
    self,
    workflow_run_id: UUID,
    step_id: str,
    user_id: UUID,
    comment: Optional[str] = None,
    project_selections: Optional[List[Dict[str, Any]]] = None,  # ← ADD THIS
    ...
):
    signal_data = {
        "step_id": target_step.step_definition_id,
        "decision": "approved",
        "user_id": str(user_id),
        "comment": comment,
        "project_selections": project_selections,  # ← ADD THIS
        "timestamp": datetime.utcnow().isoformat()
    }
```

### Gap 4: API Endpoint Doesn't Extract project_selections

**File**: `api_gateway/routers/workflow/execution.py`

**Issue**: Endpoint doesn't extract `project_selections` from request

**Fix Needed**:
```python
if request.action == "approve":
    kwargs["comment"] = action_comment
    kwargs["project_selections"] = request.project_selections  # ← ADD THIS
```

## Complete Fixed Flow (After Fixes)

### 1. UI → API
```
CrossUtilAllocationDialog
  ↓ onSubmit({ selections, comment })
ApprovalWithProjectsDialog
  ↓ onSubmit({ project_selections: selections, comment })
useApprovalAction hook
  ↓ POST /workflows/runs/{id}/steps/{id}/action
  Body: { action: "approve", comment: "...", project_selections: [...] }
```

### 2. API → Service
```
execute_step_action endpoint
  ↓ Extracts project_selections from request
WorkflowStepOrchestrationService.approve_step()
  ↓ Accepts project_selections parameter
  ↓ Sends signal with project_selections
```

### 3. Service → Temporal
```
step_orchestration_service.approve_step()
  ↓ signal_data = { ..., project_selections: [...] }
  ↓ workflow_handle.signal("approval_decision", signal_data)
Temporal Workflow
  ↓ Receives signal
  ↓ Creates ApprovalDecision(project_selections=...)
```

### 4. Temporal → Activity
```
approval_handler.wait_for_approval_decision()
  ↓ decision.project_selections = [...]
  ↓ workflow_state.outputs[step.id]["project_selections"] = [...]
  ↓ Calls save_cross_util_allocations activity
  ↓ params = { project_selections: [...], ... }
```

### 5. Activity → Database
```
save_cross_util_allocations activity
  ↓ STEP 1: Determine resolver ('source' or 'strategic')
  ↓ STEP 2: Build enriched_selections from project_selections
  ↓ STEP 3: Update current_selections FIRST
     → SelectionUpdateService.update_selections()
     → Updates CrossUtilizationRequest.current_selections (JSONB)
     → Records in selection_history
  ↓ STEP 4: Create allocations from current_selections
     → Reads from updated current_selections
     → Creates CrossUtilizationAllocation records
  ↓ STEP 5: Reserve budgets
  ↓ Returns: { total_allocated, remaining_shortfall, ... }
```

### 6. Workflow Context Update
```
approval_handler (after activity)
  ↓ Updates workflow_state.context
  ↓ context["remaining_shortfall"] = allocation_result["remaining_shortfall"]
  ↓ context["total_allocated"] = allocation_result["total_allocated"]
```

### 7. Expansion (If Needed)
```
Next step: approval_chain with resolver='donors'
  ↓ ApprovalMatrixStrategy.expand()
  ↓ Reads current_selections from workflow_context
  ↓ Groups by department_id
  ↓ Clones template N times (one per donor dept)
  ↓ Creates StepRun entities
  ↓ Workflow reloads StepRuns
  ↓ Inserts children into execution queue
```

## Summary: Where Selections Are Saved

### ✅ Correct Flow (After Fixes)

1. **UI**: User selects projects → `CrossUtilSelection[]`
2. **API Request**: `POST /workflows/runs/{id}/steps/{id}/action` with `project_selections`
3. **Service**: Extracts `project_selections` → sends in Temporal signal
4. **Temporal**: Receives signal → stores in `ApprovalDecision.project_selections`
5. **Activity**: `save_cross_util_allocations` receives `project_selections`
6. **Database Update**:
   - **PRIMARY**: `CrossUtilizationRequest.current_selections` (JSONB) ← **Single Source of Truth**
   - **AUDIT**: `CrossUtilizationRequest.selection_history` (JSONB)
   - **DERIVED**: `CrossUtilizationAllocation` records (from current_selections)

### 🔴 Current Issues

1. **Frontend**: Doesn't send `project_selections` in API body
2. **API Contract**: Doesn't accept `project_selections`
3. **Service**: Doesn't pass `project_selections` to signal
4. **Result**: `project_selections` is always empty → no selections saved!

## Next Steps

1. **Fix Frontend**: Add `project_selections` to API request body
2. **Fix API Contract**: Add `project_selections` field to `WorkflowStepActionRequest`
3. **Fix Service**: Accept and pass `project_selections` to Temporal signal
4. **Test End-to-End**: Verify selections flow from UI → Database

