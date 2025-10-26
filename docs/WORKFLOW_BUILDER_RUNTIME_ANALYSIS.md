# Workflow Builder & Runtime System - Complete Analysis

**Date**: October 26, 2025  
**Purpose**: Comprehensive understanding of how workflows are built and executed

---

## 🎯 **System Overview**

Your workflow system is a **visual workflow builder** (like Zapier/n8n) integrated with **Temporal** for reliable execution.

```
┌─────────────────────────────────────────────────────────────────┐
│                    DESIGN TIME (Builder)                         │
├─────────────────────────────────────────────────────────────────┤
│  UI: User drags nodes in React Flow                             │
│    ↓ Produces: React Flow JSON                                  │
│  Backend: TransformationOrchestrator                            │
│    ↓ Produces: WorkflowDefinition (executable)                  │
│  Database: Stores both versions                                 │
│    - react_flow_data (for UI editing)                          │
│    - definition (for execution)                                 │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│                    RUNTIME (Execution)                           │
├─────────────────────────────────────────────────────────────────┤
│  Trigger: User submits entity (e.g., CapEx proposal)            │
│    ↓                                                             │
│  WorkflowExecutor: Starts Temporal workflow                     │
│    ↓ Creates: WorkflowRun (database record)                    │
│  Temporal: UniversalWorkflow.run()                              │
│    ↓ Executes: Steps via execute_step_activity                 │
│  Agent Registry: Resolves agent for each step                   │
│    ↓ Calls: Agent.execute()                                    │
│  Agent: Delegates to Service/Helper                             │
│    ↓ Uses: Repository                                           │
│  Database: Reads/Writes data                                    │
│    ↓                                                             │
│  For human steps: wait_condition() until signal received        │
│    ↓                                                             │
│  UI sends signal → Workflow continues                           │
└─────────────────────────────────────────────────────────────────┘
```

---

## 📐 **DESIGN TIME: Workflow Builder**

### **Step 1: User Builds Workflow in UI**

**Frontend**: React Flow visual editor
- User drags nodes from palette
- Connects nodes with edges
- Configures each node (forms, inputs, etc.)

**Output**: React Flow JSON
```json
{
  "nodes": [
    {
      "id": "node-1",
      "type": "start",
      "data": {
        "label": "Start"
      },
      "position": {"x": 100, "y": 100}
    },
    {
      "id": "node-2",
      "type": "agent",
      "data": {
        "label": "Budget Check",
        "agent_type": "budget_check_agent",
        "inputs": {
          "proposal_id": "{{entity_id}}"
        }
      },
      "position": {"x": 100, "y": 200}
    },
    {
      "id": "node-3",
      "type": "approval",
      "data": {
        "label": "HOD Approval",
        "agent_type": "approval_agent",
        "inputs": {
          "approvers": ["{{hod_user_id}}"],
          "timeout_hours": 48
        }
      },
      "position": {"x": 100, "y": 300}
    }
  ],
  "edges": [
    {"id": "e1", "source": "node-1", "target": "node-2"},
    {"id": "e2", "source": "node-2", "target": "node-3"}
  ]
}
```

### **Step 2: Backend Transforms to Executable Format**

**Component**: `TransformationOrchestrator`

**Pipeline**:
```python
# 1. Parse React Flow JSON
parser = ReactFlowParser()
parsed = parser.parse(json_data)
# Validates: nodes, edges, structure

# 2. Build WorkflowDefinition
builder = WorkflowBuilder()
workflow_def = builder.build(parsed.workflow)
# Transforms: React Flow → StepGroups + Steps

# 3. Validate Business Rules
validator = WorkflowValidator()
validation = validator.validate(workflow_def)
# Checks: Required fields, dependencies, logic

# 4. Return Result
return PipelineResult(
    success=True,
    workflow=workflow_def,
    step_count=10,
    duration_ms=150
)
```

**Output**: `WorkflowDefinition`
```python
WorkflowDefinition(
    id=UUID(...),
    name="CapEx Approval with Cross-Util",
    step_groups=[
        StepGroup(
            name="Budget Check",
            execution_type=ExecutionType.SEQUENTIAL,
            steps=[
                Step(
                    id="budget_check_1",
                    name="Check Budget",
                    type=StepType.AGENT,
                    agent_type="budget_check_agent",
                    inputs={"proposal_id": "{{entity_id}}"},
                    timeout_seconds=300
                )
            ]
        ),
        StepGroup(
            name="Approval Flow",
            execution_type=ExecutionType.SEQUENTIAL,
            steps=[
                Step(
                    id="hod_approval_1",
                    name="HOD Approval",
                    type=StepType.APPROVAL,
                    agent_type="approval_agent",
                    inputs={
                        "approvers": ["{{hod_id}}"],
                        "timeout_hours": 48
                    }
                )
            ]
        )
    ]
)
```

