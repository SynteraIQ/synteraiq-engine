# Critical Issue: Approval Chain Expansion at Runtime in Temporal Workflow

## Problem Statement

When a placeholder `approval_chain` StepRun is expanded at runtime in the Temporal workflow, the newly created child StepRuns are **NOT automatically executed**. The workflow continues with the next step in the original list, leaving the child StepRuns unexecuted.

## Current Flow Analysis

### Step 1: Workflow Loads StepRuns (Once)
**Location**: `definition_executor_workflow.py:188-206`

```python
# Query step_runs from database (already created at submission time, ordered by sequence)
# This is the source of truth for execution - approval chains are already expanded
step_runs_result = await workflow.execute_activity(
    "get_step_runs_for_workflow_run",
    args=[{"workflow_run_id": str(self.workflow_run_id)}],
    ...
)
step_runs = step_runs_result.get("step_runs", [])
```

**Issue**: StepRuns are loaded **once** at the start of workflow execution.

### Step 2: Workflow Iterates Through Fixed List
**Location**: `definition_executor_workflow.py:221-266`

```python
# Execute step_runs in sequence (already ordered by sequence from database)
for index, step_run_data in enumerate(step_runs):
    # ... execute each step_run ...
    await self._execute_step_run(step_run_data, input)
```

**Issue**: The workflow iterates through a **fixed list** that was loaded at the start. It does not reload StepRuns after expansion.

### Step 3: Approval Chain Expansion
**Location**: `step_executor.py:302-409`

When an `approval_chain` StepRun is encountered:

1. Calls `execute_approval_chain_expansion()`
2. Which calls `expand_approval_chain` activity
3. Activity creates child StepRuns in database via `ApprovalChainExecutor.expand_and_create_steps()`
4. Returns `expanded_step_ids` to workflow

**Comment in code** (line 386-388):
```python
# Return "in_progress" status immediately after expansion
# The main workflow executor will handle executing each expanded step sequentially
# Each approval step will be executed through the normal workflow step execution flow
```

**Issue**: This comment is **misleading**. The main workflow executor **does NOT** automatically execute the newly created child StepRuns because:
- It's iterating through a fixed list (`step_runs`)
- The child StepRuns are not in that list
- The workflow doesn't reload StepRuns after expansion

### Step 4: Workflow Continues
After expansion completes, the workflow:
- Marks the placeholder StepRun as "in_progress"
- Continues to the **next step** in the original `step_runs` list
- **Child StepRuns are never executed**

## Impact

### For Donor HOD Expansion:
1. ✅ Placeholder StepRun is created at submission (`resolver == 'donors'`)
2. ✅ Workflow executes placeholder StepRun
3. ✅ Expansion creates child StepRuns for each donor HOD in database
4. ❌ **Child StepRuns are NEVER executed** - workflow continues to next step
5. ❌ Donor HOD approvals never happen

## Solutions

### Solution 1: Execute Child StepRuns Immediately (Recommended)

After expansion, immediately execute the child StepRuns within the expansion function:

**Modify**: `step_executor.py::execute_approval_chain_expansion()`

```python
async def execute_approval_chain_expansion(...):
    # ... expansion logic ...
    expanded_step_ids = expansion_result.get("expanded_step_ids", [])
    
    if not expanded_step_ids:
        return StepExecutionResult(...)  # skipped
    
    # Execute each child StepRun immediately
    executed_results = []
    for step_id in expanded_step_ids:
        # Load child StepRun from database
        child_step_run_data = await workflow.execute_activity(
            "load_step_for_execution",
            args=[{"workflow_run_id": str(workflow_run_id), "step_id": step_id}],
            ...
        )
        
        # Convert to Step object
        step_config = {
            "id": child_step_run_data["step_id"],
            "name": child_step_run_data["step_name"],
            "type": child_step_run_data["step_type"],
            ...
        }
        child_step = Step.from_dict(step_config)
        
        # Execute child step
        child_result = await execute_step_with_agent(
            step=child_step,
            workflow_run_id=workflow_run_id,
            workflow_input=workflow_input,
            workflow_state=workflow_state,
            approval_decisions=approval_decisions,
            wait_for_approval_func=wait_for_approval_func
        )
        executed_results.append(child_result)
    
    # Return aggregate result
    return StepExecutionResult(
        step_id=step.id,
        status="completed" if all(r.status == "completed" for r in executed_results) else "in_progress",
        outputs={"expanded_results": executed_results},
        ...
    )
```

