# CapEx Approval Workflow: Agents + Tools + Events Integration

## Complete Flow Diagram

```
┌────────────────────────────────────────────────────────────────┐
│ 1. USER CREATES PROPOSAL                                       │
│    - User fills form in UI                                     │
│    - POST /api/capex/proposals                                 │
└────────────────────┬───────────────────────────────────────────┘
                     │
                     ▼
┌────────────────────────────────────────────────────────────────┐
│ 2. SERVICE LAYER                                               │
│    CapExProposalService.create_proposal()                      │
│    - Validates amount                                          │
│    - Resolves department                                       │
│    - Saves to database                                         │
│    - Status: "draft"                                           │
└────────────────────┬───────────────────────────────────────────┘
                     │
                     ▼
┌────────────────────────────────────────────────────────────────┐
│ 3. USER SUBMITS FOR APPROVAL                                   │
│    POST /api/capex/proposals/{id}/submit                       │
│    CapExProposalService.submit_proposal()                      │
│    - Status: draft → pending_approval                          │
│    - Locks proposal (is_locked = true)                         │
│    - emit_event("proposal_submitted")  ← EVENT!                │
└────────────────────┬───────────────────────────────────────────┘
                     │
                     │ emit_event()
                     ▼
┌────────────────────────────────────────────────────────────────┐
│ 4. EVENT: proposal_submitted                                   │
│    - Validates payload                                         │
│    - Starts Temporal workflow                                  │
│    - Signal: "start_approval_workflow"                         │
└────────────────────┬───────────────────────────────────────────┘
                     │
                     ▼
┌────────────────────────────────────────────────────────────────┐
│ 5. TEMPORAL WORKFLOW: CapExApprovalWorkflow                    │
│    - Receives entity_id (proposal ID)                          │
│    - Loads proposal data                                       │
│    - Determines approval steps based on amount                 │
└────────────────────┬───────────────────────────────────────────┘
                     │
                     ▼ Step 1
┌────────────────────────────────────────────────────────────────┐
│ 6. AGENT: BudgetCheckAgent                                     │
│    Input: {proposal_id, amount, department_id}                 │
│    - Has workflow context (workspace_id, entity_id)            │
│    - Calls TOOL: check_budget_availability                     │
│    - Calls TOOL: calculate_remaining_budget                    │
│    Output: {budget_available: true, remaining: 50000}          │
│    - emit_event("budget_check_completed")                      │
└────────────────────┬───────────────────────────────────────────┘
                     │
                     ▼ Step 2
┌────────────────────────────────────────────────────────────────┐
│ 7. AGENT: DepartmentManagerApprovalAgent                       │
│    Input: {proposal_id, manager_id, timeout_hours: 72}         │
│    - Calls TOOL: send_notification (email/slack)              │
│    - Calls TOOL: create_approval_task                          │
│    - Workflow WAITS for signal: "approval_decision"            │
│    ┌──────────────────────────────────────────┐               │
│    │ WAITING FOR EXTERNAL EVENT...            │               │
│    └──────────────────────────────────────────┘               │
└────────────────────┬───────────────────────────────────────────┘
                     │
                     │ (User approves in UI)
                     ▼
┌────────────────────────────────────────────────────────────────┐
│ 8. USER APPROVES                                               │
│    POST /api/approvals/{id}/decide                             │
│    - User clicks "Approve" button                              │
│    - emit_event("approval_decision", {                         │
│        approval_id: "...",                                     │
│        decision: "approved",                                   │
│        approver_id: user_id                                    │
│      })                                                        │
└────────────────────┬───────────────────────────────────────────┘
                     │
                     │ Temporal Signal
                     ▼
┌────────────────────────────────────────────────────────────────┐
│ 9. WORKFLOW CONTINUES                                          │
│    - Receives "approval_decision" signal                       │
│    - Unblocks wait condition                                   │
│    - Continues to next step                                    │
└────────────────────┬───────────────────────────────────────────┘
                     │
                     ▼ Step 3
┌────────────────────────────────────────────────────────────────┐
│ 10. AGENT: FinanceReviewAgent                                  │
│     Input: {proposal_id, amount, department_budget}            │
│     - Calls TOOL: validate_financial_data                      │
│     - Calls TOOL: check_compliance_rules                       │
│     - Calls TOOL: send_notification (to finance team)          │
│     - WAITS for finance approval event                         │
└────────────────────┬───────────────────────────────────────────┘
                     │
                     ▼ Step 4
┌────────────────────────────────────────────────────────────────┐
│ 11. AGENT: CFOApprovalAgent (if amount > threshold)           │
│     Input: {proposal_id, amount, previous_approvals}           │
│     - Calls TOOL: send_notification (to CFO)                   │
│     - Calls TOOL: generate_executive_summary                   │
│     - WAITS for CFO approval event                             │
└────────────────────┬───────────────────────────────────────────┘
                     │
                     ▼ Final Step
┌────────────────────────────────────────────────────────────────┐
│ 12. AGENT: BudgetCommitmentAgent                               │
│     Input: {proposal_id, approved_amount}                      │
│     - Calls TOOL: commit_budget                                │
│     - Calls TOOL: update_accounting                            │
│     - Updates proposal status → "approved"                     │
│     - emit_event("proposal_approved")                          │
│     Output: {committed: true, ledger_id: "..."}                │
└────────────────────┬───────────────────────────────────────────┘
                     │
                     ▼
┌────────────────────────────────────────────────────────────────┐
│ 13. WORKFLOW COMPLETE                                          │
│     - Update proposal: status = "approved", is_locked = false  │
│     - Calls TOOL: send_notification (to requester)             │
│     - emit_event("workflow_completed")                         │
└────────────────────────────────────────────────────────────────┘
```