### **Step 3: Store Both Versions**

**Database**: `workflow_definitions` table
```python
{
    "id": UUID(...),
    "name": "CapEx Approval with Cross-Util",
    "react_flow_data": {...},  # Original React Flow JSON (for UI editing)
    "definition": {...},        # Executable WorkflowDefinition (for runtime)
    "workflow_type": "approval",
    "is_active": True
}
```

---

## ⚙️ **RUNTIME: Workflow Execution**

### **Step 1: Trigger Workflow**

**Frontend**: User submits entity (e.g., creates CapEx proposal)
```typescript
// After saving proposal
const response = await executeWorkflow({
  workflow_definition_id: "capex_approval_v1",
  entity_type: "CapExProposal",
  entity_id: proposalId
});
```

**Backend**: `WorkflowExecutor.execute()`
```python
# 1. Load workflow definition from DB
workflow_def = await workflow_repo.get_by_id(definition_id)

# 2. Create WorkflowRun record (tracking)
workflow_run = WorkflowRun(
    id=UUID(...),
    workflow_definition_id=definition_id,
    entity_type="CapExProposal",
    entity_id=entity_id,
    status="running",
    started_at=datetime.now()
)
await workflow_run_repo.create(workflow_run)

# 3. Start Temporal workflow
temporal_client = await get_temporal_client()
await temporal_client.start_workflow(
    workflow="UniversalWorkflow",
    id=f"workflow-run-{workflow_run.id}",
    args=[WorkflowInput(
        workflow_run_id=workflow_run.id,
        workflow_definition=workflow_def.definition,
        entity_type="CapExProposal",
        entity_id=entity_id,
        workspace_id=workspace_id,
        account_id=account_id,
        entity_data=proposal_data
    )],
    task_queue="workflow-execution-queue"
)
```

### **Step 2: Temporal Executes Workflow**

**Workflow**: `UniversalWorkflow.run()`

```python
@workflow.defn
class UniversalWorkflow:
    def __init__(self):
        self.state = WorkflowState(
            status="running",
            current_step_id=None,
            completed_steps=[],
            failed_steps=[],
            pending_approvals={},
            context={},
            outputs={}
        )
        self._approval_decisions = {}
    
    @workflow.run
    async def run(self, input: WorkflowInput) -> WorkflowOutput:
        # Initialize context
        self.state.context = {
            "entity": input.entity_data,
            "entity_type": input.entity_type,
            "entity_id": str(input.entity_id),
            "variables": {},
            "outputs": {}
        }
        
        # Execute step groups
        for step_group in input.workflow_definition.step_groups:
            if step_group.execution_type == ExecutionType.SEQUENTIAL:
                for step in step_group.steps:
                    await self._execute_step(step, input)
            
            elif step_group.execution_type == ExecutionType.PARALLEL:
                tasks = [self._execute_step(s, input) for s in step_group.steps]
                await asyncio.gather(*tasks)
        
        return WorkflowOutput(
            workflow_run_id=self.workflow_run_id,
            status="completed",
            outputs=self.state.outputs
        )
```

### **Step 3: Execute Each Step**

**Activity**: `execute_step_activity`
```python
@activity.defn
async def execute_step_activity(input: StepExecutionInput):
    # 1. Resolve agent from registry
    agent = await agent_registry.resolve(
        agent_type=input.step.agent_type,
        workspace_id=input.workspace_id
    )
    
    # 2. Prepare agent input
    agent_input = AgentExecutionInput(
        step_type=input.step.type,
        agent_type=input.step.agent_type,
        step_id=input.step.id,
        inputs=input.step.inputs,  # e.g., {"proposal_id": "{{entity_id}}"}
        context=input.context,
        entity_type=input.entity_type,
        entity_id=input.entity_id
    )
    
    # 3. Execute agent
    result = await agent.execute(agent_input)
    
    # 4. Return result to workflow
    return {
        "step_id": input.step.id,
        "status": "completed" if result.success else "failed",
        "outputs": result.outputs,
        "error": result.error
    }
```

### **Step 4: Agent Executes Business Logic**

