# Universal Workflow + Agents Integration Plan

**Decision:** Integrate CapEx with UniversalWorkflow (agentic architecture)  
**Current:** Using UniversalWorkflow but not leveraging agents  
**Target:** Full agent-based execution for flexibility and autonomy

---

## 🎯 Why Universal Workflow + Agents?

### Benefits

**1. Flexibility**
- One workflow handles ALL entity types (CapEx, OpEx, Procurement, etc.)
- Dynamic step execution based on definition
- No need for entity-specific workflows

**2. Agent-Based Execution**
- Steps executed by specialized agents
- Agents handle business logic autonomously
- Easy to add new capabilities

**3. Scalability**
- Add new approval types without changing workflow
- Agents can be enhanced independently
- Supports parallel execution, conditional branching

**4. Maintainability**
- Single workflow to maintain
- Agents are modular
- Clear separation of concerns

---

## 🏗️ Current vs Target Architecture

### Current (Hybrid)

```
Submit Proposal
  ↓
WorkflowExecutor
  ↓
UniversalWorkflow.run()
  ↓
??? (Unclear step execution)
  ↓
Temporal Activities (old helpers)
  ↓
Services
```

**Issues:**
- ❓ Unclear how steps execute
- ⚠️ Not using agents
- ⚠️ Direct activity calls to helpers

---

### Target (Fully Agentic)

```
Submit Proposal
  ↓
WorkflowExecutor
  ↓
UniversalWorkflow.run()
  ↓
For each step:
  ├─ If type='approval' → ApprovalAgent
  ├─ If type='system' → EntityAgent
  ├─ If type='notification' → NotificationAgent
  └─ If type='budget_check' → BudgetAgent (new)
  ↓
Agents call Services
  ↓
Services call Repositories
  ↓
Database
```

**Benefits:**
- ✅ Clear execution path
- ✅ Agents handle business logic
- ✅ Easy to test and debug
- ✅ Easy to add new step types

---

## 📋 Integration Steps

### Phase 1: Update Workflow Step Definitions [2 hours]

**Current Workflow Steps (from WorkflowResolutionService):**
```python
{
    "id": "hod_approval_1",
    "name": "HOD Approval",
    "type": "approval",
    "business_role_code": "HOD"
}
```

**Add Agent Metadata:**
```python
{
    "id": "hod_approval_1",
    "name": "HOD Approval",
    "type": "approval",
    "agent_type": "approval_agent",  # 🆕 Specify which agent
    "business_role_code": "HOD",
    "inputs": {  # 🆕 Agent inputs
        "entity_type": "CapExProposal",
        "entity_id": "{{proposal_id}}",
        "business_role_code": "HOD",
        "department_id": "{{department_id}}",
        "approval_type": "sequential",  # or "parallel"
        "sla_hours": 24
    },
    "outputs": {  # 🆕 Expected outputs
        "decision": "approved|rejected",
        "approved_by": "user_id",
        "approved_at": "timestamp"
    }
}
```

**Update WorkflowResolutionService to add agent metadata.**

---

### Phase 2: Update/Create Agents [3 hours]

**A. Update ApprovalAgent** [1.5 hours]

