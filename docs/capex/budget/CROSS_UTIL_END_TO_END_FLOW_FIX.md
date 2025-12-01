# Cross-Utilization End-to-End Flow Fix

## Problem Statement

The `project_selections` from the UI were not flowing through the entire stack:
- ✅ UI collected selections correctly
- ❌ API contract didn't accept `project_selections`
- ❌ API endpoint didn't extract `project_selections`
- ❌ Service didn't include `project_selections` in Temporal signal
- ✅ Temporal workflow already handled `project_selections` correctly

## Solution: Fixed All 4 Gaps

### 1. API Contract (`api_gateway/contracts/v1/workflow/execution.py`)

**Added `project_selections` field to `WorkflowStepActionRequest`:**

```python
project_selections: Optional[List[Dict[str, Any]]] = Field(
    None,
    description="Project selections for cross-utilization approvals (e.g., [{\"project_id\": \"uuid\", \"project_name\": \"Project A\", \"amount\": 5.0}])"
)
```

**Why**: The contract now explicitly accepts project selections from the frontend.

### 2. API Endpoint (`api_gateway/routers/workflow/execution.py`)

**Extract and pass `project_selections` to service:**

```python
# Add action-specific parameters
if request.action == "approve":
    kwargs["comment"] = action_comment
    kwargs["project_selections"] = request.project_selections  # For cross-utilization approvals
```

**Why**: The endpoint now extracts `project_selections` from the request and passes it to the service.

### 3. Service (`core_platform/services/workflow/execution/step_orchestration_service.py`)

**Accept `project_selections` parameter and include in Temporal signal:**

```python
async def approve_step(
    self,
    workflow_run_id: UUID,
    step_id: str,
    user_id: UUID,
    comment: Optional[str] = None,
    project_selections: Optional[List[Dict[str, Any]]] = None,  # NEW
    account_id: Optional[UUID] = None,
    workspace_id: Optional[UUID] = None
) -> ServiceResult[Dict[str, Any]]:
    # ...
    signal_data = {
        "step_id": target_step.step_definition_id,
        "decision": "approved",
        "user_id": str(user_id),
        "comment": comment,
        "timestamp": datetime.utcnow().isoformat()
    }

    # Add project_selections if provided (for cross-utilization approvals)
    if project_selections:
        signal_data["project_selections"] = project_selections
        logger.info(f"💰 Including {len(project_selections)} project selections in approval signal")
```

**Why**: The service now accepts `project_selections` and includes it in the Temporal signal data.

### 4. Frontend (`apps/admin/src/features/playbooks/capex/approvals/api/useApprovalsApi.ts`)

**Include `project_selections` in request body:**

```typescript
// Build request body with all fields
const requestBody: Record<string, any> = {
  action: action,
  comment: comment || reason || '',
  reason: reason || comment || ''
};

// Include project_selections if provided (for cross-utilization approvals)
if (additionalFields.project_selections) {
  requestBody.project_selections = additionalFields.project_selections;
}

const response = await fetchClient(
  endpoint,
  {
    method: 'POST',
    body: JSON.stringify(requestBody),
  }
);
```

**Why**: The frontend now includes `project_selections` from `additionalFields` in the request body.

## Complete Data Flow

### UI → API → Service → Temporal → Activity → Database

1. **UI** (`ApprovalWithProjectsDialog.tsx`):
   - User selects projects and amounts
   - Calls `onSubmit({ project_selections: selections, comment })`

2. **Workflow Panel** (`WorkflowVerticalStepsPanel.tsx`):
   - Receives `project_selections` from dialog
   - Calls `onApprovalAction({ ...approval, project_selections, comment }, 'approve')`

3. **API Hook** (`useApprovalsApi.ts`):
   - Receives `project_selections` in `additionalFields`
   - Includes in request body: `{ action: 'approve', comment: '...', project_selections: [...] }`

4. **API Endpoint** (`api_gateway/routers/workflow/execution.py`):
   - Extracts `project_selections` from request
   - Passes to service: `approve_step(..., project_selections=request.project_selections)`

5. **Service** (`step_orchestration_service.py`):
   - Includes in Temporal signal: `signal_data["project_selections"] = project_selections`

6. **Temporal Workflow** (`definition_executor_workflow.py`):
   - Receives signal with `project_selections`
   - Creates `ApprovalDecision(project_selections=decision.get("project_selections"))`

7. **Approval Handler** (`approval_handler.py`):
   - Stores in outputs: `workflow_state.outputs[step.id]["project_selections"] = decision.project_selections`

8. **Activity** (`capex_activities.py`):
   - Reads from outputs: `project_selections = workflow_outputs.get(step_id, {}).get("project_selections", [])`
   - Updates `current_selections` via `SelectionUpdateService`
   - Creates `CrossUtilizationAllocation` records

## Testing Checklist

### End-to-End Test Flow

1. **Create Cross-Utilization Request**:
   - Initiator creates request with shortfall
   - Initiator makes initial project selections
   - ✅ Verify `current_selections` populated

2. **Source HOD Approval**:
   - Source HOD opens approval dialog
   - Source HOD modifies project selections
   - Source HOD approves
   - ✅ Verify `current_selections` updated with Source HOD selections
   - ✅ Verify `selection_history` records Source HOD change
   - ✅ Verify `CrossUtilizationAllocation` records match `current_selections`

3. **SPG Approval** (if conditional step executes):
   - SPG opens approval dialog
   - SPG modifies project selections
   - SPG approves
   - ✅ Verify `current_selections` updated with SPG selections
   - ✅ Verify `selection_history` records SPG change
   - ✅ Verify `CrossUtilizationAllocation` records match `current_selections`

4. **Donor HOD Expansion**:
   - After Source HOD or SPG approval, workflow expands donor HOD steps
   - ✅ Verify `ApprovalMatrixStrategy._get_donor_departments()` reads from `current_selections`
   - ✅ Verify donor HOD steps created for correct departments

5. **Donor HOD Approval**:
   - Donor HOD opens approval dialog
   - Donor HOD modifies project selections (if allowed)
   - Donor HOD approves
   - ✅ Verify `current_selections` updated with Donor HOD selections
   - ✅ Verify `selection_history` records Donor HOD change
   - ✅ Verify `CrossUtilizationAllocation` records match `current_selections`

## Key Files Modified

1. ✅ `api_gateway/contracts/v1/workflow/execution.py` - Added `project_selections` field
2. ✅ `api_gateway/routers/workflow/execution.py` - Extract and pass `project_selections`
3. ✅ `core_platform/services/workflow/execution/step_orchestration_service.py` - Accept and include in signal
4. ✅ `apps/admin/src/features/playbooks/capex/approvals/api/useApprovalsApi.ts` - Include in request body

## Verification Points

- ✅ API contract validates `project_selections` as optional field
- ✅ API endpoint extracts `project_selections` from request
- ✅ Service includes `project_selections` in Temporal signal
- ✅ Temporal workflow receives `project_selections` in signal
- ✅ Approval handler stores `project_selections` in outputs
- ✅ Activity reads `project_selections` from outputs
- ✅ `SelectionUpdateService` updates `current_selections` with selections
- ✅ `CrossUtilizationAllocation` records derived from `current_selections`

## Next Steps

1. **Test End-to-End**: Run the complete flow from UI to database
2. **Verify Idempotency**: Ensure Temporal retries don't create duplicate data
3. **Verify Expansion**: Ensure donor HOD steps read from updated `current_selections`
4. **Monitor Logs**: Check for `💰 Including X project selections in approval signal` messages

