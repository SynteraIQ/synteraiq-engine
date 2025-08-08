"""
Enhanced Approval Agent with proper PENDING state handling and external approval support.

This module provides an improved approval agent that:
- Returns PENDING status for manual approvals
- Stores approval requests in database
- Supports webhook/API-based approval updates
- Handles timeout and escalation
"""
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone, timedelta
from uuid import uuid4
from enum import Enum
import asyncio
import logging

from flow.agents.base import BaseStepAgent, StepConfig, StepResult, ExecutionContext, StepStatus
from flow.core.registry import register_agent, AgentMetadata, AgentCapability

logger = logging.getLogger(__name__)


class ApprovalStatus(Enum):
    """Approval request status."""
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    TIMEOUT = "timeout"
    ESCALATED = "escalated"


class ApprovalRequest:
    """Represents an approval request."""
    
    def __init__(
        self,
        request_id: str,
        workflow_run_id: str,
        step_id: str,
        approver: str,
        amount: float,
        currency: str,
        context: Dict[str, Any],
        timeout_at: datetime,
        escalation_path: Optional[List[str]] = None
    ):
        self.request_id = request_id
        self.workflow_run_id = workflow_run_id
        self.step_id = step_id
        self.approver = approver
        self.amount = amount
        self.currency = currency
        self.context = context
        self.created_at = datetime.now(timezone.utc)
        self.timeout_at = timeout_at
        self.escalation_path = escalation_path or []
        self.status = ApprovalStatus.PENDING
        self.decision = None
        self.decision_by = None
        self.decision_at = None
        self.decision_comment = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for storage."""
        return {
            "request_id": self.request_id,
            "workflow_run_id": self.workflow_run_id,
            "step_id": self.step_id,
            "approver": self.approver,
            "amount": self.amount,
            "currency": self.currency,
            "context": self.context,
            "created_at": self.created_at.isoformat(),
            "timeout_at": self.timeout_at.isoformat(),
            "escalation_path": self.escalation_path,
            "status": self.status.value,
            "decision": self.decision,
            "decision_by": self.decision_by,
            "decision_at": self.decision_at.isoformat() if self.decision_at else None,
            "decision_comment": self.decision_comment
        }


class ApprovalStateManager:
    """
    Manages approval state and handles external updates.
    
    This would typically be backed by a database, but for now uses in-memory storage.
    """
    
    def __init__(self):
        self._approvals: Dict[str, ApprovalRequest] = {}
        self._workflow_approvals: Dict[str, List[str]] = {}  # workflow_id -> [request_ids]
        self._lock = asyncio.Lock()
    
    async def create_approval_request(
        self,
        workflow_run_id: str,
        step_id: str,
        approver: str,
        amount: float,
        currency: str,
        context: Dict[str, Any],
        timeout_hours: int = 24,
        escalation_path: Optional[List[str]] = None
    ) -> ApprovalRequest:
        """Create and store a new approval request."""
        async with self._lock:
            request_id = str(uuid4())
            timeout_at = datetime.now(timezone.utc) + timedelta(hours=timeout_hours)
            
            request = ApprovalRequest(
                request_id=request_id,
                workflow_run_id=workflow_run_id,
                step_id=step_id,
                approver=approver,
                amount=amount,
                currency=currency,
                context=context,
                timeout_at=timeout_at,
                escalation_path=escalation_path
            )
            
            self._approvals[request_id] = request
            
            if workflow_run_id not in self._workflow_approvals:
                self._workflow_approvals[workflow_run_id] = []
            self._workflow_approvals[workflow_run_id].append(request_id)
            
            logger.info(f"Created approval request {request_id} for workflow {workflow_run_id}")
            return request
    
    async def get_approval_request(self, request_id: str) -> Optional[ApprovalRequest]:
        """Get an approval request by ID."""
        return self._approvals.get(request_id)
    
    async def get_workflow_approvals(self, workflow_run_id: str) -> List[ApprovalRequest]:
        """Get all approval requests for a workflow."""
        request_ids = self._workflow_approvals.get(workflow_run_id, [])
        return [self._approvals[rid] for rid in request_ids if rid in self._approvals]
    
    async def update_approval_decision(
        self,
        request_id: str,
        approved: bool,
        decided_by: str,
        comment: Optional[str] = None
    ) -> bool:
        """
        Update an approval decision from external source.
        
        This would be called by an API endpoint when someone approves/rejects.
        """
        async with self._lock:
            request = self._approvals.get(request_id)
            if not request:
                logger.error(f"Approval request {request_id} not found")
                return False
            
            if request.status != ApprovalStatus.PENDING:
                logger.warning(f"Approval request {request_id} already decided: {request.status}")
                return False
            
            request.status = ApprovalStatus.APPROVED if approved else ApprovalStatus.REJECTED
            request.decision = approved
            request.decision_by = decided_by
            request.decision_at = datetime.now(timezone.utc)
            request.decision_comment = comment
            
            logger.info(
                f"Approval request {request_id} {'approved' if approved else 'rejected'} by {decided_by}"
            )
            return True
    
    async def check_for_timeout(self, request_id: str) -> bool:
        """Check if an approval request has timed out."""
        request = self._approvals.get(request_id)
        if not request:
            return False
        
        if request.status != ApprovalStatus.PENDING:
            return False
        
        if datetime.now(timezone.utc) > request.timeout_at:
            async with self._lock:
                request.status = ApprovalStatus.TIMEOUT
                logger.warning(f"Approval request {request_id} timed out")
            return True
        
        return False
    
    async def escalate_approval(self, request_id: str) -> Optional[str]:
        """
        Escalate approval to next level.
        
        Returns the new approver or None if no escalation path.
        """
        async with self._lock:
            request = self._approvals.get(request_id)
            if not request or not request.escalation_path:
                return None
            
            # Find current position in escalation path
            try:
                current_index = request.escalation_path.index(request.approver)
                if current_index < len(request.escalation_path) - 1:
                    new_approver = request.escalation_path[current_index + 1]
                    request.approver = new_approver
                    request.status = ApprovalStatus.ESCALATED
                    logger.info(f"Escalated approval {request_id} to {new_approver}")
                    return new_approver
            except ValueError:
                # Approver not in escalation path, start from beginning
                if request.escalation_path:
                    new_approver = request.escalation_path[0]
                    request.approver = new_approver
                    request.status = ApprovalStatus.ESCALATED
                    return new_approver
            
            return None


# Global approval state manager (would be database-backed in production)
approval_state_manager = ApprovalStateManager()


@register_agent(
    "approval_enhanced",
    metadata=AgentMetadata(
        name="EnhancedApprovalAgent",
        description="Approval agent with proper PENDING state and external approval support",
        capabilities={AgentCapability.ASYNC, AgentCapability.STATEFUL},
        singleton=True
    )
)
class EnhancedApprovalAgent(BaseStepAgent):
    """
    Enhanced approval agent that properly handles pending states.
    
    Features:
    - Returns PENDING status for manual approvals
    - Stores approval requests for external processing
    - Supports auto-approval based on thresholds
    - Handles timeout and escalation
    """
    
    def __init__(self, name: str = None):
        super().__init__(name)
        self.state_manager = approval_state_manager
    
    async def execute(
        self,
        config: StepConfig,
        context: ExecutionContext
    ) -> StepResult:
        """
        Execute approval logic with proper PENDING support.
        """
        # Get configuration
        threshold = config.inputs.get("threshold")
        auto_approve = config.inputs.get("auto_approve", False)
        approver = config.inputs.get("approver", "system")
        timeout_hours = config.inputs.get("timeout_hours", 24)
        escalation_path = config.inputs.get("escalation_path", [])
        check_existing = config.inputs.get("check_existing", True)
        
        # Get amount from context
        amount = context.get("amount") or context.get("budget_requested", 0)
        currency = context.get("currency", "INR")
        
        # Check for existing approval request (for resume scenarios)
        if check_existing:
            existing_approvals = await self.state_manager.get_workflow_approvals(
                context.workflow_run_id
            )
            for approval in existing_approvals:
                if approval.step_id == config.id:
                    # Found existing approval for this step
                    return await self._handle_existing_approval(config, approval)
        
        # Auto-approval logic
        if auto_approve and threshold and amount <= threshold:
            self.logger.info(
                f"Auto-approving: amount {amount} within threshold {threshold}"
            )
            return StepResult.success(
                config.id,
                {
                    "approved": True,
                    "approver": "system",
                    "reason": f"Auto-approved: within threshold of {threshold}",
                    "approved_at": datetime.now(timezone.utc).isoformat(),
                    "amount": amount,
                    "currency": currency
                }
            )
        
        # Create approval request for manual processing
        approval_request = await self.state_manager.create_approval_request(
            workflow_run_id=context.workflow_run_id,
            step_id=config.id,
            approver=approver,
            amount=amount,
            currency=currency,
            context={
                "account_id": context.account_id,
                "user_id": context.user_id,
                "proposal_id": context.get("proposal_id"),
                "metadata": config.metadata
            },
            timeout_hours=timeout_hours,
            escalation_path=escalation_path
        )
        
        self.logger.info(
            f"Created approval request {approval_request.request_id} for {approver}",
            extra={
                "request_id": approval_request.request_id,
                "workflow_run_id": context.workflow_run_id,
                "amount": amount,
                "currency": currency
            }
        )
        
        # Return PENDING status with approval request details
        return StepResult(
            step_id=config.id,
            status=StepStatus.PENDING,
            outputs={
                "approval_request_id": approval_request.request_id,
                "approver": approver,
                "amount": amount,
                "currency": currency,
                "timeout_at": approval_request.timeout_at.isoformat(),
                "status": "pending_approval",
                "message": f"Awaiting approval from {approver}",
                "check_status_url": f"/api/v1/approvals/{approval_request.request_id}"
            }
        )
    
    async def _handle_existing_approval(
        self,
        config: StepConfig,
        approval: ApprovalRequest
    ) -> StepResult:
        """Handle checking an existing approval request."""
        
        # Check for timeout
        if await self.state_manager.check_for_timeout(approval.request_id):
            # Handle timeout - could escalate or fail
            if approval.escalation_path:
                new_approver = await self.state_manager.escalate_approval(
                    approval.request_id
                )
                if new_approver:
                    return StepResult(
                        step_id=config.id,
                        status=StepStatus.PENDING,
                        outputs={
                            "approval_request_id": approval.request_id,
                            "approver": new_approver,
                            "status": "escalated",
                            "message": f"Escalated to {new_approver} due to timeout"
                        }
                    )
            
            # No escalation available, fail the step
            return StepResult.error(
                config.id,
                f"Approval request timed out after {config.inputs.get('timeout_hours', 24)} hours"
            )
        
        # Check current status
        if approval.status == ApprovalStatus.APPROVED:
            return StepResult.success(
                config.id,
                {
                    "approved": True,
                    "approver": approval.decision_by,
                    "approved_at": approval.decision_at.isoformat(),
                    "comment": approval.decision_comment,
                    "amount": approval.amount,
                    "currency": approval.currency
                }
            )
        elif approval.status == ApprovalStatus.REJECTED:
            return StepResult.error(
                config.id,
                f"Approval rejected by {approval.decision_by}",
                {
                    "approved": False,
                    "rejected_by": approval.decision_by,
                    "rejected_at": approval.decision_at.isoformat(),
                    "comment": approval.decision_comment
                }
            )
        else:
            # Still pending
            return StepResult(
                step_id=config.id,
                status=StepStatus.PENDING,
                outputs={
                    "approval_request_id": approval.request_id,
                    "approver": approval.approver,
                    "status": "still_pending",
                    "message": f"Still awaiting approval from {approval.approver}",
                    "created_at": approval.created_at.isoformat(),
                    "timeout_at": approval.timeout_at.isoformat()
                }
            )
    
    async def check_approval_status(self, request_id: str) -> Dict[str, Any]:
        """
        Check the status of an approval request.
        
        This method can be called by external systems to check status.
        """
        approval = await self.state_manager.get_approval_request(request_id)
        if not approval:
            return {"error": "Approval request not found"}
        
        return {
            "request_id": approval.request_id,
            "status": approval.status.value,
            "approver": approval.approver,
            "amount": approval.amount,
            "currency": approval.currency,
            "created_at": approval.created_at.isoformat(),
            "timeout_at": approval.timeout_at.isoformat(),
            "decision": approval.decision,
            "decision_by": approval.decision_by,
            "decision_at": approval.decision_at.isoformat() if approval.decision_at else None,
            "decision_comment": approval.decision_comment
        }


# API Handler for external approval updates (would be in a FastAPI router)
async def handle_approval_decision(
    request_id: str,
    approved: bool,
    decided_by: str,
    comment: Optional[str] = None
) -> Dict[str, Any]:
    """
    Handle approval decision from external source.
    
    This would typically be called from an API endpoint.
    """
    success = await approval_state_manager.update_approval_decision(
        request_id=request_id,
        approved=approved,
        decided_by=decided_by,
        comment=comment
    )
    
    if success:
        # Notify workflow executor to resume
        # This would trigger the workflow to continue
        return {
            "success": True,
            "message": f"Approval {'approved' if approved else 'rejected'}",
            "request_id": request_id
        }
    else:
        return {
            "success": False,
            "message": "Failed to update approval decision",
            "request_id": request_id
        }


# Polling function for workflow executor
async def poll_for_approval_completion(
    request_id: str,
    poll_interval: int = 5,
    max_attempts: int = 720  # 1 hour with 5-second intervals
) -> Optional[ApprovalRequest]:
    """
    Poll for approval completion.
    
    Used by workflow executor to wait for external approval.
    """
    for attempt in range(max_attempts):
        approval = await approval_state_manager.get_approval_request(request_id)
        
        if not approval:
            logger.error(f"Approval request {request_id} not found")
            return None
        
        if approval.status in [ApprovalStatus.APPROVED, ApprovalStatus.REJECTED]:
            return approval
        
        if approval.status == ApprovalStatus.TIMEOUT:
            return approval
        
        await asyncio.sleep(poll_interval)
    
    # Max attempts reached
    logger.warning(f"Polling timeout for approval {request_id}")
    return None