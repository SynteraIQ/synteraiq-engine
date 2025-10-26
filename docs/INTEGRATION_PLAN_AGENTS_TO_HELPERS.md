# Integration Plan: Agent System → Service Helpers

**Date**: October 26, 2025
**Context**: We have a working agent-based workflow system (UI → React Flow JSON → Temporal → Agents)
**Goal**: Enhance agents to use our new service helpers instead of stubs

---

## 🎯 **Current Architecture (Working)**

```
┌──────────────────────┐
│   UI (React Flow)    │  User drags nodes to build workflow
└──────────┬───────────┘
           │ JSON (React Flow format)
           ▼
┌──────────────────────┐
│ Backend Transformer  │  Converts to internal WorkflowDefinition
│  (orchestrator.py)   │
└──────────┬───────────┘
           │ WorkflowDefinition
           ▼
┌──────────────────────┐
│ Temporal Worker      │  Starts UniversalWorkflow
│ (UniversalWorkflow)  │
└──────────┬───────────┘
           │ For each step
           ▼
┌──────────────────────┐
│ execute_step_activity│  Resolves agent from registry
└──────────┬───────────┘
           │
           ▼
┌──────────────────────┐
│   Agent.execute()    │  ❌ Currently STUB implementations
│ (budget_check_agent) │  ✅ Should call SERVICE HELPERS
└──────────────────────┘
```

---

## 🔴 **Current Problem**

### Agents are Stubs
```python
# flow/agents/domain/finance/budget_check.py
class BudgetCheckAgent(BaseAgent):
    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        # ❌ STUB - Returns hardcoded True
        return AgentExecutionResult(success=True, outputs={"available": True})
```

### We Have Real Business Logic in Helpers
```python
# core_platform/services/finance/capex/helpers/budget_check_helper.py
class BudgetCheckHelper:
    async def check_proposal_budget(self, proposal_id: UUID) -> BudgetStatus:
        # ✅ REAL LOGIC - Queries DB, calculates shortfall, etc.
        ...
```

---

## ✅ **Solution: Enhance Agents to Use Helpers**

### Pattern
```python
# Agent (thin wrapper for Temporal)
class BudgetCheckAgent(BaseAgent):
    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        # 1. Get database session
        async with get_async_session_context() as session:
            # 2. Instantiate helper
            helper = BudgetCheckHelper(session)

            # 3. Extract entity from input
            proposal_id = UUID(input.entity_id)

            # 4. Call helper (business logic)
            result = await helper.check_proposal_budget(proposal_id)

            # 5. Transform to agent result (Temporal-safe)
            return AgentExecutionResult(
                success=result.has_sufficient,
                outputs={
                    "has_sufficient": result.has_sufficient,
                    "required": str(result.required),
                    "available": str(result.available),
                    "shortfall": str(result.shortfall)
                }
            )
```

---

## 📋 **Implementation Plan (Agents → Helpers Mapping)**

### Phase 1: CapEx Agents (Priority)

| Agent | Helper/Service | Status | Complexity |
|-------|----------------|--------|------------|
| `budget_check_agent` | `BudgetCheckHelper.check_proposal_budget()` | ⏳ TODO | Low |
| `approval_agent` | `ApprovalWorkflowHelper.submit_for_approval()` | ⏳ TODO | Medium |
| `resolve_approvers_agent` | `ApproverResolutionService.resolve_approvers_for_role()` | ⏳ TODO | Low |
| `match_approval_matrix_agent` | `ApprovalMatrixService.resolve_approval_chain()` | ⏳ TODO | Low |

### Phase 2: Cross-Util Agents

| Agent | Helper/Service | Status | Complexity |
|-------|----------------|--------|------------|
| `cross_util_request_agent` | `CrossUtilWorkflowHelper.get_request_details()` | ⏳ TODO | Low |
| `transfer_budgets_agent` | `CrossUtilWorkflowHelper.transfer_budgets()` | ⏳ TODO | Medium |
| `resolve_hod_agent` | `ApproverResolutionService.resolve_approvers_for_role("HOD")` | ⏳ TODO | Low |
| `resolve_spg_agent` | `ApproverResolutionService.resolve_approvers_for_role("SPG")` | ⏳ TODO | Low |

---

## 🔑 **Key Integration Points**

### 1. **Signal Handling (Already Works!)**
```python
# Temporal Signal (in UniversalWorkflow)
@workflow.signal(name="approval_decision")
async def approve_step(self, decision: Dict[str, Any]) -> None:
    step_id = decision.get("step_id")
    approval_decision = ApprovalDecision(
        step_id=step_id,
        decision=decision.get("decision"),  # "approved" | "rejected"
        actor_id=UUID(decision.get("user_id")),
        comment=decision.get("comment")
    )
    self._approval_decisions[step_id] = approval_decision
    # ✅ This wakes up workflow.wait_condition() in _wait_for_approval()
```