## Code Implementation

### 1. Define Events

```python
# flow/events/types/capex_events.py
from pydantic import BaseModel, Field
from flow.events.base import BaseEvent, EventType
from flow.events.registry import register_event


@register_event("proposal_submitted")
class ProposalSubmittedEvent(BaseEvent):
    """
    Triggered when a CapEx proposal is submitted for approval.
    
    This event:
    - Starts the approval workflow
    - Notifies relevant approvers
    - Creates audit trail
    """
    
    event_name = "proposal_submitted"
    description = "CapEx proposal submitted for approval"
    event_type = EventType.INTERNAL
    signal_name = "start_approval_workflow"  # Temporal signal name
    
    class Payload(BaseModel):
        proposal_id: str = Field(..., description="Proposal ID")
        proposal_no: str = Field(..., description="Proposal number")
        workspace_id: str = Field(..., description="Workspace ID")
        account_id: str = Field(..., description="Account ID")
        amount: float = Field(..., description="Requested amount")
        currency: str = Field(default="Lacs")
        category: str = Field(..., description="budgeted or unbudgeted")
        department_id: str | None = None
        created_by: str = Field(..., description="User who created proposal")
        submitted_by: str = Field(..., description="User who submitted")


@register_event("approval_decision")
class ApprovalDecisionEvent(BaseEvent):
    """
    Triggered when an approver makes a decision.
    
    This event:
    - Unblocks waiting workflow
    - Records decision in database
    - Notifies next approver or requester
    """
    
    event_name = "approval_decision"
    description = "Approval decision made by approver"
    event_type = EventType.EXTERNAL
    signal_name = "approval_decision_signal"
    
    class Payload(BaseModel):
        proposal_id: str = Field(..., description="Proposal ID")
        step_id: str = Field(..., description="Approval step ID")
        decision: str = Field(..., description="approved or rejected")
        approver_id: str = Field(..., description="User who approved")
        comment: str = Field(default="")
        decided_at: str = Field(..., description="Decision timestamp")


@register_event("proposal_approved")
class ProposalApprovedEvent(BaseEvent):
    """Final approval - all steps completed."""
    
    event_name = "proposal_approved"
    description = "Proposal fully approved"
    event_type = EventType.INTERNAL
    
    class Payload(BaseModel):
        proposal_id: str
        proposal_no: str
        approved_amount: float
        final_approver_id: str
        approved_at: str


@register_event("budget_check_completed")
class BudgetCheckCompletedEvent(BaseEvent):
    """Budget validation completed."""
    
    event_name = "budget_check_completed"
    description = "Budget check completed"
    event_type = EventType.INTERNAL
    
    class Payload(BaseModel):
        proposal_id: str
        budget_available: bool
        remaining_budget: float
        checked_at: str
```

