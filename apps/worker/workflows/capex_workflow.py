"""
CapEx Approval Workflow using Temporal

This workflow handles the complete CapEx approval process including:
- Initial submission and validation
- Multi-level approval routing
- Notifications and escalations
- Status tracking and updates
- Final approval/rejection handling
"""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from temporalio import workflow, activity
from temporalio.common import RetryPolicy
from dataclasses import dataclass
from enum import Enum

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class ApprovalStatus(Enum):
    """Approval status enumeration"""
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    ESCALATED = "escalated"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class ApprovalLevel(Enum):
    """Approval level enumeration"""
    DEPARTMENT = "department"
    FINANCE = "finance"
    EXECUTIVE = "executive"
    BOARD = "board"


@dataclass
class CapExRequest:
    """CapEx request data structure"""
    id: str
    title: str
    description: str
    amount: float
    department: str
    requestor_id: str
    requestor_name: str
    category: str
    justification: str
    expected_roi: float
    timeline: str
    attachments: List[str]
    account_id: str
    organization_id: str
    created_at: datetime


@dataclass
class ApprovalStep:
    """Approval step configuration"""
    step_number: int
    name: str
    approval_level: ApprovalLevel
    required_approvers: int
    timeout_hours: int
    approver_group_id: Optional[str] = None
    approver_role: Optional[str] = None
    is_required: bool = True
    can_escalate: bool = False


@dataclass
class ApprovalDecision:
    """Approval decision data"""
    step_number: int
    approver_id: str
    approver_name: str
    decision: ApprovalStatus
    decided_at: datetime
    comments: Optional[str] = None
    approved_amount: Optional[float] = None
    conditions: Optional[str] = None


@dataclass
class WorkflowState:
    """Workflow state tracking"""
    request: CapExRequest
    current_step: int
    total_steps: int
    status: ApprovalStatus
    decisions: List[ApprovalDecision]
    workflow_id: str
    started_at: datetime
    expires_at: datetime
    notifications_sent: List[str]
    escalations: List[str]


# Activity Definitions
@activity.defn
async def validate_capex_request(request: CapExRequest) -> Dict[str, Any]:
    """Validate CapEx request data and business rules"""
    logger.info(f"Validating CapEx request: {request.id}")
    
    # Simulate validation logic
    await asyncio.sleep(1)
    
    validation_result = {
        "is_valid": True,
        "errors": [],
        "warnings": [],
        "requires_additional_info": False
    }
    
    # Basic validation rules
    if request.amount <= 0:
        validation_result["is_valid"] = False
        validation_result["errors"].append("Amount must be greater than 0")
    
    if not request.title or len(request.title.strip()) < 5:
        validation_result["is_valid"] = False
        validation_result["errors"].append("Title must be at least 5 characters")
    
    if not request.justification or len(request.justification.strip()) < 20:
        validation_result["is_valid"] = False
        validation_result["errors"].append("Justification must be at least 20 characters")
    
    # Business rule validation
    if request.amount > 1000000:  # $1M threshold
        validation_result["warnings"].append("High-value request - may require additional approvals")
    
    if request.expected_roi < 5:
        validation_result["warnings"].append("Low ROI - may need stronger justification")
    
    logger.info(f"Validation result: {validation_result}")
    return validation_result


@activity.defn
async def determine_approval_workflow(request: CapExRequest) -> List[ApprovalStep]:
    """Determine the appropriate approval workflow based on request criteria"""
    logger.info(f"Determining approval workflow for request: {request.id}")
    
    await asyncio.sleep(1)
    
    # Define approval steps based on amount and category
    base_steps = [
        ApprovalStep(
            step_number=1,
            name="Department Review",
            approval_level=ApprovalLevel.DEPARTMENT,
            required_approvers=1,
            timeout_hours=48,
            approver_role="Department Head"
        )
    ]
    
    # Add finance review for amounts over $10K
    if request.amount > 10000:
        base_steps.append(
            ApprovalStep(
                step_number=len(base_steps) + 1,
                name="Finance Review",
                approval_level=ApprovalLevel.FINANCE,
                required_approvers=1,
                timeout_hours=72,
                approver_role="Finance Manager"
            )
        )
    
    # Add executive approval for amounts over $100K
    if request.amount > 100000:
        base_steps.append(
            ApprovalStep(
                step_number=len(base_steps) + 1,
                name="Executive Approval",
                approval_level=ApprovalLevel.EXECUTIVE,
                required_approvers=1,
                timeout_hours=96,
                approver_role="CFO"
            )
        )
    
    # Add board approval for amounts over $1M
    if request.amount > 1000000:
        base_steps.append(
            ApprovalStep(
                step_number=len(base_steps) + 1,
                name="Board Approval",
                approval_level=ApprovalLevel.BOARD,
                required_approvers=2,
                timeout_hours=168,  # 1 week
                approver_role="Board Member"
            )
        )
    
    logger.info(f"Determined {len(base_steps)} approval steps")
    return base_steps


