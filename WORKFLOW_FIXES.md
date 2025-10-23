# Workflow System Fixes - Complete Summary

## Problems Fixed

### 1. ❌ **"sql: no rows in result set"** Error

**Symptom:**
```
WARNING - Failed to send approval signal to Temporal: sql: no rows in result set
```

**Root Cause:**
Workflows were being created in the **database** but never started in **Temporal**.

When approvals/rejections tried to signal workflows:
- Code called: `client.get_workflow_handle(workflow_id)`
- Temporal searched its database for the workflow
- Found nothing → "no rows in result set"

**The Gap:**
`submission_service.py` created:
- ✅ WorkflowDefinition (database)
- ✅ WorkflowRun (database)
- ✅ StepRuns (database)
- ❌ **Missing: Actual Temporal workflow execution**

**Fix:**
Added `_start_temporal_workflow()` method to `submission_service.py` (lines 726-790):

```python
async def _start_temporal_workflow(
    self,
    workflow_def: WorkflowDefinition,
    workflow_run: WorkflowRun,
    proposal: CapExProposal
) -> Optional[str]:
    """Start the Temporal workflow for execution."""
    client = await get_temporal_client()

    temporal_workflow_id = f"capex-{proposal.proposal_no}-{workflow_run.id}"

    handle = await client.start_workflow(
        ConductorWorkflow.run,
        args=[workflow_definition, context],
        id=temporal_workflow_id,
        task_queue="workflow-queue"
    )

    return handle.id
```

And integrated it into the submission flow (lines 161-174):

```python
# 5. Start Temporal workflow (if available)
temporal_workflow_id = None
try:
    logger.info(f"🚀 [STEP 5/5] Starting Temporal workflow execution...")
    temporal_workflow_id = await self._start_temporal_workflow(
        workflow_def=workflow_def,
        workflow_run=workflow_run,
        proposal=proposal
    )
    logger.info(f"✅ Temporal workflow started: {temporal_workflow_id}")
except Exception as e:
    logger.warning(f"⚠️ Failed to start Temporal workflow: {e}")
    # Don't fail submission - database-only mode continues
```

---

### 2. ❌ **"object WorkflowHandle can't be used in 'await' expression"** Error

**Symptom:**
```
WARNING - Failed to send approval signal to Temporal:
object WorkflowHandle can't be used in 'await' expression
```

**Root Cause:**
Incorrect Temporal API usage - `get_workflow_handle()` is **SYNC**, not async!

**File:** `core_platform/services/workflow/execution/execution_service.py:754`

**Before (Wrong):**
```python
handle = await self._temporal_client.get_workflow_handle(
    workflow_id=str(workflow_run_id)
)
```

**After (Correct):**
```python
handle = self._temporal_client.get_workflow_handle(
    workflow_id=str(workflow_run_id)
)
```

**Why:**
- `get_workflow_handle()` just creates a reference (no network call) → SYNC
- `handle.signal()` sends data to Temporal (network call) → ASYNC

---

### 3. ❌ **Audit Event "account_id not found"** Warning

**Symptom:**
```
WARNING - Cannot emit audit event - account_id not found | event_type=proposal.held
```

**Root Cause:**
The `extract_account_id` lambda had wrong signature and returned `None`.

**File:** `core_platform/services/audit/decorators.py`

**Before:**
```python
extract_account_id: Callable[[args, kwargs], UUID]
# Signature: (args, kwargs) -> UUID

# Usage (WRONG):
extract_account_id=lambda args, kwargs: None  # Returns None!
```

**After:**
```python
extract_account_id: Callable[[args, kwargs, result], UUID]
# Signature: (args, kwargs, result) -> UUID

# Usage (CORRECT):
extract_account_id=lambda args, kwargs, result: result.data.get("account_id")
```

**Enhanced Default Behavior:**
Now tries multiple sources in order:
1. `kwargs.get("account_id")`
2. `args[1]` (positional parameter)
3. `result.data.get("account_id")` ← **NEW**

