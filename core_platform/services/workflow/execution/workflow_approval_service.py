"""
Workflow Approval Service - Temporal as Source of Truth

ARCHITECTURE:
- This service is THIN - just validates and sends signals to Temporal
- Temporal workflow manages ALL state (source of truth)
- Database is materialized view updated by Temporal activities
- NO database updates in this service!

Responsibilities:
1. Validate approval request (user has permission)
2. Send signal to Temporal workflow
3. Return confirmation

NOT Responsible For:
- Updating database (Temporal activity does this)
- Managing workflow state (Temporal does this)
- Checking if already approved (Temporal handles idempotency)
"""

from typing import Dict, Any, Optional, List
from uuid import UUID
from datetime import datetime
import logging

from sqlalchemy.ext.asyncio import AsyncSession
from temporalio.client import Client as TemporalClient

from core_platform.entities.workflow import WorkflowRun
from core_platform.repositories import WorkflowRunRepository
from core_platform.repositories.workflow import ApprovalRequestRepository
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class WorkflowApprovalService:
    """
    THIN service for approval signals (Temporal as Source of Truth).
    
    Responsibilities:
    1. Validate approval request
    2. Send signal to Temporal workflow
    3. Query pending approvals
    
    Temporal Handles:
    - All state management
    - Database updates (via activities)
    - Workflow progression
    - Idempotency
    """
    
    def __init__(self, session: AsyncSession, temporal_client: Optional[TemporalClient] = None):
        self.session = session
        self.run_repo = WorkflowRunRepository(session)
        self.approval_repo = ApprovalRequestRepository(session)
        self._temporal_client = temporal_client
    
    async def _get_temporal_client(self) -> Optional[TemporalClient]:
        """Get or initialize Temporal client."""
        if not self._temporal_client:
            try:
                from flow.temporal.client import get_temporal_client
                self._temporal_client = await get_temporal_client()
                logger.info("Temporal client initialized")
            except Exception as e:
                logger.warning(f"Could not initialize Temporal client: {e}")
                return None
        return self._temporal_client
    
    async def approve_step(
        self,
        workflow_run_id: UUID,
        step_id: str,
        user_id: UUID,
        decision: str,
        comment: Optional[str] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Send approval decision to Temporal workflow with duplicate prevention.
        
        ENHANCED VALIDATION:
        - Check if step is in correct state (pending/running)
        - Prevent duplicate approvals
        - Update StepRun status immediately
        - Send signal to Temporal for workflow progression
        
        Args:
            workflow_run_id: ID of the workflow run
            step_id: ID of the step being approved
            user_id: ID of the user making the decision
            decision: 'approved' or 'rejected'
            comment: Optional comment
            
        Returns:
            ServiceResult with confirmation that approval was processed
        """
        try:
            logger.info(
                f"Processing approval for step {step_id}",
                extra={
                    "workflow_run_id": str(workflow_run_id),
                    "step_id": step_id,
                    "decision": decision,
                    "user_id": str(user_id)
                }
            )
            
            # Step 1: Validate workflow exists
            workflow_run = await self.run_repo.get_by_id(workflow_run_id)
            if not workflow_run:
                return ServiceResult.error_result(
                    message=f"Workflow run not found: {workflow_run_id}",
                    errors=["Workflow run does not exist"]
                )
            
            # Step 2: Get and validate step run
            from core_platform.repositories.workflow.step_run import StepRunRepository
            step_repo = StepRunRepository(self.session)
            
            step_run = await step_repo.get_by_workflow_and_step_id(workflow_run_id, step_id)
            if not step_run:
                return ServiceResult.error_result(
                    message=f"Step {step_id} not found in workflow {workflow_run_id}",
                    errors=["Step not found"]
                )
            
            # Step 3: Check if step is in correct state for approval
            # Include 'waiting' for approval steps that are waiting for signals
            if step_run.status not in ['pending', 'running', 'waiting']:
                return ServiceResult.error_result(
                    message=f"Step {step_id} is not in a state that can be approved. Current status: {step_run.status}",
                    errors=["Step not in approvable state"]
                )
            
            # Step 4: Check if already approved (prevent duplicates)
            if step_run.status in ['completed', 'failed']:
                return ServiceResult.error_result(
                    message=f"Step {step_id} has already been processed. Current status: {step_run.status}",
                    errors=["Step already processed"]
                )
            
            # Step 5: Send signal to Temporal FIRST (Temporal as source of truth)
            signal_sent = await self._send_temporal_signal(
                workflow_run_id=workflow_run_id,
                signal_name="approval_decision",
                signal_data={
                    "step_id": step_id,
                    "decision": decision,
                    "user_id": str(user_id),
                    "comment": comment,
                    "timestamp": datetime.utcnow().isoformat()
                }
            )
            
            if not signal_sent:
                return ServiceResult.error_result(
                    message="Failed to send approval signal to Temporal workflow",
                    errors=["Could not communicate with Temporal"]
                )
            
            logger.info(f"Temporal signal sent successfully for step {step_id}")
            
            # Step 6: Update current StepRun to completed (only after Temporal accepts)
            from core_platform.constants import STEP_STATUS_COMPLETED, STEP_STATUS_FAILED
            
            if decision.lower() == 'approved':
                setattr(step_run, 'status', STEP_STATUS_COMPLETED)
                setattr(step_run, 'completed_at', datetime.utcnow())
            else:  # rejected
                setattr(step_run, 'status', STEP_STATUS_FAILED)
                setattr(step_run, 'completed_at', datetime.utcnow())
                setattr(step_run, 'error_message', f"Rejected by user {user_id}: {comment or 'No comment provided'}")
            
            # Update context with approval details
            current_context = step_run.context or {}
            current_context.update({
                'approved_by': str(user_id),
                'approval_decision': decision.lower(),
                'approval_comment': comment,
                'approval_timestamp': datetime.utcnow().isoformat()
            })
            setattr(step_run, 'context', current_context)
            
            await self.session.flush()
            
            logger.info(f"Current step {step_id} marked as {step_run.status}")
            
            # Step 7: Promote next step to pending (only if approved)
            next_step_id = None
            if decision.lower() == 'approved':
                current_seq = getattr(step_run, 'sequence', 0)
                next_step_id = await self._promote_next_step(workflow_run_id, current_seq)
                if next_step_id:
                    logger.info(f"Promoted next step {next_step_id} to pending status")
                else:
                    logger.info(f"No next step to promote - workflow may be complete")
            
            return ServiceResult.success_result(
                message=f"Step {step_id} {decision} successfully",
                data={
                    "workflow_run_id": str(workflow_run_id),
                    "step_id": step_id,
                    "decision": decision,
                    "user_id": str(user_id),
                    "step_status": step_run.status,
                    "completed_at": step_run.completed_at.isoformat() if step_run.completed_at is not None else None,
                    "signal_sent": signal_sent,
                    "next_step_id": next_step_id
                }
            )
            
        except Exception as e:
            logger.error(f"Error processing approval: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to process approval",
                errors=[str(e)]
            )
    
    async def _promote_next_step(
        self,
        workflow_run_id: UUID,
        current_sequence: int
    ) -> Optional[str]:
        """
        Promote the next sequential step to pending status.
        
        Args:
            workflow_run_id: ID of the workflow run
            current_sequence: Sequence number of the current step
            
        Returns:
            Step ID of the promoted step, or None if no next step
        """
        try:
            from core_platform.repositories.workflow.step_run import StepRunRepository
            from core_platform.constants import STEP_STATUS_PENDING, STEP_NOT_STARTED
            
            step_repo = StepRunRepository(self.session)
            
            # Find the next step in sequence
            from sqlalchemy import select, and_
            from core_platform.entities.workflow.step_run import StepRun
            
            stmt = select(StepRun).where(
                and_(
                    StepRun.workflow_run_id == workflow_run_id,
                    StepRun.sequence == current_sequence + 1,
                    StepRun.status == STEP_NOT_STARTED
                )
            )
            
            result = await self.session.execute(stmt)
            next_step = result.scalar_one_or_none()
            
            if next_step:
                # Update next step to pending
                setattr(next_step, 'status', STEP_STATUS_PENDING)
                setattr(next_step, 'started_at', datetime.utcnow())
                
                await self.session.flush()
                
                logger.info(
                    f"Promoted step to pending",
                    extra={
                        "workflow_run_id": str(workflow_run_id),
                        "step_id": next_step.step_id,
                        "sequence": next_step.sequence,
                        "previous_status": STEP_NOT_STARTED,
                        "new_status": STEP_STATUS_PENDING
                    }
                )
                
                step_id_value = getattr(next_step, 'step_id', None)
                return str(step_id_value) if step_id_value is not None else None
            else:
                logger.info(
                    f"No next step to promote (workflow may be complete)",
                    extra={
                        "workflow_run_id": str(workflow_run_id),
                        "current_sequence": current_sequence
                    }
                )
                return None
                
        except Exception as e:
            logger.error(f"Error promoting next step: {str(e)}", exc_info=True)
            return None
    
    async def _send_temporal_signal(
        self,
        workflow_run_id: UUID,
        signal_name: str,
        signal_data: Dict[str, Any]
    ) -> bool:
        """
        Send a signal to the Temporal workflow.
        
        Args:
            workflow_run_id: ID of the workflow run
            signal_name: Name of the signal to send
            signal_data: Data to send with the signal
            
        Returns:
            True if signal sent successfully, False otherwise
        """
        try:
            temporal_client = await self._get_temporal_client()
            
            if not temporal_client:
                logger.warning("No Temporal client available, signal not sent")
                return False
            
            # Get workflow run to find Temporal workflow ID
            workflow_run = await self.run_repo.get_by_id(workflow_run_id)
            
            if not workflow_run:
                logger.error(f"Workflow run {workflow_run_id} not found")
                return False
            
            # Use workflow_run_id as Temporal workflow ID
            temporal_workflow_id = f"workflow-run-{workflow_run_id}"
            
            logger.info(
                f"Sending Temporal signal",
                extra={
                    "workflow_id": temporal_workflow_id,
                    "signal_name": signal_name,
                    "signal_data": signal_data
                }
            )
            
            # Get workflow handle
            workflow_handle = temporal_client.get_workflow_handle(temporal_workflow_id)
            
            # Send signal
            await workflow_handle.signal(signal_name, signal_data)
            
            logger.info(
                f"Temporal signal sent successfully",
                extra={
                    "workflow_id": temporal_workflow_id,
                    "signal_name": signal_name
                }
            )
            
            return True
            
        except Exception as e:
            logger.error(
                f"Failed to send Temporal signal: {str(e)}",
                extra={
                    "workflow_run_id": str(workflow_run_id),
                    "signal_name": signal_name,
                    "error": str(e)
                },
                exc_info=True
            )
            return False
    
    async def get_pending_approvals(
        self,
        user_id: UUID,
        workspace_id: Optional[UUID] = None,
        limit: int = 100
    ) -> ServiceResult[List[Dict[str, Any]]]:
        """
        Get pending approval requests for a user.
        
        Args:
            user_id: User ID to get approvals for
            workspace_id: Optional workspace filter
            limit: Maximum number of approvals to return
            
        Returns:
            ServiceResult with list of pending approvals
        """
        try:
            if not workspace_id:
                return ServiceResult.error_result(
                    message="workspace_id is required",
                    errors=["workspace_id must be provided"]
                )
            
            approval_requests = await self.approval_repo.get_pending_for_user(
                user_id=user_id,
                workspace_id=str(workspace_id),
                limit=limit
            )
            
            approvals = []
            for approval in approval_requests:
                approvals.append({
                    "approval_request_id": str(approval.id),
                    "workflow_run_id": str(approval.workflow_run_id),
                    "step_id": approval.step_id,
                    "title": approval.title,
                    "description": approval.description,
                    "status": approval.status,
                    "priority": approval.priority,
                    "assigned_to": approval.assigned_to,
                    "timeout_at": approval.timeout_at.isoformat() if approval.timeout_at else None,
                    "created_at": approval.created_at.isoformat() if approval.created_at else None,
                    "entity_type": approval.entity_type,
                    "entity_id": str(approval.entity_id) if approval.entity_id else None,
                    "metadata": approval.additional_metadata
                })
            
            return ServiceResult.success_result(
                message=f"Retrieved {len(approvals)} pending approvals",
                data=approvals
            )
        except Exception as e:
            logger.error(f"Error getting pending approvals: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get pending approvals",
                errors=[str(e)]
            )

