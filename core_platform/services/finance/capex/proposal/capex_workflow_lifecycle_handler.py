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
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.finance.capex import CapExProposalRepository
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

        # Only update if still in 'submitted' state (idempotency)
        if proposal.status != 'submitted':
            logger.warning(
                f"Proposal {proposal_id} status is '{proposal.status}', expected 'submitted'. "
                f"Skipping workflow start update (already processed)."
            )
            return

        logger.info(
            f"Updating proposal {proposal_id} on workflow start | "
            f"status: submitted → pending_approval | "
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
        # Note: Commit is handled by calling activity