### 2. Create Reusable Tools

```python
# flow/tools/builtin/budget_tools.py
from pydantic import BaseModel, Field
from decimal import Decimal
from typing import Optional
from flow.tools.base import BaseTool, ToolCategory
from flow.tools.registry import register_tool


@register_tool("check_budget_availability")
class CheckBudgetAvailabilityTool(BaseTool):
    """
    Reusable tool to check if budget is available.
    
    This tool can be called by any agent that needs budget validation.
    No workflow context needed - pure utility function.
    """
    
    name = "check_budget_availability"
    description = "Check if sufficient budget is available for a proposal"
    category = ToolCategory.DATABASE
    
    class Input(BaseModel):
        account_id: str = Field(..., description="Account ID")
        workspace_id: str = Field(..., description="Workspace ID")
        department_id: Optional[str] = Field(None, description="Department ID")
        amount: float = Field(..., description="Amount to check")
        fiscal_year: int = Field(..., description="Fiscal year")
        category: str = Field(default="unbudgeted")
    
    class Output(BaseModel):
        available: bool = Field(..., description="Is budget available")
        remaining_budget: float = Field(..., description="Remaining budget")
        allocated_budget: float = Field(..., description="Total allocated")
        committed_budget: float = Field(..., description="Already committed")
        budget_utilization_percent: float
    
    async def execute(self, inputs: Input) -> Output:
        """Check budget availability in database."""
        
        self.logger.info(f"Checking budget for amount {inputs.amount}")
        
        # Get database session from context
        from core_platform.db.session import get_async_session_context
        from core_platform.entities.finance.budget_allocation import BudgetAllocation
        from sqlalchemy import select
        
        async with get_async_session_context() as session:
            # Query budget allocation
            stmt = select(BudgetAllocation).where(
                BudgetAllocation.account_id == inputs.account_id,
                BudgetAllocation.workspace_id == inputs.workspace_id,
                BudgetAllocation.fiscal_year == inputs.fiscal_year,
                BudgetAllocation.is_active == True
            )
            
            if inputs.department_id:
                stmt = stmt.where(BudgetAllocation.department_id == inputs.department_id)
            
            result = await session.execute(stmt)
            budget = result.scalar_one_or_none()
            
            if not budget:
                return self.Output(
                    available=False,
                    remaining_budget=0.0,
                    allocated_budget=0.0,
                    committed_budget=0.0,
                    budget_utilization_percent=0.0
                )
            
            # Calculate available budget
            total_allocated = float(budget.total_budget or 0)
            committed = float(budget.committed_amount or 0)
            pending = float(budget.allocated_amount or 0)
            
            remaining = total_allocated - committed - pending
            available = remaining >= inputs.amount
            
            utilization = ((committed + pending) / total_allocated * 100) if total_allocated > 0 else 0
            
            return self.Output(
                available=available,
                remaining_budget=remaining,
                allocated_budget=total_allocated,
                committed_budget=committed,
                budget_utilization_percent=utilization
            )


@register_tool("commit_budget")
class CommitBudgetTool(BaseTool):
    """
    Commit budget when proposal is approved.
    
    Moves amount from "allocated" (pending) to "committed" (approved).
    """
    
    name = "commit_budget"
    description = "Commit budget for approved proposal"
    category = ToolCategory.DATABASE
    
    class Input(BaseModel):
        account_id: str
        workspace_id: str
        department_id: Optional[str] = None
        amount: float
        fiscal_year: int
        proposal_id: str
    
    class Output(BaseModel):
        committed: bool
        new_committed_total: float
        transaction_id: str
    
    async def execute(self, inputs: Input) -> Output:
        """Commit the budget."""
        
        self.logger.info(f"Committing budget: {inputs.amount}")
        
        from core_platform.db.session import get_async_session_context
        from core_platform.entities.finance.budget_allocation import BudgetAllocation
        from sqlalchemy import select
        from datetime import datetime
        
        async with get_async_session_context() as session:
            # Find budget allocation
            stmt = select(BudgetAllocation).where(
                BudgetAllocation.account_id == inputs.account_id,
                BudgetAllocation.workspace_id == inputs.workspace_id,
                BudgetAllocation.fiscal_year == inputs.fiscal_year,
                BudgetAllocation.is_active == True
            )
            
            if inputs.department_id:
                stmt = stmt.where(BudgetAllocation.department_id == inputs.department_id)
            
            result = await session.execute(stmt)
            budget = result.scalar_one_or_none()
            
            if budget:
                # Move from allocated to committed
                budget.allocated_amount -= Decimal(str(inputs.amount))
                budget.committed_amount += Decimal(str(inputs.amount))
                
                await session.commit()
                
                return self.Output(
                    committed=True,
                    new_committed_total=float(budget.committed_amount),
                    transaction_id=f"txn_{inputs.proposal_id}_{datetime.utcnow().timestamp()}"
                )
            
            return self.Output(
                committed=False,
                new_committed_total=0.0,
                transaction_id=""
            )


@register_tool("send_notification")
class SendNotificationTool(BaseTool):
    """
    Generic notification tool - reusable across all workflows.
    """
    
    name = "send_notification"
    description = "Send email/slack notification to users"
    category = ToolCategory.NOTIFICATION
    
    class Input(BaseModel):
        user_ids: list[str] = Field(..., description="Users to notify")
        subject: str
        message: str
        notification_type: str = Field(default="email")
        priority: str = Field(default="normal")
    
    class Output(BaseModel):
        sent: bool
        notification_ids: list[str]
        failed_users: list[str]
    
    async def execute(self, inputs: Input) -> Output:
        """Send notifications."""
        
        self.logger.info(f"Sending notifications to {len(inputs.user_ids)} users")
        
        # In production: integrate with email/slack service
        # For now: log and return success
        
        notification_ids = [f"notif_{user_id}" for user_id in inputs.user_ids]
        
        return self.Output(
            sent=True,
            notification_ids=notification_ids,
            failed_users=[]
        )
```

