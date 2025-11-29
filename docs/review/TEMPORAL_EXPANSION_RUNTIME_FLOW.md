# Temporal Workflow Expansion Runtime Flow

## Problem

When a placeholder `approval_chain` StepRun is expanded at runtime, child StepRuns are created in the database. The workflow needs to:
1. Detect that expansion happened
2. Reload StepRuns from database
3. Execute the newly created child StepRuns
4. Each child StepRun will send notifications and **wait for approval** (blocking)

## Current Implementation

### Step 1: Placeholder StepRun Execution

When the workflow encounters a placeholder StepRun with `step_type = 'approval_chain'`:

```python
# definition_executor_workflow.py:266
await self._execute_step_run(step_run_data, input)
```

### Step 2: Expansion Happens

Inside `_execute_step_run` → `_execute_step` → `execute_step_with_agent`:

1. Detects `step_type == 'approval_chain'`
2. Calls `execute_approval_chain_expansion()`
3. Which calls `expand_approval_chain` activity
4. Activity creates child StepRuns in database
5. Returns `expanded_step_ids`

### Step 3: After Expansion

**Current Code**: The workflow continues to the next step in the original list. ❌

**Needed**: Reload StepRuns and execute newly created child StepRuns.

## Solution: Reload After Expansion

### Modified Flow

1. **Execute placeholder StepRun**
   - Calls expansion activity
   - Child StepRuns created in database
   - Returns from expansion

2. **After execution, check if expansion happened**
   - If `step_type == 'approval_chain'`, reload StepRuns
   - Find child StepRuns by `parent_group_id`
   - Insert them into execution queue

3. **Continue loop**
   - Child StepRuns execute in normal flow
   - Each approval step:
     - Sends notification
     - **Waits for approval** (blocks)
     - Continues after approval

### Implementation

**Modified Code** (already implemented in `definition_executor_workflow.py:272-338`):

```python
# After executing step_run
if step_type == "approval_chain":
    # Reload StepRuns from database
    updated_step_runs = await workflow.execute_activity("get_step_runs_for_workflow_run", ...)

    # Find child StepRuns
    child_step_runs = [sr for sr in updated_step_runs
                      if sr.get("parent_group_id") == step_definition_id]

    # Insert into execution queue
    for child_step_run in reversed(child_step_runs):
        step_runs.insert(index + 1, child_step_run)

    # Update list and continue
    step_runs = updated_step_runs
```

## How Approval Waiting Works

### For Sequential Execution

If child StepRuns execute sequentially:
```
Step 1: Send notification → Wait for approval → Continue
Step 2: Send notification → Wait for approval → Continue
...
```

**Issue**: Step 2 won't even send notification until Step 1 is approved.

### For Parallel Execution (Donor HODs)

For donor HOD approvals, we want all to be waiting simultaneously:

**Option A: Sequential Start, Parallel Wait**
```
All Steps: Send notifications (sequentially)
All Steps: Wait for approvals (in parallel)
```

**Current Implementation**: Steps execute sequentially, so they wait sequentially.

**Needed**: For parallel execution, we need to:
1. Start all steps (send notifications) without waiting
2. Then wait for all approvals

But this is complex because `execute_step_with_agent()` blocks on `wait_for_approval_func()`.

**Option B: Let All Steps Execute in Loop (They'll Wait Sequentially)**

If we insert all child StepRuns into the loop:
```
Loop iteration 1: Execute child StepRun 1 → Sends notification → Waits for approval (BLOCKS)
Loop iteration 2: Execute child StepRun 2 → Sends notification → Waits for approval (BLOCKS)
...
```

This still executes sequentially, not in parallel.

**Option C: True Parallel Execution**

To have all donor HODs waiting in parallel:
- Start all child steps simultaneously (all send notifications)
- Wait for all approvals in parallel

This requires special handling for parallel approval steps.

## Current Behavior

With the current implementation:
1. ✅ Expansion creates child StepRuns
2. ✅ Workflow reloads StepRuns
3. ✅ Child StepRuns are inserted into execution queue
4. ✅ Child StepRuns execute in sequence
5. ⚠️ Each child StepRun waits for approval before next starts

**For Donor HODs**: This means:
- Donor HOD 1 receives notification and waits
- Only after approval, Donor HOD 2 receives notification
- Not true parallel execution

## Question: Is Sequential Waiting OK for Donor HODs?

**Current Behavior**: Sequential (one at a time)

**Desired Behavior**: Parallel (all waiting at same time)

If parallel is required, we need additional logic to:
1. Start all child steps (send notifications) without waiting
2. Wait for all approvals in parallel

But this requires changing how approval steps work.

## Recommendation

**For now**: Accept sequential execution:
- All child StepRuns will execute
- Each will send notification and wait for approval
- They execute one after another

**For parallel execution** (future enhancement):
- Need to modify approval step execution to support "start but don't wait"
- Or implement parallel approval waiting logic

---

**Last Updated**: 2025-01-27