```python
# flow/agents/core/approval_agent.py

class ApprovalAgent(BaseAgent):
    """
    Handles approval steps in workflows.
    
    Responsibilities:
    1. Resolve approvers from business_role_code
    2. Send notifications to approvers
    3. Wait for approval signal (handled by UniversalWorkflow)
    4. Process approval decision
    5. Call service layer for business logic
    """
    
    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        """
        Execute approval step.
        
        Input:
            entity_type: 'CapExProposal', 'CrossUtilizationAllocation', etc.
            entity_id: UUID
            business_role_code: 'HOD', 'VP', 'EVP', etc.
            department_id: For department-specific roles
            approval_type: 'sequential' or 'parallel'
            sla_hours: SLA in hours
        
        Actions:
        1. Resolve who can approve (users with business_role_code)
        2. Send notifications
        3. Return (workflow will wait for signal)
        
        On Signal Received (by UniversalWorkflow):
        4. Validate user can approve (RBAC)
        5. Call appropriate service:
           - CapExProposal → CapExProposalService
           - CrossUtilAllocation → CrossUtilizationService
        6. Return result
        """
        operation = input.inputs.get("operation", "request_approval")
        
        if operation == "request_approval":
            return await self._request_approval(input)
        elif operation == "process_decision":
            return await self._process_decision(input)
        else:
            return AgentExecutionResult(
                success=False,
                error=f"Unknown operation: {operation}"
            )
    
    async def _request_approval(self, input: AgentExecutionInput):
        """Send approval request to users."""
        entity_type = input.inputs["entity_type"]
        entity_id = input.inputs["entity_id"]
        business_role_code = input.inputs["business_role_code"]
        department_id = input.inputs.get("department_id")
        
        # Resolve approvers
        from core_platform.services.finance.approver_resolution_service import ApproverResolutionService
        
        async with get_async_session_context() as session:
            # Get business role
            from core_platform.repositories.core.business_role import BusinessRoleRepository
            role_repo = BusinessRoleRepository(session)
            role = await role_repo.find_by_code(
                account_id=input.context["account_id"],
                code=business_role_code
            )
            
            if not role:
                return AgentExecutionResult(
                    success=False,
                    error=f"Business role {business_role_code} not found"
                )
            
            # Resolve users
            approver_service = ApproverResolutionService(session)
            users = await approver_service.resolve_approvers_for_role(
                business_role_id=role.id,
                account_id=input.context["account_id"],
                department_id=department_id,
                workspace_id=input.context.get("workspace_id")
            )
            
            if not users:
                return AgentExecutionResult(
                    success=False,
                    error=f"No users found with role {business_role_code}"
                )
            
            # Send notifications (integrate with notification service)
            # ... notification logic ...
            
            return AgentExecutionResult(
                success=True,
                outputs={
                    "approvers": [{"id": str(u.id), "email": u.email} for u in users],
                    "approver_count": len(users),
                    "waiting_for": "approval_signal",
                    "sla_hours": input.inputs.get("sla_hours", 24)
                },
                next_action="wait_for_signal"  # Tell UniversalWorkflow to wait
            )
    
    async def _process_decision(self, input: AgentExecutionInput):
        """Process approval decision (called after signal received)."""
        entity_type = input.inputs["entity_type"]
        entity_id = UUID(input.inputs["entity_id"])
        decision = input.inputs["decision"]  # 'approved' or 'rejected'
        user_id = UUID(input.inputs["user_id"])
        comment = input.inputs.get("comment")
        
        async with get_async_session_context() as session:
            # Route to appropriate service based on entity_type
            if entity_type == "CapExProposal":
                # Already handled by WorkflowExecutionService RBAC
                # Just need to call the helper
                from core_platform.services.finance.capex.helpers import ApprovalWorkflowHelper
                
                helper = ApprovalWorkflowHelper(session)
                
                if decision == "approved":
                    await helper.mark_as_approved(
                        proposal_id=entity_id,
                        final_approver_id=user_id
                    )
                else:
                    await helper.record_rejection(
                        proposal_id=entity_id,
                        rejector_id=user_id,
                        reason=comment or "Rejected"
                    )
            
            elif entity_type == "CrossUtilizationAllocation":
                from core_platform.services.finance.cross_utilization_service import CrossUtilizationService
                
                service = CrossUtilizationService(session)
                
                if decision == "approved":
                    await service.approve_donor_hod(
                        allocation_id=entity_id,
                        approved_by=user_id,
                        approved_by_role="HOD",  # From context
                        notes=comment
                    )
                else:
                    await service.reject_donor_hod(
                        allocation_id=entity_id,
                        rejected_by=user_id,
                        rejected_by_role="HOD",
                        reason=comment or "Rejected"
                    )
            
            # Commit happens in helper/service (via session.commit)
            
            return AgentExecutionResult(
                success=True,
                outputs={
                    "decision": decision,
                    "approved_by": str(user_id),
                    "timestamp": datetime.utcnow().isoformat()
                }
            )
```

---

**B. Create BudgetAgent** [1 hour]