**UI → Backend → Signal Flow:**
```
UI Button Click (Approve/Reject)
  ↓
POST /api/v1/workflows/{workflow_run_id}/signal
  ↓
temporal_client.signal_workflow("approval_decision", {...})
  ↓
UniversalWorkflow.approve_step() receives signal
  ↓
workflow.wait_condition() unblocks
  ↓
Workflow continues to next step
```

### 2. **Approval Agent Enhancement**
```python
# flow/agents/core/approval_agent.py
class ApprovalAgent(BaseAgent):
    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        """
        Approval agent now:
        1. Sends notifications (already working)
        2. Returns success (already working)
        3. Workflow waits for signal (already working)

        NO CHANGES NEEDED - this agent just triggers notifications
        The actual approval logic is in UniversalWorkflow._wait_for_approval()
        """
        # Just send notifications, workflow will wait for signal
        return AgentExecutionResult(success=True, outputs={
            "approval_requested": True,
            "approvers": input.inputs.get("approvers", [])
        })
```

### 3. **Budget Check Agent (NEW - Real Implementation)**
```python
# flow/agents/domain/finance/budget_check.py
from uuid import UUID
from core_platform.db.async_session import get_async_session_context
from core_platform.services.finance.capex.helpers import BudgetCheckHelper
from flow.agents.base_agent import BaseAgent
from flow.temporal.models import AgentExecutionInput, AgentExecutionResult

class BudgetCheckAgent(BaseAgent):
    @property
    def agent_id(self) -> str:
        return "budget_check_agent"

    @property
    def name(self) -> str:
        return "Budget Check"

    @property
    def description(self) -> str:
        return "Check if proposal has sufficient budget"

    @property
    def domain(self) -> str:
        return "finance"

    @property
    def input_schema(self):
        return {
            "type": "object",
            "properties": {
                "proposal_id": {"type": "string", "format": "uuid"}
            },
            "required": ["proposal_id"]
        }

    @property
    def output_schema(self):
        return {
            "type": "object",
            "properties": {
                "has_sufficient": {"type": "boolean"},
                "required": {"type": "string"},
                "available": {"type": "string"},
                "shortfall": {"type": "string"}
            }
        }

    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        """
        Check budget availability using BudgetCheckHelper.

        Input context:
        - input.entity_id: Proposal UUID
        - input.entity_type: "CapExProposal"
        - input.context: Full workflow context

        Returns:
        - has_sufficient: True if budget is available
        - required, available, shortfall: Budget amounts
        """
        try:
            # Get proposal ID from entity_id or inputs
            proposal_id_str = str(input.entity_id) if input.entity_id else input.inputs.get("proposal_id")

            if not proposal_id_str:
                return AgentExecutionResult(
                    success=False,
                    outputs={},
                    error="proposal_id not found in input"
                )

            proposal_id = UUID(proposal_id_str)

            # Use helper for business logic
            async with get_async_session_context() as session:
                helper = BudgetCheckHelper(session)
                result = await helper.check_proposal_budget(proposal_id)

                # Transform to agent result (Temporal-safe - no Decimal)
                return AgentExecutionResult(
                    success=True,
                    outputs={
                        "has_sufficient": result.has_sufficient,
                        "required": str(result.required),
                        "available": str(result.available),
                        "shortfall": str(result.shortfall),
                        "fiscal_year": result.fiscal_year,
                        "department_id": str(result.department_id) if result.department_id else None
                    }
                )

        except Exception as e:
            return AgentExecutionResult(
                success=False,
                outputs={},
                error=f"Budget check failed: {str(e)}"
            )
```

---

## 🔄 **How Cross-Util Callback Works (Already Implemented!)**

### Scenario: HOD Needs to Edit Cross-Util Sources

1. **Workflow Reaches HOD Edit Step**
   ```python
   # In UniversalWorkflow
   await self._execute_step(hod_edit_step, workflow_input, step_group)
   ```

2. **HOD Edit Agent Executes**
   ```python
   # Agent just sends notification and returns
   return AgentExecutionResult(success=True, outputs={"hod_notified": True})
   ```

3. **Workflow Waits for Signal**
   ```python
   # In UniversalWorkflow (if step.type == "approval" or "human_task")
   await workflow.wait_condition(lambda: step.id in self._approval_decisions)
   ```

4. **UI Shows HOD Edit Form**
   - HOD selects projects
   - HOD enters amounts
   - HOD clicks "Submit"