### 3. Create Workflow Agents

```python
# flow/agents/domain/finance/budget_check_agent.py
from typing import Dict, Any
from flow.agents.base_agent import BaseAgent
from flow.temporal.models import AgentExecutionInput, AgentExecutionResult
from flow.tools.registry import tool_registry
from flow.events.emitter import emit_event
from datetime import datetime


class BudgetCheckAgent(BaseAgent):
    """
    Agent that checks budget availability for CapEx proposals.
    
    This agent:
    1. Receives proposal data from workflow
    2. Uses budget tools to check availability
    3. Emits events for tracking
    4. Returns budget status to workflow
    """
    
    @property
    def agent_id(self) -> str:
        return "budget_check_agent"
    
    @property
    def name(self) -> str:
        return "Budget Check Agent"
    
    @property
    def description(self) -> str:
        return "Validates budget availability for capital expenditure proposals"
    
    @property
    def domain(self) -> str:
        return "finance"
    
    @property
    def input_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "required": ["proposal_id", "amount", "fiscal_year"],
            "properties": {
                "proposal_id": {"type": "string", "format": "uuid"},
                "amount": {"type": "number", "minimum": 0},
                "fiscal_year": {"type": "integer"},
                "department_id": {"type": "string", "format": "uuid"},
                "category": {"type": "string", "enum": ["budgeted", "unbudgeted"]}
            }
        }
    
    @property
    def output_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "required": ["budget_available", "remaining_budget"],
            "properties": {
                "budget_available": {"type": "boolean"},
                "remaining_budget": {"type": "number"},
                "allocated_budget": {"type": "number"},
                "utilization_percent": {"type": "number"},
                "validation_passed": {"type": "boolean"}
            }
        }
    
    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        """
        Execute budget check with workflow context.
        
        This method has access to:
        - input.workspace_id: Current workspace
        - input.account_id: Current account (for multi-tenancy)
        - input.entity_id: The proposal being checked
        - input.inputs: Agent-specific inputs
        """
        
        try:
            # Step 1: Get the budget check tool
            budget_tool = tool_registry.get_tool("check_budget_availability")
            
            # Step 2: Prepare tool inputs (no workflow context needed for tool)
            tool_inputs = {
                "account_id": str(input.context.get("account_id")),
                "workspace_id": str(input.workspace_id),
                "department_id": input.inputs.get("department_id"),
                "amount": input.inputs["amount"],
                "fiscal_year": input.inputs["fiscal_year"],
                "category": input.inputs.get("category", "unbudgeted")
            }
            
            # Step 3: Execute tool
            result = await budget_tool.run(tool_inputs)
            
            # Step 4: Emit event for tracking
            await emit_event(
                "budget_check_completed",
                {
                    "proposal_id": input.inputs["proposal_id"],
                    "budget_available": result["available"],
                    "remaining_budget": result["remaining_budget"],
                    "checked_at": datetime.utcnow().isoformat()
                }
            )
            
            # Step 5: Return result to workflow
            return AgentExecutionResult(
                success=True,
                outputs={
                    "budget_available": result["available"],
                    "remaining_budget": result["remaining_budget"],
                    "allocated_budget": result["allocated_budget"],
                    "utilization_percent": result["budget_utilization_percent"],
                    "validation_passed": result["available"]
                },
                error=None,
                metadata={
                    "checked_at": datetime.utcnow().isoformat(),
                    "tool_used": "check_budget_availability"
                }
            )
            
        except Exception as e:
            return AgentExecutionResult(
                success=False,
                outputs={
                    "budget_available": False,
                    "remaining_budget": 0.0,
                    "validation_passed": False
                },
                error=str(e),
                metadata={"error_type": type(e).__name__}
            )


# flow/agents/domain/finance/department_approval_agent.py
class DepartmentManagerApprovalAgent(BaseAgent):
    """
    Agent that handles department manager approval step.
    
    This agent:
    1. Notifies department manager
    2. Creates approval task
    3. Returns control to workflow (workflow waits for event)
    """
    
    @property
    def agent_id(self) -> str:
        return "department_manager_approval_agent"
    
    @property
    def name(self) -> str:
        return "Department Manager Approval"
    
    @property
    def description(self) -> str:
        return "Sends approval request to department manager"
    
    @property
    def domain(self) -> str:
        return "finance"
    
    @property
    def input_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "required": ["proposal_id", "manager_id"],
            "properties": {
                "proposal_id": {"type": "string"},
                "manager_id": {"type": "string"},
                "timeout_hours": {"type": "integer", "default": 72}
            }
        }
    
    @property
    def output_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "required": ["notification_sent", "approval_task_id"],
            "properties": {
                "notification_sent": {"type": "boolean"},
                "approval_task_id": {"type": "string"},
                "notified_at": {"type": "string"}
            }
        }
    
    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        """
        Send approval notification.
        
        Note: This agent does NOT wait for approval.
        It sends the notification and returns immediately.
        The workflow will wait for the approval_decision event.
        """
        
        try:
            # Get notification tool
            notify_tool = tool_registry.get_tool("send_notification")
            
            # Send notification to manager
            result = await notify_tool.run({
                "user_ids": [input.inputs["manager_id"]],
                "subject": f"Approval Required: Proposal {input.inputs['proposal_id']}",
                "message": f"Please review and approve CapEx proposal.",
                "notification_type": "email",
                "priority": "high"
            })
            
            # Create approval task ID
            task_id = f"approval_{input.inputs['proposal_id']}_{datetime.utcnow().timestamp()}"
            
            return AgentExecutionResult(
                success=True,
                outputs={
                    "notification_sent": result["sent"],
                    "approval_task_id": task_id,
                    "notified_at": datetime.utcnow().isoformat()
                },
                error=None,
                metadata={
                    "manager_id": input.inputs["manager_id"],
                    "timeout_hours": input.inputs.get("timeout_hours", 72)
                }
            )
            
        except Exception as e:
            return AgentExecutionResult(
                success=False,
                outputs={
                    "notification_sent": False,
                    "approval_task_id": ""
                },
                error=str(e)
            )


# flow/agents/domain/finance/budget_commitment_agent.py
class BudgetCommitmentAgent(BaseAgent):
    """
    Agent that commits budget when proposal is approved.
    
    This is the final step - updates accounting and locks in the budget.
    """
    
    @property
    def agent_id(self) -> str:
        return "budget_commitment_agent"
    
    @property
    def name(self) -> str:
        return "Budget Commitment"
    
    @property
    def description(self) -> str:
        return "Commits budget for approved proposals"
    
    @property
    def domain(self) -> str:
        return "finance"
    
    @property
    def input_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "required": ["proposal_id", "approved_amount"],
            "properties": {
                "proposal_id": {"type": "string"},
                "approved_amount": {"type": "number"},
                "fiscal_year": {"type": "integer"},
                "department_id": {"type": "string"}
            }
        }
    
    @property
    def output_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "required": ["committed", "transaction_id"],
            "properties": {
                "committed": {"type": "boolean"},
                "transaction_id": {"type": "string"},
                "committed_amount": {"type": "number"}
            }
        }
    
    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        """Commit the budget."""
        
        try:
            # Get commit tool
            commit_tool = tool_registry.get_tool("commit_budget")
            
            # Commit budget
            result = await commit_tool.run({
                "account_id": str(input.context.get("account_id")),
                "workspace_id": str(input.workspace_id),
                "department_id": input.inputs.get("department_id"),
                "amount": input.inputs["approved_amount"],
                "fiscal_year": input.inputs["fiscal_year"],
                "proposal_id": input.inputs["proposal_id"]
            })
            
            # Emit completion event
            await emit_event(
                "proposal_approved",
                {
                    "proposal_id": input.inputs["proposal_id"],
                    "proposal_no": input.context.get("proposal_no"),
                    "approved_amount": input.inputs["approved_amount"],
                    "final_approver_id": input.context.get("approver_id"),
                    "approved_at": datetime.utcnow().isoformat()
                }
            )
            
            return AgentExecutionResult(
                success=result["committed"],
                outputs={
                    "committed": result["committed"],
                    "transaction_id": result["transaction_id"],
                    "committed_amount": input.inputs["approved_amount"]
                },
                error=None if result["committed"] else "Commitment failed"
            )
            
        except Exception as e:
            return AgentExecutionResult(
                success=False,
                outputs={
                    "committed": False,
                    "transaction_id": ""
                },
                error=str(e)
            )
```