```python
# flow/agents/domain/finance/budget_agent.py

class BudgetAgent(BaseAgent):
    """
    Handles budget operations in workflows.
    
    Operations:
    - check_availability
    - reserve_budget
    - release_budget
    - transfer_budget
    """
    
    async def execute(self, input: AgentExecutionInput):
        operation = input.inputs["operation"]
        
        if operation == "check_availability":
            return await self._check_availability(input)
        elif operation == "reserve":
            return await self._reserve(input)
        # ... etc
    
    async def _check_availability(self, input):
        """Check if budget is available."""
        from core_platform.services.finance.capex.helpers import BudgetCheckHelper
        
        async with get_async_session_context() as session:
            helper = BudgetCheckHelper(session)
            result = await helper.check_proposal_budget(
                UUID(input.inputs["proposal_id"])
            )
            
            return AgentExecutionResult(
                success=True,
                outputs={
                    "has_sufficient": result.shortfall == 0,
                    "available": float(result.available),
                    "required": float(result.required),
                    "shortfall": float(result.shortfall)
                }
            )
```

---

**C. Update EntityAgent** [30 min]

Already exists, just verify it handles CapExProposal operations:
- validate
- update_status
- mark_approved
- mark_rejected

---

### Phase 3: Register Agents [15 min]

```python
# flow/agents/registry.py

from flow.agents.core.approval_agent import ApprovalAgent
from flow.agents.core.entity_agent import EntityAgent
from flow.agents.domain.finance.budget_agent import BudgetAgent

AGENT_REGISTRY = {
    "approval_agent": ApprovalAgent,
    "entity_agent": EntityAgent,
    "budget_agent": BudgetAgent,
    # ... others
}
```

---

### Phase 4: Update UniversalWorkflow Step Execution [1 hour]

**Verify/Update:**
```python
# flow/temporal/workflows/universal_workflow.py

async def _execute_step(self, step: Dict):
    """Execute a single step."""
    
    # Get agent type
    agent_type = step.get("agent_type")
    
    if agent_type:
        # Execute via agent
        result = await workflow.execute_activity(
            "execute_agent_activity",  # Generic agent executor
            args=[
                agent_type,
                step.get("inputs", {}),
                self.state.context
            ],
            start_to_close_timeout=timedelta(minutes=5)
        )
    else:
        # Legacy: Direct activity call
        activity_name = step.get("activity_name", f"execute_{step['type']}")
        result = await workflow.execute_activity(
            activity_name,
            args=[...],
            start_to_close_timeout=timedelta(minutes=5)
        )
    
    return result
```

---

### Phase 5: Create Agent Executor Activity [30 min]

```python
# flow/temporal/activities/agent_executor.py

@activity.defn
async def execute_agent_activity(
    agent_type: str,
    inputs: Dict[str, Any],
    context: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Generic agent executor activity.
    
    Routes to appropriate agent based on agent_type.
    """
    activity.logger.info(f"Executing agent: {agent_type}")
    
    from flow.agents.registry import get_agent
    from flow.temporal.models import AgentExecutionInput
    
    # Get agent instance
    agent = get_agent(agent_type)
    if not agent:
        raise ValueError(f"Agent not found: {agent_type}")
    
    # Execute agent
    agent_input = AgentExecutionInput(
        inputs=inputs,
        context=context
    )
    
    result = await agent.execute(agent_input)
    
    if not result.success:
        raise Exception(result.error)
    
    return result.outputs
```

---

### Phase 6: Register Agent Activity [5 min]

```python
# flow/temporal/worker.py

from flow.temporal.activities.agent_executor import execute_agent_activity

self.worker = Worker(
    self.client,
    task_queue=self.task_queue,
    workflows=[UniversalWorkflow],
    activities=[
        execute_step_activity,
        execute_agent_activity,  # 🆕 ADD THIS
        # ... existing activities ...
    ],
    ...
)
```

---

## 🔄 Complete Flow After Integration

### Example: HOD Approval Step

**1. Workflow Definition (from WorkflowResolutionService):**
```python
{
    "id": "hod_approval_1",
    "name": "HOD Approval",
    "type": "approval",
    "agent_type": "approval_agent",
    "business_role_code": "HOD",
    "inputs": {
        "entity_type": "CapExProposal",
        "entity_id": "{{proposal_id}}",
        "business_role_code": "HOD",
        "department_id": "{{department_id}}",
        "operation": "request_approval"
    }
}
```

**2. UniversalWorkflow Executes Step:**
```python
# In UniversalWorkflow._execute_step():
result = await workflow.execute_activity(
    "execute_agent_activity",
    args=[
        "approval_agent",
        step["inputs"],
        self.state.context
    ]
)

# Returns: {approvers: [...], waiting_for: "approval_signal"}
```