**Example**: BudgetCheckAgent (Enhanced today!)
```python
class BudgetCheckAgent(BaseAgent):
    async def execute(self, input: AgentExecutionInput):
        # Extract entity ID
        proposal_id = UUID(input.entity_id)
        
        # Get session and instantiate helper
        async with get_async_session_context() as session:
            helper = BudgetCheckHelper(session)
            
            # Call helper (business logic)
            result = await helper.check_proposal_budget(proposal_id)
            
            # Return to workflow
            return AgentExecutionResult(
                success=True,
                outputs={
                    "has_sufficient": result.has_sufficient,
                    "shortfall": str(result.shortfall)
                }
            )
```

### **Step 5: Workflow Continues or Waits**

**Case A: Automated Step (e.g., Budget Check)**
```python
# Workflow receives result
result = await execute_step_activity(...)

# Stores in outputs
self.state.outputs["budget_check_1"] = result.outputs

# Continues to next step immediately
await self._execute_step(next_step, input)
```

**Case B: Human Step (e.g., HOD Approval)**
```python
# Step type is "approval"
if step.type == StepType.APPROVAL:
    # Approval agent sends notification
    result = await execute_step_activity(...)  # Notifies HOD
    
    # Workflow WAITS for signal
    await workflow.wait_condition(
        lambda: step.id in self._approval_decisions
    )
    
    # BLOCKS HERE until signal received
    # ... hours/days pass ...
    
    # Signal arrives (from UI)
    # wait_condition() unblocks
    
    # Get decision
    decision = self._approval_decisions[step.id]
    
    # Store in outputs
    self.state.outputs[step.id] = {
        "decision": decision.decision,
        "decided_by": str(decision.actor_id),
        "comment": decision.comment
    }
    
    # Continue to next step
    await self._execute_step(next_step, input)
```

---

## 🔄 **Signal Flow (Human in the Loop)**

### **Scenario: HOD Needs to Select Budget Sources**

**1. Workflow Reaches HOD Edit Step**
```python
# Step definition
Step(
    id="hod_edit_sources",
    name="HOD: Select Budget Sources",
    type=StepType.HUMAN_TASK,  # Or APPROVAL
    agent_type="resolve_approvers_agent",  # Finds HOD
    inputs={
        "business_role_code": "HOD",
        "department_id": "{{entity.department_id}}"
    }
)

# Execute
result = await execute_step_activity(hod_edit_step)
# Agent resolves HOD: ["john@gmr.in"]
# Agent sends notification

# Workflow WAITS
await workflow.wait_condition(
    lambda: "hod_edit_sources" in self._approval_decisions
)
```

**2. HOD Receives Notification**
- Email/Push notification sent
- UI shows pending task in approvals queue
- HOD opens cross-util source selection dialog

**3. UI Shows HOD the Form**
```typescript
<HODSourceSelectorDialog
  workflowRunId={approval.workflow_run_id}
  stepId="hod_edit_sources"
  departmentId={proposal.department_id}
  requiredAmount={budgetShortfall}
/>
```

**4. HOD Selects Projects**
```typescript
// HOD checks boxes
Selected:
- Project A: ₹50,000
- Project B: ₹30,000
Total: ₹80,000 ✅ (matches required)

// HOD clicks Submit
handleSubmit = () => {
  sendEditSourcesSignal.mutate({
    workflowRunId: approval.workflow_run_id,
    stepId: "hod_edit_sources",
    businessRole: "HOD",
    selectedSources: [
      {project_id: "proj-a", amount: "50000"},
      {project_id: "proj-b", amount: "30000"}
    ]
  });
};
```

**5. Signal Sent to Backend**
```
POST /api/v1/workflows/{workflow_run_id}/signal/edit-sources
{
  "step_id": "hod_edit_sources",
  "business_role": "HOD",
  "selected_sources": [...]
}
```

**6. Backend Forwards to Temporal**
```python
# API endpoint
client = await get_temporal_client()
workflow_handle = client.get_workflow_handle(workflow_run_id)
await workflow_handle.signal("edit_sources_decision", {
    "step_id": "hod_edit_sources",
    "user_id": str(current_user.id),
    "business_role": "HOD",
    "selected_sources": [...]
})
```

