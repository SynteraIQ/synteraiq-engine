# Temporal & Agents Integration Review

**Purpose:** Review Temporal workflow and agents integration for CapEx
**Scope:** Workflow orchestration, activities, agents, signals

---

## 🔍 Current Architecture

### Workflow Execution Path

```
User Submits Proposal
  ↓
CapExProposalService.submit_proposal()
  ↓
WorkflowExecutor.execute_workflow()
  ↓
Temporal: UniversalWorkflow.run()
  ↓
Activities (via execute_step_activity)
  ↓
Agents (if step uses agents)
  ↓
Services/Helpers
  ↓
Database
```

---

## 📋 Temporal Components Found

### 1. Workflows

**A. UniversalWorkflow** (PRIMARY - Currently Used)
- **Location:** `flow/temporal/workflows/universal_workflow.py`
- **Status:** ✅ Active - Used by WorkflowExecutor
- **Purpose:** Generic workflow that executes ANY workflow definition
- **Features:**
  - Dynamic step execution
  - Agent integration
  - Signal handling (approve_step, pause, resume, cancel)
  - State management

**B. CapExProposalWorkflow** (LEGACY?)
- **Location:** `flow/temporal/workflows/capex_proposal_workflow.py`
- **Status:** ⚠️ Unclear if used
- **Purpose:** CapEx-specific workflow
- **Features:**
  - Budget checks
  - Cross-util child workflow
  - Approval chain

**C. ConductorWorkflow** (LEGACY?)
- **Location:** Referenced in WorkflowSubmissionService
- **Status:** ⚠️ Old code path?

**❓ QUESTION:** Which workflow is actually being used?

---

### 2. Activities

**Location:** `flow/temporal/activities/capex_activities.py`

**Registered Activities:**
- `validate_proposal` - Get proposal from DB
- `check_budget_availability` - Budget check via BudgetCheckHelper
- `approve_proposal` - ApprovalWorkflowHelper.mark_as_approved()
- `reject_proposal` - ApprovalWorkflowHelper.record_rejection()

**Status:**
✅ Activities exist and delegate to helpers/services
✅ Use `get_async_session_context()` for transaction management
✅ Call our updated helpers (with budget lifecycle fixes)

---

### 3. Agents

**Found Agents:**
- `ApprovalAgent` (`flow/agents/core/approval_agent.py`)
- `WorkflowAgent` (`flow/agents/core/workflow_agent.py`)
- `EntityAgent` (`flow/agents/core/entity_agent.py`)
- `ProposalAgent` (`agents/proposal/proposal_agent.py`)
- `AnalyticsAgent`, `ComplianceAgent`

**Integration:**
- ⚠️ Agents exist but unclear if integrated with UniversalWorkflow
- ⚠️ No clear agent execution in current workflow path
- ❓ Are agents actually being called during CapEx workflow?

---

## 🚨 CRITICAL QUESTIONS

### Q1: Which Workflow is Actually Executing?

**Check in code:**
```python
# WorkflowExecutor._start_temporal_workflow():
handle = await client.start_workflow(
    UniversalWorkflow.run,  # ✅ Using UniversalWorkflow
    workflow_input,
    ...
)
```

**Answer:** ✅ UniversalWorkflow is being used (correct!)

---

### Q2: How Do Approvals Work in UniversalWorkflow?

**Current Flow:**
```python
# UniversalWorkflow has signal:
@workflow.signal(name="approval_with_edits_decision")
async def handle_approval_with_edits(self, decision):
    # Stores decision in self._approval_decisions
    # Workflow continues when signal received
```

**But we're using:**
```python
# WorkflowExecutionService.approve_workflow_step()
await self.send_approval_decision(
    workflow_run_id, step_run_id, user_id, decision, comment
)
```

**❓ QUESTION:** Does send_approval_decision() send the right signal to UniversalWorkflow?

---

### Q3: Are Activities Actually Called?

**UniversalWorkflow executes steps via:**
```python
# In execute_step():
if step.agent_type:
    # Execute via agent
    result = await workflow.execute_activity(
        "execute_agent",
        args=[step.agent_type, step.inputs]
    )
else:
    # Execute via activity
    result = await workflow.execute_activity(
        step.activity_name,
        args=[...]
    )
```

**But our workflow definition:**
```python
# From WorkflowResolutionService:
step = {
    "id": "hod_approval",
    "name": "HOD Approval",
    "type": "approval",
    "business_role_code": "HOD",
    # ❓ Does it have agent_type or activity_name?
}
```

**❓ QUESTION:** What activity/agent executes our approval steps?

---

### Q4: Do Our Approval Steps Integrate with Temporal?

