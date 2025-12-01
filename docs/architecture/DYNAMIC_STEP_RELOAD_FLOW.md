# Dynamic Step Reload Flow: Temporal ↔ Orchestration Logic

## Overview

When an `ApprovalChainStep` with a dynamic resolver (e.g., `resolver='donors'`) is encountered at runtime, it must be expanded into multiple concrete `ApprovalStep` instances. This document explains how the expansion and reload mechanism works between Temporal workflows and our orchestration logic.

## Key Concepts

### 1. **ApprovalChainStep (Template)**
- Stored in workflow definition (JSONB)
- Contains template information: `resolver`, `assignment`, `sla_hours`, etc.
- **NOT** a StepRun - it's a logical container
- Example: `{id: "approval_chain_donors", resolver: "donors", assignment: {role_code: "HOD"}}`

### 2. **ApprovalStep (Concrete)**
- Created at runtime by `ApprovalMatrixStrategy.expand()`
- One `ApprovalStep` per donor department (for `resolver='donors'`)
- Stored as `StepRun` entities in database
- Example: `[{id: "approval_hod_hr", department_id: "dept-1"}, {id: "approval_hod_it", department_id: "dept-2"}]`

### 3. **StepRun (Execution Entity)**
- Database entity representing a step to execute
- Created by `ApprovalChainExecutor.expand_and_create_steps()`
- Has `parent_group_id` linking to parent `ApprovalChainStep.id`
- Executed by Temporal workflow

## Complete Flow

### Phase 1: Workflow Definition Creation (Submission Time)

```
┌─────────────────────────────────────────────────────────────┐
│ 1. Workflow Definition Created                               │
│    Location: capex_workflow_resolution_service.py            │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ 2. ApprovalChainStep Template Created                        │
│    {                                                          │
│      id: "approval_chain_donors",                            │
│      type: "approval_chain",                                 │
│      resolver: "donors",                                      │
│      assignment: {role_code: "HOD", role_id: "uuid"},       │
│      strategy: "approval_matrix"                              │
│    }                                                          │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ 3. Workflow Definition Stored                                │
│    - Stored in WorkflowDefinition.definition (JSONB)         │
│    - Contains ApprovalChainStep template                     │
│    - NO StepRuns created yet (will be created at runtime)     │
└─────────────────────────────────────────────────────────────┘
```

### Phase 2: Workflow Execution (Runtime)

#### Step 1: Initial StepRun Load

**Location**: `definition_executor_workflow.py:189-218`

```python
# Workflow starts - load StepRuns ONCE
step_runs_result = await workflow.execute_activity(
    "get_step_runs_for_workflow_run",
    args=[{"workflow_run_id": str(self.workflow_run_id)}],
    ...
)
step_runs = step_runs_result.get("step_runs", [])
```

**At this point**:
- StepRuns list: `[trigger_step, approval_chain_placeholder, ...]`
- `approval_chain_placeholder` has `step_type = "approval_chain"`
- Child StepRuns **don't exist yet** (will be created during expansion)

#### Step 2: Execution Loop (While Loop for Dynamic Insertion)

**Location**: `definition_executor_workflow.py:223-338`

```python
# Use WHILE loop (not FOR loop) to allow dynamic insertion
index = 0
while index < len(step_runs):
    step_run_data = step_runs[index]
    step_type = step_run_data.get("step_type")

    # Execute step
    await self._execute_step_run(step_run_data, input)

    # After execution, check if expansion happened
    if step_type == "approval_chain":
        # RELOAD StepRuns to get newly created children
        ...
```

**Key**: `while` loop allows modifying `step_runs` list during iteration.

#### Step 3: ApprovalChainStep Detection & Expansion

**Location**: `definition_executor_workflow.py:593-654`

When workflow encounters `step_type == "approval_chain"`:

```python
if step.type.value == "approval_chain":
    # Expand via Temporal activity
    expansion_result = await workflow.execute_activity(
        "expand_approval_chain",
        args=[{
            "workflow_run_id": str(self.workflow_run_id),
            "step_id": step.id,
            "workflow_context": self.state.context,  # ← Contains current_selections!
            "entity_type": workflow_input.entity_type,
            "entity_id": str(workflow_input.entity_id),
            ...
        }],
        ...
    )

    expanded_step_ids = expansion_result.get("expanded_step_ids", [])
    # Mark parent as completed (logical container)
    await self._update_step_status(step_id=step.id, status="completed")
    return  # Don't execute as regular step
```

