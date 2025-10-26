"""
Approval Workflow Helper

Helper for workflow-related proposal operations.
Handles submit, approve, reject actions for proposals.
"""

from uuid import UUID
from datetime import datetime, timezone
from typing import Optional
from dataclasses import dataclass
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.finance.capex.capex_proposal import CapExProposalRepository
from core_platform.exceptions import ResourceNotFoundException, BusinessException
from core_platform.utils.logging import get_logger
from core_platform.services.audit.decorators import audit_event

logger = get_logger(__name__)


@dataclass
class WorkflowSubmissionResult:
    """Result of workflow submission."""
    workflow_run_id: str
    proposal_id: UUID
    status: str
    message: str


class ApprovalWorkflowHelper:
    """
    Helper for proposal approval workflow actions.

    Responsibilities:
    - Submit proposal for approval
    - Record approval decisions
    - Record rejections
    - Update proposal status
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.proposal_repo = CapExProposalRepository(session)

    @audit_event(
        event_type="proposal.submitted_for_approval",
        entity_type="CapExProposal",
        extract_entity_id=lambda result: result.proposal_id if result else None,
        extract_actor_id=lambda args, kwargs: kwargs.get("submitter_id")
    )
    async def submit_for_approval(
        self,
        proposal_id: UUID,
        workflow_run_id: str,
        submitter_id: UUID
    ) -> WorkflowSubmissionResult:
        """
        Submit proposal for approval and link to workflow.

        Business Logic:
        1. Validate proposal is in draft state
        2. Link proposal to workflow_run_id
        3. Update status to pending_approval
        4. Audit trail

        Args:
            proposal_id: Proposal UUID
            workflow_run_id: Temporal workflow run ID
            submitter_id: User who submitted

        Returns:
            WorkflowSubmissionResult

        Raises:
            ResourceNotFoundException: If proposal not found
            BusinessException: If proposal in invalid state
        """
        logger.info(
            f"Submitting proposal for approval | "
            f"proposal_id={proposal_id} | "
            f"workflow_run_id={workflow_run_id}"
        )

        # 1. Get proposal
        proposal = await self.proposal_repo.get_by_id(proposal_id)

        if not proposal:
            raise ResourceNotFoundException(f"Proposal {proposal_id} not found")

        # 2. Validate state
        if proposal.status not in ["draft", "waiting_for_cross_util"]:
            raise BusinessException(
                f"Cannot submit proposal in status '{proposal.status}'. "
                f"Only draft or waiting_for_cross_util proposals can be submitted."
            )

        # 3. Update proposal
        proposal.workflow_run_id = workflow_run_id
        proposal.status = "pending_approval"
        proposal.submitted_at = datetime.now(timezone.utc)
        proposal.submitted_by = submitter_id
        proposal.updated_by = submitter_id

        await self.proposal_repo.update(proposal)
        await self.session.commit()

        logger.info(f"✅ Proposal submitted for approval | status=pending_approval")

        return WorkflowSubmissionResult(
            workflow_run_id=workflow_run_id,
            proposal_id=proposal_id,
            status="pending_approval",
            message="Proposal submitted for approval successfully"
        )

    @audit_event(
        event_type="proposal.approved_at_level",
        entity_type="CapExProposal",
        extract_entity_id=lambda args, kwargs: kwargs.get("proposal_id"),
        extract_actor_id=lambda args, kwargs: kwargs.get("approver_id")
    )
    async def record_approval(
        self,
        proposal_id: UUID,
        approver_id: UUID,
        level: int,
        comments: str = ""
    ):
        """
        Record approval decision for a proposal level.

        Business Logic:
        1. Validate proposal exists
        2. Record approval in audit trail
        3. Update proposal metadata (last_approved_by, etc.)

        Note: Proposal status is updated by workflow (after all levels complete)

        Args:
            proposal_id: Proposal UUID
            approver_id: User who approved
            level: Approval level (1, 2, 3...)
            comments: Optional approver comments
        """
        logger.info(
            f"Recording approval | "
            f"proposal_id={proposal_id} | "
            f"approver={approver_id} | "
            f"level={level}"
        )

        proposal = await self.proposal_repo.get_by_id(proposal_id)

        if not proposal:
            raise ResourceNotFoundException(f"Proposal {proposal_id} not found")

        # Update proposal metadata
        proposal.last_approved_by = approver_id
        proposal.last_approved_at = datetime.now(timezone.utc)
        proposal.updated_by = approver_id

        await self.proposal_repo.update(proposal)
        await self.session.commit()

        logger.info(f"✅ Approval recorded for level {level}")

    @audit_event(
        event_type="proposal.rejected",
        entity_type="CapExProposal",
        extract_entity_id=lambda args, kwargs: kwargs.get("proposal_id"),
        extract_actor_id=lambda args, kwargs: kwargs.get("rejector_id")
    )
    async def record_rejection(
        self,
        proposal_id: UUID,
        rejector_id: Optional[UUID],
        reason: str
    ):
        """
        Record rejection of a proposal.

        Business Logic:
        1. Validate proposal exists
        2. Update status to rejected
        3. Record rejection reason
        4. Audit trail

        Args:
            proposal_id: Proposal UUID
            rejector_id: User who rejected
            reason: Rejection reason
        """
        logger.info(
            f"Recording rejection | "
            f"proposal_id={proposal_id} | "
            f"rejector={rejector_id} | "
            f"reason={reason}"
        )

        proposal = await self.proposal_repo.get_by_id(proposal_id)

        if not proposal:
            raise ResourceNotFoundException(f"Proposal {proposal_id} not found")

        # Update proposal
        proposal.status = "rejected"
        proposal.rejection_reason = reason
        proposal.rejected_by = rejector_id
        proposal.rejected_at = datetime.now(timezone.utc)
        proposal.updated_by = rejector_id if rejector_id else None

        await self.proposal_repo.update(proposal)
        await self.session.commit()

        logger.info(f"✅ Rejection recorded")

    @audit_event(
        event_type="proposal.final_approved",
        entity_type="CapExProposal",
        extract_entity_id=lambda args, kwargs: kwargs.get("proposal_id"),
        extract_actor_id=lambda args, kwargs: kwargs.get("final_approver_id")
    )
    async def mark_as_approved(
        self,
        proposal_id: UUID,
        final_approver_id: Optional[UUID] = None
    ):
        """
        Mark proposal as finally approved (after all levels).

        Business Logic:
        1. Validate proposal exists
        2. Update status to approved
        3. Record final approval timestamp
        4. Audit trail

        Args:
            proposal_id: Proposal UUID
            final_approver_id: Last approver who approved
        """
        logger.info(f"Marking proposal as approved | proposal_id={proposal_id}")

        proposal = await self.proposal_repo.get_by_id(proposal_id)

        if not proposal:
            raise ResourceNotFoundException(f"Proposal {proposal_id} not found")

        # Update proposal
        proposal.status = "approved"
        proposal.approved_at = datetime.now(timezone.utc)

        if final_approver_id:
            proposal.approved_by = final_approver_id
            proposal.updated_by = final_approver_id

        await self.proposal_repo.update(proposal)
        await self.session.commit()

        logger.info(f"✅ Proposal marked as approved")

