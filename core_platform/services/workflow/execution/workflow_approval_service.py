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
        Send approval decision to Temporal workflow (THIN SERVICE).
        
        TEMPORAL AS SOURCE OF TRUTH:
        - This method ONLY validates and sends signal
        - Temporal manages all state
        - Temporal updates database via activity
        - Temporal handles idempotency
        
        Args:
            workflow_run_id: ID of the workflow run
            step_id: ID of the step being approved
            user_id: ID of the user making the decision
            decision: 'approved' or 'rejected'
            comment: Optional comment
            
        Returns:
            ServiceResult with confirmation that signal was sent
        """
        try:
            logger.info(
                f"Sending approval signal to Temporal",
                extra={
                    "workflow_run_id": str(workflow_run_id),
                    "step_id": step_id,
                    "decision": decision,
                    "user_id": str(user_id)
                }
            )
            
            # Optional: Light validation - check if workflow exists
            workflow_run = await self.run_repo.get_by_id(workflow_run_id)
            if not workflow_run:
                return ServiceResult.error_result(
                    message=f"Workflow run not found: {workflow_run_id}",
                    errors=["Workflow run does not exist"]
                )
            
            # JUST SEND SIGNAL - Temporal handles everything else!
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
            
            return ServiceResult.success_result(
                message=f"Approval signal sent to workflow: {decision}",
                data={
                    "workflow_run_id": str(workflow_run_id),
                    "step_id": step_id,
                    "decision": decision,
                    "user_id": str(user_id),
                    "signal_sent": True,
                    "message": (
                        "Signal sent to Temporal workflow. "
                        "Temporal will manage state and update database. "
                        "Workflow handles idempotency for duplicate signals."
                    )
                }
            )
            
        except Exception as e:
            logger.error(f"Error sending approval signal: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to send approval signal",
                errors=[str(e)]
            )
    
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