**What happens**:
1. Calls `expand_approval_chain` activity
2. Activity creates child StepRuns in database
3. Returns `expanded_step_ids`
4. Parent step marked as "completed" (it's a logical container)

#### Step 4: Expansion Activity (Database Write)

**Location**: `workflow_persistence.py:1620-1785`

```python
@activity.defn(name="expand_approval_chain")
async def expand_approval_chain(params: Dict[str, Any]) -> Dict[str, Any]:
    # 1. Load workflow definition
    workflow_definition = await load_workflow_definition(...)

    # 2. Find ApprovalChainStep template
    approval_chain_step_dict = find_in_definition(step_id)
    approval_chain_step = ApprovalChainStep(**approval_chain_step_dict)

    # 3. IDEMPOTENCY CHECK
    existing_step_runs = await check_existing_expansions(...)
    if existing_step_runs:
        return {"expanded_step_ids": [...], "already_expanded": True}

    # 4. Call ApprovalChainExecutor
    executor = ApprovalChainExecutor(session)
    expanded_step_runs = await executor.expand_and_create_steps(
        workflow_run_id=workflow_run_id,
        approval_chain_step_definition=approval_chain_step,
        workflow_context=workflow_context,  # ← Contains current_selections!
        ...
    )

    # 5. Commit to database
    await session.commit()

    return {
        "expanded_step_ids": [str(sr.id) for sr in expanded_step_runs],
        "expanded_count": len(expanded_step_runs)
    }
```

**What happens**:
1. Loads ApprovalChainStep template from workflow definition
2. Checks if already expanded (idempotent)
3. Calls `ApprovalChainExecutor.expand_and_create_steps()`
4. Creates StepRun entities in database
5. Commits transaction

#### Step 5: Strategy Expansion (Business Logic)

**Location**: `approval_chain_executor.py:55-180`

```python
async def expand_and_create_steps(...):
    # 1. Build StrategyContext
    strategy_context = StrategyContext(
        workflow_context=workflow_context,  # ← Contains current_selections!
        approval_chain_step=approval_chain_step_definition,
        entity_id=entity_id,
        entity_type=entity_type,
        ...
    )

    # 2. Resolve strategy
    strategy = strategy_resolver.resolve("approval_matrix")

    # 3. Expand into ApprovalStep instances
    expanded_configs: List[ApprovalStep] = await strategy.expand(strategy_context)

    # 4. Create StepRun entities for each ApprovalStep
    for approval_config in expanded_configs:
        step_run = StepRun(
            workflow_run_id=workflow_run_id,
            step_definition_id=f"{parent_id}_expanded_{approval_config.id}",
            step_name=approval_config.name,
            step_type="approval",
            status="pending",
            sequence=base_sequence + idx,
            context=approval_config.model_dump(),
            parent_group_id=approval_chain_step_definition.id  # ← Links to parent
        )
        await step_run_repo.create_entity(step_run)

    return expanded_step_runs
```

**What happens**:
1. Builds `StrategyContext` with workflow context (contains `current_selections`)
2. Resolves `ApprovalMatrixStrategy`
3. Calls `strategy.expand()` which:
   - Reads `current_selections` from `workflow_context`
   - Groups by donor department
   - Clones ApprovalChainStep template N times (one per department)
   - Returns `List[ApprovalStep]`
4. Creates `StepRun` entities for each `ApprovalStep`
5. Sets `parent_group_id` to link children to parent

#### Step 6: Strategy Expansion Details (ApprovalMatrixStrategy)

**Location**: `approval_matrix_strategy.py:76-203`

```python
async def expand(self, context: StrategyContext) -> List[ApprovalStep]:
    template = context.approval_chain_step  # ApprovalChainStep template
    resolver = template.resolver  # "donors"

    if resolver == 'donors':
        # Read from workflow_context (contains current_selections)
        donor_departments = await self._get_donor_departments(context)

        # Clone template for each donor department
        steps = []
        for dept in donor_departments:
            step = ApprovalStep(
                id=f"approval_{template.assignment.role_code}_{dept['id']}",
                name=f"{dept['name']} {template.assignment.role_name} Approval",
                assignment=template.assignment,  # Clone assignment
                metadata={
                    'resolver': 'donors',
                    'department_id': str(dept['id']),
                    'conditional': template.metadata.get('conditional'),
                    'when': template.metadata.get('when')
                }
            )
            steps.append(step)

        return steps
```

**What happens**:
1. Reads `current_selections` from `workflow_context` (via `_get_donor_departments()`)
2. Groups selections by `department_id`
3. Clones ApprovalChainStep template once per unique department
4. Returns `List[ApprovalStep]` (one per donor department)

#### Step 7: Reload StepRuns (Pick Up Children)

**Location**: `definition_executor_workflow.py:274-334`

After expansion activity completes:

```python
if step_type == "approval_chain":
    # Reload StepRuns from database
    step_runs_result = await workflow.execute_activity(
        "get_step_runs_for_workflow_run",
        args=[{"workflow_run_id": str(self.workflow_run_id)}],
        ...
    )

    updated_step_runs = step_runs_result.get("step_runs", [])

    # Find child StepRuns (by parent_group_id)
    child_step_runs = [
        sr for sr in updated_step_runs
        if sr.get("parent_group_id") == step_definition_id
        and sr.get("step_definition_id") not in [s.get("step_definition_id") for s in step_runs]
    ]

    if child_step_runs:
        # Sort by sequence
        child_step_runs.sort(key=lambda x: x.get("sequence", 0))

        # Insert children into execution queue RIGHT AFTER parent
        for child_step_run in reversed(child_step_runs):
            step_runs.insert(index + 1, child_step_run)

        # Update step_runs list
        step_runs = updated_step_runs

        # Re-index to continue from current position
        current_index = next(
            (i for i, sr in enumerate(step_runs)
             if sr.get("step_definition_id") == step_definition_id),
            index
        )
        index = current_index + 1
```

**What happens**:
1. Reloads ALL StepRuns from database (includes newly created children)
2. Finds child StepRuns by `parent_group_id == approval_chain_step.id`
3. Filters out children already in `step_runs` list (avoid duplicates)
4. Inserts children into execution queue right after parent
5. Updates `step_runs` list and re-indexes

#### Step 8: Continue Execution (Children Execute)

After reload, the `while` loop continues:

```python
# Loop continues with updated step_runs list
# Next iteration: index points to first child StepRun
while index < len(step_runs):
    step_run_data = step_runs[index]  # ← First child StepRun
    step_type = step_run_data.get("step_type")  # "approval"

    # Execute child approval step
    await self._execute_step_run(step_run_data, input)

    # Child step:
    # 1. Sends notification to approver
    # 2. Waits for approval decision (blocking)
    # 3. Continues after approval
```

**What happens**:
1. Next iteration picks up first child StepRun
2. Executes as normal approval step
3. Sends notification, waits for approval
4. Continues to next child StepRun

## Critical Dependencies

### 1. **Workflow Context Must Be Updated**

Before expansion, `workflow_context` must contain `current_selections`:

```python
# After Source HOD or SPG updates selections
workflow_state.context["remaining_shortfall"] = allocation_result.get("remaining_shortfall", 0)
workflow_state.context["cross_util_request_id"] = request_id
# current_selections is read from database by _get_donor_departments()
```

**Location**: `approval_handler.py:237`

### 2. **Idempotency**

Expansion is idempotent:

```python
# Check if already expanded
existing_step_runs = await session.execute(
    select(StepRun)
    .where(StepRun.workflow_run_id == workflow_run_id)
    .where(StepRun.parent_group_id == step_id)
)
if existing_step_runs:
    return {"expanded_step_ids": [...], "already_expanded": True}
```

**Why**: Temporal can retry activities. If expansion already happened, return existing StepRuns.

### 3. **Sequence Ordering**

Child StepRuns are inserted with correct sequence:

```python
sequence=base_sequence + idx + 1  # Increment for each child
```

**Why**: Ensures children execute in correct order after parent.

## Data Flow Diagram

```
┌─────────────────────────────────────────────────────────────┐
│ Temporal Workflow                                            │
│ ─────────────────────────────────────────────────────────── │
│ 1. Load StepRuns (initial)                                  │
│    step_runs = [trigger, approval_chain_donors, ...]         │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ 2. Execute approval_chain step                               │
│    → Calls expand_approval_chain activity                    │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ Activity: expand_approval_chain                              │
│ ─────────────────────────────────────────────────────────── │
│ 3. Load ApprovalChainStep template                          │
│    from WorkflowDefinition.definition                        │
│                                                              │
│ 4. Call ApprovalChainExecutor                                │
│    → Calls ApprovalMatrixStrategy.expand()                  │
│    → Reads current_selections from workflow_context          │
│    → Clones template N times (one per donor dept)            │
│    → Returns List[ApprovalStep]                             │
│                                                              │
│ 5. Create StepRun entities                                   │
│    → One StepRun per ApprovalStep                           │
│    → parent_group_id = approval_chain_step.id                │
│    → Commits to database                                     │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ Temporal Workflow (After Activity Returns)                  │
│ ─────────────────────────────────────────────────────────── │
│ 6. Reload StepRuns from database                            │
│    → Queries all StepRuns for workflow_run_id                │
│    → Finds children by parent_group_id                       │
│                                                              │
│ 7. Insert children into execution queue                     │
│    → Inserts after parent at index + 1                      │
│    → Updates step_runs list                                 │
│                                                              │
│ 8. Continue while loop                                       │
│    → Next iteration executes first child                    │
│    → Each child waits for approval                          │
└─────────────────────────────────────────────────────────────┘
```

## Key Points

### ✅ What Works Well

1. **Generic Design**: Works for any resolver type (donors, source, strategic, account)
2. **Idempotent**: Safe to retry expansion activity
3. **Dynamic**: Children created at runtime based on current state
4. **Ordered**: Sequence ensures correct execution order
5. **Traceable**: `parent_group_id` links children to parent

### ⚠️ Potential Issues

1. **Context Staleness**: If `workflow_context` is stale, expansion reads wrong data
   - **Solution**: Always update context after selection changes (already done)

2. **Race Conditions**: Multiple expansions could happen simultaneously
   - **Solution**: Idempotency check prevents duplicate StepRuns

3. **Reload Timing**: If reload happens before commit, children not found
   - **Solution**: Activity commits before returning (already done)

## Example: Donor HOD Expansion

### Before Expansion

**Workflow Definition**:
```json
{
  "id": "approval_chain_donors",
  "type": "approval_chain",
  "resolver": "donors",
  "assignment": {"role_code": "HOD", "role_id": "uuid"}
}
```

**StepRuns** (initial):
```python
[
  {"step_definition_id": "trigger", "step_type": "trigger"},
  {"step_definition_id": "approval_chain_donors", "step_type": "approval_chain"}
]
```

### After Expansion

**StepRuns** (after reload):
```python
[
  {"step_definition_id": "trigger", "step_type": "trigger"},
  {"step_definition_id": "approval_chain_donors", "step_type": "approval_chain", "status": "completed"},
  {"step_definition_id": "approval_chain_donors_expanded_approval_hod_hr",
   "step_type": "approval",
   "parent_group_id": "approval_chain_donors",
   "metadata": {"department_id": "dept-hr"}},
  {"step_definition_id": "approval_chain_donors_expanded_approval_hod_it",
   "step_type": "approval",
   "parent_group_id": "approval_chain_donors",
   "metadata": {"department_id": "dept-it"}}
]
```

## Summary

The dynamic step reload flow is a **cooperative design** between Temporal and our orchestration logic:

1. **Temporal**: Provides execution loop, activity calls, state management
2. **Orchestration**: Provides expansion logic, database writes, context management
3. **Reload Mechanism**: Explicit reload after expansion to pick up children
4. **While Loop**: Allows dynamic insertion of children into execution queue

This design enables **runtime expansion** based on current state (e.g., `current_selections`), making the workflow truly dynamic and configuration-driven.