@activity.defn
async def notify_approvers(
    request: CapExRequest, 
    step: ApprovalStep, 
    approver_ids: List[str]
) -> Dict[str, Any]:
    """Send notifications to approvers for the current step"""
    logger.info(f"Notifying approvers for step {step.step_number}: {approver_ids}")
    
    await asyncio.sleep(2)  # Simulate notification sending
    
    notification_result = {
        "notifications_sent": len(approver_ids),
        "approver_ids": approver_ids,
        "step_number": step.step_number,
        "sent_at": datetime.utcnow().isoformat()
    }
    
    # Simulate notification sending to each approver
    for approver_id in approver_ids:
        logger.info(f"Sent notification to approver: {approver_id}")
    
    return notification_result


@activity.defn
async def wait_for_approval(
    request: CapExRequest,
    step: ApprovalStep,
    timeout_hours: int
) -> Optional[ApprovalDecision]:
    """Wait for approval decision with timeout"""
    logger.info(f"Waiting for approval on step {step.step_number} (timeout: {timeout_hours}h)")
    
    # In a real implementation, this would wait for user input
    # For demo purposes, we'll simulate a timeout or approval
    await asyncio.sleep(min(timeout_hours * 0.1, 10))  # Simulate shorter wait for demo
    
    # Simulate approval decision (in real implementation, this would come from UI)
    # For demo: 80% approval rate, 20% rejection
    import random
    if random.random() < 0.8:
        decision = ApprovalDecision(
            step_number=step.step_number,
            approver_id="approver-123",
            approver_name="Demo Approver",
            decision=ApprovalStatus.APPROVED,
            comments="Approved based on business case",
            decided_at=datetime.utcnow(),
            approved_amount=request.amount
        )
        logger.info(f"Step {step.step_number} approved")
        return decision
    else:
        decision = ApprovalDecision(
            step_number=step.step_number,
            approver_id="approver-123",
            approver_name="Demo Approver",
            decision=ApprovalStatus.REJECTED,
            comments="Rejected - insufficient justification",
            decided_at=datetime.utcnow()
        )
        logger.info(f"Step {step.step_number} rejected")
        return decision


@activity.defn
async def escalate_approval(
    request: CapExRequest,
    step: ApprovalStep,
    reason: str
) -> Dict[str, Any]:
    """Escalate approval to next level or manager"""
    logger.info(f"Escalating approval for step {step.step_number}: {reason}")
    
    await asyncio.sleep(1)
    
    escalation_result = {
        "escalated": True,
        "step_number": step.step_number,
        "reason": reason,
        "escalated_at": datetime.utcnow().isoformat(),
        "escalated_to": "Manager"
    }
    
    return escalation_result


@activity.defn
async def update_request_status(
    request: CapExRequest,
    status: ApprovalStatus,
    current_step: int,
    decisions: List[ApprovalDecision]
) -> Dict[str, Any]:
    """Update the CapEx request status in the database"""
    logger.info(f"Updating request {request.id} status to {status.value}")
    
    await asyncio.sleep(1)
    
    update_result = {
        "request_id": request.id,
        "status": status.value,
        "current_step": current_step,
        "total_decisions": len(decisions),
        "updated_at": datetime.utcnow().isoformat()
    }
    
    return update_result


@activity.defn
async def send_final_notification(
    request: CapExRequest,
    status: ApprovalStatus,
    decisions: List[ApprovalDecision]
) -> Dict[str, Any]:
    """Send final notification to requestor and stakeholders"""
    logger.info(f"Sending final notification for request {request.id}: {status.value}")
    
    await asyncio.sleep(1)
    
    notification_data = {
        "request_id": request.id,
        "status": status.value,
        "requestor_id": request.requestor_id,
        "final_decision": decisions[-1] if decisions else None,
        "total_approval_time": "calculated_time",
        "sent_at": datetime.utcnow().isoformat()
    }
    
    return notification_data