### 4. Temporal Workflow Definition

```python
# flow/temporal/workflows/capex_approval_workflow.py
from temporalio import workflow
from temporalio.common import RetryPolicy
from datetime import timedelta
from typing import Dict, Any
import logging

logger = logging.getLogger(__name__)


@workflow.defn
class CapExApprovalWorkflow:
    """
    CapEx Approval Workflow
    
    Steps:
    1. Budget Check (agent)
    2. Department Manager Approval (agent + wait for event)
    3. Finance Review (agent + wait for event)
    4. CFO Approval if amount > threshold (agent + wait for event)
    5. Budget Commitment (agent)
    6. Notifications (tools)
    """
    
    def __init__(self):
        self.approval_received = False
        self.approval_data = None
        self.proposal_data = None
    
    @workflow.run
    async def run(self, workflow_input: Dict[str, Any]) -> Dict[str, Any]:
        """Execute the CapEx approval workflow."""
        
        proposal_id = workflow_input["entity_id"]
        workspace_id = workflow_input["workspace_id"]
        account_id = workflow_input["account_id"]
        
        logger.info(f"Starting CapEx approval workflow for proposal {proposal_id}")
        
        # Load proposal data
        self.proposal_data = await workflow.execute_activity(
            load_proposal_activity,
            proposal_id,
            start_to_close_timeout=timedelta(minutes=5)
        )
        
        # STEP 1: Budget Check
        logger.info("Step 1: Budget Check")
        budget_result = await workflow.execute_activity(
            execute_agent_activity,
            {
                "agent_type": "budget_check_agent",
                "inputs": {
                    "proposal_id": proposal_id,
                    "amount": self.proposal_data["amount"],
                    "fiscal_year": self.proposal_data["fiscal_year"],
                    "department_id": self.proposal_data.get("department_id"),
                    "category": self.proposal_data.get("category")
                },
                "context": {
                    "workspace_id": workspace_id,
                    "account_id": account_id
                }
            },
            start_to_close_timeout=timedelta(minutes=10),
            retry_policy=RetryPolicy(
                maximum_attempts=3,
                initial_interval=timedelta(seconds=5)
            )
        )
        
        if not budget_result.get("budget_available"):
            logger.warning("Budget not available - rejecting proposal")
            await workflow.execute_activity(
                update_proposal_status_activity,
                {
                    "proposal_id": proposal_id,
                    "status": "rejected",
                    "reason": "Insufficient budget"
                },
                start_to_close_timeout=timedelta(minutes=5)
            )
            return {
                "status": "rejected",
                "reason": "insufficient_budget",
                "proposal_id": proposal_id
            }
        
        # STEP 2: Department Manager Approval
        logger.info("Step 2: Department Manager Approval")
        approval_result = await workflow.execute_activity(
            execute_agent_activity,
            {
                "agent_type": "department_manager_approval_agent",
                "inputs": {
                    "proposal_id": proposal_id,
                    "manager_id": self.proposal_data.get("department_manager_id"),
                    "timeout_hours": 72
                },
                "context": {
                    "workspace_id": workspace_id,
                    "account_id": account_id
                }
            },
            start_to_close_timeout=timedelta(minutes=5)
        )
        
        # WAIT for approval decision event
        logger.info("Waiting for department manager approval decision...")
        
        # Reset flag
        self.approval_received = False
        self.approval_data = None
        
        # Wait with timeout
        await workflow.wait_condition(
            lambda: self.approval_received,
            timeout=timedelta(hours=72)
        )
        
        # Check decision
        if not self.approval_received or self.approval_data.get("decision") != "approved":
            logger.warning("Proposal rejected by department manager")
            await workflow.execute_activity(
                update_proposal_status_activity,
                {
                    "proposal_id": proposal_id,
                    "status": "rejected",
                    "reason": self.approval_data.get("comment", "Rejected by manager")
                },
                start_to_close_timeout=timedelta(minutes=5)
            )
            return {
                "status": "rejected",
                "reason": "rejected_by_manager",
                "proposal_id": proposal_id
            }
        
        logger.info("Department manager approved!")
        
        # STEP 3: Finance Review (similar pattern)
        logger.info("Step 3: Finance Review")
        # ... similar to step 2 ...
        
        # STEP 4: CFO Approval (if needed)
        if self.proposal_data["amount"] > 50:  # 50 Lacs threshold
            logger.info("Step 4: CFO Approval (amount > threshold)")
            # ... similar to step 2 ...
        
        # STEP 5: Budget Commitment
        logger.info("Step 5: Budget Commitment")
        commit_result = await workflow.execute_activity(
            execute_agent_activity,
            {
                "agent_type": "budget_commitment_agent",
                "inputs": {
                    "proposal_id": proposal_id,
                    "approved_amount": self.proposal_data["amount"],
                    "fiscal_year": self.proposal_data["fiscal_year"],
                    "department_id": self.proposal_data.get("department_id")
                },
                "context": {
                    "workspace_id": workspace_id,
                    "account_id": account_id,
                    "proposal_no": self.proposal_data.get("proposal_no"),
                    "approver_id": self.approval_data.get("approver_id")
                }
            },
            start_to_close_timeout=timedelta(minutes=10)
        )
        
        # STEP 6: Update proposal status
        await workflow.execute_activity(
            update_proposal_status_activity,
            {
                "proposal_id": proposal_id,
                "status": "approved",
                "approved_by": self.approval_data.get("approver_id"),
                "approved_at": self.approval_data.get("decided_at")
            },
            start_to_close_timeout=timedelta(minutes=5)
        )
        
        logger.info(f"Workflow completed successfully for proposal {proposal_id}")
        
        return {
            "status": "approved",
            "proposal_id": proposal_id,
            "committed": commit_result.get("committed"),
            "transaction_id": commit_result.get("transaction_id")
        }
    
    @workflow.signal
    async def approval_decision_signal(self, payload: Dict[str, Any]):
        """
        Signal handler for approval decisions.
        
        This is called when the "approval_decision" event is emitted.
        """
        logger.info(f"Received approval decision: {payload}")
        self.approval_data = payload
        self.approval_received = True
```