**7. Workflow Receives Signal**
```python
# UniversalWorkflow.handle_edit_sources()
@workflow.signal(name="edit_sources_decision")
async def handle_edit_sources(self, decision: Dict):
    step_id = decision["step_id"]
    
    # Store decision
    self._approval_decisions[step_id] = ApprovalDecision(
        step_id=step_id,
        decision="approved",
        actor_id=UUID(decision["user_id"])
    )
    
    # Store selected sources in context
    self.state.context["source_selection"] = {
        "selected_sources": decision["selected_sources"]
    }
    
    # ✅ This makes wait_condition() return True
```

**8. Workflow Unblocks and Continues**
```python
# wait_condition() returns
# Workflow continues to next step

# Next step: Save HOD Selections
next_step = Step(
    id="save_selections",
    agent_type="save_hod_selections_agent",
    inputs={
        "sources": "{{context.source_selection.selected_sources}}"
    }
)

# Execute
await self._execute_step(next_step, input)
# Agent reads from context and saves to CrossUtilizationAllocation table
```

---

## 🗃️ **Database Schema**

### **Design Time Tables**

```sql
-- Visual workflow definitions
workflow_definitions
- id (PK)
- name
- description
- react_flow_data (JSONB)  -- For UI editing
- definition (JSONB)        -- For execution (WorkflowDefinition)
- workflow_type
- is_active
- created_by
- created_at
```

### **Runtime Tables**

```sql
-- Workflow execution tracking
workflow_runs
- id (PK)
- workflow_definition_id (FK)
- entity_type (e.g., "CapExProposal")
- entity_id (FK to entity)
- status (running, completed, failed, cancelled)
- started_at
- completed_at
- outputs (JSONB)
- error_message

-- Step execution tracking
step_runs
- id (PK)
- workflow_run_id (FK)
- step_id (from definition)
- step_name
- status (pending, running, waiting, completed, failed)
- started_at
- completed_at
- result (JSONB)
- error_message
- assigned_to (for approval steps)

-- Approval requests (for human steps)
approval_requests
- id (PK)
- workflow_run_id (FK)
- step_run_id (FK)
- assigned_to (User IDs)
- status (pending, approved, rejected)
- decided_by
- decision_comment
- decided_at
```

---

## 🎭 **Key Components**

### **1. TransformationOrchestrator**
**File**: `flow/builder/transformer/orchestrator.py`

**Purpose**: Convert React Flow JSON → Executable WorkflowDefinition

**Methods**:
- `transform()` - Main transformation pipeline
- Returns `PipelineResult` with success/errors/warnings

**Stages**:
1. Parse (validate React Flow structure)
2. Transform (map to internal format)
3. Validate (check business rules)

### **2. UniversalWorkflow**
**File**: `flow/temporal/workflows/universal_workflow.py`

**Purpose**: Execute ANY workflow dynamically

**Features**:
- State management (survives restarts)
- Signal handling (human tasks)
- Error recovery
- Progress tracking

**Signals**:
- `approval_decision` - Standard approve/reject
- `edit_sources_decision` - Select budget sources (NEW ✅)
- `approval_with_edits_decision` - Approve with mods (NEW ✅)
- `pause`, `resume`, `cancel` - Control signals

**Queries**:
- `get_status()` - Current workflow status
- `get_pending_approvals()` - What's waiting
- `get_outputs()` - Step results

### **3. Agent Registry**
**File**: `flow/agents/registry.py`

**Purpose**: Resolve agents dynamically at runtime

**Types**:
- **Core agents**: Built-in (start, end, approval, resolve_approvers) ✅
- **Domain agents**: Domain-specific (budget_check, budget_transfer, ROI calc, etc.) ✅
- **Custom agents**: Workspace-specific (user-defined)

**Resolution Order**:
1. Custom (workspace-specific)
2. Domain (finance, HR, procurement)
3. Core (universal)

### **4. Agents (Enhanced Today!)**
**Files**: `flow/agents/domain/finance/`, `flow/agents/core/`

**Enhanced Agents**:
- `BudgetCheckAgent` - Uses `BudgetCheckHelper` ✅
- `BudgetTransferAgent` - Uses `CrossUtilWorkflowHelper` ✅
- `ResolveApproversAgent` - Uses `ApproverResolutionService` ✅

**Pattern**:
```python
class SomeAgent(BaseAgent):
    async def execute(self, input: AgentExecutionInput):
        async with get_async_session_context() as session:
            helper = SomeHelper(session)
            result = await helper.do_something()
            return AgentExecutionResult(
                success=True,
                outputs=transform_to_temporal_safe(result)
            )
```

---

## 🔌 **Integration Points**

