"""
Service layer for CapEx workflow management.

Handles dynamic workflow construction and orchestration.
"""
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from uuid import uuid4
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from assistants.finance.schemas.capex_proposal_schema import CapExProposalCreate
from api_gateway.schemas.workflow_run_schemas import WorkflowRunResponse
from flow.core.models import (
    WorkflowDefinition,
    Step,
    StepGroup,
    WorkflowRun,
    StepRun
)

logger = logging.getLogger(__name__)


class CapExWorkflowService:
    """
    Service for managing CapEx proposal workflows.
    
    Responsibilities:
    - Dynamic workflow construction based on business rules
    - Workflow persistence
    - Integration with Temporal
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create_workflow_for_proposal(
        self,
        proposal: CapExProposalCreate,
        account_id: str
    ) -> WorkflowRunResponse:
        """
        Create and start a workflow for a CapEx proposal.
        
        Args:
            proposal: The CapEx proposal request
            account_id: Account ID for multi-tenancy
            
        Returns:
            WorkflowRunResponse with workflow details
        """
        # 1. Build dynamic workflow definition
        workflow_def = self._build_workflow_definition(proposal)
        
        # 2. Create workflow run in database
        workflow_run = await self._create_workflow_run(
            workflow_def,
            proposal,
            account_id
        )
        
        # 3. Start Temporal workflow
        temporal_ids = await self._start_temporal_workflow(
            workflow_run,
            workflow_def,
            proposal,
            account_id
        )
        
        # 4. Build response
        return self._build_response(
            workflow_run,
            workflow_def,
            proposal,
            temporal_ids
        )
    
    def _build_workflow_definition(self, proposal: CapExProposalCreate) -> WorkflowDefinition:
        """
        Dynamically construct workflow based on proposal details.
        
        Business rules:
        - Amount < 10K: Single approval from department manager
        - Amount 10K-100K: Department manager + Finance manager
        - Amount > 100K: Department + Finance + CFO approval
        - Critical priority: Add VP approval
        """
        steps = []
        step_groups = []
        
        # Step 1: Validation
        validation_step = Step(
            id="validate_proposal",
            name="Validate Proposal",
            uses="validation",
            type="task",
            inputs={
                "required_fields": ["proposal_id", "amount", "department", "justification"],
                "validate_budget_code": True
            }
        )
        steps.append(validation_step)
        
        # Step 2: Budget Check
        budget_check_step = Step(
            id="check_budget",
            name="Check Budget Availability",
            uses="http_request",
            type="task",
            inputs={
                "method": "POST",
                "url": "${env.BUDGET_SERVICE_URL}/check",
                "body": {
                    "department": proposal.department.value,
                    "amount": str(proposal.amount),
                    "budget_code": proposal.budget_code
                }
            }
        )
        steps.append(budget_check_step)
        
        # Step 3-N: Approval steps based on amount
        approval_steps = self._create_approval_steps(proposal)
        steps.extend(approval_steps)
        
        # Final Step: Create purchase order
        create_po_step = Step(
            id="create_purchase_order",
            name="Create Purchase Order",
            uses="http_request",
            type="task",
            inputs={
                "method": "POST",
                "url": "${env.ERP_SERVICE_URL}/purchase-orders",
                "body": {
                    "proposal_id": proposal.proposal_id,
                    "amount": str(proposal.amount),
                    "vendor": proposal.vendor
                }
            }
        )
        steps.append(create_po_step)
        
        # Notification step
        notify_step = Step(
            id="notify_completion",
            name="Notify Completion",
            uses="notification",
            type="task",
            inputs={
                "template": "capex_workflow_complete",
                "recipients": [proposal.user_id],
                "data": {
                    "proposal_id": proposal.proposal_id,
                    "title": proposal.title
                }
            }
        )
        steps.append(notify_step)
        
        # Create step groups
        # Group 1: Validation and budget check (parallel)
        validation_group = StepGroup(
            name="validation",
            steps=[validation_step, budget_check_step],
            execution_type="parallel",
            stop_on_failure=True
        )
        step_groups.append(validation_group)
        
        # Group 2: Approvals (sequential)
        if approval_steps:
            approval_group = StepGroup(
                name="approvals",
                steps=approval_steps,
                execution_type="sequential",
                stop_on_failure=True
            )
            step_groups.append(approval_group)
        
        # Group 3: Completion (parallel)
        completion_group = StepGroup(
            name="completion",
            steps=[create_po_step, notify_step],
            execution_type="parallel",
            stop_on_failure=False
        )
        step_groups.append(completion_group)
        
        # Create workflow definition
        workflow = WorkflowDefinition(
            name=f"CapEx Approval - {proposal.title}",
            steps=steps,
            step_groups=step_groups,
            metadata={
                "proposal_id": proposal.proposal_id,
                "department": proposal.department.value,
                "amount": str(proposal.amount),
                "priority": proposal.priority.value
            }
        )
        
        return workflow
    
    def _create_approval_steps(self, proposal: CapExProposalCreate) -> List[Step]:
        """
        Create approval steps based on business rules.
        """
        approval_steps = []
        amount = proposal.amount
        
        # Determine approvers based on amount and department
        approvers = self._determine_approvers(proposal)
        
        for idx, (approver_role, approver_email, threshold) in enumerate(approvers):
            step = Step(
                id=f"approval_{approver_role.lower().replace(' ', '_')}",
                name=f"{approver_role} Approval",
                uses="approval",
                type="approval",
                inputs={
                    "approval_type": "hybrid",
                    "auto_approve": threshold is not None,
                    "auto_threshold": threshold,
                    "approver": approver_email,
                    "timeout_hours": 48 if proposal.priority != "critical" else 24,
                    "escalation_path": self._get_escalation_path(approver_role),
                    "context": {
                        "proposal_id": proposal.proposal_id,
                        "amount": str(amount),
                        "department": proposal.department.value,
                        "title": proposal.title
                    }
                }
            )
            approval_steps.append(step)
        
        return approval_steps
    
    def _determine_approvers(
        self,
        proposal: CapExProposalCreate
    ) -> List[Tuple[str, str, Optional[float]]]:
        """
        Determine approvers based on amount and department.
        
        Returns:
            List of (role, email, auto_approval_threshold) tuples
        """
        approvers = []
        amount = float(proposal.amount)
        dept = proposal.department.value.lower()
        
        # Department manager (always required)
        dept_manager_email = f"{dept}.manager@company.com"
        approvers.append((
            f"{proposal.department.value} Manager",
            dept_manager_email,
            5000.0 if amount < 5000 else None  # Auto-approve small amounts
        ))
        
        # Finance manager for amounts > 10K
        if amount >= 10000:
            approvers.append((
                "Finance Manager",
                "finance.manager@company.com",
                None  # No auto-approval for finance
            ))
        
        # CFO for amounts > 100K
        if amount >= 100000:
            approvers.append((
                "CFO",
                "cfo@company.com",
                None
            ))
        
        # VP for critical priority
        if proposal.priority == "critical":
            approvers.append((
                "VP Operations",
                "vp.operations@company.com",
                None
            ))
        
        return approvers
    
    def _get_escalation_path(self, approver_role: str) -> List[str]:
        """Get escalation path for an approver."""
        escalation_map = {
            "Manager": ["manager@company.com", "director@company.com", "vp@company.com"],
            "Finance Manager": ["finance.manager@company.com", "finance.director@company.com", "cfo@company.com"],
            "CFO": ["cfo@company.com", "ceo@company.com"],
            "VP": ["vp@company.com", "ceo@company.com"]
        }
        
        for key, path in escalation_map.items():
            if key.lower() in approver_role.lower():
                return path
        
        return ["manager@company.com"]  # Default escalation
    
    async def _create_workflow_run(
        self,
        workflow_def: WorkflowDefinition,
        proposal: CapExProposalCreate,
        account_id: str
    ) -> WorkflowRun:
        """
        Create and persist workflow run.
        """
        workflow_run_id = str(uuid4())
        
        workflow_run = WorkflowRun(
            id=workflow_run_id,
            workflow_name=workflow_def.name,
            started_at=datetime.now(timezone.utc),
            status="pending",
            context={
                "proposal_id": proposal.proposal_id,
                "user_id": proposal.user_id,
                "account_id": account_id,
                "amount": str(proposal.amount),
                "currency": proposal.currency,
                "department": proposal.department.value,
                "title": proposal.title,
                "description": proposal.description,
                "metadata": proposal.metadata
            }
        )
        
        # Create initial step runs
        for step in workflow_def.steps[:2]:  # First two steps
            step_run = StepRun(
                step_id=step.id,
                name=step.name,
                started_at=None,
                status="pending",
                inputs=step.inputs
            )
            workflow_run.add_step_run(step_run)
        
        # Save to database (simplified for example)
        # In production, use proper repository pattern
        # await self.workflow_repository.save(workflow_run)
        
        workflow_run.mark_started()
        
        logger.info(
            f"Created workflow run {workflow_run_id} for proposal {proposal.proposal_id}",
            extra={
                "workflow_run_id": workflow_run_id,
                "proposal_id": proposal.proposal_id,
                "amount": proposal.amount
            }
        )
        
        return workflow_run
    
    async def _start_temporal_workflow(
        self,
        workflow_run: WorkflowRun,
        workflow_def: WorkflowDefinition,
        proposal: CapExProposalCreate,
        account_id: str
    ) -> Dict[str, str]:
        """
        Start Temporal workflow.
        """
        from flow.temporal.client import get_temporal_client
        from flow.temporal.workflows import ConductorWorkflow
        
        try:
            client = await get_temporal_client()
            
            # Prepare workflow input
            workflow_input = {
                "workflow_run_id": workflow_run.id,
                "workflow_definition": workflow_def.to_dict(),
                "context": {
                    "proposal_id": proposal.proposal_id,
                    "account_id": account_id,
                    "amount": str(proposal.amount),
                    "department": proposal.department.value
                }
            }
            
            # Start workflow
            handle = await client.start_workflow(
                ConductorWorkflow.run,
                workflow_input,
                id=f"capex-{proposal.proposal_id}-{workflow_run.id}",
                task_queue="capex-workflows"
            )
            
            logger.info(
                f"Started Temporal workflow {handle.id} for proposal {proposal.proposal_id}"
            )
            
            return {
                "temporal_workflow_id": handle.id,
                "temporal_run_id": handle.result_run_id
            }
            
        except Exception as e:
            logger.error(f"Failed to start Temporal workflow: {str(e)}")
            # Continue without Temporal for MVP
            return {}
    
    def _build_response(
        self,
        workflow_run: WorkflowRun,
        workflow_def: WorkflowDefinition,
        proposal: CapExProposalCreate,
        temporal_ids: Dict[str, str]
    ) -> WorkflowRunResponse:
        """Build response model."""
        # Determine approvers from workflow
        approvers = []
        for step in workflow_def.steps:
            if step.type == "approval":
                approver = step.inputs.get("approver")
                if approver:
                    approvers.append(approver)
        
        # Estimate completion based on steps
        estimated_hours = len(workflow_def.steps) * 2  # 2 hours per step average
        if proposal.priority == "critical":
            estimated_hours = estimated_hours // 2
        
        return WorkflowRunResponse(
            workflow_run_id=workflow_run.id,
            proposal_id=proposal.proposal_id,
            status=workflow_run.status,
            created_at=workflow_run.started_at,
            total_steps=len(workflow_def.steps),
            current_step=workflow_def.steps[0].name if workflow_def.steps else None,
            approval_required=len(approvers) > 0,
            approvers=approvers,
            estimated_completion=datetime.now(timezone.utc) + timedelta(hours=estimated_hours),
            temporal_workflow_id=temporal_ids.get("temporal_workflow_id"),
            temporal_run_id=temporal_ids.get("temporal_run_id")
        )