**Pros**:
- ✅ Child StepRuns execute immediately
- ✅ No need to reload StepRuns
- ✅ Sequential execution (respects sequence ordering)

**Cons**:
- ⚠️ More complex expansion logic
- ⚠️ Expansion function becomes longer

---

### Solution 2: Reload StepRuns After Expansion

After expansion, reload StepRuns from database and insert child StepRuns into execution queue:

**Modify**: `definition_executor_workflow.py::run()`

```python
# Execute step_runs in sequence (already ordered by sequence from database)
for index, step_run_data in enumerate(step_runs):
    # ... execute step_run ...
    result = await self._execute_step_run(step_run_data, input)
    
    # Check if step was expanded (approval_chain)
    if result.status == "in_progress" and "expanded_step_ids" in result.outputs:
        # Reload StepRuns to get newly created child StepRuns
        step_runs_result = await workflow.execute_activity(
            "get_step_runs_for_workflow_run",
            args=[{"workflow_run_id": str(self.workflow_run_id)}],
            ...
        )
        step_runs = step_runs_result.get("step_runs", [])
        
        # Re-index to continue from current position
        # Find child StepRuns by parent_group_id and insert them into queue
        child_step_runs = [sr for sr in step_runs 
                          if sr.get("parent_group_id") == step_run_data.get("step_definition_id")]
        
        # Sort by sequence
        child_step_runs.sort(key=lambda x: x.get("sequence", 0))
        
        # Insert child StepRuns into current execution queue
        # Continue loop to execute them
        for child_step_run in child_step_runs:
            await self._execute_step_run(child_step_run, input)
```

**Pros**:
- ✅ Separation of concerns (expansion vs execution)
- ✅ Consistent with existing architecture

**Cons**:
- ⚠️ More complex workflow loop logic
- ⚠️ Need to handle insertion into execution queue
- ⚠️ Potential issues with sequence ordering

---

### Solution 3: Don't Create Placeholder StepRun for Donors (Alternative)

Instead of creating a placeholder StepRun at submission, **don't create any StepRun** for `resolver == 'donors'`. Instead, expand at runtime and inject child StepRuns into workflow.

**Modify**: `workflow_submission_service.py::_expand_approval_chain_step()`

```python
if resolver_code == "donors":
    # Don't create placeholder StepRun
    # Instead, mark that expansion is needed at runtime
    # Skip creating StepRun for this level
    logger.info("Donor expansion deferred to runtime - no placeholder StepRun created")
    continue  # Skip this level
```

Then in Temporal workflow, check workflow definition for approval_chain steps that need runtime expansion.

**Pros**:
- ✅ Cleaner separation (no placeholder StepRuns)

**Cons**:
- ⚠️ Requires significant refactoring
- ⚠️ Need to scan workflow definition during execution
- ⚠️ Less explicit tracking

---

## Recommendation

**Use Solution 1** (Execute Child StepRuns Immediately):

1. ✅ Simplest to implement
2. ✅ Clear execution flow
3. ✅ Respects sequence ordering
4. ✅ No need to modify workflow loop logic
5. ✅ Child StepRuns execute as part of expansion

## Implementation Plan

1. **Modify `execute_approval_chain_expansion()`**:
   - After expansion, load each child StepRun
   - Execute each child StepRun immediately
   - Aggregate results

2. **Handle Sequence Ordering**:
   - Child StepRuns should execute in sequence order
   - Use `sequence` field from StepRun entity

3. **Handle Parallel vs Sequential**:
   - Check `expanded_steps_execution` metadata
   - If `parallel`: Execute all children concurrently
   - If `sequential`: Execute children one by one

4. **Error Handling**:
   - If expansion fails: Mark placeholder as failed
   - If child execution fails: Mark specific child as failed, continue with others

5. **Testing**:
   - Test with single donor department
   - Test with multiple donor departments (parallel execution)
   - Test with expansion failure
   - Test with child execution failure

---

**Last Updated**: 2025-01-27

