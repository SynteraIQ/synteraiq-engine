"""
CapEx Proposal Workflow Lifecycle Handler

Handles workflow lifecycle events for CapEx proposals.
When workflow state changes (started/completed/failed), this handler
updates the proposal accordingly.

FUTURE: When we add more entity types (PurchaseOrder, Contract), create:
- EntityWorkflowLifecycleHandler interface
- EntityHandlerRegistry
Then this becomes one implementation of that interface.

For now, keeping it simple since we only have ONE entity type.
"""

from typing import Optional
from uuid import UUID
from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.finance.capex import CapExProposalRepository
from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository
from core_platform.exceptions import BusinessException
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class CapExProposalWorkflowLifecycleHandler:
    """
    Handles workflow lifecycle events for CapEx proposals.

    This is a standalone class that:
    - Uses repository pattern (no direct DB access)
    - Is easy to test (mock the repository)
    - Will fit into EntityHandlerRegistry pattern when we add entity #2

    Methods follow the lifecycle event names that Temporal activities emit.
    """

    def __init__(self, session: AsyncSession):
        """
        Initialize handler with database session.

        Args:
            session: SQLAlchemy async session (provided by activity)
        """
        self.session = session
        self.proposal_repo = CapExProposalRepository(session)
        self.budget_repo = BudgetAllocationRepository(session)
        self._budget_mutation_service = None
        self._budget_project_port = None

    @property
    def budget_mutation_service(self):
        """Lazy-load BudgetMutationService for workflow lifecycle events."""
        if self._budget_mutation_service is None:
            from ..budget.mutation_service import BudgetMutationService
            from ..budget.project_port_adapter import AOPProjectPortAdapter

            if self._budget_project_port is None:
                self._budget_project_port = AOPProjectPortAdapter(self.session)

            self._budget_mutation_service = BudgetMutationService(
                session=self.session,
                project_service=self._budget_project_port,
            )

        return self._budget_mutation_service

    async def on_workflow_started(
        self,
        proposal_id: UUID,
        workflow_run_id: UUID,
        step_name: str
    ) -> None:
        """
        Called when workflow starts processing first step.

        Updates proposal:
        - Status: submitted → pending_approval
        - Lock: True (prevent editing)
        - Clear lock_timeout (workflow is healthy)

        Args:
            proposal_id: ID of the proposal
            workflow_run_id: ID of the workflow run
            step_name: Name of the first step being started

        Raises:
            BusinessException: If proposal not found
        """
        proposal = await self.proposal_repo.get_by_id(proposal_id)

        if not proposal:
            raise BusinessException(
                f"Proposal {proposal_id} not found",
                code="PROPOSAL_NOT_FOUND"
            )

        # Only update if in 'draft' state (idempotency)
        if proposal.status != 'draft':
            logger.warning(
                f"Proposal {proposal_id} status is '{proposal.status}', expected 'draft'. "
                f"Skipping workflow start update (already processed)."
            )
            return

        logger.info(
            f"Updating proposal {proposal_id} on workflow start | "
            f"status: {proposal.status} → pending_approval | "
            f"first_step: {step_name}"
        )

        # Update proposal state
        proposal.status = 'pending_approval'
        proposal.is_locked = True
        proposal.lock_timeout = None  # Clear timeout (workflow is healthy)

        # Update workflow state metadata
        proposal.workflow_state = proposal.workflow_state or {}
        proposal.workflow_state.update({
            'awaiting_executor': False,
            'first_step_started': step_name,
            'first_step_started_at': datetime.now(timezone.utc).isoformat()
        })

        self.session.add(proposal)
        # Note: Commit is handled by calling activity

    async def on_workflow_completed(
        self,
        proposal_id: UUID,
        workflow_run_id: UUID,
        final_status: str
    ) -> None:
        """
        Called when workflow completes (approved/rejected/cancelled).

        Updates proposal:
        - Status: pending_approval → approved/rejected
        - Unlock proposal (allow viewing)
        - Budget: If approved, move from reserved → allocated
        - Budget: If rejected/cancelled, release from reserved

        Args:
            proposal_id: ID of the proposal
            workflow_run_id: ID of the workflow run
            final_status: Final workflow status (approved/rejected/cancelled)
        """
        proposal = await self.proposal_repo.get_by_id(proposal_id)

        if not proposal:
            logger.error(f"Proposal {proposal_id} not found on workflow completion")
            return

        # Map workflow status to proposal status
        status_map = {
            'approved': 'approved',
            'rejected': 'rejected',
            'cancelled': 'cancelled'
        }

        new_status = status_map.get(final_status, 'completed')

        logger.info(
            f"Updating proposal {proposal_id} on workflow completion | "
            f"status: {proposal.status} → {new_status} | "
            f"workflow_status: {final_status}"
        )

        proposal.status = new_status
        proposal.is_locked = False  # Unlock on completion

        self.session.add(proposal)

        # Handle budget transitions based on final status
        if final_status == 'approved':
            # Move budget from reserved → allocated
            await self._finalize_budget_on_approval(proposal)
        elif final_status in ['rejected', 'cancelled']:
            # Release budget from reserved
            await self._release_budget_on_rejection(proposal)

        # Note: Commit is handled by calling activity

    async def on_workflow_failed(
        self,
        proposal_id: UUID,
        workflow_run_id: UUID,
        error: str
    ) -> None:
        """
        Called when workflow fails unexpectedly.

        Updates proposal:
        - Status: * → draft (allow resubmission)
        - Unlock proposal
        - Clear workflow_run_id
        - Budget: Release from reserved (failure = budget released)

        Args:
            proposal_id: ID of the proposal
            workflow_run_id: ID of the workflow run
            error: Error message
        """
        proposal = await self.proposal_repo.get_by_id(proposal_id)

        if not proposal:
            logger.error(f"Proposal {proposal_id} not found on workflow failure")
            return

        logger.warning(
            f"Resetting proposal {proposal_id} on workflow failure | "
            f"status: {proposal.status} → draft | "
            f"error: {error}"
        )

        # Reset to draft on failure (allow resubmission)
        proposal.status = 'draft'
        proposal.is_locked = False
        proposal.workflow_run_id = None  # Clear failed workflow

        # Store error in workflow state
        proposal.workflow_state = proposal.workflow_state or {}
        proposal.workflow_state.update({
            'last_error': error,
            'last_error_at': datetime.now(timezone.utc).isoformat()
        })

        self.session.add(proposal)

        # Release budget on failure
        await self._release_budget_on_rejection(proposal, reason="Workflow failed")

        # Note: Commit is handled by calling activity

    # ========================================
    # Budget Transition Helpers
    # ========================================

    def _convert_to_absolute_rupees(self, amount: Decimal, currency: str) -> Decimal:
        """Convert amount in Lacs/Crores to absolute rupees."""
        normalized = currency.strip().upper() if currency else 'INR'

        # Check for Lacs/Lakhs variants
        if normalized in ['LACS', 'L', 'LAC', 'LAKHS', 'LAKH']:
            return amount * Decimal('100000')  # 1 Lakh = 1,00,000
        # Check for Crores variants
        elif normalized in ['CR', 'CRORES', 'CRORE']:
            return amount * Decimal('10000000')  # 1 Crore = 1,00,00,000
        else:
            # Assume already in absolute rupees (INR, Rupees, etc.)
            return amount

    async def _get_primary_budget_allocation(self, proposal) -> Optional[object]:
        """Fetch the active budget allocation backing the proposal."""
        if not proposal.department_id:
            return None

        fiscal_year_value = proposal.fiscal_year

        if isinstance(fiscal_year_value, int):
            fiscal_year_int = fiscal_year_value
        else:
            try:
                fiscal_year_int = int(str(fiscal_year_value).split('-')[0])
            except ValueError:
                logger.warning(
                    "⚠️ Unable to parse fiscal year for proposal",
                    extra={"proposal_id": str(proposal.id), "fiscal_year": fiscal_year_value},
                )
                return None

        return await self.budget_repo.find_one(
            account_id=proposal.account_id,
            workspace_id=proposal.workspace_id,
            department_id=proposal.department_id,
            fiscal_year=fiscal_year_int,
            aop_project_id=proposal.aop_project_id,
            is_active=True,
        )

    async def _finalize_budget_on_approval(self, proposal) -> None:
        """
        Move budget from reserved → allocated when proposal is approved.

        Delegates the mutation to BudgetMutationService so that the same
        invariants (reservations, movements, AOP updates) are applied as
        other budget flows.
        """
        # Only for budgeted proposals with AOP project
        if proposal.category != 'budgeted' or not proposal.aop_project_id:
            logger.info(
                f"Proposal {proposal.id} is not budgeted or has no AOP project | "
                f"category: {proposal.category}, aop_project_id: {proposal.aop_project_id} | "
                f"Skipping budget finalization"
            )
            return

        logger.info("=" * 80)
        logger.info(f"💰 FINALIZING BUDGET ON APPROVAL - Proposal {proposal.id}")
        logger.info("=" * 80)
        logger.info(f"  Amount (proposal): ₹{proposal.amount:,.2f} {proposal.currency}")

        try:
            allocation = await self._get_primary_budget_allocation(proposal)

            if not allocation:
                logger.warning(
                    "⚠️ No budget allocation available for approval finalization",
                    extra={"proposal_id": str(proposal.id)},
                )
                return

            absolute_amount = self._convert_to_absolute_rupees(
                proposal.amount,
                proposal.currency,
            )

            performer = (
                proposal.updated_by
                or getattr(proposal, "approved_by", None)
                or proposal.created_by
            )

            await self.budget_mutation_service.allocate_proposal_budget(
                proposal_id=proposal.id,
                allocation_id=allocation.id,
                allocated_by=performer,
                notes=f"Proposal {proposal.proposal_no or proposal.id} approved",
            )

            logger.info(
                "✅ Reserved budget converted to allocated",
                extra={
                    "proposal_id": str(proposal.id),
                    "allocation_id": str(allocation.id),
                    "amount_abs": str(absolute_amount),
                },
            )

        except Exception:  # pragma: no cover - defensive logging
            logger.error(
                "❌ Budget finalization failed",
                extra={"proposal_id": str(proposal.id)},
                exc_info=True,
            )

    async def _release_budget_on_rejection(self, proposal, reason: str = "Proposal rejected") -> None:
        """
        Release budget from reserved when proposal is rejected/cancelled/failed.

        Delegates to BudgetMutationService for consistent handling of
        reservations, audit movements, and AOP project adjustments.
        """
        # Only for budgeted proposals with AOP project
        if proposal.category != 'budgeted' or not proposal.aop_project_id:
            logger.info(
                f"Proposal {proposal.id} is not budgeted or has no AOP project | "
                f"category: {proposal.category}, aop_project_id: {proposal.aop_project_id} | "
                f"Skipping budget release"
            )
            return

        logger.info("=" * 80)
        logger.info(f"💸 RELEASING BUDGET ON REJECTION - Proposal {proposal.id}")
        logger.info("=" * 80)
        logger.info(f"  Reason: {reason}")
        logger.info(f"  Amount (proposal): ₹{proposal.amount:,.2f} {proposal.currency}")

        try:
            allocation = await self._get_primary_budget_allocation(proposal)

            if not allocation:
                logger.warning(
                    "⚠️ No budget allocation available for rejection release",
                    extra={"proposal_id": str(proposal.id)},
                )
                return

            performer = proposal.updated_by or proposal.created_by

            await self.budget_mutation_service.release_proposal_budget(
                proposal_id=proposal.id,
                allocation_id=allocation.id,
                released_by=performer,
                reason=reason,
            )

            logger.info(
                "✅ Released reserved budget after rejection",
                extra={
                    "proposal_id": str(proposal.id),
                    "allocation_id": str(allocation.id),
                },
            )

        except Exception:  # pragma: no cover - defensive logging
            logger.error(
                "❌ Budget release failed",
                extra={"proposal_id": str(proposal.id)},
                exc_info=True,
            )