@activity.defn
async def create_approval_audit_log(
    request: CapExRequest,
    workflow_state: WorkflowState
) -> Dict[str, Any]:
    """Create audit log entry for the approval process"""
    logger.info(f"Creating audit log for request {request.id}")
    
    await asyncio.sleep(1)
    
    audit_data = {
        "request_id": request.id,
        "workflow_id": workflow_state.workflow_id,
        "started_at": workflow_state.started_at.isoformat(),
        "completed_at": datetime.utcnow().isoformat(),
        "total_steps": workflow_state.total_steps,
        "decisions": [d.__dict__ for d in workflow_state.decisions],
        "final_status": workflow_state.status.value,
        "audit_id": str(uuid4())
    }
    
    return audit_data


# Main Workflow Definition
@workflow.defn
class CapExApprovalWorkflow:
    """Main CapEx approval workflow"""
    
    @workflow.run
    async def run(self, request: CapExRequest) -> Dict[str, Any]:
        """Main workflow execution"""
        logger.info(f"Starting CapEx approval workflow for request: {request.id}")
        
        # Initialize workflow state
        workflow_state = WorkflowState(
            request=request,
            current_step=1,
            total_steps=0,
            status=ApprovalStatus.PENDING,
            decisions=[],
            workflow_id=str(uuid4()),
            started_at=datetime.utcnow(),
            expires_at=datetime.utcnow() + timedelta(days=30),
            notifications_sent=[],
            escalations=[]
        )
        
        try:
            # Step 1: Validate request
            validation_result = await workflow.execute_activity(
                validate_capex_request,
                request,
                start_to_close_timeout=timedelta(minutes=5),
                retry_policy=RetryPolicy(maximum_attempts=3)
            )
            
            if not validation_result["is_valid"]:
                workflow_state.status = ApprovalStatus.REJECTED
                await workflow.execute_activity(
                    update_request_status,
                    request,
                    ApprovalStatus.REJECTED,
                    workflow_state.current_step,
                    workflow_state.decisions
                )
                return {
                    "status": "rejected",
                    "reason": "Validation failed",
                    "errors": validation_result["errors"]
                }
            
            # Step 2: Determine approval workflow
            approval_steps = await workflow.execute_activity(
                determine_approval_workflow,
                request,
                start_to_close_timeout=timedelta(minutes=5)
            )
            
            workflow_state.total_steps = len(approval_steps)
            
            # Step 3: Execute approval steps
            for step in approval_steps:
                workflow_state.current_step = step.step_number
                
                # Update status to show current step
                await workflow.execute_activity(
                    update_request_status,
                    request,
                    workflow_state.status,
                    workflow_state.current_step,
                    workflow_state.decisions
                )
                
                # Notify approvers
                approver_ids = [f"approver-{step.step_number}"]  # Simplified for demo
                notification_result = await workflow.execute_activity(
                    notify_approvers,
                    request,
                    step,
                    approver_ids,
                    start_to_close_timeout=timedelta(minutes=5)
                )
                
                workflow_state.notifications_sent.append(
                    f"Step {step.step_number}: {notification_result['notifications_sent']} notifications sent"
                )
                
                # Wait for approval decision
                decision = await workflow.execute_activity(
                    wait_for_approval,
                    request,
                    step,
                    step.timeout_hours,
                    start_to_close_timeout=timedelta(hours=step.timeout_hours + 1),
                    retry_policy=RetryPolicy(maximum_attempts=1)
                )
                
                if decision:
                    workflow_state.decisions.append(decision)
                    
                    if decision.decision == ApprovalStatus.REJECTED:
                        workflow_state.status = ApprovalStatus.REJECTED
                        break
                    elif decision.decision == ApprovalStatus.APPROVED:
                        # Continue to next step
                        continue
                    elif decision.decision == ApprovalStatus.ESCALATED:
                        # Handle escalation
                        escalation_result = await workflow.execute_activity(
                            escalate_approval,
                            request,
                            step,
                            "Manual escalation required",
                            start_to_close_timeout=timedelta(minutes=5)
                        )
                        workflow_state.escalations.append(escalation_result)
                else:
                    # Timeout occurred
                    workflow_state.status = ApprovalStatus.EXPIRED
                    break
            
            # Step 4: Determine final status
            if workflow_state.status == ApprovalStatus.PENDING:
                if len(workflow_state.decisions) == workflow_state.total_steps:
                    workflow_state.status = ApprovalStatus.APPROVED
                else:
                    workflow_state.status = ApprovalStatus.EXPIRED
            
            # Step 5: Update final status
            await workflow.execute_activity(
                update_request_status,
                request,
                workflow_state.status,
                workflow_state.current_step,
                workflow_state.decisions
            )
            
            # Step 6: Send final notifications
            await workflow.execute_activity(
                send_final_notification,
                request,
                workflow_state.status,
                workflow_state.decisions,
                start_to_close_timeout=timedelta(minutes=5)
            )
            
            # Step 7: Create audit log
            await workflow.execute_activity(
                create_approval_audit_log,
                request,
                workflow_state,
                start_to_close_timeout=timedelta(minutes=5)
            )
            
            # Return final result
            return {
                "status": workflow_state.status.value,
                "request_id": request.id,
                "workflow_id": workflow_state.workflow_id,
                "total_steps": workflow_state.total_steps,
                "decisions": len(workflow_state.decisions),
                "started_at": workflow_state.started_at.isoformat(),
                "completed_at": datetime.utcnow().isoformat(),
                "escalations": len(workflow_state.escalations)
            }
            
        except Exception as e:
            logger.error(f"Workflow failed for request {request.id}: {str(e)}")
            workflow_state.status = ApprovalStatus.CANCELLED
            
            await workflow.execute_activity(
                update_request_status,
                request,
                ApprovalStatus.CANCELLED,
                workflow_state.current_step,
                workflow_state.decisions
            )
            
            return {
                "status": "cancelled",
                "reason": "Workflow error",
                "error": str(e)
            }