**3. User Approves (via REST API):**
```python
POST /approvals/{workflow_run_id}/approve

# WorkflowExecutionService.approve_workflow_step():
# 1. ✅ RBAC validation (our new code)
# 2. ✅ Concurrent check (our new code)
# 3. ✅ Send signal to UniversalWorkflow
```

**4. UniversalWorkflow Receives Signal:**
```python
@workflow.signal(name="approval_decision")
async def handle_approval(self, decision):
    # Store decision
    self._approval_decisions[step_id] = decision
    
    # Call agent to process
    await workflow.execute_activity(
        "execute_agent_activity",
        args=[
            "approval_agent",
            {
                "operation": "process_decision",
                "entity_type": "CapExProposal",
                "entity_id": proposal_id,
                "decision": decision["decision"],
                "user_id": decision["user_id"],
                "comment": decision["comment"]
            },
            context
        ]
    )
```

**5. ApprovalAgent Processes Decision:**
```python
# Calls: ApprovalWorkflowHelper.mark_as_approved()
# Which calls: BudgetTrackingService.convert_reservation_to_allocation()
# Which updates: BudgetAllocation, creates audit trail
```

**6. UniversalWorkflow Continues:**
```python
# Move to next step
next_step = steps[current_index + 1]
await self._execute_step(next_step)
```

---

## 📊 Benefits After Integration

### For Development

- ✅ Add new approval types easily (just new agent)
- ✅ Test agents independently
- ✅ Clear execution flow
- ✅ Easy debugging (agent logs)

### For Operations

- ✅ Monitor agent execution
- ✅ Retry failed agents
- ✅ Agent-level metrics
- ✅ Clear error messages

### For Business

- ✅ Flexible approval routing
- ✅ Dynamic step types
- ✅ Custom business logic per agent
- ✅ Easy to change approval rules

---

## ⏰ Implementation Timeline

### Weekend (Essential)

**Saturday Morning: Quick Integration** [3 hours]
1. Update WorkflowResolutionService to add agent metadata (1 hour)
2. Update ApprovalAgent for CapEx (1 hour)
3. Register agent executor activity (30 min)
4. Test one approval end-to-end (30 min)

**If Works:** Continue with UI  
**If Broken:** Fall back to direct activities (current state works)

---

### After Weekend (Enhancement)

**Week 1:**
- Create BudgetAgent
- Create CrossUtilAgent
- Full agent coverage

**Week 2:**
- Add more agent capabilities
- Enhance ApprovalAgent with delegation
- Add analytics agents

---

## 🎯 Recommendation for Weekend Delivery

### Option A: Full Agent Integration (Risky but Better)

**Pros:**
- Modern architecture
- Future-proof
- Flexible

**Cons:**
- 3 hours of work
- Risk of breaking existing flow
- Need thorough testing

**Time:** Saturday morning (3 hours)

---

### Option B: Keep Current + Document Agent Path (Safe)

**Pros:**
- Current flow works
- No risk of breaking
- Deliver on time

**Cons:**
- Not using agents yet
- Need to integrate later

**Time:** 0 hours (just document)

---

### Option C: Hybrid (Recommended for Weekend)

**For Weekend:**
- Keep current Temporal integration (activities → helpers)
- Document agent integration plan
- Deliver working system

**After Weekend:**
- Integrate agents properly
- Migrate to full agentic architecture
- No rush, do it right

**Time:** 0 hours for weekend, 5 hours next week

---

## 💡 My Recommendation

**For Weekend Delivery:**

✅ **Option C - Hybrid Approach**

**Why:**
1. Current flow works (activities → helpers)
2. Our budget & RBAC fixes are in helpers (will be called!)
3. No risk of breaking before delivery
4. Agents can be integrated next week properly

**For Next Week:**
- Proper agent integration (5 hours)
- Full testing (2 hours)
- Migration plan (1 hour)

**Total:** 8 hours of careful integration vs rushed 3 hours

---

**What do you think?** 

**A.** Integrate agents this weekend (risky, 3 hours)  
**B.** Keep current, integrate next week (safe, proper)  
**C.** Quick test to see if it works, then decide

**My vote:** B (safe delivery) or C (test first)

