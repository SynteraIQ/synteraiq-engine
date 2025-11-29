# Workflow Definition to Temporal Execution Flow

This document describes the complete flow from creating a `WorkflowDefinition` through Temporal workflow execution, including how `WorkflowRun` and `StepRun` entities are created and executed.

## Table of Contents

1. [Phase 1: Workflow Definition Creation](#phase-1-workflow-definition-creation)
2. [Phase 2: Workflow Submission](#phase-2-workflow-submission)
3. [Phase 3: Temporal Workflow Execution](#phase-3-temporal-workflow-execution)
4. [Key Architecture Decisions](#key-architecture-decisions)
5. [Files Reference](#files-reference)
6. [Review Questions](#review-questions)

---

## Phase 1: Workflow Definition Creation

**Location**: `core_platform/services/finance/capex/workflow/capex_workflow_resolution_service.py::create_workflow_definition_for_proposal()`

### Step-by-Step Process

#### 1. Create CrossUtilizationRequest (if cross-util proposal)

- Creates `CrossUtilizationRequest` entity
- Links to proposal via `triggering_entity_id`
- Stores requested amount, fiscal year, requesting department

#### 2. Match Approval Matrix

- Calls `_match_approval_matrix()` to find matching matrix based on:
  - `requires_cross_util` (checkbox filter - checked first)
  - `category`
  - `amount_min` <= proposal.amount < `amount_max` (exclusive upper bound)
  - `cross_util_type` (if applicable)

#### 3. Create Trigger Step

- Creates `ApprovalStep` with:
  - `id="trigger_submit"`
  - `name="Proposal Submitted"`
  - `type="trigger"`
- Auto-completes immediately (status="completed" at submission)

#### 4. Resolve Approval Steps from Matrix

- Calls `_resolve_approval_steps()` which:
  - Iterates through `matrix.approval_levels`
  - For each level:
    - If `resolver == 'donors'` → creates `ApprovalChainStep` (dynamic expansion at runtime)
    - Otherwise → creates `ApprovalStep` (concrete step)
  - Returns mixed list: `[ApprovalStep, ApprovalChainStep, ApprovalStep, ...]`

**Key Point**: Each approval level can independently decide its step type based on its resolver.

#### 5. Combine Steps

- Final workflow definition structure:
  ```
  [
    trigger_step,
    ...approval_steps  # Mix of ApprovalStep and ApprovalChainStep
  ]
  ```

#### 6. Create WorkflowDefinition Entity

- Stores definition as JSON in `workflow_definitions.definition` field
- Entity fields:
  - `id`: UUID
  - `name`: Generated name (e.g., "WF_PROPOSAL_123")
  - `version`: Auto-incremented
  - `definition`: JSON containing steps structure
  - `entity_type`: "capex_proposal"
- Returns entity for submission

---

## Phase 2: Workflow Submission

**Location**: `core_platform/services/finance/capex/workflow/workflow_submission_service.py::submit_proposal_to_workflow()`

### Step 1: Get or Create Workflow Definition

- Calls `CapExWorkflowResolutionService.create_workflow_definition_for_proposal()`
- Returns `WorkflowDefinition` entity
- **Idempotent**: Same proposal + context = same definition

### Step 2: Validate Temporal Availability

- Checks if Temporal server is reachable
- **Critical**: Fails fast if unavailable (prevents orphaned records)
- Raises `BusinessException` if Temporal is down

### Step 3: Create WorkflowRun

**Method**: `_create_workflow_run()`

**Key Characteristics**:
- **Deterministic ID**: `UUID5(NAMESPACE_DNS, f"workflow_run:{proposal_id}:{workflow_def_id}")`
- **Idempotent**: If run exists, returns existing run

**Entity Structure**:
```python
WorkflowRun(
    id=workflow_run_id,  # Deterministic UUID
    workflow_definition_id=workflow_def.id,  # Links to WorkflowDefinition
    entity_type="capex_proposal",
    entity_id=proposal.id,
    status="running",
    run_number=f"WF-{proposal.id.hex[:8]}-{timestamp}",
    context={
        "submission_notes": notes,
        "submitted_at": iso_timestamp
    },
    entity_snapshot={
        "proposal_no": "...",
        "name": "...",
        "amount": float,
        "currency": "...",
        # ... immutable proposal state at submission
    },
    started_at=datetime.now(),
    started_by=current_user_id
)
```

**Separation of Concerns**:
- `context`: Runtime data (can change during execution)
- `entity_snapshot`: Immutable proposal state at submission time

### Step 4: Create StepRuns

**Method**: `_create_step_runs()`

This is the most complex step, involving expansion of approval chains and creation of concrete step runs.

#### 4.1 Extract Steps from Definition

- Reads `workflow_def.definition['items']`
- For each item:
  - If `type == 'approval_chain'` → calls `_expand_approval_chain_step()` to expand into concrete steps
  - If has `steps` array → extracts nested steps
  - Otherwise → treats as direct step

#### 4.2 Expand ApprovalChainStep (if present)

**Method**: `_expand_approval_chain_step()`

**Process**:
1. Loads approval matrix from `metadata.matrix_id`
2. For each `matrix.approval_levels`:
   - Resolves business role using `BusinessRoleAssignment`
   - Resolves users based on resolver:
     - `resolver == 'source'` → requesting department HOD
     - `resolver == 'strategic'` → account-level role (e.g., SPG)
     - `resolver == 'donors'` → creates placeholder (expands at runtime)
     - `resolver == 'role'` → standard role-based resolution
   - Creates concrete `ApprovalStep` dictionaries
3. Returns list of concrete step dictionaries

**Key Point**: Approval chains are expanded **at submission time**, not at execution time.

#### 4.3 Enrich with Cross-Util Metadata (if applicable)

- Calls `enrich_steps_with_cross_util_metadata()` for direct approval steps
- Adds metadata:
  - `can_edit_allocations`: Whether approver can modify budget allocations
  - `cross_util_action`: Action type (e.g., "allocate", "approve")
  - `step_role`: Role identifier for UI display
  - `cross_util_request_id`: Links to CrossUtilizationRequest

**Configurable Logic**:
- Priority 1: Explicit `can_edit_allocations` from approval matrix
- Priority 2: Resolver-based defaults:
  - `resolver == 'source'` → `can_edit_allocations = True`
  - `resolver == 'strategic'` → `can_edit_allocations = True`
  - `resolver == 'donors'` → `can_edit_allocations = False`
  - `resolver == 'role'` → `can_edit_allocations = False`

#### 4.4 Batch Fetch Users (Performance Optimization)

- Collects all unique role slugs from legacy steps
- Fetches users in **ONE query** (eliminates N+1 queries)
- Results cached in `users_by_role` dictionary

#### 4.5 Create StepRun Entities

For each step dictionary:

**Deterministic ID Generation**:
```python
idempotency_key = f"step_run:{workflow_run_id}:{step_id}"
step_run_id = UUID5(NAMESPACE_DNS, idempotency_key)
```

**Idempotency**: Skips if step_run already exists for this workflow_run + step_id

**Assignment Resolution**:
- **Static (User)**: Resolved at submission time, stored in `StepRun.assigned_to`
- **Dynamic (Business Role)**: Empty `assigned_to`, resolved at execution time
- **Runtime Resolution**: Uses `BusinessRoleAssignment` with `role_id`, `role_code`, `resolver`

**Entity Structure**:
```python
StepRun(
    id=step_run_id,  # Deterministic UUID
    workflow_run_id=workflow_run.id,  # Links to WorkflowRun
    step_definition_id=step_id,  # Logical ID (e.g., "approval_level_1")
    step_name="Approval Level 1",
    step_type="approval",  # or "trigger", "approval_chain", etc.
    sequence=1,  # Execution order
    status="pending",  # or "completed" for trigger
    context={
        **step,  # All step configuration fields
        'type': step_type,
        'name': step_name,
        'resolved_assignees': assigned_to or []
    },
    assigned_to=[user_ids...] or [],  # Empty for runtime resolution
    created_by=current_user_id
)
```

**Key Points**:
- **StepRuns are the source of truth** for execution (not workflow definition)
- Approval chains are already expanded into concrete steps
- All dynamic resolvers (except "donors") are resolved at submission time

### Step 5: Start Temporal Workflow

**Method**: `_start_temporal_workflow()`

#### 5.1 Convert to Flow Model

- Converts `WorkflowDefinition.definition` (dict) to `FlowWorkflowDefinition` (Pydantic model)
- Adds metadata: `name`, `description`, `version`

#### 5.2 Build WorkflowInput

```python
WorkflowInput(
    workflow_run_id=workflow_run.id,
    entity_type="capex_proposal",
    entity_id=proposal.id,
    entity_data={
        "proposal_id": str(proposal.id),
        "proposal_no": proposal.proposal_no,
        "amount": float(proposal.amount),
        # ... proposal snapshot
    },
    workspace_id=proposal.workspace_id,
    account_id=proposal.account_id,
    started_by=proposal.created_by,
    context={
        "run_number": workflow_run.run_number,
        "submission_notes": notes,
        # Cross-util context (if applicable):
        "cross_util_request_id": "...",
        "cross_util_type": "...",
        "remaining_shortfall": float,
        # ...
    }
)
```

#### 5.3 Start Temporal Workflow

- Calls `client.start_workflow(DefinitionExecutorWorkflow.run, args=[workflow_input])`
- **Temporal Workflow ID**: `capex-{proposal_no}-{workflow_run_id}`
- Stores `temporal_workflow_id` in `WorkflowRun.temporal_workflow_id`

**Critical**: If Temporal start fails, FastAPI transaction rolls back (prevents orphaned records)

### Step 6: Update Proposal

- Sets `proposal.status` = "submitted"
- Sets `proposal.is_locked` = True
- Links `proposal.workflow_run_id` = workflow_run.id

---

## Phase 3: Temporal Workflow Execution

**Location**: `flow/temporal/workflows/definition_executor_workflow.py::DefinitionExecutorWorkflow.run()`

### Initialization

#### 1. Record Workflow Start

- Activity: `record_workflow_started`
- Updates `WorkflowRun.started_at` in database
- Records workflow start event

#### 2. Load StepRuns from Database

- Activity: `get_step_runs_for_workflow_run`
- **Queries `step_runs` table** (NOT workflow definition!)
- Returns list of step_run dictionaries, ordered by `sequence`
- **This is the source of truth** - approval chains are already expanded

**Key Point**: Temporal workflow does NOT read from `WorkflowDefinition`. It executes based on `StepRun` entities created at submission time.

### Step Execution Loop

For each `step_run_data` in `step_runs`:

#### 1. Check Status

- Skip if `status` in ["completed", "failed", "skipped"]
- Track in state:
  - `completed_steps.append(step_id)` if completed
  - `failed_steps.append(step_id)` if failed
- Continue to next step

#### 2. Execute StepRun

**Method**: `_execute_step_run()`

##### 2.1 Load Full StepRun from Database

- Activity: `load_step_for_execution`
- Returns full `StepRun` entity with `context` (step configuration)

##### 2.2 Convert to Step Object

- Parses `step_run.context` (flattened step config)
- Creates Pydantic `Step` object based on `step_type`:
  - `ApprovalStep` for approval steps
  - `TriggerStep` for trigger steps
  - `AutomationStep` for automation steps
  - etc.

##### 2.3 Execute Step

**Method**: `_execute_step()`

**Process**:
1. **Update Current Step**
   - Activity: `update_workflow_current_step`
   - Sets `WorkflowRun.current_step` = step.id

2. **Record Step Start**
   - Activity: `record_step_started`
   - Updates `StepRun.status` = "running"
   - Records step start event

3. **Execute Step Activity**
   - Activity: `execute_step_activity`
   - Resolves agent from registry based on `step.agent_type`
   - Calls `agent.execute(step, workflow_input)`
   - For approval steps: waits for approval signal from UI

4. **Record Step Completion**
   - Activity: `record_step_completed`
   - Updates `StepRun.status` = "completed" or "failed"
   - Records step completion event

**Approval Step Flow**:
- Agent creates `ApprovalRequest` entity
- Waits for `approval_decision` signal from UI
- On approval/rejection:
  - Updates `ApprovalRequest.status`
  - Continues workflow or stops

#### 3. Track State

- Adds to `self.state.completed_steps`
- Updates workflow state
- Tracks progress percentage

### Completion

#### 1. Determine Final Status

- Method: `_compute_final_status()`
- Based on step outcomes:
  - All steps completed → "completed"
  - Any step failed → "failed"
  - Workflow cancelled → "cancelled"

#### 2. Record Workflow Completion

- Activity: `record_workflow_completed`
- Updates `WorkflowRun.status` = "completed" or "failed"
- Sets `WorkflowRun.completed_at`
- Records workflow completion event

#### 3. Update Entity Status

- Updates proposal status based on workflow outcome:
  - Approved → "approved"
  - Rejected → "rejected"
  - Failed → "failed"

---

## Key Architecture Decisions

### 1. Database-Driven Execution

**Decision**: StepRuns are the source of truth, not workflow definition.

**Rationale**:
- Workflow definition can change over time
- StepRuns capture the exact steps that were executed
- Approval chains are expanded at submission time (when context is available)

**Implementation**:
- Temporal workflow queries `step_runs` table
- No dependency on `workflow_definitions` table during execution
- All dynamic expansion happens before execution

### 2. Idempotency

**Decision**: Use deterministic UUIDs for WorkflowRun and StepRun.

**Rationale**:
- Prevents duplicate runs on retries (network issues, user double-clicks)
- Enables safe retry of submission process

**Implementation**:
- **WorkflowRun**: `UUID5(NAMESPACE_DNS, f"workflow_run:{proposal_id}:{workflow_def_id}")`
- **StepRun**: `UUID5(NAMESPACE_DNS, f"step_run:{workflow_run_id}:{step_id}")`

### 3. Dynamic Resolution Timing

**Decision**: Three-phase resolution (definition → submission → execution).

**Rationale**:
- Definition time: Can't resolve users (context not available)
- Submission time: Full context available, resolve what we can
- Execution time: Resolve remaining dynamic assignments (e.g., donors)

**Implementation**:
- **Definition Time**: Creates `ApprovalChainStep` for dynamic resolvers (e.g., "donors")
- **Submission Time**: Expands `ApprovalChainStep` into concrete `ApprovalStep` instances (where possible)
- **Execution Time**: Executes concrete steps, resolves remaining assignments via `BusinessRoleAssignment`

### 4. Assignment Resolution

**Decision**: Support both static (user) and dynamic (business role) assignments.

**Rationale**:
- Static assignments: Better performance, predictable users
- Dynamic assignments: Flexible, context-aware resolution

**Implementation**:
- **Static (User)**: Resolved at submission time, stored in `StepRun.assigned_to`
- **Dynamic (Business Role)**: Resolved at execution time via `assignment.resolver`
- **Runtime Resolution**: Uses `BusinessRoleAssignment` with:
  - `role_id`: Business role UUID
  - `role_code`: Business role code (e.g., "SPG", "HOD")
  - `resolver`: Resolution strategy ("source", "strategic", "donors", "role")
  - `role_name`: None (to avoid stale data)

### 5. Context Storage

**Decision**: Separate runtime context from immutable snapshots.

**Rationale**:
- Runtime context can change during execution
- Snapshots provide audit trail of state at submission

**Implementation**:
- **WorkflowRun.context**: Runtime data (submission_notes, cross-util allocations, etc.)
- **WorkflowRun.entity_snapshot**: Immutable proposal state at submission
- **StepRun.context**: Flattened step configuration + `resolved_assignees`

### 6. Approval Chain Expansion

**Decision**: Expand approval chains at submission time, not execution time.

**Rationale**:
- Full context available at submission (proposal, department, cross-util request)
- Simpler execution (no expansion logic needed)
- Better performance (expansion happens once)

**Exception**: "donors" resolver expands at runtime (donor departments not known until execution)

---

## Files Reference

### Definition Creation
- `core_platform/services/finance/capex/workflow/capex_workflow_resolution_service.py`
  - `create_workflow_definition_for_proposal()`: Main entry point
  - `_resolve_approval_steps()`: Creates ApprovalStep/ApprovalChainStep from matrix
  - `_match_approval_matrix()`: Finds matching approval matrix

- `core_platform/services/finance/capex/workflow/cross_util_metadata_enricher.py`
  - `enrich_steps_with_cross_util_metadata()`: Adds cross-util metadata to steps

### Submission
- `core_platform/services/finance/capex/workflow/workflow_submission_service.py`
  - `submit_proposal_to_workflow()`: Main entry point
  - `_create_workflow_run()`: Creates WorkflowRun entity
  - `_create_step_runs()`: Creates StepRun entities
  - `_expand_approval_chain_step()`: Expands ApprovalChainStep into concrete steps
  - `_start_temporal_workflow()`: Starts Temporal workflow

- `core_platform/repositories/workflow/run.py`
  - `WorkflowRunRepository.create_run_with_snapshot()`: Creates WorkflowRun
  - `StepRunRepository`: StepRun CRUD operations

### Temporal Execution
- `flow/temporal/workflows/definition_executor_workflow.py`
  - `DefinitionExecutorWorkflow.run()`: Main Temporal workflow
  - `_execute_step_run()`: Executes individual StepRun
  - `_execute_step()`: Executes step via agent

- `flow/temporal/activities/workflow_persistence.py`
  - `get_step_runs_for_workflow_run()`: Loads StepRuns from database
  - `load_step_for_execution()`: Loads full StepRun for execution
  - `record_workflow_started()`: Records workflow start
  - `record_step_started()`: Records step start
  - `record_step_completed()`: Records step completion
  - `record_workflow_completed()`: Records workflow completion

### Entities
- `core_platform/entities/workflow/workflow_definition.py`: WorkflowDefinition entity
- `core_platform/entities/workflow/workflow_run.py`: WorkflowRun entity
- `core_platform/entities/workflow/step_run.py`: StepRun entity
- `core_platform/entities/workflow/steps/approval_step.py`: ApprovalStep model
- `core_platform/entities/workflow/steps/approval_chain_step.py`: ApprovalChainStep model

---

## Review Questions

### 1. ApprovalChainStep Expansion

**Question**: Is expansion happening at the right time (submission vs. execution)?

**Current Behavior**:
- Expansion happens at submission time in `_expand_approval_chain_step()`
- Exception: "donors" resolver expands at runtime (donor departments not known until execution)

**Considerations**:
- ✅ Submission time: Full context available, simpler execution
- ⚠️ Runtime: More flexible, but requires expansion logic in Temporal workflow

**Action**: Verify that all resolvers except "donors" are expanded at submission time.

### 2. StepRun Context

**Question**: Is all necessary data stored in `StepRun.context` for execution?

**Current Structure**:
```python
step_context = {
    **step,  # All step configuration fields
    'type': step_type,
    'name': step_name,
    'resolved_assignees': resolved_assignees or []
}
```

**Considerations**:
- ✅ Flattened structure (no nested config/data wrappers)
- ✅ Includes all step fields from definition
- ✅ Includes `resolved_assignees` for static assignments

**Action**: Verify that dynamic assignment fields (`BusinessRoleAssignment`) are correctly stored in context.

### 3. Assignment Resolution

**Question**: Are runtime resolvers working correctly for business roles?

**Current Behavior**:
- Static (user): Resolved at submission, stored in `assigned_to`
- Dynamic (business role): Empty `assigned_to`, resolved at execution via `BusinessRoleAssignment`

**Considerations**:
- ✅ `BusinessRoleAssignment` stores `role_id`, `role_code`, `resolver`
- ✅ Agent resolves users at execution time based on resolver
- ⚠️ Verify all resolvers are correctly handled ("source", "strategic", "donors", "role")

**Action**: Test each resolver type to ensure correct resolution.

### 4. Idempotency

**Question**: Are deterministic IDs preventing duplicate runs correctly?

**Current Implementation**:
- WorkflowRun: `UUID5(NAMESPACE_DNS, f"workflow_run:{proposal_id}:{workflow_def_id}")`
- StepRun: `UUID5(NAMESPACE_DNS, f"step_run:{workflow_run_id}:{step_id}")`

**Considerations**:
- ✅ Same proposal + workflow_def = same WorkflowRun
- ✅ Same workflow_run + step_id = same StepRun
- ⚠️ Verify that retries don't create duplicate StepRuns

**Action**: Test submission retry scenarios.

### 5. Error Handling

**Question**: What happens if Temporal fails after WorkflowRun/StepRuns are created?

**Current Behavior**:
- Temporal validation happens BEFORE creating WorkflowRun
- If Temporal start fails, FastAPI transaction rolls back
- Prevents orphaned records

**Considerations**:
- ✅ Temporal availability check before DB writes
- ✅ Transaction rollback on Temporal failure
- ⚠️ What if Temporal fails mid-execution?

**Action**: Review error handling for mid-execution failures.

### 6. Performance

**Question**: Is batch user fetching eliminating N+1 queries?

**Current Implementation**:
- Collects all unique role slugs from legacy steps
- Fetches users in ONE query via `get_users_by_roles_bulk()`
- Results cached in `users_by_role` dictionary

**Considerations**:
- ✅ Batch fetch eliminates N+1 queries
- ✅ Only fetches for legacy steps (non-polymorphic assignment)
- ✅ Polymorphic assignments resolve at runtime (no fetch needed)

**Action**: Verify query counts in production logs.

### 7. Cross-Util Metadata

**Question**: Is `can_edit_allocations` correctly propagated to StepRun.context?

**Current Implementation**:
- Metadata enriched in `enrich_steps_with_cross_util_metadata()`
- Stored in `StepRun.context.metadata`
- UI checks `step.context?.metadata?.can_edit_allocations`

**Considerations**:
- ✅ Metadata added to step before StepRun creation
- ✅ Stored in flattened context structure
- ⚠️ Verify UI can access metadata correctly

**Action**: Test UI edit permissions for cross-util proposals.

---

## Summary

The workflow execution flow is **database-driven**, with StepRuns as the source of truth. Key characteristics:

1. **Definition Time**: Creates WorkflowDefinition with steps (mix of ApprovalStep and ApprovalChainStep)
2. **Submission Time**: Expands ApprovalChainStep into concrete steps, creates StepRun entities
3. **Execution Time**: Temporal workflow executes StepRuns from database (no expansion needed)

This architecture provides:
- **Idempotency**: Deterministic IDs prevent duplicate runs
- **Performance**: Batch user fetching, expansion at submission time
- **Flexibility**: Support for static and dynamic assignments
- **Audit Trail**: Immutable snapshots at submission time

---

**Last Updated**: 2025-01-27
**Author**: System Documentation