5. **UI Sends Signal**
   ```python
   # Frontend
   POST /api/v1/workflows/{workflow_run_id}/signal
   {
     "signal_name": "hod_edit_decision",
     "data": {
       "step_id": "hod_edit_step_1",
       "decision": "approved",
       "selected_sources": [
         {"project_id": "...", "amount": "50000"},
         {"project_id": "...", "amount": "30000"}
       ]
     }
   }
   ```

6. **Signal Handler Receives**
   ```python
   @workflow.signal(name="hod_edit_decision")
   async def handle_hod_edit(self, data: Dict[str, Any]) -> None:
       step_id = data.get("step_id")

       # Store decision with selected sources
       self._approval_decisions[step_id] = ApprovalDecision(
           step_id=step_id,
           decision="approved",
           actor_id=UUID(data.get("user_id")),
           comment=None,
           decided_at=workflow.now(),
           metadata={"selected_sources": data.get("selected_sources")}
       )

       # ✅ This wakes up workflow.wait_condition()
   ```

7. **Workflow Continues**
   ```python
   # wait_condition() unblocks
   decision = self._approval_decisions[step_id]

   # Store selected sources in outputs
   self.state.outputs[step_id] = {
       "decision": "approved",
       "selected_sources": decision.metadata.get("selected_sources")
   }

   # Next step can use this data
   # e.g., save_hod_selections_agent will read from context
   ```

---

## ✅ **What's Already Working**

1. ✅ **UniversalWorkflow** - Agent-based orchestration
2. ✅ **Signal handling** - `approval_decision` signal
3. ✅ **Agent registry** - Dynamic agent resolution
4. ✅ **Activity execution** - `execute_step_activity`
5. ✅ **Wait conditions** - `workflow.wait_condition()`
6. ✅ **State management** - Workflow state persistence
7. ✅ **React Flow → Temporal** - JSON transformation

---

## ⏳ **What Needs Enhancement**

1. ⏳ **Agent implementations** - Replace stubs with helper calls
2. ⏳ **New signal types** - Add `hod_edit_decision`, `spg_approval_decision`
3. ⏳ **Agent output schemas** - Update to match helper return types
4. ⏳ **Error handling** - Propagate helper errors to workflow

---

## 📝 **Next Logical Steps**

### Step 1: Enhance Budget Check Agent (30 min)
- Replace stub with `BudgetCheckHelper` call
- Test with real proposal data
- Verify outputs in workflow

### Step 2: Add Cross-Util Signal Handlers (1 hour)
- Add `hod_edit_decision` signal to UniversalWorkflow
- Add `spg_approval_decision` signal
- Update signal handlers to store metadata

### Step 3: Create Cross-Util Agents (2 hours)
- `cross_util_request_agent` → `CrossUtilWorkflowHelper.get_request_details()`
- `transfer_budgets_agent` → `CrossUtilWorkflowHelper.transfer_budgets()`
- `resolve_hod_agent` → `ApproverResolutionService.resolve_approvers_for_role("HOD")`
- `resolve_spg_agent` → `ApproverResolutionService.resolve_approvers_for_role("SPG")`

### Step 4: Create API Endpoints for Signals (1 hour)
```python
# api_gateway/routers/workflow/signals.py

@router.post("/{workflow_run_id}/signal/hod-edit")
async def send_hod_edit_signal(
    workflow_run_id: str,
    data: HODEditSignalRequest,
    temporal_client: TemporalClient = Depends(get_temporal_client)
):
    """Send HOD edit decision to workflow"""
    await temporal_client.signal_workflow(
        workflow_id=workflow_run_id,
        signal_name="hod_edit_decision",
        signal_data={
            "step_id": data.step_id,
            "decision": "approved",
            "user_id": data.user_id,
            "selected_sources": data.selected_sources
        }
    )
    return {"success": True}
```

### Step 5: E2E Testing (2 hours)
- Test full CapEx proposal flow
- Test cross-util with HOD edits
- Test SPG approval
- Test budget transfer

---

## 🎯 **Summary**

**Architecture is SOLID** ✅
- Agent-based system works
- Signal handling works
- Workflow orchestration works

**What We Built Today** ✅
- Service helpers with business logic
- Clean architecture separation
- Reusable components

**Integration Needed** ⏳
- Connect agents to helpers (simple delegation)
- Add new signal types for cross-util
- Create API endpoints for signal sending

**Estimated Time**: 6-7 hours total

**Recommendation**: Start with **Step 1 (Budget Check Agent)** to validate the pattern, then proceed with cross-util enhancements.

---

**Status**: Ready to enhance agents with helpers 🚀