---

### 4. ❌ **ConductorWorkflow Argument Mismatch** Error

**Symptom:**
```
TypeError: ConductorWorkflow.run() takes 2 positional arguments but 3 were given
```

**Root Cause:**
`ConductorWorkflow.run()` expects a **single** `ConductorInput` object, but submission_service.py was passing **two separate arguments** (workflow_definition dict and context dict).

**File:** `core_platform/services/workflow/execution/submission_service.py:762-776`

**Before (Wrong):**
```python
handle = await client.start_workflow(
    ConductorWorkflow.run,
    args=[
        {
            "id": str(workflow_def.id),
            "name": workflow_def.name,
            # ... workflow definition dict
        },
        context  # Second argument!
    ],
    id=temporal_workflow_id,
    task_queue=TEMPORAL_TASK_QUEUE
)
```

**After (Correct):**
```python
from flow.temporal.workflows.conductor_workflow import ConductorWorkflow, ConductorInput

# Create ConductorInput object
conductor_input = ConductorInput(
    workflow_definition={
        "id": str(workflow_def.id),
        "name": workflow_def.name,
        "version": workflow_def.version,
        "description": workflow_def.description or "",
        "groups": []
    },
    context=context,
    workflow_run_id=str(workflow_run.id),
    account_id=str(proposal.account_id),
    user_id=str(proposal.created_by) if proposal.created_by else None
)

# Start workflow with single argument
handle = await client.start_workflow(
    ConductorWorkflow.run,
    args=[conductor_input],  # Single ConductorInput object
    id=temporal_workflow_id,
    task_queue=TEMPORAL_TASK_QUEUE
)
```

**Why:**
- ConductorWorkflow signature: `async def run(self, input_data: ConductorInput)` (conductor_workflow.py:237)
- Requires single `ConductorInput` dataclass instance
- Passing two separate dicts caused signature mismatch

---

### 5. ✅ **Removed MockTemporalClient**

**Why:**
Silent failures are worse than loud failures. Mock client gave false confidence.

**Before:**
```python
try:
    client = await Client.connect(...)
except Exception as e:
    logger.error(f"Failed to connect...")
    client = MockTemporalClient()  # Silent failure!
```

**After:**
```python
try:
    client = await Client.connect(...)
except Exception as e:
    logger.error(f"Failed to connect...")
    raise RuntimeError(
        "Cannot connect to Temporal server. "
        "Start it with: docker compose up -d temporal"
    )  # Loud failure!
```

**Result:**
System now **fails fast** when Temporal isn't available. Better to know immediately than silently not execute workflows.

---

## How It Works Now

### Complete Workflow Submission Flow

```
1. User submits proposal for approval
   │
   ↓
2. Router calls WorkflowSubmissionService.submit_proposal()
   │
   ├─→ Creates WorkflowDefinition (database)
   ├─→ Creates WorkflowRun (database)
   ├─→ Creates StepRuns (database)
   ├─→ Updates Proposal status
   ├─→ Commits to database
   │
   └─→ 🆕 Starts Temporal workflow execution
       │
       ├─→ Connects to Temporal server
       ├─→ Starts ConductorWorkflow with proposal context
       ├─→ Workflow ID: "capex-{proposal_no}-{run_id}"
       └─→ Task queue: "workflow-queue"
   │
   ↓
3. Temporal Worker picks up workflow
   │
   ├─→ Executes ConductorWorkflow.run()
   ├─→ Reads step definitions from database
   ├─→ Executes steps sequentially/parallel
   ├─→ Waits for approval signals
   │
   ↓
4. User approves/rejects via API
   │
   ├─→ Updates StepRun in database
   ├─→ Sends signal to Temporal workflow
   │   handle = client.get_workflow_handle(workflow_id)  # SYNC
   │   await handle.signal("approval_decision", data)    # ASYNC
   │
   ↓
5. Temporal workflow receives signal
   │
   ├─→ Continues execution based on decision
   ├─→ Moves to next step or completes
   └─→ Updates database via activities
```

