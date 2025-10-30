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
        2. Release ALL budget reservations
        3. Update status to rejected
        4. Record rejection reason
        5. Audit trail

        Args:
            proposal_id: Proposal UUID
            rejector_id: User who rejected
            reason: Rejection reason
        """
        logger.info(
            f"═══════════════════════════════════════════════════════════\n"
            f"❌ RECORDING PROPOSAL REJECTION\n"
            f"═══════════════════════════════════════════════════════════\n"
            f"Proposal ID: {proposal_id}\n"
            f"Rejected By: {rejector_id}\n"
            f"Reason: {reason}\n"
            f"═══════════════════════════════════════════════════════════"
        )

        proposal = await self.proposal_repo.get_by_id(proposal_id)

        if not proposal:
            raise ResourceNotFoundException(f"Proposal {proposal_id} not found")

        logger.info(
            f"Proposal: {proposal.proposal_no}\n"
            f"Amount: ₹{proposal.amount:,.2f}\n"
            f"Cross-Util: {proposal.cross_util_type or 'None'}"
        )

        # Release budget reservation(s)
        logger.info(f"  💰 Releasing budget reservation(s)...")
        from core_platform.services.finance.budget_tracking_service import BudgetTrackingService

        budget_tracking = BudgetTrackingService(self.session)

        # Release main proposal reservation (for non-cross-util)
        try:
            result = await budget_tracking.release_reservation(
                entity_type='CapExProposal',
                entity_id=proposal_id,
                released_by=rejector_id,
                reason=f"Proposal rejected: {reason}"
            )

            if result.success:
                released_amount = result.data
                logger.info(
                    f"  ✓ Main Reservation Released:\n"
                    f"    Amount: ₹{released_amount:,.2f}"
                )
        except Exception as e:
            logger.info(
                f"  ℹ️  No main reservation to release: {e}\n"
                f"    (May be cross-util with separate allocations)"
            )

        # If cross-util, release all allocation reservations
        if proposal.cross_util_type:
            logger.info(f"  🔄 Releasing cross-util allocation reservations...")

            # Get cross-util request
            from core_platform.repositories.finance import CrossUtilizationRequestRepository
            from sqlalchemy import select, and_
            from core_platform.entities.finance import CrossUtilizationRequest

            stmt = select(CrossUtilizationRequest).where(
                and_(
                    CrossUtilizationRequest.triggering_entity_type == 'CapExProposal',
                    CrossUtilizationRequest.triggering_entity_id == proposal_id
                )
            )
            result = await self.session.execute(stmt)
            cross_util_request = result.scalar_one_or_none()

            if cross_util_request:
                # Get all allocations
                from core_platform.repositories.finance import CrossUtilizationAllocationRepository
                alloc_repo = CrossUtilizationAllocationRepository(self.session)
                allocations = await alloc_repo.find_by_request(cross_util_request.id)

                released_count = 0
                for allocation in allocations:
                    # CRITICAL FIX: Release both 'pending' AND 'approved' allocations
                    # If donor HODs already approved, we need to return their budget!
                    if allocation.status in ['pending', 'approved']:
                        try:
                            alloc_result = await budget_tracking.release_reservation(
                                entity_type='CrossUtilizationAllocation',
                                entity_id=allocation.id,
                                released_by=rejector_id,
                                reason=f"Proposal rejected: {reason}"
                            )
                            if alloc_result.success:
                                released_count += 1
                                logger.info(f"    ✓ Released: {allocation.donor_name} (was {allocation.status})")
                        except Exception as e:
                            logger.warning(f"    ⚠️  Could not release {allocation.donor_name}: {e}")
                    elif allocation.status == 'rejected':
                        logger.info(f"    ⏭️  Skipped: {allocation.donor_name} (already rejected)")
                    else:
                        logger.info(f"    ⏭️  Skipped: {allocation.donor_name} (status: {allocation.status})")
                
                logger.info(f"  ✓ Released {released_count} cross-util reservation(s)")

        # Update proposal
        proposal.status = "rejected"
        proposal.rejection_reason = reason
        proposal.rejected_by = rejector_id
        proposal.rejected_at = datetime.now(timezone.utc)
        proposal.updated_by = rejector_id if rejector_id else None

        await self.proposal_repo.update(proposal)
        await self.session.commit()

        logger.info(
            f"═══════════════════════════════════════════════════════════\n"
            f"✅ PROPOSAL REJECTED & BUDGET RELEASED\n"
            f"═══════════════════════════════════════════════════════════"
        )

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
        2. Convert budget reservation to allocation
        3. Update status to approved
        4. Record final approval timestamp
        5. Audit trail

        Args:
            proposal_id: Proposal UUID
            final_approver_id: Last approver who approved
        """
        logger.info(
            f"═══════════════════════════════════════════════════════════\n"
            f"✅ MARKING PROPOSAL AS APPROVED\n"
            f"═══════════════════════════════════════════════════════════\n"
            f"Proposal ID: {proposal_id}\n"
            f"Approved By: {final_approver_id}\n"
            f"═══════════════════════════════════════════════════════════"
        )

        proposal = await self.proposal_repo.get_by_id(proposal_id)

        if not proposal:
            raise ResourceNotFoundException(f"Proposal {proposal_id} not found")

        logger.info(
            f"Proposal: {proposal.proposal_no}\n"
            f"Amount: ₹{proposal.amount:,.2f}\n"
            f"Cross-Util: {proposal.cross_util_type or 'None'}"
        )

        # Convert budget reservation to allocation
        logger.info(f"  💰 Converting budget reservation to allocation...")
        from core_platform.services.finance.budget_tracking_service import BudgetTrackingService

        budget_tracking = BudgetTrackingService(self.session)

        try:
            result = await budget_tracking.convert_reservation_to_allocation(
                entity_type='CapExProposal',
                entity_id=proposal_id,
                converted_by=final_approver_id,
                reason=f"Proposal {proposal.proposal_no} approved"
            )

            if result.success:
                logger.info(
                    f"  ✓ Budget Reservation Converted:\n"
                    f"    Reserved → Allocated\n"
                    f"    Amount: ₹{proposal.amount:,.2f}"
                )
        except Exception as e:
            logger.warning(
                f"  ⚠️  Could not convert reservation (may not exist for cross-util): {e}\n"
                f"    This is OK for cross-util proposals (budget already allocated by donor HODs)"
            )

        # Update proposal
        proposal.status = "approved"
        proposal.approved_at = datetime.now(timezone.utc)

        if final_approver_id:
            proposal.approved_by = final_approver_id
            proposal.updated_by = final_approver_id

        await self.proposal_repo.update(proposal)
        await self.session.commit()

        # If cross-util, transfer budget to receiver
        if proposal.cross_util_type:
            await self._transfer_cross_util_budget_to_receiver(
                proposal=proposal,
                approved_by=final_approver_id
            )

        logger.info(
            f"═══════════════════════════════════════════════════════════\n"
            f"✅ PROPOSAL APPROVED & BUDGET ALLOCATED\n"
            f"═══════════════════════════════════════════════════════════"
        )

    async def _get_cross_util_request_id(self, proposal_id: UUID) -> Optional[UUID]:
        """Get cross-util request ID for a proposal."""
        from sqlalchemy import select, and_
        from core_platform.entities.finance import CrossUtilizationRequest

        stmt = select(CrossUtilizationRequest.id).where(
            and_(
                CrossUtilizationRequest.triggering_entity_type == 'CapExProposal',
                CrossUtilizationRequest.triggering_entity_id == proposal_id
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def _get_total_cross_util_allocated(self, request_id: UUID) -> Decimal:
        """Get total amount allocated from all approved cross-util allocations."""
        from sqlalchemy import select, func
        from core_platform.entities.finance import CrossUtilizationAllocation
        from decimal import Decimal

        stmt = select(func.sum(CrossUtilizationAllocation.allocated_amount)).where(
            CrossUtilizationAllocation.request_id == request_id,
            CrossUtilizationAllocation.status.in_(['approved', 'transferred'])
        )
        result = await self.session.execute(stmt)
        total = result.scalar_one_or_none()
        return total if total else Decimal(0)

    async def _get_or_create_receiver_budget_allocation(
        self,
        proposal,
        fiscal_year: int
    ):
        """Get or create budget allocation for receiver department/project."""
        from sqlalchemy import select, and_
        from core_platform.entities.finance.budget_allocation import BudgetAllocation
        from uuid import uuid4
        from decimal import Decimal

        # Try to find existing budget allocation for receiver
        # Priority: Project-level > Department-level

        budget_alloc = None

        # If proposal has AOP project, get/create project-level budget
        if proposal.aop_project_id:
            stmt = select(BudgetAllocation).where(
                and_(
                    BudgetAllocation.entity_type == 'Project',
                    BudgetAllocation.entity_id == proposal.aop_project_id,
                    BudgetAllocation.fiscal_year == fiscal_year,
                    BudgetAllocation.is_active == True
                )
            )
            result = await self.session.execute(stmt)
            budget_alloc = result.scalar_one_or_none()

            if not budget_alloc:
                logger.info(f"    Creating project-level budget allocation...")
                budget_alloc = BudgetAllocation(
                    id=uuid4(),
                    account_id=proposal.account_id,
                    workspace_id=proposal.workspace_id,
                    department_id=proposal.department_id,
                    entity_type='Project',
                    entity_id=proposal.aop_project_id,
                    budget_type='capex',
                    fiscal_year=fiscal_year,
                    category='project_budget',
                    total_budget=Decimal(0),
                    allocated_amount=Decimal(0),
                    reserved=Decimal(0),
                    spent_amount=Decimal(0),
                    is_active=True,
                    aop_project_id=proposal.aop_project_id,
                    description=f"Budget for AOP Project (created during cross-util)",
                    created_by=proposal.created_by,
                    updated_by=proposal.created_by
                )
                self.session.add(budget_alloc)
                await self.session.flush()

        # Fallback: Department-level budget
        if not budget_alloc and proposal.department_id:
            stmt = select(BudgetAllocation).where(
                and_(
                    BudgetAllocation.department_id == proposal.department_id,
                    BudgetAllocation.fiscal_year == fiscal_year,
                    BudgetAllocation.budget_type == 'capex',
                    BudgetAllocation.is_active == True
                )
            ).limit(1)
            result = await self.session.execute(stmt)
            budget_alloc = result.scalar_one_or_none()

        return budget_alloc

    async def _transfer_cross_util_budget_to_receiver(
        self,
        proposal,
        approved_by: UUID
    ):
        """
        Transfer cross-util budget to receiver project/department.

        Updates receiver's total_budget to reflect the transferred amount.
        """
        logger.info(f"  🔄 Transferring cross-util budget to receiver...")

        # Get cross-util request
        cross_util_request_id = await self._get_cross_util_request_id(proposal.id)

        if not cross_util_request_id:
            logger.warning(f"    ⚠️  No cross-util request found for proposal {proposal.id}")
            return

        # Get total allocated from donors
        total_transferred = await self._get_total_cross_util_allocated(cross_util_request_id)

        if total_transferred <= 0:
            logger.warning(f"    ⚠️  No budget allocated for cross-util request")
            return

        logger.info(f"    Total to transfer: ₹{total_transferred:,.2f}")

        # Get or create receiver budget allocation
        fiscal_year = proposal.fiscal_year if hasattr(proposal, 'fiscal_year') and proposal.fiscal_year else datetime.now().year

        receiver_budget = await self._get_or_create_receiver_budget_allocation(
            proposal=proposal,
            fiscal_year=fiscal_year
        )

        if not receiver_budget:
            logger.error(
                f"    ❌ Could not find/create receiver budget allocation\n"
                f"      Department: {proposal.department_id}\n"
                f"      Project: {proposal.aop_project_id}\n"
                f"      Budget transfer skipped!"
            )
            return

        # Record state before
        before_total = receiver_budget.total_budget
        before_available = receiver_budget.available_budget

        # Transfer budget to receiver
        receiver_budget.total_budget += total_transferred
        receiver_budget.updated_by = approved_by

        # Record state after
        after_total = receiver_budget.total_budget
        after_available = receiver_budget.available_budget

        logger.info(
            f"    ✓ Receiver Budget Updated:\n"
            f"      Entity: {receiver_budget.entity_type}\n"
            f"      Total Budget: ₹{before_total:,.2f} → ₹{after_total:,.2f}\n"
            f"      Available: ₹{before_available:,.2f} → ₹{after_available:,.2f}\n"
            f"      Increase: +₹{total_transferred:,.2f}"
        )

        # Create audit trail for receiver
        from core_platform.entities.finance.capex.budget_movement import CapExBudgetMovement
        from uuid import uuid4
        from decimal import Decimal

        movement = CapExBudgetMovement(
            id=uuid4(),
            proposal_id=proposal.id,
            movement_type='receive_cross_util',
            from_entity_type='CrossUtilizationRequest',
            from_entity_id=cross_util_request_id,
            to_entity_type='BudgetAllocation',
            to_entity_id=receiver_budget.id,
            amount=total_transferred,
            before_allocated=receiver_budget.allocated_amount,
            after_allocated=receiver_budget.allocated_amount,
            cross_util_request_id=cross_util_request_id,
            performed_by=approved_by,
            reason=f"Cross-util budget received for proposal {proposal.proposal_no}",
            context={
                "proposal_no": proposal.proposal_no,
                "proposal_name": proposal.name,
                "receiver_department": str(proposal.department_id) if proposal.department_id else None,
                "receiver_project": str(proposal.aop_project_id) if proposal.aop_project_id else None,
                "receiver_budget_entity_type": receiver_budget.entity_type,
                "before_total_budget": float(before_total),
                "after_total_budget": float(after_total)
            }
        )
        self.session.add(movement)

