# How Temporal Handles Runtime Expansion

## Key Point

**Temporal doesn't "understand" expansion automatically** - it's **explicit code logic** we added to the workflow executor.

## The Flow

### Step 1: Initial Load

When workflow starts, it loads StepRuns **once**:

```python
# definition_executor_workflow.py:189-218
step_runs_result = await workflow.execute_activity(
    "get_step_runs_for_workflow_run",
    args=[{"workflow_run_id": str(self.workflow_run_id)}],
    ...
)
step_runs = step_runs_result.get("step_runs", [])
```

At this point:
- StepRuns list contains: `[trigger_step, approval_chain_placeholder, ...]`
- Child StepRuns **don't exist yet** (they'll be created during expansion)

### Step 2: Execution Loop

The workflow uses a **`while` loop** (not `for` loop) to allow dynamic insertion:

```python
# definition_executor_workflow.py:223-224
index = 0
while index < len(step_runs):
    step_run_data = step_runs[index]
    step_type = step_run_data.get("step_type")
    # ...
```

**Key**: `while` loop allows us to modify `step_runs` list during iteration.

### Step 3: Execute Placeholder Step

When workflow encounters `approval_chain` StepRun:

```python
# definition_executor_workflow.py:270
await self._execute_step_run(step_run_data, input)
```

This calls:
1. `_execute_step_run()` → loads Step from database
2. `_execute_step()` → converts to Step object
3. `execute_step_with_agent()` → detects `step_type == "approval_chain"`
4. `execute_approval_chain_expansion()` → calls expansion activity
5. **Activity creates child StepRuns in database** ✅

At this point:
- Child StepRuns exist in database
- But they're **NOT in the `step_runs` list** yet
- Workflow continues with original list

### Step 4: Explicit Detection & Reload

After executing the step, we **explicitly check** if it was an approval_chain:

```python
# definition_executor_workflow.py:274
if step_type == "approval_chain":
    # Reload StepRuns from database
    step_runs_result = await workflow.execute_activity(
        "get_step_runs_for_workflow_run",
        ...
    )
    updated_step_runs = step_runs_result.get("step_runs", [])
```

This is **explicit detection** - we check the `step_type` we saw before execution.

### Step 5: Find Child StepRuns

We find child StepRuns by `parent_group_id`:

```python
# definition_executor_workflow.py:298-302
child_step_runs = [
    sr for sr in updated_step_runs
    if sr.get("parent_group_id") == step_definition_id
    and sr.get("step_definition_id") not in [s.get("step_definition_id") for s in step_runs]
]
```

This filters:
- StepRuns with matching `parent_group_id` (children of the placeholder)
- That are NOT already in the current list (newly created)

### Step 6: Insert into Execution Queue

We insert child StepRuns right after the parent:

```python
# definition_executor_workflow.py:319-320
for child_step_run in reversed(child_step_runs):
    step_runs.insert(index + 1, child_step_run)
```

This:
- Inserts children at position `index + 1` (right after parent)
- Inserts in reverse order so they execute in sequence order
- **Modifies the `step_runs` list** - which is why we use `while` loop

### Step 7: Update List & Continue

We update the list and continue:

```python
# definition_executor_workflow.py:327-334
step_runs = updated_step_runs  # Use full list from database
current_index = next(
    (i for i, sr in enumerate(step_runs) if sr.get("step_definition_id") == step_definition_id),
    index
)
index = current_index + 1  # Continue after parent step
```

This:
- Updates `step_runs` to include all StepRuns from database
- Finds current position in updated list
- Continues loop (child StepRuns are now in the queue)

### Step 8: Execute Child StepRuns

The loop continues, and child StepRuns execute normally:

```python
# Loop continues...
index += 1  # Moves to first child StepRun
# ... executes child StepRun
# ... sends notification
# ... waits for approval (blocks)
# ... continues after approval
index += 1  # Moves to next child StepRun
# ... repeats
```

## Why This Works

1. **`while` loop**: Allows dynamic modification of `step_runs` list
2. **Explicit detection**: We check `step_type == "approval_chain"` after execution
3. **Explicit reload**: We call activity to reload StepRuns from database
4. **Explicit insertion**: We insert child StepRuns into execution queue
5. **Explicit continuation**: We update index and continue loop

## What Temporal Sees

From Temporal's perspective:

1. **Workflow executes code** - it doesn't "know" about expansion
2. **Code calls activities** - `expand_approval_chain` creates child StepRuns in database
3. **Code reloads StepRuns** - `get_step_runs_for_workflow_run` activity returns updated list
4. **Code modifies execution queue** - inserts child StepRuns into list
5. **Code continues loop** - executes child StepRuns one by one

**Temporal just executes our code** - all the "understanding" is in our explicit logic.

## Visual Flow

```
Initial State:
step_runs = [trigger, approval_chain_placeholder, next_step]
                ↓
        Execute approval_chain_placeholder
                ↓
    [Activity] Creates child StepRuns in DB
                ↓
    Check: step_type == "approval_chain"? YES
                ↓
    [Activity] Reload StepRuns from DB
                ↓
    Find: child_step_runs = [child1, child2, child3]
                ↓
    Insert: step_runs.insert(index + 1, child1, child2, child3)
                ↓
Updated State:
step_runs = [trigger, approval_chain_placeholder, child1, child2, child3, next_step]
                ↓
    Continue loop → Execute child1 → Wait for approval
                ↓
    Continue loop → Execute child2 → Wait for approval
                ↓
    Continue loop → Execute child3 → Wait for approval
                ↓
    Continue loop → Execute next_step
```

## Summary

**How does Temporal understand this?**

**Answer**: It doesn't - we handle it explicitly through:
1. ✅ `while` loop for dynamic list modification
2. ✅ Explicit check for `step_type == "approval_chain"`
3. ✅ Explicit reload of StepRuns from database
4. ✅ Explicit insertion of child StepRuns into queue
5. ✅ Explicit continuation of execution loop

Temporal just executes our code - all the logic is in the workflow implementation.

---

**Last Updated**: 2025-01-27

