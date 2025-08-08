"""
Manual approval agent for handling approvals that require human intervention.
"""
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone, timedelta
from uuid import uuid4

from flow.agents.base import StepConfig, StepResult, ExecutionContext, StepStatus
from flow.agents.approval_strategy import ApprovalStrategy
from flow.core.repositories.approval_repository import ApprovalRepository
from flow.core.entities.approval import ApprovalRequest, ApprovalStatus


class ManualApprovalAgent(ApprovalStrategy):
    """
    Handles manual approvals that require human intervention.
    
    Features:
    - Creates approval requests in database
    - Supports multiple approvers
    - Handles escalation paths
    - Manages timeouts and reminders
    - Tracks approval history
    """
    
    def __init__(self, approval_repository: Optional[ApprovalRepository] = None):
        super().__init__()
        self.approval_repository = approval_repository
    
    async def execute(
        self,
        config: StepConfig,
        context: ExecutionContext,
        amount: float,
        currency: str
    ) -> StepResult:
        """
        Execute manual approval logic.
        
        Creates an approval request and returns PENDING status,
        allowing the workflow to pause until approval is received.
        """
        # Get manual approval configuration
        approver = config.inputs.get("approver", "manager")
        approvers = config.inputs.get("approvers", [approver])  # Support multiple approvers
        timeout_hours = config.inputs.get("timeout_hours", 24)
        escalation_path = config.inputs.get("escalation_path", [])
        require_all = config.inputs.get("require_all_approvers", False)
        min_approvals = config.inputs.get("min_approvals", 1)
        
        # Check for existing approval (for resume scenarios)
        existing_approval_id = context.get("approval_request_id")
        if existing_approval_id:
            return await self._check_existing_approval(
                config,
                existing_approval_id,
                amount,
                currency
            )
        
        # Determine the primary approver
        primary_approver = self._select_approver(
            approvers=approvers,
            context=context,
            amount=amount
        )
        
        # Create approval request
        approval_request_id = await self._create_approval_request(
            config=config,
            context=context,
            approver=primary_approver,
            approvers=approvers,
            amount=amount,
            currency=currency,
            timeout_hours=timeout_hours,
            escalation_path=escalation_path
        )
        
        self.logger.info(
            f"Created manual approval request {approval_request_id}",
            extra={
                "step_id": config.id,
                "approver": primary_approver,
                "amount": amount,
                "currency": currency,
                "timeout_hours": timeout_hours
            }
        )
        
        # Send notifications (would integrate with notification service)
        await self._send_approval_notifications(
            approval_request_id=approval_request_id,
            approvers=approvers,
            amount=amount,
            currency=currency,
            context=context
        )
        
        # Return PENDING status to pause workflow
        return StepResult(
            step_id=config.id,
            status=StepStatus.PENDING,
            outputs=self._create_approval_context(
                amount=amount,
                currency=currency,
                approval_request_id=approval_request_id,
                approver=primary_approver,
                approvers=approvers,
                approval_type="manual",
                status="pending_approval",
                timeout_at=(datetime.now(timezone.utc) + timedelta(hours=timeout_hours)).isoformat(),
                escalation_path=escalation_path,
                require_all=require_all,
                min_approvals=min_approvals,
                message=self._generate_pending_message(primary_approver, approvers, require_all),
                notification_sent=True,
                check_status_url=f"/api/v1/approvals/{approval_request_id}"
            )
        )
    
    def can_handle(self, config: StepConfig) -> bool:
        """
        Check if this strategy can handle manual approval.
        
        Returns True if:
        - auto_approve is False or not set
        - approver is specified
        - approval_type is "manual"
        """
        return (
            not config.inputs.get("auto_approve", False) or
            config.inputs.get("approver") is not None or
            config.inputs.get("approvers") is not None or
            config.inputs.get("approval_type") == "manual"
        )
    
    def validate_config(self, config: StepConfig) -> Optional[str]:
        """Validate manual approval configuration."""
        # Check for approver specification
        approver = config.inputs.get("approver")
        approvers = config.inputs.get("approvers", [])
        
        if not approver and not approvers:
            return "Either 'approver' or 'approvers' must be specified for manual approval"
        
        # Validate timeout
        timeout_hours = config.inputs.get("timeout_hours")
        if timeout_hours is not None:
            if not isinstance(timeout_hours, (int, float)) or timeout_hours <= 0:
                return "timeout_hours must be a positive number"
        
        # Validate min_approvals
        min_approvals = config.inputs.get("min_approvals", 1)
        if min_approvals < 1:
            return "min_approvals must be at least 1"
        
        if min_approvals > len(approvers) and approvers:
            return f"min_approvals ({min_approvals}) cannot exceed number of approvers ({len(approvers)})"
        
        return None
    
    def _select_approver(
        self,
        approvers: List[str],
        context: ExecutionContext,
        amount: float
    ) -> str:
        """
        Select the appropriate approver based on rules.
        
        Can implement complex logic like:
        - Amount-based routing
        - Department-based routing
        - Load balancing
        - Availability checking
        """
        if not approvers:
            return "default_approver"
        
        # Amount-based routing example
        if amount > 1000000 and "senior_manager" in approvers:
            return "senior_manager"
        elif amount > 100000 and "manager" in approvers:
            return "manager"
        
        # Department-based routing
        department = context.get("department", "").lower()
        for approver in approvers:
            if department in approver.lower():
                return approver
        
        # Default to first approver
        return approvers[0]
    
    async def _create_approval_request(
        self,
        config: StepConfig,
        context: ExecutionContext,
        approver: str,
        approvers: List[str],
        amount: float,
        currency: str,
        timeout_hours: int,
        escalation_path: List[str]
    ) -> str:
        """Create approval request in database or external system."""
        # If repository is available, use it
        if self.approval_repository:
            approval = await self.approval_repository.create_approval_request(
                workflow_run_id=context.workflow_run_id,
                step_id=config.id,
                approver=approver,
                amount=amount,
                currency=currency,
                timeout_hours=timeout_hours,
                context={
                    "account_id": context.account_id,
                    "user_id": context.user_id,
                    "approvers": approvers,
                    "metadata": config.metadata
                },
                escalation_path=escalation_path
            )
            return str(approval.id)
        
        # Fallback to generating ID
        return str(uuid4())
    
    async def _check_existing_approval(
        self,
        config: StepConfig,
        approval_request_id: str,
        amount: float,
        currency: str
    ) -> StepResult:
        """Check status of existing approval request."""
        if self.approval_repository:
            from uuid import UUID
            approval = await self.approval_repository.get_approval_by_id(
                UUID(approval_request_id)
            )
            
            if approval:
                if approval.status == ApprovalStatus.APPROVED:
                    return StepResult.success(
                        config.id,
                        self._create_approval_context(
                            amount=amount,
                            currency=currency,
                            approved=True,
                            approver=approval.decision_by,
                            approval_type="manual",
                            approved_at=approval.decision_at.isoformat() if approval.decision_at else None,
                            comment=approval.decision_comment
                        )
                    )
                elif approval.status == ApprovalStatus.REJECTED:
                    return StepResult.error(
                        config.id,
                        f"Approval rejected by {approval.decision_by}",
                        self._create_approval_context(
                            amount=amount,
                            currency=currency,
                            approved=False,
                            rejected_by=approval.decision_by,
                            rejection_reason=approval.decision_comment
                        )
                    )
                elif approval.status == ApprovalStatus.TIMEOUT:
                    return StepResult.error(
                        config.id,
                        "Approval request timed out",
                        {"timeout": True}
                    )
        
        # Still pending
        return StepResult(
            step_id=config.id,
            status=StepStatus.PENDING,
            outputs={
                "approval_request_id": approval_request_id,
                "status": "still_pending",
                "message": "Awaiting approval decision"
            }
        )
    
    async def _send_approval_notifications(
        self,
        approval_request_id: str,
        approvers: List[str],
        amount: float,
        currency: str,
        context: ExecutionContext
    ):
        """
        Send notifications to approvers.
        
        Would integrate with:
        - Email service
        - Slack/Teams
        - SMS
        - In-app notifications
        """
        for approver in approvers:
            self.logger.info(
                f"Sending approval notification to {approver}",
                extra={
                    "approval_request_id": approval_request_id,
                    "amount": amount,
                    "currency": currency
                }
            )
            
            # In production, this would call notification services
            # await notification_service.send_approval_request(
            #     to=approver,
            #     approval_id=approval_request_id,
            #     amount=amount,
            #     currency=currency,
            #     requester=context.user_id,
            #     context=context
            # )
    
    def _generate_pending_message(
        self,
        primary_approver: str,
        approvers: List[str],
        require_all: bool
    ) -> str:
        """Generate descriptive pending message."""
        if require_all and len(approvers) > 1:
            return f"Awaiting approval from all {len(approvers)} approvers"
        elif len(approvers) > 1:
            return f"Awaiting approval from {primary_approver} (and {len(approvers)-1} others)"
        else:
            return f"Awaiting approval from {primary_approver}"