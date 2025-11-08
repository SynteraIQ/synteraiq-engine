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
from core_platform.repositories.finance.capex.budget import CapExBudgetMovementRepository
from core_platform.repositories.finance.capex.aop import AOPProjectYearRepository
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
        self.aop_year_repo = AOPProjectYearRepository(session)
        self.budget_movement_repo = CapExBudgetMovementRepository(session)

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
        """
        Convert proposal amount to absolute rupees for budget tables.

        Args:
            amount: Amount in proposal currency
            currency: Currency unit (Lacs, Crores, INR, etc.) - case-insensitive

        Returns:
            Amount in absolute rupees
        """
        # Normalize currency (case-insensitive, strip whitespace)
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

    async def _finalize_budget_on_approval(self, proposal) -> None:
        """
        Move budget from reserved → allocated when proposal is approved.

        Budget Lifecycle:
        - Draft/Pending: reserved_amount (budget is reserved)
        - Approved: allocated_amount (budget is finalized)

        This method:
        1. Decreases reserved_amount by proposal.amount
        2. Increases allocated_amount by proposal.amount
        3. Creates budget movement audit record

        Args:
            proposal: CapEx proposal entity (must have category='budgeted')
        """
        # Only for budgeted proposals with AOP project
        if proposal.category != 'budgeted' or not proposal.aop_project_id:
            logger.info(
                f"Proposal {proposal.id} is not budgeted or has no AOP project | "
                f"category: {proposal.category}, aop_project_id: {proposal.aop_project_id} | "
                f"Skipping budget finalization"
            )
            return

        logger.info("="*80)
        logger.info(f"💰 FINALIZING BUDGET ON APPROVAL - Proposal {proposal.id}")
        logger.info("="*80)
        logger.info(f"  Amount (proposal): ₹{proposal.amount:,.2f} {proposal.currency}")

        # Convert to absolute rupees for budget tables
        absolute_amount = self._convert_to_absolute_rupees(proposal.amount, proposal.currency)
        logger.info(f"  Amount (absolute): ₹{absolute_amount:,.2f}")

        try:
            fiscal_year_int = proposal.fiscal_year if isinstance(proposal.fiscal_year, int) else int(proposal.fiscal_year)

            # ========== UPDATE 1: budget_allocations table ==========
            logger.info("")
            logger.info("🔍 UPDATE 1/2: budget_allocations table...")

            if proposal.department_id:
                budget_allocation = await self.budget_repo.find_one(
                    account_id=proposal.account_id,
                    workspace_id=proposal.workspace_id,
                    department_id=proposal.department_id,
                    fiscal_year=fiscal_year_int,
                    aop_project_id=proposal.aop_project_id,
                    is_active=True
                )

                if budget_allocation:
                    logger.info(f"  ✅ Found budget_allocation: {budget_allocation.id}")
                    logger.info(f"  📊 BEFORE:")
                    logger.info(f"     Reserved:  ₹{budget_allocation.reserved:,.2f}")
                    logger.info(f"     Allocated: ₹{budget_allocation.allocated_amount:,.2f}")
                    logger.info(f"     Available: ₹{budget_allocation.available_budget:,.2f}")

                    # Defensive: Ensure reserved amount is sufficient
                    if budget_allocation.reserved >= absolute_amount:
                        budget_allocation.reserved -= absolute_amount
                        budget_allocation.allocated_amount += absolute_amount
                        logger.info(f"  ✅ Moved ₹{absolute_amount:,.2f} from reserved → allocated")
                    else:
                        logger.warning(
                            f"  ⚠️ PARTIAL MOVE: Reserved only has ₹{budget_allocation.reserved:,.2f}, "
                            f"need ₹{absolute_amount:,.2f}"
                        )
                        # Move what we can
                        move_amount = budget_allocation.reserved
                        budget_allocation.reserved = Decimal('0')
                        budget_allocation.allocated_amount += move_amount
                        logger.warning(f"  ⚠️ Moved ₹{move_amount:,.2f} from reserved → allocated (partial)")

                    logger.info(f"  📊 AFTER:")
                    logger.info(f"     Reserved:  ₹{budget_allocation.reserved:,.2f}")
                    logger.info(f"     Allocated: ₹{budget_allocation.allocated_amount:,.2f}")
                    logger.info(f"     Available: ₹{budget_allocation.available_budget:,.2f}")
                else:
                    logger.warning("  ⚠️ No budget_allocation found!")

            # ========== UPDATE 2: aop_project_years table ==========
            logger.info("")
            logger.info("🔍 UPDATE 2/2: aop_project_years table...")

            project_year = await self.aop_year_repo.find_by_project_and_year(
                project_id=proposal.aop_project_id,
                fiscal_year=fiscal_year_int
            )

            if project_year:
                logger.info(f"  ✅ Found aop_project_year!")
                logger.info(f"  📊 BEFORE:")
                logger.info(f"     Reserved:  ₹{project_year.reserved_amount:,.2f}")
                logger.info(f"     Allocated: ₹{project_year.allocated_amount:,.2f}")
                logger.info(f"     Available: ₹{project_year.available_amount:,.2f}")

                # Defensive: Ensure reserved amount is sufficient
                if project_year.reserved_amount >= absolute_amount:
                    project_year.reserved_amount -= absolute_amount
                    project_year.allocated_amount += absolute_amount
                    logger.info(f"  ✅ Moved ₹{absolute_amount:,.2f} from reserved → allocated")
                else:
                    logger.warning(
                        f"  ⚠️ PARTIAL MOVE: Reserved only has ₹{project_year.reserved_amount:,.2f}, "
                        f"need ₹{absolute_amount:,.2f}"
                    )
                    # Move what we can
                    move_amount = project_year.reserved_amount
                    project_year.reserved_amount = Decimal('0')
                    project_year.allocated_amount += move_amount
                    logger.warning(f"  ⚠️ Moved ₹{move_amount:,.2f} from reserved → allocated (partial)")

                logger.info(f"  📊 AFTER:")
                logger.info(f"     Reserved:  ₹{project_year.reserved_amount:,.2f}")
                logger.info(f"     Allocated: ₹{project_year.allocated_amount:,.2f}")
                logger.info(f"     Available: ₹{project_year.available_amount:,.2f}")
            else:
                logger.warning("  ⚠️ No aop_project_year found!")

            # ========== CREATE AUDIT TRAIL ==========
            logger.info("")
            logger.info("📝 Creating approval audit trail...")

            from core_platform.entities.finance.capex.budget_movement import CapExBudgetMovement
            from uuid import uuid4

            aop_project_year_id = project_year.id if project_year else None

            movement = CapExBudgetMovement(
                id=uuid4(),
                account_id=proposal.account_id,
                proposal_id=proposal.id,
                movement_type='approve',
                from_entity_type='CapExProposal',
                from_entity_id=proposal.id,
                to_entity_type='CapExProposal',
                to_entity_id=proposal.id,
                amount=proposal.amount,
                currency=proposal.currency,
                fiscal_year=proposal.fiscal_year,
                performed_by=proposal.updated_by or proposal.created_by,
                performed_at=datetime.now(),
                reason=f"Proposal approved - budget finalized from reserved to allocated",
                aop_project_year_id=aop_project_year_id,
                context={
                    "proposal_no": proposal.proposal_no,
                    "proposal_name": proposal.name,
                    "category": proposal.category,
                    "aop_project_id": str(proposal.aop_project_id) if proposal.aop_project_id else None,
                    "workflow_run_id": str(proposal.workflow_run_id) if proposal.workflow_run_id else None,
                }
            )

            self.session.add(movement)
            logger.info("  ✅ Audit trail created")

            logger.info("="*80)
            logger.info("✅ Budget finalization completed successfully")
            logger.info("="*80)

        except Exception as e:
            logger.error("="*80)
            logger.error(f"❌ BUDGET FINALIZATION FAILED")
            logger.error("="*80)
            logger.error(f"Error: {str(e)}", exc_info=True)
            logger.error("="*80)
            # Don't re-raise - approval should succeed even if budget update fails
            # The proposal is still approved, budget can be manually corrected

    async def _release_budget_on_rejection(self, proposal, reason: str = "Proposal rejected") -> None:
        """
        Release budget from reserved when proposal is rejected/cancelled/failed.

        Budget Lifecycle:
        - Draft/Pending: reserved_amount (budget is reserved)
        - Rejected/Cancelled/Failed: reserved_amount released (budget returned to pool)

        This method:
        1. Decreases reserved_amount by proposal.amount
        2. Creates budget movement audit record

        Args:
            proposal: CapEx proposal entity
            reason: Reason for budget release (for audit trail)
        """
        # Only for budgeted proposals with AOP project
        if proposal.category != 'budgeted' or not proposal.aop_project_id:
            logger.info(
                f"Proposal {proposal.id} is not budgeted or has no AOP project | "
                f"category: {proposal.category}, aop_project_id: {proposal.aop_project_id} | "
                f"Skipping budget release"
            )
            return

        logger.info("="*80)
        logger.info(f"💸 RELEASING BUDGET ON REJECTION - Proposal {proposal.id}")
        logger.info("="*80)
        logger.info(f"  Reason: {reason}")
        logger.info(f"  Amount (proposal): ₹{proposal.amount:,.2f} {proposal.currency}")

        # Convert to absolute rupees for budget tables
        absolute_amount = self._convert_to_absolute_rupees(proposal.amount, proposal.currency)
        logger.info(f"  Amount (absolute): ₹{absolute_amount:,.2f}")

        try:
            fiscal_year_int = proposal.fiscal_year if isinstance(proposal.fiscal_year, int) else int(proposal.fiscal_year)

            # ========== UPDATE 1: budget_allocations table ==========
            logger.info("")
            logger.info("🔍 RELEASE 1/2: budget_allocations table...")

            if proposal.department_id:
                budget_allocation = await self.budget_repo.find_one(
                    account_id=proposal.account_id,
                    workspace_id=proposal.workspace_id,
                    department_id=proposal.department_id,
                    fiscal_year=fiscal_year_int,
                    aop_project_id=proposal.aop_project_id,
                    is_active=True
                )

                if budget_allocation:
                    logger.info(f"  ✅ Found budget_allocation: {budget_allocation.id}")
                    logger.info(f"  📊 BEFORE:")
                    logger.info(f"     Reserved:  ₹{budget_allocation.reserved:,.2f}")
                    logger.info(f"     Available: ₹{budget_allocation.available_budget:,.2f}")

                    # Defensive: Don't go negative
                    if budget_allocation.reserved >= absolute_amount:
                        budget_allocation.reserved -= absolute_amount
                        logger.info(f"  ✅ Released ₹{absolute_amount:,.2f} from reserved")
                    elif budget_allocation.reserved > 0:
                        logger.warning(f"  ⚠️ PARTIAL RELEASE: Only ₹{budget_allocation.reserved:,.2f} reserved")
                        budget_allocation.reserved = Decimal('0')
                    else:
                        logger.warning(f"  ⚠️ NO BUDGET TO RELEASE (reserved already ₹0.00)")

                    logger.info(f"  📊 AFTER:")
                    logger.info(f"     Reserved:  ₹{budget_allocation.reserved:,.2f}")
                    logger.info(f"     Available: ₹{budget_allocation.available_budget:,.2f}")
                else:
                    logger.warning("  ⚠️ No budget_allocation found!")

            # ========== UPDATE 2: aop_project_years table ==========
            logger.info("")
            logger.info("🔍 RELEASE 2/2: aop_project_years table...")

            project_year = await self.aop_year_repo.find_by_project_and_year(
                project_id=proposal.aop_project_id,
                fiscal_year=fiscal_year_int
            )

            if project_year:
                logger.info(f"  ✅ Found aop_project_year!")
                logger.info(f"  📊 BEFORE:")
                logger.info(f"     Reserved:  ₹{project_year.reserved_amount:,.2f}")
                logger.info(f"     Available: ₹{project_year.available_amount:,.2f}")

                # Defensive: Don't go negative
                if project_year.reserved_amount >= absolute_amount:
                    project_year.reserved_amount -= absolute_amount
                    logger.info(f"  ✅ Released ₹{absolute_amount:,.2f} from reserved")
                elif project_year.reserved_amount > 0:
                    logger.warning(f"  ⚠️ PARTIAL RELEASE: Only ₹{project_year.reserved_amount:,.2f} reserved")
                    project_year.reserved_amount = Decimal('0')
                else:
                    logger.warning(f"  ⚠️ NO BUDGET TO RELEASE (reserved already ₹0.00)")

                logger.info(f"  📊 AFTER:")
                logger.info(f"     Reserved:  ₹{project_year.reserved_amount:,.2f}")
                logger.info(f"     Available: ₹{project_year.available_amount:,.2f}")
            else:
                logger.warning("  ⚠️ No aop_project_year found!")

            # ========== CREATE AUDIT TRAIL ==========
            logger.info("")
            logger.info("📝 Creating rejection audit trail...")

            from core_platform.entities.finance.capex.budget_movement import CapExBudgetMovement
            from uuid import uuid4

            project_year = await self.aop_year_repo.find_by_project_and_year(
                project_id=proposal.aop_project_id,
                fiscal_year=fiscal_year_int
            ) if proposal.aop_project_id else None

            movement = CapExBudgetMovement(
                id=uuid4(),
                account_id=proposal.account_id,
                proposal_id=proposal.id,
                movement_type='release',
                from_entity_type='CapExProposal',
                from_entity_id=proposal.id,
                to_entity_type=None,
                to_entity_id=None,
                amount=proposal.amount,
                currency=proposal.currency,
                fiscal_year=proposal.fiscal_year,
                performed_by=proposal.updated_by or proposal.created_by,
                performed_at=datetime.now(),
                reason=reason,
                aop_project_year_id=project_year.id if project_year else None,
                context={
                    "proposal_no": proposal.proposal_no,
                    "proposal_name": proposal.name,
                    "category": proposal.category,
                    "aop_project_id": str(proposal.aop_project_id) if proposal.aop_project_id else None,
                    "workflow_run_id": str(proposal.workflow_run_id) if proposal.workflow_run_id else None,
                }
            )

            self.session.add(movement)
            logger.info("  ✅ Audit trail created")

            logger.info("="*80)
            logger.info("✅ Budget release completed successfully")
            logger.info("="*80)

        except Exception as e:
            logger.error("="*80)
            logger.error(f"❌ BUDGET RELEASE FAILED")
            logger.error("="*80)
            logger.error(f"Error: {str(e)}", exc_info=True)
            logger.error("="*80)
            # Don't re-raise - rejection should succeed even if budget update fails