---

## Files Changed

### 1. `core_platform/services/workflow/execution/submission_service.py`

**Lines 161-174:** Added Temporal workflow start integration
**Lines 726-790:** New `_start_temporal_workflow()` method
**Line 30:** Added `TEMPORAL_TASK_QUEUE` constant

### 2. `core_platform/services/workflow/execution/execution_service.py`

**Line 754:** Removed `await` from `get_workflow_handle()` call

### 3. `core_platform/services/audit/decorators.py`

**Lines 59-61:** Updated `extract_account_id` signature to include `result`
**Lines 155-177:** Enhanced default account_id extraction with 3-tier fallback

### 4. `core_platform/services/finance/capex/approval_service.py`

**Lines 252, 501, 1810, 1919:** Fixed `extract_account_id` lambda signatures

### 5. `flow/temporal/client.py`

**Lines 67-85:** Removed MockTemporalClient, added clear error messages

### 6. `flow/temporal/worker.py`

**Lines 115-131:** Fixed activity registration (removed non-existent activities)

---

## Testing Checklist

### ✅ Temporal Server
```bash
docker ps | grep temporal-server
# Should show: Up X seconds (healthy)
```

### ✅ Temporal Worker
```bash
# Terminal 1:
task worker

# Expected output:
# 🔄 Starting Temporal Worker...
# INFO - Connected to Temporal at localhost:7233
# INFO - Worker started successfully
```

### ✅ Submit Proposal
```bash
# Terminal 2:
task dev

# Submit a proposal, check logs for:
# 🚀 [STEP 5/5] Starting Temporal workflow execution...
# ✅ Temporal workflow started: capex-{proposal_no}-{uuid}
```

### ✅ Verify in Temporal UI
```bash
open http://localhost:8233
# Navigate to: Workflows → Running
# Should see: capex-{proposal_no}-{uuid}
```

### ✅ Approve/Reject
```bash
# Use API to approve/reject
# Check logs for:
# ✅ Successfully sent approved signal to Temporal workflow {id}
# (NOT: Failed to send approval signal)
```

---

## Troubleshooting

### Workflow Not Starting

**Error:** "Failed to start Temporal workflow"

**Check:**
```bash
# 1. Is Temporal running?
docker ps | grep temporal-server

# 2. Is worker running?
# Should have "task worker" in separate terminal

# 3. Check Temporal logs
docker logs temporal-server --tail 50
```

### Signal Not Sending

**Error:** "sql: no rows in result set"

**Cause:** Workflow not in Temporal (only in database)

**Check:**
```bash
# Search Temporal UI for workflow ID
open http://localhost:8233
```

### Worker Not Processing

**Symptom:** Workflow shows as "Running" but nothing happens

**Cause:** Worker not running or not registered

**Fix:**
```bash
# Restart worker
task worker

# Should see:
# INFO - Worker started successfully
# INFO - Polling for tasks on workflow-queue
```

---

## Architecture Summary

### Database-Only Mode (Temporal Disabled)
- ✅ Workflows created in database
- ✅ Manual step-by-step approval tracking
- ❌ No orchestration
- ❌ No automated flow
- ❌ No timeouts/retries

### Temporal Mode (Temporal Enabled)
- ✅ Workflows created in database
- ✅ Workflows started in Temporal
- ✅ Orchestration with ConductorWorkflow
- ✅ Automated flow based on signals
- ✅ Built-in timeouts/retries
- ✅ Visual monitoring via Temporal UI

---

## Next Steps

1. **Start Temporal Worker:**
   ```bash
   task worker
   ```

2. **Submit a Test Proposal**

3. **Monitor in Temporal UI:**
   ```bash
   open http://localhost:8233
   ```

4. **Approve/Reject and Watch Workflow Progress**

Now workflows will **actually execute** in Temporal! 🎉