**Our New Workflow Steps:**
```python
# From WorkflowResolutionService._generate_workflow_definition():
{
    "id": "initiator_submit",
    "name": "Initiator: Submit Proposal",
    "type": "system",
    "status": "completed"  # Auto-complete
}

{
    "id": "cross_util_initiator_hod",
    "name": "Initiator HOD: Approve Cross-Utilization",
    "type": "approval",
    "business_role_code": "HOD"
}

{
    "id": "hod_approval_1",
    "name": "HOD Approval",
    "type": "approval",
    "business_role_code": "HOD"
}
```

**❓ QUESTION:** Do these steps execute via:
- A. Activities (capex_activities.py)?
- B. Agents (ApprovalAgent)?
- C. Direct service calls?
- D. Something else?

---

## 🎯 What We Need to Verify

### CRITICAL - Must Understand

**1. Approval Signal Integration** [1 hour]
- Does our `send_approval_decision()` work with UniversalWorkflow?
- Which signal does it send?
- Does UniversalWorkflow receive and process it?
- Test: Submit proposal → Approve → Verify Temporal receives signal

**2. Step Execution Method** [1 hour]
- How are our approval steps executed in Temporal?
- Are activities called?
- Are agents called?
- Or is it handled differently?
- Test: Check Temporal logs during approval

**3. Workflow Completion** [30 min]
- When all steps complete, does Temporal call our final approval?
- Does it call `approve_proposal` activity?
- Does that activity call our updated `mark_as_approved()`?
- Test: Complete workflow → Verify budget transferred

**4. Error Handling** [30 min]
- If activity fails, does Temporal retry?
- Do our retries work with budget operations?
- Is idempotency handled?

---

## 🔧 Potential Issues

### Issue #1: Signal Mismatch

**If:**
- We send signal "approval_decision"
- But UniversalWorkflow expects "approval_with_edits_decision"

**Result:**
- Signal ignored
- Workflow hangs waiting
- User approval doesn't progress workflow

**Fix:**
- Verify signal names match
- OR update UniversalWorkflow to handle both

---

### Issue #2: Activity Not Registered

**If:**
- UniversalWorkflow tries to call "approve_proposal" activity
- But activity not registered in worker

**Result:**
- Activity not found error
- Workflow fails

**Fix:**
- Check worker.py activity registration
- Ensure all activities registered

---

### Issue #3: Agent vs Activity Confusion

**If:**
- Step definition has `agent_type: "approval"`
- But we don't have ApprovalAgent integrated
- And no activity_name specified

**Result:**
- Step doesn't execute
- Workflow hangs

**Fix:**
- Clarify step execution method
- Ensure steps have correct metadata

---

## 📝 Action Plan

### Step 1: Trace Complete Flow [1 hour]

```bash
# 1. Start backend with verbose logging
python run_api_gateway.py

# 2. Start Temporal worker
python -m flow.temporal.worker

# 3. Submit test proposal
curl POST /proposals/{id}/submit

# 4. Check logs:
# - Backend: Workflow resolution
# - Temporal: Workflow started
# - Temporal: Steps executed
# - Temporal: Signals received
```

### Step 2: Verify Signal Integration [30 min]

```python
# Check WorkflowExecutionService.send_approval_decision():
# - What signal does it send?
# - Does UniversalWorkflow handle it?
```

### Step 3: Verify Activity Registration [15 min]

```python
# Check flow/temporal/worker.py:
activities=[
    execute_step_activity,  # ✅ Generic step executor
    # ... CapEx specific ...
    # ❓ Are capex_activities registered?
]
```

### Step 4: Test End-to-End [1 hour]

```
1. Submit proposal
2. Check Temporal dashboard
3. Approve via API
4. Verify signal received
5. Check step completion
6. Verify workflow progression
```

---

## ⏰ Time Estimate

- Trace complete flow: 1 hour
- Verify signal integration: 30 min
- Check activity registration: 15 min
- Test end-to-end: 1 hour

**Total:** 2.75 hours

**Priority:** HIGH (need to verify Temporal integration works!)

---

## 🎯 Expected Findings

**Best Case:**
- ✅ UniversalWorkflow handles our steps
- ✅ Signals work correctly
- ✅ Activities call our updated helpers
- ✅ Budget lifecycle works end-to-end
- ✅ RBAC enforced before Temporal signals

**Worst Case:**
- ❌ Signal mismatch (workflow hangs)
- ❌ Activities not registered
- ❌ Steps don't execute
- ❌ Need to update Temporal integration

---

**RECOMMENDATION:**
1. Start Temporal worker
2. Test one simple proposal end-to-end
3. Verify signals and activities work
4. Document any gaps found
5. Fix integration issues (if any)

**Should I help you trace through the Temporal integration now?** 🔍