### **UI → Backend**
```typescript
// Create workflow from builder
POST /api/v1/workflows/from-builder
{
  "name": "CapEx Approval",
  "react_flow_data": {...}
}

// Execute workflow
POST /api/v1/workflow-execution/execute
{
  "workflow_definition_id": "...",
  "entity_type": "CapExProposal",
  "entity_id": "..."
}

// Send signal (HOD/SPG decisions)
POST /api/v1/workflows/{workflow_run_id}/signal/edit-sources
{
  "step_id": "...",
  "business_role": "HOD",
  "selected_sources": [...]
}
```

### **Temporal → Database**
```python
# Activities update database
@activity.defn
async def record_step_started(data):
    await step_run_repo.update_status(...)

@activity.defn
async def record_step_completed(data):
    await step_run_repo.update_status(...)
```

### **Agent → Service → Repository → DB**
```python
# Clean architecture flow
Agent.execute()
  ↓
Helper.do_something()
  ↓
Repository.get_by_id()
  ↓
Database query
```

---

## 📊 **Example: Complete CapEx Flow**

### **Design Time**
1. User drags nodes: Start → Budget Check → (Decision) → HOD Edit → SPG Approve → Transfer → Approval Chain → End
2. User configures each node
3. User saves workflow
4. Backend transforms and stores

### **Runtime**
1. User creates CapEx proposal (₹10L, dept budget: ₹3L)
2. User clicks "Submit for Approval"
3. Backend starts workflow
4. **Budget Check** executes:
   - Agent → Helper → DB query
   - Result: Insufficient (shortfall: ₹7L)
   - Workflow continues (not enough budget)
5. **Resolve HOD** executes:
   - Agent resolves "HOD" role in Marketing dept
   - Finds: John Doe (john@gmr.in)
   - Sends notification
6. **Wait for HOD Edit**:
   - Workflow blocks: `wait_condition()`
   - John receives email
   - John opens UI, sees "Source Selection Required"
7. **John Selects Sources**:
   - Checks: Project A (₹5L available), Project B (₹2L available)
   - Enters: ₹5L from A, ₹2L from B
   - Clicks Submit
   - UI sends signal
8. **Workflow Unblocks**:
   - Signal received
   - Stores selections in context
   - Continues to next step
9. **Resolve SPG** executes:
   - Finds SPG members
   - Sends notification
10. **Wait for SPG Approval**:
    - SPG reviews HOD selections
    - SPG approves all (or partial)
    - UI sends signal
11. **Workflow Unblocks**:
    - Executes budget transfer
    - BudgetTransferAgent → CrossUtilWorkflowHelper
    - Deducts from projects, adds to dept
12. **Approval Chain**:
    - Resolves GM, VP, EVP based on amount
    - Each approves sequentially
13. **Final Approval**:
    - Proposal marked as approved
    - Workflow completes

---

## 🎯 **Key Insights**

### **1. Separation of Concerns**
- **React Flow**: UI representation (visual)
- **WorkflowDefinition**: Execution logic (semantic)
- Both stored, both important

### **2. Agent-Based Execution**
- Steps are executed by agents
- Agents are **thin wrappers** (since today!)
- Business logic in services/helpers
- Highly reusable

### **3. Human in the Loop**
- Temporal's `wait_condition()` handles waiting
- Signals wake up workflows
- No polling, no cron jobs
- Event-driven

### **4. State Management**
- Workflow state in Temporal (in-memory, durable)
- Execution tracking in DB (step_runs, workflow_runs)
- Entity state in DB (proposals, cross-util requests)
- Three-level state management

---

## ✅ **What's Complete**

- ✅ Workflow builder (UI → JSON → Definition)
- ✅ Workflow executor (Start → Temporal → Track)
- ✅ Agent registry (Dynamic resolution)
- ✅ Enhanced agents (Call helpers, not stubs)
- ✅ Signal handlers (Generic, not role-specific)
- ✅ API endpoints (UI → Temporal bridge)
- ✅ Service layer (Business logic)
- ✅ Clean architecture (Layered properly)

---

## ⏳ **What's Needed**

- ⏳ Frontend workflow signal hooks (~30 min)
- ⏳ Cross-util UI components (~2 hours)
- ⏳ Integration testing (~2 hours)

---

**Status**: Backend 100% complete ✅, Frontend ~20% complete ⏳

Enjoy your time with your dog! When you return, we can create the frontend hooks and UI components to complete the full circle. 🐕

