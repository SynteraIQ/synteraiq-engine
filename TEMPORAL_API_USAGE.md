# Temporal Python Client API Usage

## Common Methods and Their Correct Usage

### ✅ Correct Usage

```python
from temporalio.client import Client

# 1. Connect to Temporal (ASYNC)
client = await Client.connect("localhost:7233", namespace="default")

# 2. Get workflow handle (SYNC - no await!)
handle = client.get_workflow_handle(workflow_id="my-workflow-123")
# ❌ WRONG: handle = await client.get_workflow_handle(...)

# 3. Signal a workflow (ASYNC)
await handle.signal("approval_decision", {"approved": True})

# 4. Query a workflow (ASYNC)
result = await handle.query("get_status")

# 5. Start a workflow (ASYNC)
handle = await client.start_workflow(
    MyWorkflow.run,
    args=["arg1", "arg2"],
    id="workflow-123",
    task_queue="my-queue"
)

# 6. List workflows (ASYNC iterator)
async for workflow in client.list_workflows("ExecutionStatus='Running'"):
    print(f"Workflow: {workflow.id}")
```

### ❌ Common Mistakes

```python
# WRONG - get_workflow_handle is NOT async
handle = await client.get_workflow_handle(workflow_id)
# Error: object WorkflowHandle can't be used in 'await' expression

# RIGHT
handle = client.get_workflow_handle(workflow_id)

# -------------------------

# WRONG - signal IS async, MUST await
handle.signal("my_signal", data)
# Warning: coroutine was never awaited

# RIGHT
await handle.signal("my_signal", data)
```

## Quick Reference Table

| Method | Async? | Usage |
|--------|--------|-------|
| `Client.connect()` | ✅ Yes | `client = await Client.connect(...)` |
| `client.get_workflow_handle()` | ❌ No | `handle = client.get_workflow_handle(...)` |
| `client.start_workflow()` | ✅ Yes | `handle = await client.start_workflow(...)` |
| `client.list_workflows()` | ✅ Yes (iter) | `async for w in client.list_workflows(...)` |
| `handle.signal()` | ✅ Yes | `await handle.signal(...)` |
| `handle.query()` | ✅ Yes | `result = await handle.query(...)` |
| `handle.result()` | ✅ Yes | `result = await handle.result()` |
| `handle.describe()` | ✅ Yes | `info = await handle.describe()` |
| `handle.cancel()` | ✅ Yes | `await handle.cancel()` |
| `handle.terminate()` | ✅ Yes | `await handle.terminate()` |

## Rule of Thumb

**Getting a handle = SYNC (no await)**
- `get_workflow_handle()` just creates a handle object
- It doesn't make any network calls
- Like getting a reference/pointer

**Using a handle = ASYNC (await)**
- `signal()`, `query()`, `result()`, `cancel()`, etc.
- These make actual network calls to Temporal server
- Must be awaited

## Fixed Issues

### Issue: "object WorkflowHandle can't be used in 'await' expression"

**File:** `/Users/sudha/GMR/CapEX/synteraiq-engine/core_platform/services/workflow/execution/execution_service.py:754`

**Before (wrong):**
```python
handle = await self._temporal_client.get_workflow_handle(
    workflow_id=str(workflow_run_id)
)
```

**After (correct):**
```python
handle = self._temporal_client.get_workflow_handle(
    workflow_id=str(workflow_run_id)
)
```

**Why it failed:**
- `get_workflow_handle()` is a synchronous method
- Using `await` on a non-async function causes this error
- Python tries to await a regular object, which fails

**How to remember:**
- **Get** handle = sync (no network call)
- **Use** handle = async (network call to Temporal)

## Testing Connection

```python
import asyncio
from temporalio.client import Client

async def test_temporal():
    # Connect (async)
    client = await Client.connect("localhost:7233")

    # Get handle (sync - no await)
    handle = client.get_workflow_handle("test-workflow-id")

    # Signal workflow (async - await)
    try:
        await handle.signal("test_signal", {"data": "value"})
        print("✅ Signal sent successfully")
    except Exception as e:
        print(f"❌ Failed: {e}")

asyncio.run(test_temporal())
```

## See Also

- [Temporal Python SDK Documentation](https://docs.temporal.io/develop/python)
- [Client API Reference](https://python.temporal.io/temporalio.client.Client.html)