# Workflow signal handlers for external interactions
@workflow.defn
class CapExApprovalWorkflowWithSignals:
    """CapEx approval workflow with signal support for external interactions"""
    
    def __init__(self):
        self._approval_signal = workflow.set_data_class(ApprovalDecision)
        self._cancel_signal = workflow.set_data_class(bool)
        self._escalate_signal = workflow.set_data_class(str)
    
    @workflow.run
    async def run(self, request: CapExRequest) -> Dict[str, Any]:
        """Main workflow with signal support"""
        logger.info(f"Starting CapEx approval workflow with signals for request: {request.id}")
        
        # Initialize workflow state
        workflow_state = WorkflowState(
            request=request,
            current_step=1,
            total_steps=0,
            status=ApprovalStatus.PENDING,
            decisions=[],
            workflow_id=str(uuid4()),
            started_at=datetime.utcnow(),
            expires_at=datetime.utcnow() + timedelta(days=30),
            notifications_sent=[],
            escalations=[]
        )
        
        try:
            # Similar workflow logic as above, but with signal handling
            # This would allow external systems to send approval decisions
            
            # Wait for external approval signals
            while workflow_state.current_step <= workflow_state.total_steps:
                # Wait for approval signal with timeout
                try:
                    decision = await workflow.wait_for_signal(
                        self._approval_signal,
                        timeout=timedelta(hours=72)
                    )
                    
                    if decision:
                        workflow_state.decisions.append(decision)
                        
                        if decision.decision == ApprovalStatus.REJECTED:
                            workflow_state.status = ApprovalStatus.REJECTED
                            break
                        elif decision.decision == ApprovalStatus.APPROVED:
                            workflow_state.current_step += 1
                            continue
                    
                except TimeoutError:
                    # Handle timeout
                    workflow_state.status = ApprovalStatus.EXPIRED
                    break
            
            # Return final result
            return {
                "status": workflow_state.status.value,
                "request_id": request.id,
                "workflow_id": workflow_state.workflow_id,
                "total_steps": workflow_state.total_steps,
                "decisions": len(workflow_state.decisions)
            }
            
        except Exception as e:
            logger.error(f"Workflow with signals failed for request {request.id}: {str(e)}")
            return {
                "status": "cancelled",
                "reason": "Workflow error",
                "error": str(e)
            }
    
    @workflow.signal
    async def submit_approval(self, decision: ApprovalDecision):
        """Signal handler for approval decisions"""
        logger.info(f"Received approval signal: {decision.decision.value}")
        self._approval_signal.set(decision)
    
    @workflow.signal
    async def cancel_workflow(self, reason: str):
        """Signal handler for workflow cancellation"""
        logger.info(f"Received cancel signal: {reason}")
        self._cancel_signal.set(True)
    
    @workflow.signal
    async def escalate_workflow(self, reason: str):
        """Signal handler for workflow escalation"""
        logger.info(f"Received escalate signal: {reason}")
        self._escalate_signal.set(reason)
    
    @workflow.query
    def get_workflow_status(self) -> Dict[str, Any]:
        """Query handler for workflow status"""
        return {
            "current_step": getattr(self, '_current_step', 1),
            "status": getattr(self, '_status', 'pending'),
            "decisions_count": len(getattr(self, '_decisions', [])),
            "started_at": getattr(self, '_started_at', datetime.utcnow()).isoformat()
        } 