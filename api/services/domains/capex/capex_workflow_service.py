"""
CapEx Workflow Service

This service integrates with Temporal to manage CapEx approval workflows.
"""

import asyncio
import logging
import os
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from flow.temporal.python.workflows.capex_workflow import (
    ApprovalDecision as WorkflowApprovalDecision,
    ApprovalStatus,
    CapExApprovalWorkflow,
    CapExApprovalWorkflowWithSignals,
    CapExRequest,
)
from temporalio import workflow
from temporalio.client import Client

from api.entities.core.workflow import Workflow, StepAction, ActionType, WorkflowStatus
from api.entities.assistants.capex import CapExProposal
from api.schemas.domains.capex.capex import (  # Import workflow data structures
    CapExProposalCreate,
    CapExProposalUpdate,
)

logger = logging.getLogger(__name__)


class CapExWorkflowService:
    """Service for managing CapEx approval workflows"""

    def __init__(self, db_session):
        self.db = db_session
        self.temporal_client = None
        self._init_temporal_client()

    async def _init_temporal_client(self):
        """Initialize Temporal client"""
        try:
            temporal_host = os.getenv("TEMPORAL_HOST", "localhost:7233")
            self.temporal_client = await Client.connect(temporal_host)
            logger.info(f"Temporal client connected successfully to {temporal_host}")
        except Exception as e:
            logger.error(f"Failed to connect to Temporal: {e}")
            self.temporal_client = None

    async def start_approval_workflow(self, proposal: CapExProposal) -> Dict[str, Any]:
        """Start a CapEx approval workflow for a proposal"""
        if not self.temporal_client:
            raise Exception("Temporal client not available")

        try:  # Convert proposal to workflow request
            workflow_request = CapExRequest(
                id=str(proposal.id),
                title=proposal.title,
                description=proposal.description,
                amount=float(proposal.amount),
                department=proposal.department,
                requestor_id=str(proposal.requestor_id),
                requestor_name=proposal.requestor_name,
                category=proposal.category,
                justification=proposal.justification,
                expected_roi=float(proposal.expected_roi),
                timeline=proposal.timeline,
                attachments=proposal.attachments or [],
                account_id=str(proposal.account_id),
                organization_id=str(proposal.organization_id),
                created_at=proposal.created_at,
            )  # Start workflow
            workflow_id = f"capex-approval-{proposal.id}"
            handle = await self.temporal_client.start_workflow(
                CapExApprovalWorkflow.run,
                workflow_request,
                id=workflow_id,
                task_queue="capex-approval-queue",
            )

            logger.info(
                f"Started CapEx approval workflow: {workflow_id}"
            )  # Update proposal with workflow info
            proposal.workflow_id = workflow_id
            proposal.status = "pending_approval"
            self.db.commit()

            return {
                "workflow_id": workflow_id,
                "proposal_id": str(proposal.id),
                "status": "started",
            }

        except Exception as e:
            logger.error(f"Failed to start approval workflow: {e}")
            raise

    async def get_workflow_status(self, workflow_id: str) -> Dict[str, Any]:
        """Get the status of a workflow"""
        if not self.temporal_client:
            raise Exception("Temporal client not available")

        try:
            handle = self.temporal_client.get_workflow_handle(
                workflow_id
            )  # Get workflow status
            status = await handle.describe()

            return {
                "workflow_id": workflow_id,
                "status": status.status.name,
                "start_time": (
                    status.start_time.isoformat() if status.start_time else None
                ),
                "close_time": (
                    status.close_time.isoformat() if status.close_time else None
                ),
                "execution_time": (
                    status.execution_time.isoformat() if status.execution_time else None
                ),
            }

        except Exception as e:
            logger.error(f"Failed to get workflow status: {e}")
            raise

    async def submit_approval_decision(
        self,
        workflow_id: str,
        step_number: int,
        approver_id: str,
        approver_name: str,
        decision: str,
        comments: Optional[str] = None,
        approved_amount: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Submit an approval decision to a workflow"""
        if not self.temporal_client:
            raise Exception("Temporal client not available")

        try:  # Create approval decision
            approval_decision = WorkflowApprovalDecision(
                step_number=step_number,
                approver_id=approver_id,
                approver_name=approver_name,
                decision=ApprovalStatus(decision),
                comments=comments,
                decided_at=datetime.utcnow(),
                approved_amount=approved_amount,
            )  # Get workflow handle
            handle = self.temporal_client.get_workflow_handle(
                workflow_id
            )  # Submit approval signal
            await handle.signal(
                CapExApprovalWorkflowWithSignals.submit_approval, approval_decision
            )

            logger.info(
                f"Submitted approval decision for workflow {workflow_id}, step {step_number}"
            )

            return {
                "workflow_id": workflow_id,
                "step_number": step_number,
                "decision": decision,
                "submitted_at": datetime.utcnow().isoformat(),
            }

        except Exception as e:
            logger.error(f"Failed to submit approval decision: {e}")
            raise

    async def cancel_workflow(self, workflow_id: str, reason: str) -> Dict[str, Any]:
        """Cancel a workflow"""
        if not self.temporal_client:
            raise Exception("Temporal client not available")

        try:
            handle = self.temporal_client.get_workflow_handle(
                workflow_id
            )  # Send cancel signal
            await handle.signal(
                CapExApprovalWorkflowWithSignals.cancel_workflow, reason
            )

            logger.info(f"Cancelled workflow {workflow_id}: {reason}")

            return {
                "workflow_id": workflow_id,
                "action": "cancelled",
                "reason": reason,
                "cancelled_at": datetime.utcnow().isoformat(),
            }

        except Exception as e:
            logger.error(f"Failed to cancel workflow: {e}")
            raise

    async def escalate_workflow(self, workflow_id: str, reason: str) -> Dict[str, Any]:
        """Escalate a workflow"""
        if not self.temporal_client:
            raise Exception("Temporal client not available")

        try:
            handle = self.temporal_client.get_workflow_handle(
                workflow_id
            )  # Send escalate signal
            await handle.signal(
                CapExApprovalWorkflowWithSignals.escalate_workflow, reason
            )

            logger.info(f"Escalated workflow {workflow_id}: {reason}")

            return {
                "workflow_id": workflow_id,
                "action": "escalated",
                "reason": reason,
                "escalated_at": datetime.utcnow().isoformat(),
            }

        except Exception as e:
            logger.error(f"Failed to escalate workflow: {e}")
            raise

    async def get_workflow_history(self, workflow_id: str) -> Dict[str, Any]:
        """Get workflow execution history"""
        if not self.temporal_client:
            raise Exception("Temporal client not available")

        try:
            handle = self.temporal_client.get_workflow_handle(
                workflow_id
            )  # Get workflow history
            history = await handle.fetch_history()

            return {
                "workflow_id": workflow_id,
                "history": history,
                "events_count": len(history.events) if history.events else 0,
            }

        except Exception as e:
            logger.error(f"Failed to get workflow history: {e}")
            raise

    async def list_active_workflows(self) -> List[Dict[str, Any]]:
        """List all active CapEx approval workflows"""
        if not self.temporal_client:
            raise Exception("Temporal client not available")

        try:  # Query for active workflows
            workflows = []

            # This would require implementing a proper query mechanism  # For now, we'll return a placeholder
            logger.info("Listing active workflows (placeholder)")

            return workflows

        except Exception as e:
            logger.error(f"Failed to list active workflows: {e}")
            raise

    async def sync_workflow_status(self, proposal_id: UUID) -> Dict[str, Any]:
        """Sync workflow status with proposal status"""
        try:  # Get proposal
            proposal = (
                self.db.query(CapExProposal)
                .filter(CapExProposal.id == proposal_id)
                .first()
            )
            if not proposal or not proposal.workflow_id:
                raise Exception(
                    "Proposal not found or no workflow associated"
                )  # Get workflow status
            workflow_status = await self.get_workflow_status(
                proposal.workflow_id
            )  # Update proposal status based on workflow status
            if (
                workflow_status["status"] == "COMPLETED"
            ):  # Get workflow result to determine final status
                handle = self.temporal_client.get_workflow_handle(proposal.workflow_id)
                result = await handle.result()

                if result.get("status") == "approved":
                    proposal.status = "approved"
                elif result.get("status") == "rejected":
                    proposal.status = "rejected"
                elif result.get("status") == "expired":
                    proposal.status = "expired"
                elif result.get("status") == "cancelled":
                    proposal.status = "cancelled"

            self.db.commit()

            return {
                "proposal_id": str(proposal_id),
                "workflow_id": proposal.workflow_id,
                "proposal_status": proposal.status,
                "workflow_status": workflow_status["status"],
            }

        except Exception as e:
            logger.error(f"Failed to sync workflow status: {e}")
            raise

    async def create_approval_request_from_proposal(
        self, proposal: CapExProposal
    ) -> Workflow:
        """Create an approval request from a CapEx proposal"""
        try:  # Create approval request
            approval_request = Workflow(
                id=uuid4(),
                account_id=proposal.account_id,
                organization_id=proposal.organization_id,
                name=proposal.project_name,
                description=proposal.description,
                workflow_type="capex_approval",
                reference_id=str(proposal.id),
                reference_type="capex_proposal",
                initiated_by_id=proposal.created_by,
                initiated_by_name="System",  # TODO: Get actual user name
                temporal_workflow_id=proposal.workflow_id,
                temporal_run_id=proposal.workflow_run_id,
                current_step_index=0,
                total_steps=proposal.total_steps or 1,
                status=WorkflowStatus.PENDING,
                created_at=datetime.utcnow(),
            )

            self.db.add(approval_request)
            self.db.commit()
            self.db.refresh(approval_request)

            logger.info(
                f"Created approval request {approval_request.id} for proposal {proposal.id}"
            )

            return approval_request

        except Exception as e:
            logger.error(f"Failed to create approval request: {e}")
            raise

    async def update_approval_request_status(
        self, approval_request_id: UUID, status: str, current_step: int
    ) -> Workflow:
        """Update approval request status"""
        try:
            approval_request = (
                self.db.query(Workflow)
                .filter(Workflow.id == approval_request_id)
                .first()
            )

            if not approval_request:
                raise Exception("Approval request not found")

            # Map string status to WorkflowStatus enum
            status_map = {
                "pending": WorkflowStatus.PENDING,
                "in_progress": WorkflowStatus.IN_PROGRESS,
                "approved": WorkflowStatus.COMPLETED,
                "rejected": WorkflowStatus.FAILED,
                "cancelled": WorkflowStatus.CANCELLED,
                "expired": WorkflowStatus.EXPIRED,
            }
            approval_request.status = status_map.get(status, WorkflowStatus.PENDING)
            approval_request.current_step_index = current_step

            if status in ["approved", "rejected", "cancelled", "expired"]:
                approval_request.completed_at = datetime.utcnow()

            self.db.commit()
            self.db.refresh(approval_request)

            logger.info(
                f"Updated approval request {approval_request_id} status to {status}"
            )

            return approval_request

        except Exception as e:
            logger.error(f"Failed to update approval request status: {e}")
            raise