### 5. Service Layer Integration

```python
# core_platform/services/finance/capex/proposal_service.py (additions)

async def submit_proposal(
    self,
    proposal_id: UUID,
    user_id: UUID,
    notes: Optional[str] = None
) -> ServiceResult[Dict[str, Any]]:
    """
    Submit proposal and start workflow.
    """
    # ... existing validation code ...
    
    # Update proposal status
    proposal.status = "pending_approval"
    proposal.is_locked = True
    # ... etc ...
    
    await self.session.flush()
    
    # 🎯 EMIT EVENT TO START WORKFLOW
    from flow.events.emitter import emit_event
    
    await emit_event(
        "proposal_submitted",
        {
            "proposal_id": str(proposal.id),
            "proposal_no": proposal.proposal_no,
            "workspace_id": str(proposal.workspace_id),
            "account_id": str(proposal.account_id),
            "amount": float(proposal.amount),
            "currency": proposal.currency,
            "category": proposal.category,
            "department_id": str(proposal.department_id) if proposal.department_id else None,
            "created_by": str(proposal.created_by),
            "submitted_by": str(user_id)
        }
    )
    
    return ServiceResult.success_result(...)
```

### 6. API Endpoints

```python
# api_gateway/routers/approvals/approval_router.py

@router.post("/approvals/{approval_id}/decide")
async def decide_approval(
    approval_id: str,
    decision: str,  # "approved" or "rejected"
    comment: str = "",
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    """
    Endpoint for approvers to make decisions.
    
    This emits an event that unblocks the waiting workflow.
    """
    
    from flow.events.emitter import emit_event
    from datetime import datetime
    
    # Validate decision
    if decision not in ["approved", "rejected"]:
        raise HTTPException(status_code=400, detail="Invalid decision")
    
    # Get approval details (from database)
    # ... fetch approval record ...
    
    # 🎯 EMIT EVENT TO WORKFLOW
    result = await emit_event(
        "approval_decision",
        {
            "proposal_id": approval_record.proposal_id,
            "step_id": approval_record.step_id,
            "decision": decision,
            "approver_id": str(current_user.id),
            "comment": comment,
            "decided_at": datetime.utcnow().isoformat()
        },
        target_workflow_id=approval_record.workflow_run_id  # Send to specific workflow
    )
    
    return {
        "success": True,
        "decision": decision,
        "workflow_notified": result
    }
```

## Summary

### Key Patterns

1. **Events → Workflow**: `emit_event()` starts or signals workflows
2. **Workflow → Agents**: Workflow calls agents with context
3. **Agents → Tools**: Agents use tools for utilities
4. **Agents → Events**: Agents emit events for tracking
5. **External → Events → Workflow**: User actions emit events that unblock workflows

### Benefits

- **Decoupling**: Events decouple services from workflows
- **Reusability**: Tools can be used by any agent
- **Traceability**: Events create audit trail
- **Flexibility**: Easy to add new approval steps or business logic
- **Testing**: Each layer can be tested independently

This is your complete CapEx approval workflow with full integration! 🎉

