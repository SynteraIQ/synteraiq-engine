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
from sqlalchemy import select

from core_platform.repositories.finance.capex import CapExProposalRepository
from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository
from core_platform.exceptions import BusinessException
from core_platform.utils.logging import get_logger
from core_platform.constants import PROPOSAL_STATUS_APPROVED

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
        final_status: str,
        approved_amount: Optional[float] = None
    ) -> None:
        """
        Called when workflow completes (approved/rejected/cancelled).

        Updates proposal:
        - Status: pending_approval → approved/rejected
        - Unlock proposal (allow viewing)
        - approved_amount: If final approver set approved_amount and it differs from requested,
          store in workflow_state and update proposal amount (triggers linked workflow in future)
        - Budget: If approved, move from reserved → allocated
        - Budget: If rejected/cancelled, release from reserved

        Args:
            proposal_id: ID of the proposal
            workflow_run_id: ID of the workflow run
            final_status: Final workflow status (approved/rejected/cancelled)
            approved_amount: Optional approved budget amount (final approver override)
        """
        logger.info(
            f"🔍 [LIFECYCLE-HANDLER] ═════════════════════════════════════════════════════════════\n"
            f"🔍 [LIFECYCLE-HANDLER] METHOD ENTRY: on_workflow_completed\n"
            f"🔍 [LIFECYCLE-HANDLER] ═════════════════════════════════════════════════════════════\n"
            f"🔍 [LIFECYCLE-HANDLER] Parameters:\n"
            f"🔍 [LIFECYCLE-HANDLER]   - proposal_id: {proposal_id}\n"
            f"🔍 [LIFECYCLE-HANDLER]   - workflow_run_id: {workflow_run_id}\n"
            f"🔍 [LIFECYCLE-HANDLER]   - final_status: '{final_status}'\n"
            f"🔍 [LIFECYCLE-HANDLER] ═════════════════════════════════════════════════════════════"
        )

        proposal = await self.proposal_repo.get_by_id(proposal_id)

        if not proposal:
            logger.error(
                f"🔍 [LIFECYCLE-HANDLER] ❌ ERROR: Proposal not found | "
                f"proposal_id={proposal_id}"
            )
            return

        logger.info(
            f"🔍 [LIFECYCLE-HANDLER] ✅ Proposal loaded from database:\n"
            f"🔍 [LIFECYCLE-HANDLER]   - proposal_no: {proposal.proposal_no}\n"
            f"🔍 [LIFECYCLE-HANDLER]   - current_status: '{proposal.status}'\n"
            f"🔍 [LIFECYCLE-HANDLER]   - is_locked: {proposal.is_locked}\n"
            f"🔍 [LIFECYCLE-HANDLER]   - amount: {proposal.amount} {proposal.currency}"
        )

        # Store approved_amount if final approver overrode the requested amount
        # When approved != requested: create linked child proposal revision and update original
        if approved_amount is not None and final_status in ['approved', 'completed']:
            requested = float(proposal.amount)
            if abs(approved_amount - requested) > 0.001:
                proposal.workflow_state = proposal.workflow_state or {}
                proposal.workflow_state["approved_amount"] = approved_amount
                proposal.workflow_state["approved_amount_set_at"] = datetime.now(timezone.utc).isoformat()
                # Create linked child proposal revision (Unbudgeted Workflow v2)
                child_proposal = await self._create_linked_proposal_revision(
                    original_proposal=proposal,
                    approved_amount=Decimal(str(approved_amount))
                )
                if child_proposal:
                    proposal.workflow_state["linked_proposal_id"] = str(child_proposal.id)
                    proposal.workflow_state["linked_proposal_no"] = child_proposal.proposal_no
                    logger.info(
                        f"Proposal {proposal_id}: created linked revision {child_proposal.id} "
                        f"(amount={approved_amount}, requested={requested})"
                    )
                # Update original proposal amount to approved (source of truth for this approval)
                proposal.amount = Decimal(str(approved_amount))
                logger.info(
                    f"Proposal {proposal_id}: final approver set approved_amount={approved_amount} "
                    f"(requested={requested}). Updated proposal amount."
                )

        # Map workflow status to proposal status
        # Note: Workflow passes 'completed' when all approvals succeed
        # We need to map 'completed' → 'approved' for the proposal
        status_map = {
            'approved': 'approved',
            'completed': 'approved',  # Workflow passes 'completed' when all steps approved
            'rejected': 'rejected',
            'cancelled': 'cancelled',
            'failed': 'failed'  # Workflow failure → proposal failed (distinguishes from user-cancelled)
        }

        new_status = status_map.get(final_status, final_status)

        logger.info(
            f"🔍 [LIFECYCLE-HANDLER] Status mapping: '{final_status}' → '{new_status}'"
        )

        logger.info(
            f"🔍 [LIFECYCLE-HANDLER] Updating proposal entity:\n"
            f"🔍 [LIFECYCLE-HANDLER]   - status: '{proposal.status}' → '{new_status}'\n"
            f"🔍 [LIFECYCLE-HANDLER]   - is_locked: {proposal.is_locked} (unchanged)"
        )

        # ✅ Only update status, don't touch is_locked property
        proposal.status = new_status

        self.session.add(proposal)

        logger.info(
            f"🔍 [LIFECYCLE-HANDLER] ✅ Proposal entity updated (pre-commit) | "
            f"proposal.status='{proposal.status}', is_locked={proposal.is_locked}"
        )

        # Handle budget transitions based on final status
        # Check for both 'approved' and 'completed' (workflow sends 'completed')
        if final_status in ['approved', 'completed']:
            logger.info(
                f"🔍 [LIFECYCLE-HANDLER] Triggering budget finalization | "
                f"proposal_id={proposal_id}, final_status='{final_status}'"
            )
            # Move budget from reserved → allocated
            await self._finalize_budget_on_approval(proposal)
        elif final_status in ['rejected', 'cancelled']:
            logger.info(
                f"🔍 [LIFECYCLE-HANDLER] Triggering budget release | "
                f"proposal_id={proposal_id}, final_status='{final_status}'"
            )
            # Release budget from reserved
            await self._release_budget_on_rejection(proposal)

        logger.info(
            f"🔍 [LIFECYCLE-HANDLER] ═════════════════════════════════════════════════════════════\n"
            f"🔍 [LIFECYCLE-HANDLER] METHOD EXIT: on_workflow_completed - SUCCESS\n"
            f"🔍 [LIFECYCLE-HANDLER]   - proposal_id: {proposal_id}\n"
            f"🔍 [LIFECYCLE-HANDLER]   - final_status: '{final_status}'\n"
            f"🔍 [LIFECYCLE-HANDLER]   - new_status: '{new_status}'\n"
            f"🔍 [LIFECYCLE-HANDLER]   - proposal.status: '{proposal.status}'\n"
            f"🔍 [LIFECYCLE-HANDLER]   - is_locked: {proposal.is_locked}\n"
            f"🔍 [LIFECYCLE-HANDLER] Note: Changes will be committed by calling activity\n"
            f"🔍 [LIFECYCLE-HANDLER] ═════════════════════════════════════════════════════════════"
        )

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

    async def on_workflow_held(
        self,
        proposal_id: UUID,
        workflow_run_id: UUID,
        step_id: str,
        reason: Optional[str] = None
    ) -> None:
        """
        Called when a workflow step is put on hold.

        Updates proposal:
        - Status: pending_approval → on_hold
        - Unlock (is_locked = False) so initiator/GM can edit and attach documents

        Args:
            proposal_id: ID of the proposal
            workflow_run_id: ID of the workflow run
            step_id: ID of the step being held
            reason: Optional reason for hold
        """
        logger.info(
            f"🔍 [ON_WORKFLOW_HELD] Begin processing | "
            f"proposal_id={proposal_id} | workflow_run_id={workflow_run_id} | step_id={step_id}"
        )

        proposal = await self.proposal_repo.get_by_id(proposal_id)

        if not proposal:
            logger.error(
                f"❌ [ON_WORKFLOW_HELD] Proposal not found | proposal_id={proposal_id}"
            )
            return

        logger.info(
            f"🔍 [ON_WORKFLOW_HELD] Proposal loaded | "
            f"proposal_id={proposal_id} | current_status='{proposal.status}' | "
            f"is_locked={proposal.is_locked}"
        )

        # Only update if currently in pending_approval state (idempotency)
        if proposal.status != 'pending_approval':
            if proposal.status == 'on_hold':
                logger.info(
                    f"ℹ️ [ON_WORKFLOW_HELD] Proposal already on hold | proposal_id={proposal_id} | step_id={step_id}"
                )
                return

            logger.warning(
                f"Proposal {proposal_id} status is '{proposal.status}', expected 'pending_approval'. "
                f"Skipping hold update (already processed or in wrong state)."
            )
            return

        logger.info(
            f"Updating proposal {proposal_id} on workflow hold | "
            f"status: {proposal.status} → on_hold | "
            f"step_id: {step_id} | "
            f"reason: {reason or 'Not specified'}"
        )

        # Update proposal state
        proposal.status = 'on_hold'
        # Unlock so initiator/GM can edit approval details and attach documents while on hold
        proposal.is_locked = False

        # Update workflow state metadata
        proposal.workflow_state = proposal.workflow_state or {}
        proposal.workflow_state.update({
            'hold_step_id': step_id,
            'hold_reason': reason,
            'held_at': datetime.now(timezone.utc).isoformat()
        })

        self.session.add(proposal)
        logger.info(
            f"✅ [ON_WORKFLOW_HELD] Proposal updated (pending commit) | "
            f"proposal_id={proposal_id} | new_status='{proposal.status}' | "
            f"hold_step_id={step_id}"
        )
        # Note: Commit is handled by calling activity

    async def on_workflow_released(
        self,
        proposal_id: UUID,
        workflow_run_id: UUID,
        step_id: str
    ) -> None:
        """
        Called when a workflow step is released from hold.

        Updates proposal:
        - Status: on_hold → pending_approval
        - Lock again (is_locked = True) so proposal is not editable until next hold

        Args:
            proposal_id: ID of the proposal
            workflow_run_id: ID of the workflow run
            step_id: ID of the step being released
        """
        logger.info(
            f"🔍 [ON_WORKFLOW_RELEASED] Starting release handler | "
            f"proposal_id={proposal_id} | workflow_run_id={workflow_run_id} | step_id={step_id}"
        )

        proposal = await self.proposal_repo.get_by_id(proposal_id)

        if not proposal:
            logger.error(
                f"❌ [ON_WORKFLOW_RELEASED] Proposal not found | "
                f"proposal_id={proposal_id}"
            )
            return

        logger.info(
            f"📋 [ON_WORKFLOW_RELEASED] Proposal found | "
            f"proposal_id={proposal_id} | current_status='{proposal.status}'"
        )

        # Only update if currently on_hold (idempotency)
        if proposal.status != 'on_hold':
            logger.warning(
                f"⚠️ [ON_WORKFLOW_RELEASED] Proposal status check failed | "
                f"proposal_id={proposal_id} | current_status='{proposal.status}' | "
                f"expected='on_hold' | skipping release update (already processed or in wrong state)"
            )
            return

        logger.info(
            f"🔄 [ON_WORKFLOW_RELEASED] Updating proposal status | "
            f"proposal_id={proposal_id} | "
            f"status: '{proposal.status}' → 'pending_approval' | "
            f"step_id={step_id}"
        )

        # Update proposal state
        proposal.status = 'pending_approval'
        # Lock again when released so proposal is not editable until next hold
        proposal.is_locked = True

        # Update workflow state metadata
        proposal.workflow_state = proposal.workflow_state or {}
        proposal.workflow_state.update({
            'released_at': datetime.now(timezone.utc).isoformat(),
            'hold_step_id': None,  # Clear hold metadata
            'hold_reason': None
        })

        self.session.add(proposal)
        logger.info(
            f"✅ [ON_WORKFLOW_RELEASED] Proposal updated (pending commit) | "
            f"proposal_id={proposal_id} | new_status='{proposal.status}' | "
            f"step_id={step_id}"
        )

        # Notify initiator (submitter or creator), then prior-step stakeholders (FYI copy)
        recipient_id = proposal.submitted_by or proposal.created_by
        proposal_title = proposal.name or proposal.proposal_no or "Proposal"
        amount_display = (
            f"{float(proposal.amount):,.0f} {proposal.currency}"
            if proposal.amount is not None
            else ""
        )
        base_ctx = {
            "proposal_title": proposal_title,
            "proposal_id": str(proposal.id),
            "proposal_no": proposal.proposal_no or "",
            "amount_display": amount_display,
            "status": "pending_approval",
            "workflow_run_id": str(workflow_run_id),
            "entity_id": str(proposal.id),
        }

        if recipient_id:
            try:
                from core_platform.services.notification_dispatcher import send_notification
                from core_platform.entities.core.notification_types import NotificationType

                await send_notification(
                    session=self.session,
                    notification_type=NotificationType.PROPOSAL_RELEASED,
                    recipients=[recipient_id],
                    context=base_ctx,
                )
                logger.info(
                    f"📬 [ON_WORKFLOW_RELEASED] PROPOSAL_RELEASED initiator batch | "
                    f"proposal_id={proposal_id} | recipient_count=1 recipient={recipient_id}"
                )
            except Exception as e:
                logger.warning(
                    f"⚠️ [ON_WORKFLOW_RELEASED] Failed to send release notification (initiator) | "
                    f"proposal_id={proposal_id} | error={e}",
                    exc_info=True,
                )
        else:
            logger.warning(
                f"⚠️ [ON_WORKFLOW_RELEASED] No submitted_by/created_by; skip initiator notification | "
                f"proposal_id={proposal_id}"
            )

        try:
            from core_platform.entities.core.notification_types import NotificationType
            from core_platform.services.notification_dispatcher import send_notification
            from core_platform.services.workflow.approval_outcome_notification import (
                build_stakeholder_release_subject_and_message,
                collect_prior_stakeholder_user_ids,
            )

            stakeholder_ids = await collect_prior_stakeholder_user_ids(
                self.session,
                workflow_run_id,
                step_id,
                exclude_user_id=recipient_id,
            )
            if stakeholder_ids:
                sh_subject, sh_message = build_stakeholder_release_subject_and_message(
                    proposal_title
                )
                sh_ctx = {**base_ctx, "step_id": step_id, "audience": "prior_stakeholder"}
                await send_notification(
                    session=self.session,
                    notification_type=NotificationType.PROPOSAL_RELEASED,
                    recipients=stakeholder_ids,
                    context=sh_ctx,
                    subject_override=sh_subject,
                    message_override=sh_message,
                )
                logger.info(
                    f"📬 [ON_WORKFLOW_RELEASED] PROPOSAL_RELEASED stakeholder batch | "
                    f"proposal_id={proposal_id} | recipient_count={len(stakeholder_ids)}"
                )
            else:
                logger.info(
                    f"📬 [ON_WORKFLOW_RELEASED] skip stakeholder batch (no prior stakeholders) | "
                    f"proposal_id={proposal_id}"
                )
        except Exception as e:
            logger.warning(
                f"⚠️ [ON_WORKFLOW_RELEASED] Failed to send release notification (stakeholders) | "
                f"proposal_id={proposal_id} | error={e}",
                exc_info=True,
            )

        # Note: Commit is handled by calling activity

    # ========================================
    # Linked Proposal Revision (Unbudgeted Workflow v2)
    # ========================================

    async def _create_linked_proposal_revision(
        self,
        original_proposal: "CapExProposal",
        approved_amount: Decimal
    ) -> Optional["CapExProposal"]:
        """
        Create a child proposal revision when final approver sets approved_amount != requested.

        The child links to the same AOP project and carries the approved amount.
        Used for audit trail and triggering DOP.
        """
        from core_platform.entities.finance.capex.capex_proposal import CapExProposal

        try:
            proposal_no = await self.proposal_repo.generate_proposal_no(
                account_id=original_proposal.account_id
            )
            child = CapExProposal(
                proposal_no=proposal_no,
                name=original_proposal.name,
                description=original_proposal.description,
                justification=original_proposal.justification,
                payback_roi=original_proposal.payback_roi,
                notes_for_approval=original_proposal.notes_for_approval,
                category=original_proposal.category,
                amount=approved_amount,
                currency=original_proposal.currency,
                cost_breakdown=original_proposal.cost_breakdown or {},
                priority=original_proposal.priority,
                status=PROPOSAL_STATUS_APPROVED,
                account_id=original_proposal.account_id,
                workspace_id=original_proposal.workspace_id,
                playbook_id=original_proposal.playbook_id,
                aop_project_id=original_proposal.aop_project_id,
                department_id=original_proposal.department_id,
                fiscal_year=original_proposal.fiscal_year,
                parent_proposal_id=original_proposal.id,
                cross_util_type=original_proposal.cross_util_type,
                cross_util_initiator_selections=original_proposal.cross_util_initiator_selections,
                created_by=original_proposal.approved_by or original_proposal.created_by,
                updated_by=original_proposal.approved_by or original_proposal.updated_by,
            )
            child = await self.proposal_repo.create_entity(child)
            logger.info(f"Created linked proposal revision {child.id} (parent={original_proposal.id})")
            return child
        except Exception as e:
            logger.error(f"Failed to create linked proposal revision: {e}", exc_info=True)
            return None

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
        # ✅ Capture proposal.id early to avoid lazy-loading in exception handler
        proposal_id_str = str(proposal.id)

        # Use current fiscal year (proposal.fiscal_year is not reliable)
        from core_platform.utils.fiscal_year import get_current_fiscal_year
        fiscal_year_int = get_current_fiscal_year()

        logger.info(
            f"🔍 [BUDGET-FINALIZE] Looking for allocation | "
            f"proposal_id={proposal_id_str}, fiscal_year={fiscal_year_int}, "
            f"aop_project_id={proposal.aop_project_id}, department_id={proposal.department_id}, "
            f"playbook_id={proposal.playbook_id}"
        )

        # Use repository method that properly handles NULL values
        # Repository uses IS NULL checks instead of = NULL (which never matches in SQL)
        logger.info(
            f"🔍 [BUDGET-FINALIZE] Allocation search: "
            f"account_id={proposal.account_id}, fiscal_year={fiscal_year_int}, "
            f"department_id={proposal.department_id}, aop_project_id={proposal.aop_project_id}, "
            f"workspace_id={proposal.workspace_id}, playbook_id={proposal.playbook_id}"
        )

        try:
            allocation = await self.budget_repo.find_by_proposal_context(
                account_id=proposal.account_id,
                fiscal_year=fiscal_year_int,
                department_id=proposal.department_id,
                aop_project_id=proposal.aop_project_id,
                workspace_id=proposal.workspace_id,
                playbook_id=proposal.playbook_id
            )
        except Exception as e:
            logger.error(
                f"❌ Error finding allocation: {e}",
                exc_info=True
            )
            return None

        if allocation:
            logger.info(
                f"🔍 [BUDGET-FINALIZE] ✅ Found allocation | "
                f"allocation_id={allocation.id}, reserved={allocation.reserved}, "
                f"allocated={allocation.allocated_amount}"
            )
        else:
            logger.error(
                f"❌ No allocation found | "
                f"account_id={proposal.account_id}, fiscal_year={fiscal_year_int}, "
                f"department_id={proposal.department_id}, aop_project_id={proposal.aop_project_id}, "
                f"workspace_id={proposal.workspace_id}, playbook_id={proposal.playbook_id}"
            )

        return allocation

    async def _finalize_budget_on_approval(self, proposal) -> None:
        """
        Move budget from reserved → allocated when proposal is approved.

        Delegates the mutation to BudgetMutationService so that the same
        invariants (reservations, movements, AOP updates) are applied as
        other budget flows.
        """
        # ✅ Capture proposal.id BEFORE try block to avoid lazy-loading in exception handler
        proposal_id_str = str(proposal.id)

        # Process both budgeted and unbudgeted proposals
        # Budgeted proposals: use AOPProjectYear (source of truth)
        # Unbudgeted proposals: use BudgetAllocation (department/playbook budget)
        if not proposal.department_id and not proposal.playbook_id:
            logger.warning(
                f"⚠️ Proposal {proposal_id_str} has no department_id or playbook_id | "
                f"category: {proposal.category}, aop_project_id: {proposal.aop_project_id} | "
                f"Cannot find budget allocation, skipping budget finalization"
            )
            return

        logger.info("=" * 80)
        logger.info(f"💰 FINALIZING BUDGET ON APPROVAL - Proposal {proposal_id_str}")
        logger.info("=" * 80)
        logger.info(f"  Amount (proposal): ₹{proposal.amount:,.2f} {proposal.currency}")

        try:
            # Use current fiscal year (proposal.fiscal_year is not reliable)
            from core_platform.utils.fiscal_year import get_current_fiscal_year
            fiscal_year_int = get_current_fiscal_year()
            logger.info(f"  Using current fiscal year: {fiscal_year_int}")

            allocation = await self._get_primary_budget_allocation(proposal)

            if not allocation:
                logger.error(
                    f"❌ No budget allocation found for proposal {proposal_id_str} | "
                    f"account_id={proposal.account_id}, workspace_id={proposal.workspace_id}, "
                    f"department_id={proposal.department_id}, fiscal_year={fiscal_year_int}, "
                    f"aop_project_id={proposal.aop_project_id} | "
                    f"This will prevent budget from being moved from reserved to allocated!"
                )
                return

            logger.info(
                f"🔍 [BUDGET-FINALIZE] Found allocation | "
                f"proposal_id={proposal_id_str}, allocation_id={allocation.id}, "
                f"amount={proposal.amount} {proposal.currency or 'Lacs'}"
            )

            performer = (
                proposal.updated_by
                or getattr(proposal, "approved_by", None)
                or proposal.created_by
            )

            logger.info(
                f"🔍 [BUDGET-FINALIZE] BEFORE allocate_proposal_budget | "
                f"proposal_id={proposal_id_str}, allocation_id={allocation.id}, "
                f"amount={proposal.amount} {proposal.currency or 'Lacs'}, performer={performer}"
            )

            await self.budget_mutation_service.allocate_proposal_budget(
                proposal_id=proposal.id,
                allocation_id=allocation.id,
                allocated_by=performer,
                aop_project_id=proposal.aop_project_id,
                fiscal_year=fiscal_year_int,  # Use current fiscal year
                notes=f"Proposal {proposal.proposal_no or proposal_id_str} approved",
            )

            logger.info(
                f"🔍 [BUDGET-FINALIZE] AFTER allocate_proposal_budget SUCCESS | "
                f"proposal_id={proposal_id_str}, allocation_id={allocation.id}"
            )

            logger.info(
                "✅ Reserved budget converted to allocated",
                extra={
                    "proposal_id": proposal_id_str,
                    "allocation_id": str(allocation.id),
                    "amount": str(proposal.amount),
                    "currency": proposal.currency or "Lacs",
                },
            )

        except Exception as e:  # pragma: no cover - defensive logging
            # ✅ Use captured string to avoid lazy-loading after potential session error
            logger.error(
                f"❌ Budget finalization failed for proposal {proposal_id_str} | "
                f"Error: {type(e).__name__}: {str(e)} | "
                f"This will prevent budget from being moved from reserved to allocated!",
                extra={"proposal_id": proposal_id_str},
                exc_info=True,
            )
            # Don't re-raise - budget finalization failure shouldn't fail the workflow
            # The proposal is still approved, just the budget state might be inconsistent
            # BUT: Log this as an error so it can be investigated

        # If this is a cross-util proposal, also release the original reservation and finalize transfers
        if proposal.cross_util_request:
            await self._finalize_cross_util_transfers(proposal)

    async def _release_budget_on_rejection(self, proposal, reason: str = "Proposal rejected") -> None:
        """
        Release budget from reserved when proposal is rejected/cancelled/failed.

        Handles both budgeted and unbudgeted proposals:
        - Budgeted: releases BudgetAllocation.reserved AND AOPProjectYear.reserved_amount
        - Unbudgeted: releases BudgetAllocation.reserved only (no AOP year to update)

        Delegates to BudgetMutationService for consistent handling of
        reservations, audit movements, and AOP project adjustments.
        """
        proposal_id_str = str(proposal.id)

        logger.info("=" * 80)
        logger.info(f"💸 RELEASING BUDGET ON REJECTION - Proposal {proposal_id_str}")
        logger.info("=" * 80)
        logger.info(f"  Reason: {reason}")
        logger.info(f"  Category: {proposal.category}")
        logger.info(f"  Amount (proposal): ₹{proposal.amount:,.2f} {proposal.currency}")

        try:
            allocation = await self._get_primary_budget_allocation(proposal)

            if not allocation:
                logger.warning(
                    "⚠️ No budget allocation available for rejection release",
                    extra={"proposal_id": proposal_id_str},
                )
                return

            performer = proposal.updated_by or proposal.created_by

            # Use get_current_fiscal_year() to match reservation/approval paths.
            # Only pass aop_project_id/fiscal_year for budgeted proposals so that
            # AOPProjectYear.reserved_amount is decremented on the correct row.
            from core_platform.utils.fiscal_year import get_current_fiscal_year
            fiscal_year_int = get_current_fiscal_year()

            is_budgeted = (proposal.category == 'budgeted' and proposal.aop_project_id)

            await self.budget_mutation_service.release_proposal_budget(
                proposal_id=proposal.id,
                allocation_id=allocation.id,
                released_by=performer,
                reason=reason,
                aop_project_id=proposal.aop_project_id if is_budgeted else None,
                fiscal_year=fiscal_year_int if is_budgeted else None,
            )

            logger.info(
                "✅ Released reserved budget after rejection",
                extra={
                    "proposal_id": proposal_id_str,
                    "allocation_id": str(allocation.id),
                    "is_budgeted": is_budgeted,
                },
            )

        except Exception:  # pragma: no cover - defensive logging
            logger.error(
                "❌ Budget release failed",
                extra={"proposal_id": proposal_id_str},
                exc_info=True,
            )

        # Also release cross-util allocations if they exist
        await self._release_cross_util_allocations(proposal, reason)

    async def _release_cross_util_allocations(self, proposal, reason: str) -> None:
        """
        Release budget reserved for cross-util allocations when workflow fails/rejected.

        Args:
            proposal: CapExProposal entity
            reason: Reason for release
        """
        proposal_id_str = str(proposal.id)

        # Check if proposal has cross-util request
        if not proposal.cross_util_request:
            logger.debug(f"Proposal {proposal_id_str} has no cross-util request, skipping allocation release")
            return

        try:
            from core_platform.repositories.finance.capex.budget import CrossUtilizationAllocationRepository

            allocation_repo = CrossUtilizationAllocationRepository(self.session)

            # Get all allocations for this cross-util request
            allocations = await allocation_repo.find_by_request_id(proposal.cross_util_request.id)

            if not allocations:
                logger.info(f"No cross-util allocations found for proposal {proposal_id_str}")
                return

            logger.info("=" * 80)
            logger.info(f"💸 RELEASING CROSS-UTIL ALLOCATIONS - Proposal {proposal_id_str}")
            logger.info("=" * 80)
            logger.info(f"  Found {len(allocations)} allocations to release")

            performer = proposal.updated_by or proposal.created_by

            for allocation in allocations:
                try:
                    logger.info(
                        f"  🔓 Releasing allocation: {allocation.id} | "
                        f"amount={allocation.allocated_amount} | donor_budget={allocation.donor_budget_id}"
                    )

                    await self.budget_mutation_service.release_cross_util_allocation(
                        allocation_id=allocation.id,
                        donor_allocation_id=allocation.donor_budget_id,
                        released_by=performer,
                        reason=reason
                    )

                    logger.info(f"  ✅ Allocation {allocation.id} released successfully")

                except Exception as e:
                    logger.error(
                        f"  ❌ Failed to release allocation {allocation.id}: {e}",
                        exc_info=True
                    )
                    # Continue with other allocations even if one fails

            logger.info(f"✅ Finished releasing cross-util allocations for proposal {proposal_id_str}")

        except Exception as e:
            logger.error(
                f"❌ Error releasing cross-util allocations for proposal {proposal_id_str}: {e}",
                exc_info=True
            )
            # Don't re-raise - release failure shouldn't fail the workflow

    async def _finalize_cross_util_transfers(self, proposal) -> None:
        """
        Execute cross-util budget transfers when workflow is approved.

        This converts reserved budget from donors to allocated budget in the receiving project.

        Args:
            proposal: CapExProposal entity
        """
        proposal_id_str = str(proposal.id)

        logger.info("=" * 80)
        logger.info(f"🔄 FINALIZING CROSS-UTIL TRANSFERS - Proposal {proposal_id_str}")
        logger.info("=" * 80)

        try:
            from core_platform.services.finance.capex.budget.cross_utilization_service import (
                CrossUtilizationService
            )

            cross_util_service = CrossUtilizationService(self.session)

            # Execute budget transfers (converts reservations → allocations)
            await cross_util_service.execute_budget_transfers(
                request_id=proposal.cross_util_request.id,
                performed_by=proposal.updated_by or proposal.created_by
            )

            logger.info(
                f"✅ Cross-util budget transfers executed successfully for proposal {proposal_id_str}"
            )

        except Exception as e:
            logger.error(
                f"❌ Error executing cross-util transfers for proposal {proposal_id_str}: {e}",
                exc_info=True
            )
            # Don't re-raise - transfer failure shouldn't fail the workflow

