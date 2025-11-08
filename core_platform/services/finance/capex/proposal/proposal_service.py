"""
CapEx Proposal Service

Service for managing Capital Expenditure proposals.
"""

from typing import Dict, Any, Optional, List
from uuid import UUID
from decimal import Decimal
from datetime import datetime, timezone, timedelta
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.finance.capex.capex_proposal import CapExProposal
from core_platform.entities.finance.capex import AOPProject
from core_platform.entities.core.workspace import Workspace
from core_platform.entities.core.user import User
from core_platform.entities.core.department import Department
from core_platform.entities.finance.budget_allocation import BudgetAllocation

from core_platform.repositories.finance.capex import CapExProposalRepository, AOPProjectRepository
from core_platform.repositories.finance.capex.aop import AOPProjectYearRepository
from core_platform.repositories.workflow import WorkflowRunRepository
from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository
from core_platform.repositories import WorkspaceRepository

from core_platform.services.base_service import BaseService
from core_platform.services.mixins import UserFetchMixin, DepartmentFetchMixin
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.services.core.user_service import UserService
from core_platform.services.core.department_service import DepartmentService
# TODO: Batch workflow methods need to be implemented in WorkflowQueryService:
# - get_workflow_runs_batch(entity_ids, entity_type)
# - process_workflow_data_batch(workflow_runs_map)
# These are currently called at lines 989/1833 and 996/1840 but don't exist
from core_platform.utils.transaction import transactional
from core_platform.utils.display_utils import get_user_display_name, count_attachments
from core_platform.utils.time_utils import calculate_tat
from core_platform.utils.currency_utils import format_currency
# Removed deprecated audit_financial import - now using @audit_event below
from core_platform.utils.logging import (
    get_logger,
    log_timing,
    LogEvent,
    log_proposal_event,
    log_audit_trail,
    log_security_event,
    LogLevel
)
from core_platform.exceptions.business import (
    ValidationException,
    ResourceNotFoundException,
    DuplicateResourceException
)
from core_platform.exceptions.enhanced import (
    EnhancedException,
    ErrorContext,
    with_error_context,
    with_retry
)
from core_platform.services.audit.decorators import audit_event

logger = get_logger(__name__)


class CapExProposalBusinessEvents:
    """Standardized business events for CapEx proposals."""
    PROPOSAL_CREATED = LogEvent.PROPOSAL_CREATED
    PROPOSAL_SUBMITTED = LogEvent.PROPOSAL_SUBMITTED
    PROPOSAL_APPROVED = LogEvent.PROPOSAL_APPROVED
    PROPOSAL_REJECTED = LogEvent.PROPOSAL_REJECTED


# Configuration constants (should move to settings)
DEFAULT_SLA_HOURS = 72  # Default 3 days SLA
MAX_PROPOSAL_AMOUNT = Decimal('10000000')  # 10 million max
MIN_PROPOSAL_AMOUNT = Decimal('0.01')  # Minimum amount

class CapExProposalService(BaseService, UserFetchMixin, DepartmentFetchMixin):
    """
    Service for managing CapEx proposals.

    Handles creation, updates, approvals, and workflow integration
    for Capital Expenditure proposals.

    Mixins:
        - UserFetchMixin: Provides batch_fetch_users()
        - DepartmentFetchMixin: Provides batch_fetch_departments()
    """

    # Proposal Status State Machine
    VALID_STATUS_TRANSITIONS = {
        'draft': ['pending_approval', 'cancelled', 'withdrawn'],
        'pending_approval': ['approved', 'rejected', 'returned', 'on_hold', 'cancelled', 'withdrawn'],
        'returned': ['pending_approval', 'draft', 'cancelled'],
        'approved': [],  # Terminal state
        'rejected': [],  # Terminal state
        'on_hold': ['pending_approval', 'cancelled'],  # Can resume or cancel
        'cancelled': [],  # Terminal state
        'withdrawn': []  # Terminal state
    }

    def __init__(self, session: AsyncSession):
        super().__init__(session)
        # Initialize repositories for clean architecture
        self._proposal_repo = CapExProposalRepository(session)
        self._aop_repo = AOPProjectRepository(session)
        self._aop_year_repo = AOPProjectYearRepository(session)
        self._workflow_repo = WorkflowRunRepository(session)
        self._budget_repo = BudgetAllocationRepository(session)

        # Lazy-loaded services (CapEx-specific workflow services)
        self._resolution_service = None
        self._workflow_submission_service = None

    def get_service_name(self) -> str:
        """Get service name for logging and identification."""
        return "CapExProposalService"

    @property
    def workflow_submission_service(self):
        """
        Lazy-load WorkflowSubmissionService with proper dependencies.

        Creates and caches the workflow submission service with its
        required resolution service dependency.

        This pattern allows ProposalService to use workflow services
        without tight coupling, while maintaining proper dependency injection.

        Note: This is CapEx-specific. When we add a router/orchestration
        service layer later, this can be refactored.

        Returns:
            WorkflowSubmissionService instance
        """
        if self._workflow_submission_service is None:
            # First, ensure resolution service is created
            if self._resolution_service is None:
                from ..workflow import CapExWorkflowResolutionService
                self._resolution_service = CapExWorkflowResolutionService(self.session)

            # Create submission service with resolution service injected
            from ..workflow import WorkflowSubmissionService
            self._workflow_submission_service = WorkflowSubmissionService(
                session=self.session,
                workflow_resolution_service=self._resolution_service
            )

        return self._workflow_submission_service

    def _validate_status_transition(
        self,
        from_status: str,
        to_status: str,
        proposal_id: Optional[UUID] = None
    ):
        """
        Validate proposal status transition using state machine.

        Args:
            from_status: Current status
            to_status: Target status
            proposal_id: Proposal ID for logging

        Raises:
            BusinessException: If transition is invalid
        """
        valid_transitions = self.VALID_STATUS_TRANSITIONS.get(from_status, [])

        if to_status not in valid_transitions:
            error_msg = (
                f"Invalid status transition: {from_status} → {to_status}. "
                f"Valid transitions from '{from_status}': {valid_transitions}"
            )
            logger.error(
                f"❌ INVALID STATUS TRANSITION\n"
                f"   Proposal: {proposal_id}\n"
                f"   From: {from_status}\n"
                f"   To: {to_status}\n"
                f"   Valid: {valid_transitions}"
            )
            raise BusinessException(error_msg)

        logger.info(f"✅ Status transition validated: {from_status} → {to_status}")

    # ========================================
    # Budget Allocation Methods
    # ========================================

    def _convert_to_absolute_rupees(self, amount: Decimal, currency: str) -> Decimal:
        """
        Convert amount to absolute rupees based on currency unit.

        Proposal amounts are stored in display units (Lacs/Crores).
        Budget tables store in absolute rupees.

        Args:
            amount: Amount in display unit
            currency: Unit (Lacs, L, Cr, Crores, INR, etc.) - case-insensitive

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
            # Default: assume already in rupees (INR, Rupees, etc.)
            import logging
            logger = logging.getLogger(__name__)
            logger.warning(
                f"Unknown currency unit: '{currency}' (normalized: '{normalized}'). "
                f"Assuming amount is already in absolute rupees."
            )
            return amount

    async def _resolve_aop_project_year_id(
        self,
        project_id: Optional[UUID],
        fiscal_year: Optional[int]
    ) -> Optional[UUID]:
        """Find AOP project year ID for given project/year combination."""

        if not project_id or not fiscal_year:
            return None

        project_year = await self._aop_year_repo.find_by_project_and_year(
            project_id=project_id,
            fiscal_year=fiscal_year
        )

        return project_year.id if project_year else None

    async def _reserve_budget_on_proposal_creation(
        self,
        session: AsyncSession,
        account_id: UUID,
        workspace_id: Optional[UUID],
        department_id: Optional[UUID],
        amount: Decimal,
        currency: str,
        fiscal_year: str,
        category: str,
        aop_project_id: Optional[UUID] = None
    ) -> None:
        """
        Reserve budget when a proposal is created as draft - increases reserved_amount.

        IMPORTANT: Drafts reserve budget, not allocate it!
        - reserved_amount = Drafts + Pending proposals
        - allocated_amount = Approved/finalized proposals

        Budget Lifecycle:
        1. Draft Created → reserved_amount increases
        2. Submitted → reserved_amount (no change)
        3. Approved → reserved_amount decreases, allocated_amount increases
        4. Rejected → reserved_amount decreases (budget released)

        Updates TWO places:
        1. budget_allocations table (for cross-util visibility)
        2. aop_project_years table (for project budget display)
        """
        logger.info("="*80)
        logger.info("💰 RESERVING BUDGET ON PROPOSAL CREATION")
        logger.info("="*80)
        logger.info(f"  Amount (proposal): ₹{amount:,.2f} {currency}")

        # Convert to absolute rupees for budget tables
        # Proposal stores in Lacs, budget tables store in absolute rupees
        absolute_amount = self._convert_to_absolute_rupees(amount, currency or 'Lacs')
        logger.info(f"  Amount (absolute): ₹{absolute_amount:,.2f} (for budget tables)")

        logger.info(f"  Category: {category}")
        logger.info(f"  Fiscal Year: {fiscal_year}")
        logger.info(f"  Account ID: {account_id}")
        logger.info(f"  Workspace ID: {workspace_id}")
        logger.info(f"  Department ID: {department_id}")
        logger.info(f"  AOP Project ID: {aop_project_id}")
        logger.info("-"*80)

        try:
            # Convert fiscal_year string to integer if needed
            fiscal_year_int = None
            if fiscal_year:
                try:
                    # Handle both "2025" and "2025-2026" formats
                    fiscal_year_int = int(fiscal_year.split('-')[0])
                except (ValueError, IndexError):
                    try:
                        fiscal_year_int = int(fiscal_year) if fiscal_year.isdigit() else None
                    except:
                        fiscal_year_int = None

            if not fiscal_year_int:
                logger.warning(f"⚠️ Invalid or missing fiscal year format: {fiscal_year}")
                logger.info("="*80)
                return

            logger.info(f"📅 Fiscal Year (parsed): {fiscal_year_int}")
            logger.info("")

            # ========== UPDATE 1: budget_allocations table ==========
            logger.info("🔍 UPDATE 1/2: Searching budget_allocations table...")
            budget_state_before = None
            budget_state_after = None

            filter_kwargs = {
                'account_id': account_id,
                'fiscal_year': fiscal_year_int,
                'is_active': True
            }
            if workspace_id is not None:
                filter_kwargs['workspace_id'] = workspace_id
            if department_id:
                filter_kwargs['department_id'] = department_id
            if aop_project_id:
                filter_kwargs['aop_project_id'] = aop_project_id  # ✅ Fixed: was 'project_id'

            logger.info(f"  Searching with filters: {filter_kwargs}")
            budget_allocation = await self._budget_repo.find_one(**filter_kwargs)

            if budget_allocation:
                logger.info(f"  ✅ Found budget_allocation: {budget_allocation.id}")

                # Capture BEFORE state
                budget_state_before = {
                    'allocated': budget_allocation.allocated_amount,
                    'reserved': budget_allocation.reserved,
                    'available': budget_allocation.available_budget
                }

                logger.info(f"  📊 BEFORE:")
                logger.info(f"     Allocated: ₹{budget_state_before['allocated']:,.2f}")
                logger.info(f"     Reserved:  ₹{budget_state_before['reserved']:,.2f}")
                logger.info(f"     Available: ₹{budget_state_before['available']:,.2f}")
                logger.info(f"  🔄 Adding ₹{absolute_amount:,.2f} to reserved_amount (draft reservation)...")

                # Update reserved_amount for draft - use absolute amount
                # IMPORTANT: Drafts reserve budget, not allocate it!
                budget_allocation.reserved += absolute_amount

                # Capture AFTER state
                budget_state_after = {
                    'allocated': budget_allocation.allocated_amount,
                    'reserved': budget_allocation.reserved,
                    'available': budget_allocation.available_budget
                }

                logger.info(f"  📊 AFTER:")
                logger.info(f"     Allocated: ₹{budget_state_after['allocated']:,.2f}")
                logger.info(f"     Reserved:  ₹{budget_state_after['reserved']:,.2f}")
                logger.info(f"     Available: ₹{budget_state_after['available']:,.2f}")
                logger.info(f"  ✅ budget_allocations updated successfully!")
            else:
                logger.warning("  ⚠️ No budget_allocation found!")
                logger.warning(f"     This means cross-util tracking won't work.")
                logger.warning(f"     Filters used: account_id={account_id}, workspace_id={workspace_id},")
                logger.warning(f"                  department_id={department_id}, fiscal_year={fiscal_year_int},")
                logger.warning(f"                  aop_project_id={aop_project_id}")
                logger.warning(f"     Check if budget_allocation was created during AOP upload.")

            # ========== UPDATE 2: aop_project_years table ==========
            logger.info("")
            logger.info("🔍 UPDATE 2/2: Searching aop_project_years table...")

            if aop_project_id and category == 'budgeted':
                logger.info(f"  Project ID: {aop_project_id}")
                logger.info(f"  Fiscal Year: {fiscal_year_int}")

                # Use repository instead of direct query (clean architecture)
                project_year = await self._aop_year_repo.find_by_project_and_year(
                    project_id=aop_project_id,
                    fiscal_year=fiscal_year_int
                )

                if project_year:
                    logger.info(f"  ✅ Found aop_project_year record!")
                    logger.info(f"  📊 BEFORE:")
                    logger.info(f"     Planned:   ₹{project_year.planned:,.2f}")
                    logger.info(f"     Allocated: ₹{project_year.allocated_amount:,.2f}")
                    logger.info(f"     Reserved:  ₹{project_year.reserved_amount:,.2f}")
                    logger.info(f"     Actuals:   ₹{project_year.actuals_till_date:,.2f}")
                    logger.info(f"     Available: ₹{project_year.available_amount:,.2f}")
                    logger.info(f"  🔄 Adding ₹{absolute_amount:,.2f} to reserved_amount (draft reservation)...")

                    # Update reserved_amount for draft - use absolute amount
                    # IMPORTANT: Drafts reserve budget, not allocate it!
                    project_year.reserved_amount += absolute_amount

                    logger.info(f"  📊 AFTER:")
                    logger.info(f"     Planned:   ₹{project_year.planned:,.2f}")
                    logger.info(f"     Allocated: ₹{project_year.allocated_amount:,.2f}")
                    logger.info(f"     Reserved:  ₹{project_year.reserved_amount:,.2f}")
                    logger.info(f"     Actuals:   ₹{project_year.actuals_till_date:,.2f}")
                    logger.info(f"     Available: ₹{project_year.available_amount:,.2f}")
                    logger.info(f"  ✅ aop_project_years updated successfully!")
                else:
                    logger.warning("  ⚠️ No aop_project_year found!")
                    logger.warning(f"     Project budget display won't update.")
                    logger.warning(f"     Check if AOP was uploaded for this project/year.")
            else:
                if not aop_project_id:
                    logger.info("  ⏭️ Skipped: No AOP project linked (unbudgeted proposal)")
                elif category != 'budgeted':
                    logger.info(f"  ⏭️ Skipped: Category is '{category}' (not budgeted)")

            logger.info("="*80)

        except Exception as e:
            # Log the error but don't raise it
            logger.error(
                f"❌ Budget allocation update failed for proposal: {str(e)}",
                exc_info=True
            )
            # Don't re-raise the exception - let proposal creation continue
            # This is intentional - we want the proposal to succeed even if budget update fails

    async def _update_budget_on_proposal_update(
        self,
        session: AsyncSession,
        proposal: CapExProposal,
        old_amount: Decimal,
        new_amount: Decimal
    ) -> None:
        """
        Update budget reservation when proposal amount changes.

        Only for draft/returned proposals that can still be edited.
        Adjusts the reserved_amount by the difference (NOT allocated_amount).

        IMPORTANT: Editable proposals reserve budget, not allocate it!
        """
        logger.info("="*80)
        logger.info("💰 UPDATING BUDGET RESERVATION ON PROPOSAL AMOUNT CHANGE")
        logger.info("="*80)
        logger.info(f"  Proposal ID: {proposal.id}")
        logger.info(f"  Proposal No: {proposal.proposal_no}")
        logger.info(f"  Status: {proposal.status}")
        logger.info(f"  Old Amount: ₹{old_amount:,.2f} {proposal.currency}")
        logger.info(f"  New Amount: ₹{new_amount:,.2f} {proposal.currency}")

        if proposal.status not in ['draft', 'returned']:
            logger.info(f"  ⏭️ SKIPPED: Status is '{proposal.status}' (not draft/returned)")
            logger.info("     Budget adjustments only for editable proposals")
            logger.info("="*80)
            return  # Don't adjust budget for submitted/approved proposals

        # Convert to absolute rupees for budget tables
        old_amount_abs = self._convert_to_absolute_rupees(old_amount, proposal.currency)
        new_amount_abs = self._convert_to_absolute_rupees(new_amount, proposal.currency)
        amount_diff = new_amount_abs - old_amount_abs

        logger.info(f"  Difference (proposal): ₹{new_amount - old_amount:,.2f} {proposal.currency}")
        logger.info(f"  Difference (absolute): ₹{amount_diff:,.2f}")

        if amount_diff == 0:
            logger.info("  ⏭️ SKIPPED: Amount unchanged")
            logger.info("="*80)
            return  # No change

        if amount_diff > 0:
            logger.info(f"  📈 INCREASE: Adding ₹{amount_diff:,.2f} to reserved budget")
        else:
            logger.info(f"  📉 DECREASE: Removing ₹{abs(amount_diff):,.2f} from reserved budget")

        logger.info(f"  Category: {proposal.category}")
        logger.info(f"  AOP Project ID: {proposal.aop_project_id}")
        logger.info(f"  Department ID: {proposal.department_id}")
        logger.info("-"*80)

        try:
            fiscal_year_int = proposal.fiscal_year if isinstance(proposal.fiscal_year, int) else int(proposal.fiscal_year)
            logger.info(f"📅 Fiscal Year: {fiscal_year_int}")

            # Update budget_allocations table
            logger.info("")
            logger.info("🔍 UPDATE 1/2: Searching budget_allocations table...")

            if proposal.department_id:
                filter_kwargs = {
                    'account_id': proposal.account_id,
                    'workspace_id': proposal.workspace_id,
                    'department_id': proposal.department_id,
                    'fiscal_year': fiscal_year_int,
                    'aop_project_id': proposal.aop_project_id,
                    'is_active': True
                }
                logger.info(f"  Searching with filters: {filter_kwargs}")

                budget_allocation = await self._budget_repo.find_one(**filter_kwargs)

                if budget_allocation:
                    logger.info(f"  ✅ Found budget_allocation: {budget_allocation.id}")
                    logger.info(f"  📊 BEFORE:")
                    logger.info(f"     Allocated: ₹{budget_allocation.allocated_amount:,.2f}")
                    logger.info(f"     Reserved:  ₹{budget_allocation.reserved:,.2f}")
                    logger.info(f"     Available: ₹{budget_allocation.available_budget:,.2f}")
                    logger.info(f"  🔄 Adjusting reserved by: ₹{amount_diff:,.2f}")

                    # Update reserved_amount for draft/returned proposals
                    # IMPORTANT: Editable proposals reserve budget, not allocate it!
                    budget_allocation.reserved += amount_diff

                    logger.info(f"  📊 AFTER:")
                    logger.info(f"     Allocated: ₹{budget_allocation.allocated_amount:,.2f}")
                    logger.info(f"     Reserved:  ₹{budget_allocation.reserved:,.2f}")
                    logger.info(f"     Available: ₹{budget_allocation.available_budget:,.2f}")
                    logger.info(f"  ✅ budget_allocations updated successfully!")
                else:
                    logger.warning("  ⚠️ No budget_allocation found!")
                    logger.warning("     Budget won't be tracked for cross-utilization")
                    logger.warning("     Check if budget_allocation exists in database")
            else:
                logger.warning("  ⚠️ No department_id on proposal - skipping budget_allocations update")

            # Update aop_project_years table
            logger.info("")
            logger.info("🔍 UPDATE 2/2: Searching aop_project_years table...")

            if proposal.aop_project_id and proposal.category == 'budgeted':
                logger.info(f"  Project ID: {proposal.aop_project_id}")
                logger.info(f"  Fiscal Year: {fiscal_year_int}")

                project_year = await self._aop_year_repo.find_by_project_and_year(
                    project_id=proposal.aop_project_id,
                    fiscal_year=fiscal_year_int
                )

                if project_year:
                    logger.info(f"  ✅ Found aop_project_year record!")
                    logger.info(f"  📊 BEFORE:")
                    logger.info(f"     Planned:   ₹{project_year.planned:,.2f}")
                    logger.info(f"     Allocated: ₹{project_year.allocated_amount:,.2f}")
                    logger.info(f"     Reserved:  ₹{project_year.reserved_amount:,.2f}")
                    logger.info(f"     Actuals:   ₹{project_year.actuals_till_date:,.2f}")
                    logger.info(f"     Available: ₹{project_year.available_amount:,.2f}")
                    logger.info(f"  🔄 Adjusting reserved by: ₹{amount_diff:,.2f}")

                    # Update reserved_amount for draft/returned proposals
                    # IMPORTANT: Editable proposals reserve budget, not allocate it!
                    project_year.reserved_amount += amount_diff

                    logger.info(f"  📊 AFTER:")
                    logger.info(f"     Planned:   ₹{project_year.planned:,.2f}")
                    logger.info(f"     Allocated: ₹{project_year.allocated_amount:,.2f}")
                    logger.info(f"     Reserved:  ₹{project_year.reserved_amount:,.2f}")
                    logger.info(f"     Actuals:   ₹{project_year.actuals_till_date:,.2f}")
                    logger.info(f"     Available: ₹{project_year.available_amount:,.2f}")
                    logger.info(f"  ✅ aop_project_years updated successfully!")
                else:
                    logger.warning("  ⚠️ No aop_project_year found!")
                    logger.warning("     Project budget display won't update")
            else:
                if not proposal.aop_project_id:
                    logger.info("  ⏭️ Skipped: No AOP project linked (unbudgeted)")
                else:
                    logger.info(f"  ⏭️ Skipped: Category is '{proposal.category}' (not budgeted)")

            logger.info("="*80)
            logger.info("✅ Budget update completed successfully")
            logger.info("="*80)

        except Exception as e:
            logger.error("="*80)
            logger.error("❌ BUDGET UPDATE FAILED")
            logger.error("="*80)
            logger.error(f"Error: {str(e)}", exc_info=True)
            logger.error("="*80)

    async def _release_budget_on_proposal_deletion(
        self,
        session: AsyncSession,
        proposal: CapExProposal
    ) -> None:
        """
        Release budget reservation when proposal is deleted/cancelled.

        IMPORTANT: Releases from reserved_amount for both drafts and submitted proposals!
        - Draft: reserved_amount decreases (budget was never allocated)
        - Submitted/Pending: reserved_amount decreases (budget was never allocated)
        - Approved: Should NOT delete (use different flow to decrease allocated_amount)
        """
        logger.info("="*80)
        logger.info("💸 RELEASING BUDGET ON PROPOSAL DELETION")
        logger.info("="*80)
        logger.info(f"  Proposal ID: {proposal.id}")
        logger.info(f"  Proposal No: {proposal.proposal_no}")
        logger.info(f"  Amount (proposal): ₹{proposal.amount:,.2f} {proposal.currency}")
        logger.info(f"  Status: {proposal.status}")
        logger.info(f"  Category: {proposal.category}")
        logger.info("-"*80)

        try:
            fiscal_year_int = proposal.fiscal_year if isinstance(proposal.fiscal_year, int) else int(proposal.fiscal_year)

            # Convert to absolute rupees for budget tables
            amount = self._convert_to_absolute_rupees(proposal.amount, proposal.currency)
            logger.info(f"  Amount (absolute): ₹{amount:,.2f}")

            # Determine which bucket to release from
            # IMPORTANT: Both drafts and pending proposals use reserved_amount!
            if proposal.status in ['draft', 'pending_approval', 'submitted']:
                field_to_release = 'reserved_amount'
                logger.info(f"  📌 Release from: reserved_amount ({proposal.status} proposal)")
            else:
                logger.info(f"  ⏭️ Proposal in '{proposal.status}' status - no budget to release")
                logger.info(f"     Only draft/pending proposals can be deleted")
                logger.info("="*80)
                return

            logger.info(f"  💰 Amount to release: ₹{amount:,.2f}")
            logger.info("")

            # Update budget_allocations table
            logger.info("🔍 RELEASE 1/2: Updating budget_allocations table...")

            if proposal.department_id:
                budget_allocation = await self._budget_repo.find_one(
                    account_id=proposal.account_id,
                    workspace_id=proposal.workspace_id,
                    department_id=proposal.department_id,
                    fiscal_year=fiscal_year_int,
                    aop_project_id=proposal.aop_project_id,
                    is_active=True
                )

                if budget_allocation:
                    logger.info(f"  ✅ Found budget_allocation: {budget_allocation.id}")

                    if field_to_release == 'allocated_amount':
                        # Defensive: Don't go negative
                        current_allocated = budget_allocation.allocated_amount or Decimal('0')
                        logger.info(f"  📊 Current allocated: ₹{current_allocated:,.2f}")
                        logger.info(f"  🔄 Trying to release: ₹{amount:,.2f}")

                        if current_allocated >= amount:
                            budget_allocation.allocated_amount -= amount
                            logger.info(f"  ✅ Released ₹{amount:,.2f} from allocated_amount")
                            logger.info(f"     New allocated: ₹{budget_allocation.allocated_amount:,.2f}")
                            logger.info(f"     New available: ₹{budget_allocation.available_budget:,.2f}")
                        elif current_allocated > 0:
                            logger.warning(f"  ⚠️ PARTIAL RELEASE: Only ₹{current_allocated:,.2f} available (need ₹{amount:,.2f})")
                            logger.warning(f"     Releasing all ₹{current_allocated:,.2f} instead")
                            budget_allocation.allocated_amount = Decimal('0')
                        else:
                            logger.warning(f"  ⚠️ NO BUDGET TO RELEASE")
                            logger.warning(f"     allocated_amount is already ₹0.00")
                            logger.warning(f"     Proposal likely created before budget tracking was enabled")
                    else:
                        # Same logic for reserved
                        current_reserved = budget_allocation.reserved or Decimal('0')
                        logger.info(f"  📊 Current reserved: ₹{current_reserved:,.2f}")
                        logger.info(f"  🔄 Trying to release: ₹{amount:,.2f}")

                        if current_reserved >= amount:
                            budget_allocation.reserved -= amount
                            logger.info(f"  ✅ Released ₹{amount:,.2f} from reserved")
                            logger.info(f"     New reserved: ₹{budget_allocation.reserved:,.2f}")
                            logger.info(f"     New available: ₹{budget_allocation.available_budget:,.2f}")
                        elif current_reserved > 0:
                            logger.warning(f"  ⚠️ PARTIAL RELEASE: Only ₹{current_reserved:,.2f} reserved (need ₹{amount:,.2f})")
                            logger.warning(f"     Releasing all ₹{current_reserved:,.2f} instead")
                            budget_allocation.reserved = Decimal('0')
                        else:
                            logger.warning(f"  ⚠️ NO BUDGET TO RELEASE")
                            logger.warning(f"     reserved is already ₹0.00")
                else:
                    logger.warning("  ⚠️ No budget_allocation found!")

            # Update aop_project_years table
            logger.info("")
            logger.info("🔍 RELEASE 2/2: Updating aop_project_years table...")

            if proposal.aop_project_id and proposal.category == 'budgeted':
                logger.info(f"  Project ID: {proposal.aop_project_id}")
                logger.info(f"  Fiscal Year: {fiscal_year_int}")

                project_year = await self._aop_year_repo.find_by_project_and_year(
                    project_id=proposal.aop_project_id,
                    fiscal_year=fiscal_year_int
                )

                if project_year:
                    logger.info(f"  ✅ Found aop_project_year record!")

                    if field_to_release == 'allocated_amount':
                        # Defensive: Don't go negative
                        current_allocated = project_year.allocated_amount or Decimal('0')
                        logger.info(f"  📊 Current allocated: ₹{current_allocated:,.2f}")
                        logger.info(f"  🔄 Trying to release: ₹{amount:,.2f}")

                        if current_allocated >= amount:
                            project_year.allocated_amount -= amount
                            logger.info(f"  ✅ Released ₹{amount:,.2f} from allocated_amount")
                            logger.info(f"     New allocated: ₹{project_year.allocated_amount:,.2f}")
                            logger.info(f"     New available: ₹{project_year.available_amount:,.2f}")
                        elif current_allocated > 0:
                            # Release only what's available
                            logger.warning(
                                f"⚠️ Partial release: trying to release {amount} but only {current_allocated} allocated. "
                                f"Releasing {current_allocated} instead."
                            )
                            project_year.allocated_amount = Decimal('0')
                        else:
                            logger.warning(
                                f"⚠️ No budget to release: allocated_amount is already 0. "
                                f"Proposal may have been created before budget tracking was implemented."
                            )
                    else:
                        # Same logic for reserved_amount
                        current_reserved = project_year.reserved_amount or Decimal('0')
                        logger.info(f"  📊 Current reserved: ₹{current_reserved:,.2f}")
                        logger.info(f"  🔄 Trying to release: ₹{amount:,.2f}")

                        if current_reserved >= amount:
                            project_year.reserved_amount -= amount
                            logger.info(f"  ✅ Released ₹{amount:,.2f} from reserved_amount")
                            logger.info(f"     New reserved: ₹{project_year.reserved_amount:,.2f}")
                            logger.info(f"     New available: ₹{project_year.available_amount:,.2f}")
                        elif current_reserved > 0:
                            logger.warning(f"  ⚠️ PARTIAL RELEASE: Only ₹{current_reserved:,.2f} reserved (need ₹{amount:,.2f})")
                            logger.warning(f"     Releasing all ₹{current_reserved:,.2f} instead")
                            project_year.reserved_amount = Decimal('0')
                        else:
                            logger.warning(f"  ⚠️ NO BUDGET TO RELEASE")
                            logger.warning(f"     reserved_amount is already ₹0.00")
                else:
                    logger.warning("  ⚠️ No aop_project_year found!")
            else:
                if not proposal.aop_project_id:
                    logger.info("  ⏭️ Skipped: No AOP project linked")
                else:
                    logger.info(f"  ⏭️ Skipped: Category is '{proposal.category}' (not budgeted)")

            logger.info("="*80)
            logger.info("✅ Budget release completed successfully")
            logger.info("="*80)

        except Exception as e:
            logger.error("="*80)
            logger.error(f"❌ BUDGET RELEASE FAILED")
            logger.error("="*80)
            logger.error(f"Error: {str(e)}", exc_info=True)
            logger.error("="*80)
    # If needed in future, should be implemented in CapExBudgetService

    # ========================================
    # Validation Methods
    # ========================================

    @with_error_context(
        operation="validate_proposal_amount",
        capture_input=True,
        capture_performance=True
    )
    async def _validate_proposal_amount(
        self,
        amount: Decimal,
        category: str,
        aop_project_id: Optional[UUID] = None,
        user_id: Optional[UUID] = None
    ) -> None:
        """
        Validate proposal amount against business rules with comprehensive logging.

        Args:
            amount: Proposal amount
            category: Proposal category (budgeted/unbudgeted)
            aop_project_id: Optional AOP project for budgeted proposals
            user_id: User performing the validation (for logging)

        Raises:
            ValidationException: If amount validation fails
        """
        # Log validation attempt
        self.logger.debug(
            f"Validating proposal amount: {amount} for category {category}",
            extra={
                'amount': float(amount),
                'category': category,
                'aop_project_id': str(aop_project_id) if aop_project_id else None,
                'user_id': str(user_id) if user_id else None
            }
        )

        # Basic amount validation
        if amount < MIN_PROPOSAL_AMOUNT:
            self.logger.warning(
                f"Amount validation failed: {amount} < {MIN_PROPOSAL_AMOUNT}",
                extra={
                    'field': 'amount',
                    'value': float(amount),
                    'rule': f'minimum_amount_{MIN_PROPOSAL_AMOUNT}',
                    'entity_type': 'CapExProposal'
                }
            )
            raise ValidationException(f"Amount must be at least {MIN_PROPOSAL_AMOUNT}", field='amount')

        if amount > MAX_PROPOSAL_AMOUNT:
            self.logger.warning(
                f"Amount validation failed: {amount} > {MAX_PROPOSAL_AMOUNT}",
                extra={
                    'field': 'amount',
                    'value': float(amount),
                    'rule': f'maximum_amount_{MAX_PROPOSAL_AMOUNT}',
                    'entity_type': 'CapExProposal'
                }
            )
            raise ValidationException(f"Amount exceeds maximum of {MAX_PROPOSAL_AMOUNT}", field='amount')

        # For budgeted proposals, check against AOP budget if available
        if category == "budgeted" and aop_project_id:
            try:
                # Get AOPProjectYear (has reserved_amount and allocated_amount tracking)
                # Note: fiscal_year should be passed, but for now we can get current year
                # TODO: Pass fiscal_year parameter to this method
                from core_platform.repositories.finance.capex.aop import AOPProjectYearRepository
                aop_year_repo = AOPProjectYearRepository(self.session)

                # Try to find the year (assumes current fiscal year for now)
                # In production, fiscal_year should be passed as parameter
                aop_years = await aop_year_repo.get_by_project_id(aop_project_id)

                if aop_years:
                    # Use the first year (or match by fiscal_year when available)
                    aop_year = aop_years[0]

                    # Use available_amount property (accounts for reserved + allocated + actuals)
                    available_budget = aop_year.available_amount

                    if amount > available_budget:
                        self.logger.warning(
                            f"Business rule violation: Amount {amount} exceeds available budget {available_budget}",
                            extra={
                                'rule': "aop_budget_limit",
                                'entity_type': "CapExProposal",
                                'requested_amount': float(amount),
                                'available_budget': float(available_budget),
                                'aop_project_id': str(aop_project_id),
                                'planned': float(aop_year.planned or 0),
                                'allocated': float(aop_year.allocated_amount or 0),
                                'reserved': float(aop_year.reserved_amount or 0),
                                'actuals': float(aop_year.actuals_till_date or 0)
                            }
                        )
                        raise ValidationException(
                            f"Amount ₹{amount} exceeds available budget ₹{available_budget}. "
                            f"(Planned: ₹{aop_year.planned}, Reserved: ₹{aop_year.reserved_amount}, "
                            f"Allocated: ₹{aop_year.allocated_amount}, Actuals: ₹{aop_year.actuals_till_date})",
                            field='amount'
                        )

                    # Log successful budget validation
                    self.logger.info(
                        f"✅ AOP budget validation passed: {amount} <= {available_budget}",
                        extra={
                            'aop_project_id': str(aop_project_id),
                            'fiscal_year': aop_year.fiscal_year,
                            'requested_amount': float(amount),
                            'available_budget': float(available_budget),
                            'breakdown': {
                                'planned': float(aop_year.planned or 0),
                                'allocated': float(aop_year.allocated_amount or 0),
                                'reserved': float(aop_year.reserved_amount or 0),
                                'actuals': float(aop_year.actuals_till_date or 0)
                            }
                        }
                    )

            except Exception as e:
                # Log AOP validation error but don't fail the entire validation
                self.logger.error(
                    f"Failed to validate against AOP budget: {str(e)}",
                    extra={
                        'aop_project_id': str(aop_project_id),
                        'error_type': type(e).__name__
                    }
                )
                # Continue without AOP validation for now

        # Log successful validation
        self.logger.debug(
            f"Proposal amount validation successful: {amount}",
            extra={
                'amount': float(amount),
                'category': category,
                'validation_passed': True
            }
        )

    async def _validate_required_fields(
        self,
        data: Dict[str, Any],
        for_submission: bool = False
    ) -> None:
        """
        Validate required fields for proposal.

        Args:
            data: Proposal data
            for_submission: If True, validates for submission requirements

        Raises:
            ValidationException: If required fields are missing
        """
        # Basic required fields
        required = ['name', 'amount']

        if for_submission:
            # Additional fields required for submission
            required.extend(['description', 'justification', 'category', 'priority'])

        missing_fields = [field for field in required if not data.get(field)]

        if missing_fields:
            raise ValidationException(
                f"Missing required fields: {', '.join(missing_fields)}"
            )

    def _convert_currency_if_needed(self, amount: Decimal, currency: Optional[str] = None) -> tuple[Decimal, str]:
        """
        Convert currency based on business rules:
        - If amount > 100 in Lacs, convert to Crores (amount/100, currency='CR')

        Args:
            amount: Original amount
            currency: Original currency (defaults to 'Lacs')

        Returns:
            Tuple of (converted_amount, final_currency)
        """
        # Default to 'Lacs' if no currency specified
        if currency is None or currency == '':
            currency = 'Lacs'

        logger.info(f"Currency conversion check: {amount} {currency}")

        # Apply conversion rule: if amount > 100 Lacs, convert to Crores
        if currency == 'Lacs' and amount > 100:
            converted_amount = amount / 100
            final_currency = 'CR'

            logger.info(f"Currency converted: {amount} Lacs → {converted_amount} CR")

            return converted_amount, final_currency
        else:
            logger.info(f"No currency conversion applied: {amount} {currency}")
            return amount, currency

    @log_timing("create_proposal_clean")
    async def create_proposal_data(self, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """
        Create a new CapEx proposal using clean architecture patterns.

        Args:
            data: Validated proposal data from router/contract

        Returns:
            ServiceResult with created proposal data
        """
        logger.info(
            "Creating new CapEx proposal",
            extra={
                'proposal_name': data.get('name'),
                'workspace_id': str(data.get('workspace_id')),
                'category': data.get('category'),
                'amount': data.get('amount')
            }
        )

        try:
            # Validate required fields
            await self._validate_required_fields(data)

            # Workspace ID is optional - account-level if None
            # No validation needed

            # Validate amount
            await self._validate_proposal_amount(
                amount=Decimal(str(data['amount'])),
                category=data.get('category', 'unbudgeted'),
                aop_project_id=data.get('aop_project_id')
            )

            # Store amount as-is (in Lacs)
            amount = Decimal(str(data['amount']))
            currency = data.get('currency', 'Lacs')

            # Call existing create_proposal method
            result = await self.create_proposal(
                session=self.session,
                name=data['name'],
                description=data.get('description', ''),
                requested_amount=amount,
                currency=currency,
                category=data.get('category', 'unbudgeted'),
                priority=data.get('priority', 'medium'),
                justification=data.get('justification', ''),
                workspace_id=data['workspace_id'],
                created_by=data['created_by'],
                account_id=data['account_id'],  # Required - always need account context
                aop_project_id=data.get('aop_project_id'),
                department_id=data.get('department_id'),
                department_name=data.get('department_name'),
                **{k: v for k, v in data.items() if k not in [
                    'name', 'description', 'amount', 'currency', 'category', 'priority',
                    'justification', 'workspace_id', 'created_by', 'account_id',
                    'aop_project_id', 'department_id', 'department_name'
                ]}
            )

            # Check if creation was successful
            if not result.success:
                return result

            # Get the created proposal from result
            proposal = result.data

            # Create audit trail for proposal creation (non-blocking)
            try:
                await self._create_proposal_creation_audit_trail(
                    proposal=proposal,
                    created_by=data['created_by']
                )
            except Exception as e:
                # ✅ Audit trail failure should NOT block proposal creation
                logger.warning(
                    f"Budget movement audit trail failed (proposal still created): {e}",
                    exc_info=True
                )

            logger.info(
                f"═══════════════════════════════════════════════════════════\n"
                f"📝 PROPOSAL CREATED\n"
                f"═══════════════════════════════════════════════════════════\n"
                f"Proposal ID: {proposal.id}\n"
                f"Proposal No: {proposal.proposal_no}\n"
                f"Name: {proposal.name}\n"
                f"Amount: ₹{proposal.amount:,.2f}\n"
                f"Category: {proposal.category}\n"
                f"Department: {proposal.department_id}\n"
                f"Cross-Util Type: {proposal.cross_util_type or 'None'}\n"
                f"Created By: {data['created_by']}\n"
                f"═══════════════════════════════════════════════════════════"
            )

            # Prepare response data
            result_data = {
                "proposal": {
                    "id": str(proposal.id),
                    "proposal_no": proposal.proposal_no,
                    "name": proposal.name,
                    "description": proposal.description,
                    "amount": float(proposal.amount),
                    "currency": proposal.currency,
                    "category": proposal.category,
                    "priority": proposal.priority,
                    "status": proposal.status,
                    "department_id": str(proposal.department_id) if proposal.department_id else None,
                    "aop_project_id": str(proposal.aop_project_id) if proposal.aop_project_id else None,
                    "workspace_id": str(proposal.workspace_id),
                    "created_at": proposal.created_at.isoformat() if proposal.created_at else None,
                    "created_by": str(proposal.created_by)
                }
            }

            return ServiceResult.success_result(
                message="Proposal created successfully",
                data=result_data,
                metadata={
                    "proposal_no": proposal.proposal_no,
                    "status": proposal.status
                }
            )

        except ValidationException as e:
            logger.warning(f"Validation error creating proposal: {e}")
            return ServiceResult.error_result(
                message=str(e),
                errors=[str(e)],
                metadata={"validation_error": True}
            )

        except Exception as e:
            logger.error(f"Error creating proposal: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to create proposal",
                errors=["SYSTEM_ERROR"],
                metadata={"error_type": type(e).__name__}
            )

    async def resolve_department_id(
        self,
        session: AsyncSession,
        account_id: UUID,
        user_id: UUID,
        department_id: Optional[UUID] = None,
        department_name: Optional[str] = None,
        category: str = "unbudgeted",
        aop_project_id: Optional[UUID] = None
    ) -> Optional[UUID]:
        """
        Smart department resolution with fallback strategies:

        1. If department_id provided -> use it
        2. If department_name provided -> find or create department
        3. If budgeted with AOP -> use AOP's department
        4. If user manages department(s) -> use first one
        5. Create "General" department as fallback
        6. Allow None for maximum flexibility
        """
        self.logger.info(f"Resolving department for user {user_id}: dept_id={department_id}, dept_name='{department_name}', category={category}")

        # Strategy 1: Direct department_id provided
        if department_id:
            self.logger.info(f"Using provided department_id: {department_id}")
            return department_id

        # Strategy 2: Department name provided - find or create
        if department_name and department_name.strip():
            dept_service = DepartmentService(session)
            try:
                department = await dept_service.get_or_create_by_name(
                    account_id=account_id,
                    department_name=department_name.strip(),
                    user_id=user_id
                )
                self.logger.info(f"Resolved department by name '{department_name}': {department.id}")
                return department.id
            except Exception as e:
                self.logger.warning(f"Failed to resolve department by name '{department_name}': {e}")

        # Strategy 3: Budgeted proposal - inherit from AOP project
        if category == "budgeted" and aop_project_id:
            try:
                # Use AOP repository to get department (clean architecture)
                aop_project = await self._aop_repo.get_by_id(aop_project_id)
                if aop_project and aop_project.department_id:
                    self.logger.info(f"Using department from AOP project {aop_project_id}: {aop_project.department_id}")
                    return aop_project.department_id
            except Exception as e:
                self.logger.warning(f"Failed to get department from AOP project {aop_project_id}: {e}")

        # Strategy 4: Check if user manages any departments
        try:
            dept_repo = DepartmentRepository(session)
            # Find departments managed by user
            managed_depts = await dept_repo.find_many(
                filters={
                    'account_id': account_id,
                    'manager_id': user_id,
                    'is_active': True
                }
            )
            if managed_depts:
                managed_dept_id = managed_depts[0].id
                self.logger.info(f"Using user's managed department: {managed_dept_id}")
                return managed_dept_id
        except Exception as e:
            self.logger.warning(f"Failed to find user's managed departments: {e}")

        # Strategy 5: Create/use "General" department as fallback
        try:
            dept_service = DepartmentService(session)
            general_dept = await dept_service.get_or_create_by_name(
                account_id=account_id,
                department_name="General",
                user_id=user_id
            )
            self.logger.info(f"Using General department as fallback: {general_dept.id}")
            return general_dept.id
        except Exception as e:
            self.logger.error(f"Failed to create General department fallback: {e}")

        # Strategy 6: Allow None (most flexible - let business logic decide)
        self.logger.info("No department resolved, allowing None for maximum flexibility")
        return None

    @audit_event(
        event_type="proposal.created",
        entity_type="proposal",
        extract_entity_id=lambda result: result.data.id if result.data else None,
        extract_account_id=lambda args, kwargs, result: (
            result.data.account_id
            if hasattr(result, 'data') and result.data and hasattr(result.data, 'account_id')
            else None
        ),
        extract_payload=lambda args, kwargs, result: {
            "name": result.data.name,
            "amount": str(result.data.amount),
            "currency": result.data.currency,
            "category": result.data.category,
            "priority": result.data.priority,
            "status": result.data.status,
            "proposal_no": result.data.proposal_no,
            "workspace_id": str(result.data.workspace_id) if result.data.workspace_id else None,
            "department_id": str(result.data.department_id) if result.data.department_id else None,
            "aop_project_id": str(result.data.aop_project_id) if result.data.aop_project_id else None
        } if result.data else {},
        extract_actor_id=lambda args, kwargs: kwargs.get("created_by")
    )
    @transactional()
    async def create_proposal(
        self,
        session: AsyncSession,
        name: str,  # Entity field is 'name' not 'title'
        description: str,
        requested_amount: Decimal,
        category: str,
        priority: str,
        justification: str,
        workspace_id: Optional[UUID],  # Optional - account-level if None
        created_by: UUID,
        account_id: UUID,  # Required - always need account context
        aop_project_id: Optional[UUID] = None,
        department_id: Optional[UUID] = None,
        department_name: Optional[str] = None,
        currency: Optional[str] = None,
        **additional_data
    ) -> ServiceResult[CapExProposal]:
        """Create a new CapEx proposal with comprehensive logging and error handling."""

        # Generate proposal number if not provided
        proposal_no = additional_data.get('proposal_no')
        if not proposal_no:
            # Generate department-based proposal number: DEPT-YYYY-XXX
            proposal_no = await self._generate_proposal_number(
                department_id=department_id,
                fiscal_year=additional_data.get('fiscal_year')
            )

            self.logger.debug(
                f"Generated proposal number: {proposal_no}",
                extra={
                    'generated_proposal_no': proposal_no,
                    'department_id': str(department_id),
                    'workspace_id': str(workspace_id),
                    'created_by': str(created_by)
                }
            )

        # Store amount as-is (in Lacs)
        if currency is None:
            currency = 'Lacs'  # Default currency

        # Filter out fields that don't exist in the entity or are passed explicitly
        invalid_fields = {
            'alternatives_considered', 'risk_assessment', 'expected_completion_date'
        }
        explicit_fields = {
            'name', 'description', 'amount', 'category', 'priority', 'justification',
            'account_id', 'workspace_id', 'aop_project_id', 'department_id',
            'status', 'proposal_no', 'fiscal_year', 'created_by'
        }
        filtered_additional = {k: v for k, v in additional_data.items()
                             if k not in invalid_fields and k not in explicit_fields}

        # account_id is now passed as a parameter (required)
        # workspace_id is optional (None for account-level operations)

        # Smart department resolution with logging
        self.logger.debug(
            "Resolving department for proposal",
            extra={
                'provided_department_id': str(department_id) if department_id else None,
                'provided_department_name': department_name,
                'category': category,
                'aop_project_id': str(aop_project_id) if aop_project_id else None
            }
        )

        resolved_department_id = await self.resolve_department_id(
            session=session,
            account_id=account_id,
            user_id=created_by,
            department_id=department_id,
            department_name=department_name,
            category=category,
            aop_project_id=aop_project_id
        )

        if resolved_department_id != department_id:
            self.logger.info(
                f"Department resolution: {department_id} -> {resolved_department_id}",
                extra={
                    'original_department_id': str(department_id) if department_id else None,
                    'resolved_department_id': str(resolved_department_id) if resolved_department_id else None,
                    'resolution_method': 'smart_resolution'
                }
            )

        proposal = CapExProposal(
            name=name,  # Correct field name
            description=description,
            amount=requested_amount,  # Entity field is 'amount'
            currency=currency,  # Add currency field
            category=category,
            priority=priority,
            justification=justification,
            account_id=account_id,  # Add account_id
            workspace_id=workspace_id,
            aop_project_id=aop_project_id,
            department_id=resolved_department_id,  # Use smart-resolved department_id
            status="draft",
            proposal_no=proposal_no,
            fiscal_year=datetime.now().year,  # Current year for MVP
            created_by=created_by,
            **filtered_additional
        )

        session.add(proposal)
        # FastAPI will commit at end of request - no manual flush needed

        # Reserve budget for draft - increase reserved_amount
        await self._reserve_budget_on_proposal_creation(
            session=session,
            account_id=account_id,
            workspace_id=workspace_id,
            department_id=resolved_department_id,
            amount=requested_amount,
            currency=currency,  # Pass currency for conversion
            fiscal_year=str(datetime.now().year),
            category=category,
            aop_project_id=aop_project_id
        )

        return ServiceResult.success_result(
            message="Proposal created successfully",
            data=proposal
        )

    async def get_proposal(
        self,
        proposal_id: UUID,
        workspace_id: Optional[UUID] = None,
        session: Optional[AsyncSession] = None,
        account_id: Optional[UUID] = None
    ) -> Optional[CapExProposal]:
        """
        Get a CapEx proposal by ID using repository pattern.

        This is the internal method for getting proposals (returns entity directly).
        For router/ServiceHandler use, see get_proposal_with_result().

        Args:
            proposal_id: Proposal ID
            workspace_id: Optional workspace filter for security
            session: Optional session override (ignored, for backward compatibility)
            account_id: Optional account filter for security

        Returns:
            CapExProposal entity or None
        """
        # Use repository pattern (clean architecture)
        proposal = await self._proposal_repo.find_by_id(proposal_id, account_id)

        # Apply workspace security filter if provided
        if proposal and workspace_id and proposal.workspace_id != workspace_id:
            return None  # Security check

        return proposal

    async def get_proposal_with_result(
        self,
        proposal_id: UUID,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None
    ) -> ServiceResult[CapExProposal]:
        """
        Get a CapEx proposal by ID - ServiceResult wrapper for router use.

        Returns enriched proposal with user names, department names, etc.

        Args:
            proposal_id: Proposal ID
            workspace_id: Optional workspace filter for security
            account_id: Optional account filter for security

        Returns:
            ServiceResult with enriched CapExProposal entity or error
        """
        proposal = await self.get_proposal(proposal_id, workspace_id, None, account_id)

        if not proposal:
            return ServiceResult.error_result(
                message=f"Proposal {proposal_id} not found",
                errors=["PROPOSAL_NOT_FOUND"]
            )

        # ✅ Enrich the single proposal using the same batch method
        # This ensures consistent enrichment for both get and list operations
        enriched_proposals = await self._enrich_proposals_batch([proposal])
        enriched_proposal = enriched_proposals[0] if enriched_proposals else proposal

        return ServiceResult.success_result(
            message="Proposal retrieved successfully",
            data=enriched_proposal
        )

    # REMOVED: Duplicate update_proposal method (unreachable - overridden by line 1123)

    async def get_proposal_by_workflow_run_id(
        self,
        workflow_run_id: UUID
    ) -> Optional[CapExProposal]:
        """
        Get a proposal by its workflow run ID.

        Args:
            workflow_run_id: Workflow run ID

        Returns:
            CapExProposal entity or None
        """
        # Use repository method for data access
        return await self._proposal_repo.find_by_workflow_run_id(workflow_run_id)

    @log_timing("list_proposals")
    async def list_proposals(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        # Status and category filters
        status: Optional[str] = None,
        category: Optional[str] = None,
        priority: Optional[str] = None,
        created_by: Optional[UUID] = None,
        # Search
        search_term: Optional[str] = None,
        search_fields: Optional[List[str]] = None,
        # Additional filters
        department_id: Optional[UUID] = None,
        amount_min: Optional[float] = None,
        amount_max: Optional[float] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        # Sorting
        sort_by: str = "created_at",
        sort_order: str = "desc",
        # Pagination
        limit: int = 50,
        offset: int = 0
    ) -> ServiceResult[Dict[str, Any]]:
        """
        List/Search CapEx proposals with complete data including workflow progress.

        This is the SINGLE method for both listing and searching proposals.
        Supports filtering, text search, sorting, and pagination.
        """
        # Handle string "None" being passed as workspace_id
        if isinstance(workspace_id, str):
            if workspace_id.lower() == "none":
                workspace_id = None
            else:
                try:
                    workspace_id = UUID(workspace_id)
                except (ValueError, AttributeError):
                    return ServiceResult.error_result(
                        message="Invalid workspace_id format",
                        errors=["workspace_id must be a valid UUID or None"]
                    )

        logger.info(f"list_proposals called with account_id={account_id}, workspace_id={workspace_id}, status={status}, category={category}, priority={priority}, limit={limit}, offset={offset}")
        try:
            # Get proposals using repository (clean architecture)
            logger.info(f"Getting proposals with account_id={account_id}, workspace_id={workspace_id}")
            proposals = await self._proposal_repo.list_by_account(
                account_id=account_id,
                workspace_id=workspace_id,
                status=status,
                category=category,
                priority=priority,
                created_by=created_by,
                department_id=department_id,
                min_budget=Decimal(str(amount_min)) if amount_min is not None else None,
                max_budget=Decimal(str(amount_max)) if amount_max is not None else None,
                from_date=date_from,
                to_date=date_to,
                search_term=search_term,
                search_fields=search_fields,
                sort_by=sort_by,
                sort_order=sort_order,
                limit=limit,
                offset=offset
            )
            logger.info(f"Repository returned {len(proposals)} proposals")

            # Use repository for count query (clean architecture)
            total_count = await self._proposal_repo.count_by_account(
                account_id=account_id,
                status=status,
                category=category
            )

            # Early return if no proposals
            if not proposals:
                return ServiceResult.success_result(
                    message="No proposals found",
                    data={
                        'items': [],
                        'total': total_count,
                        'workspace': None
                    },
                    metadata={
                        "total_count": total_count,
                        "workspace_id": str(workspace_id)
                    }
                )

            # Get workspace info using repository (clean architecture)
            workspace_repo = WorkspaceRepository(self.session)
            workspace = await workspace_repo.get_by_id(workspace_id) if workspace_id else None

            # Use batch enrichment for better performance (includes workflow data fetching)
            # Get workflow runs for all proposals at once for better performance
            proposal_ids = [p.id for p in proposals]
            workflow_runs_map = {}
            workflow_data_map = {}

            if proposal_ids:
                # TODO: Implement batch workflow methods in WorkflowQueryService
                # These methods don't exist and will cause this code to fail:
                # - get_workflow_runs_batch(entity_ids, entity_type)
                # - process_workflow_data_batch(workflow_runs_map)
                # Temporarily commenting out to prevent runtime errors
                pass
                # workflow_service = WorkflowQueryService(self.session)
                # workflow_runs_map = await workflow_service.get_workflow_runs_batch(
                #     entity_ids=proposal_ids,
                #     entity_type='capex_proposal'
                # )
                # if workflow_runs_map:
                #     workflow_data_map = await workflow_service.process_workflow_data_batch(workflow_runs_map)

            # Use batch enrichment for better performance
            logger.info(f"Starting batch enrichment for {len(proposals)} proposals")
            enriched_proposals = await self._enrich_proposals_batch(proposals, workspace)
            logger.info(f"Batch enrichment complete: {len(enriched_proposals)} proposals enriched")

            result_data = {
                'items': enriched_proposals,
                'total': total_count,
                'workspace': workspace
            }

            logger.info(f"Preparing ServiceResult with {len(enriched_proposals)} proposals, total_count={total_count}")

            return ServiceResult.success_result(
                message="Proposals retrieved successfully",
                data=result_data,
                metadata={
                    "total_count": total_count,
                    "workspace_id": str(workspace_id),
                    "page": (offset // limit) + 1 if limit > 0 else 1,
                    "page_size": limit
                }
            )
        except Exception as e:
            logger.error(f"Error listing proposals: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to list proposals",
                errors=["SYSTEM_ERROR"],
                metadata={"error_type": type(e).__name__}
            )

    @transactional()
    @audit_event(
        event_type="proposal.updated",
        entity_type="proposal",
        extract_entity_id=lambda result: result.data.id if result.data else None,
        extract_account_id=lambda args, kwargs, result: (
            result.data.account_id
            if hasattr(result, 'data') and result.data and hasattr(result.data, 'account_id')
            else None
        ),
        extract_payload=lambda args, kwargs, result: {
            "updated_fields": list(kwargs.get("updates", {}).keys()),
            "status": result.data.status,
            "name": result.data.name
        } if result.data else {},
        extract_actor_id=lambda args, kwargs: kwargs.get("updated_by")
    )
    async def update_proposal(
        self,
        session: AsyncSession,
        proposal_id: UUID,
        updated_by: UUID,
        **updates
    ) -> ServiceResult[CapExProposal]:
        """Update a CapEx proposal"""
        logger.info("="*80)
        logger.info(f"[UPDATE_PROPOSAL] Starting update for proposal {proposal_id}")
        logger.info(f"Updated by: {updated_by}")
        logger.info(f"Updates requested: {list(updates.keys())}")
        logger.info("-"*40)

        # Log each update field
        for key, value in updates.items():
            if key == 'workflow_state':
                logger.info(f"  {key}: {value if value else '{}'}")
            else:
                logger.info(f"  {key}: {value}")
        logger.info("-"*40)

        # Use repository to fetch proposal (clean architecture)
        proposal = await self._proposal_repo.find_by_id(proposal_id)

        if not proposal:
            logger.error(f"[ERROR] Proposal {proposal_id} not found in database")
            return ServiceResult.error_result(
                message="Proposal not found",
                errors=["PROPOSAL_NOT_FOUND"]
            )

        logger.info(f"[CURRENT STATE] Found proposal:")
        logger.info(f"  - Status: {proposal.status}")
        logger.info(f"  - is_locked: {proposal.is_locked}")
        logger.info(f"  - locked_at: {proposal.locked_at if hasattr(proposal, 'locked_at') else 'N/A'}")
        logger.info(f"  - locked_by: {proposal.locked_by if hasattr(proposal, 'locked_by') else 'N/A'}")
        logger.info(f"  - lock_reason: {proposal.lock_reason if hasattr(proposal, 'lock_reason') else 'N/A'}")

        # Check if this is a system update (includes is_locked, status, workflow fields)
        system_fields = {'is_locked', 'locked_at', 'locked_by', 'lock_reason',  # Lock fields
                        'status', 'workflow_definition_id', 'workflow_run_id',
                        'workflow_state', 'submitted_by', 'submitted_at', 'approved_by',
                        'approved_at', 'rejection_reason', 'notes_for_approval'}
        is_system_update = any(field in updates for field in system_fields)
        logger.info(f"[VALIDATION] Is system update: {is_system_update}")

        if is_system_update:
            logger.info(f"  System fields being updated: {[f for f in updates.keys() if f in system_fields]}")

        # If proposal is locked and this isn't a system update, reject the change
        if proposal.is_locked and not is_system_update:
            logger.warning(f"[LOCKED] Attempt to update locked proposal {proposal_id}")
            logger.warning(f"  Requested non-system updates: {[k for k in updates.keys() if k not in system_fields]}")
            raise ValueError(f"Proposal is locked and cannot be modified")

        # Only allow non-system updates if proposal is in draft or returned status
        if not is_system_update and proposal.status not in ["draft", "returned"]:
            logger.warning(f"[STATUS CHECK] Cannot update proposal in {proposal.status} status")
            raise ValueError(f"Cannot update proposal in {proposal.status} status")

        # Track amount changes for budget adjustment
        old_amount = proposal.amount if hasattr(proposal, 'amount') else None
        amount_changed = False

        # Update fields
        logger.info("[UPDATING FIELDS]")
        for key, value in updates.items():
            if hasattr(proposal, key) and value is not None:
                old_value = getattr(proposal, key)
                setattr(proposal, key, value)
                new_value = getattr(proposal, key)

                # Track if amount changed
                if key == 'amount' and old_value != new_value:
                    amount_changed = True

                # Log the change
                if key == 'workflow_state':
                    logger.info(f"  {key}: Updated")
                elif old_value != new_value:
                    logger.info(f"  {key}: {old_value} -> {new_value}")
                else:
                    logger.info(f"  {key}: No change ({new_value})")

        proposal.updated_by = updated_by
        logger.info(f"  updated_by: {updated_by}")

        # Update budget allocation if amount changed
        if amount_changed and old_amount is not None:
            await self._update_budget_on_proposal_update(
                session=session,
                proposal=proposal,
                old_amount=old_amount,
                new_amount=proposal.amount
            )

            # Create audit trail for amount change (non-blocking)
            try:
                await self._create_proposal_update_audit_trail(
                    proposal=proposal,
                    old_amount=old_amount,
                    new_amount=proposal.amount,
                    updated_by=updated_by
                )
            except Exception as e:
                logger.warning(f"Audit trail creation failed (update still succeeded): {e}")

        # Log the final state before flush
        logger.info("[FINAL STATE BEFORE FLUSH]")
        logger.info(f"  - Status: {proposal.status}")
        logger.info(f"  - is_locked: {proposal.is_locked}")
        logger.info(f"  - workflow_run_id: {proposal.workflow_run_id}")

        # FastAPI will commit at end of request
        logger.info("[DATABASE] Changes staged for commit...")

        # Verify the changes
        logger.info("[VERIFICATION AFTER FLUSH]")
        logger.info(f"  - Status: {proposal.status}")
        logger.info(f"  - is_locked: {proposal.is_locked}")
        logger.info(f"  - workflow_run_id: {proposal.workflow_run_id}")

        logger.info(f"[SUCCESS] Proposal {proposal_id} updated successfully")
        logger.info("="*80)

        return ServiceResult.success_result(
            message="Proposal updated successfully",
            data=proposal
        )


    async def update_proposal_status(
        self,
        proposal_id: UUID,
        status: str,
        approved_by: Optional[UUID] = None,
        approved_at: Optional[Any] = None,
        approval_notes: Optional[str] = None,
        rejection_reason: Optional[str] = None,
        workflow_state: Optional[Dict[str, Any]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Update proposal status and related fields.

        Args:
            proposal_id: Proposal ID
            status: New status
            approved_by: User who approved (for approved status)
            approved_at: Approval timestamp
            approval_notes: Approval notes
            rejection_reason: Rejection reason (for rejected status)
            workflow_state: Workflow state updates

        Returns:
            ServiceResult with update status
        """
        try:
            proposal = await self.get_proposal(proposal_id)

            if not proposal:
                return ServiceResult.error_result(
                    message=f"Proposal {proposal_id} not found",
                    errors=["PROPOSAL_NOT_FOUND"]
                )

            # Update status
            proposal.status = status

            # Update approval fields if approved
            if status == "approved" and approved_by:
                proposal.approved_by = approved_by
                proposal.approved_at = approved_at
                proposal.approval_notes = approval_notes

            # Update rejection fields if rejected
            if status == "rejected" and rejection_reason:
                proposal.rejection_reason = rejection_reason
                if workflow_state:
                    proposal.workflow_state = proposal.workflow_state or {}
                    proposal.workflow_state.update(workflow_state)

            # FastAPI will commit at end of request

            return ServiceResult.success_result(
                message="Proposal status updated successfully",
                data={
                    "proposal_id": str(proposal_id),
                    "status": status,
                    "updated_at": datetime.utcnow().isoformat()
                }
            )

        except Exception as e:
            logger.error(f"Error updating proposal status {proposal_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to update proposal status",
                errors=[f"Error updating status: {str(e)}"]
            )

    async def submit_proposal(
        self,
        proposal_id: UUID,
        submission_data: Dict[str, Any],
        submitted_by: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Submit proposal for approval workflow.

        This method handles:
        1. Status update to pending_approval
        2. Cross-utilization request creation (if needed)
        3. Budget reservation (if needed)
        4. Workflow resolution
        5. Workflow execution
        6. Audit trail creation

        Args:
            proposal_id: Proposal ID to submit
            submission_data: Additional data (cross_util_initiator_selections, etc.)
            submitted_by: User ID submitting the proposal

        Returns:
            ServiceResult with proposal submission details

        Raises:
            ResourceNotFoundException: Proposal not found
            BusinessException: Validation or business rule failures
        """
        from ..workflow import WorkflowSubmissionService

        logger.info(f"📤 Submitting proposal {proposal_id} for approval workflow")

        try:
            # Get proposal
            proposal = await self._proposal_repo.get_by_id(proposal_id)
            if not proposal:
                return ServiceResult.error_result(
                    message=f"Proposal {proposal_id} not found",
                    errors=["PROPOSAL_NOT_FOUND"]
                )

            # Delegate to WorkflowSubmissionService for workflow orchestration
            # Use lazy-loaded property (creates services with proper DI)
            result = await self.workflow_submission_service.submit_proposal(
                proposal_id=proposal_id,
                account_id=proposal.account_id,
                workspace_id=proposal.workspace_id,
                submitted_by=submitted_by,
                notes=submission_data.get('notes')
            )

            if not result.success:
                return ServiceResult.error_result(
                    message=result.message,
                    errors=result.errors or ["WORKFLOW_SUBMISSION_FAILED"]
                )

            # Return ServiceResult with submission details
            return ServiceResult.success_result(
                message="Proposal submitted successfully",
                data={
            "proposal_id": str(proposal_id),
                    "workflow_run_id": result.data.get("workflow_run_id"),
                    "cross_util_request_id": result.data.get("cross_util_request_id"),
                    "status": "submitted",
                    "workflow_triggered": True
                }
            )

        except Exception as e:
            logger.error(f"Error submitting proposal: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to submit proposal: {str(e)}",
                errors=["SUBMISSION_ERROR"]
            )

    # ============================================================================
    # REMOVED: Duplicate workflow orchestration methods (339 lines)
    # ============================================================================
    # Deleted methods (moved to appropriate services):
    # - _handle_cross_util_submission() → CrossUtilizationService
    # - _resolve_and_create_workflow() → WorkflowSubmissionService
    # - _execute_workflow() → WorkflowSubmissionService
    # - _get_department_budget_allocation() → CapExBudgetService
    # - _reserve_proposal_budget() → CapExBudgetService
    # ============================================================================

    # ============================================================================
    # Audit Trail Methods
    # ============================================================================

    async def _create_proposal_creation_audit_trail(
        self,
        proposal: CapExProposal,
        created_by: UUID
    ):
        """
        Create audit trail for proposal creation.
        Captures the actual budget state from budget_allocations table.
        """
        from core_platform.entities.finance.capex.budget_movement import CapExBudgetMovement
        from uuid import uuid4
        from decimal import Decimal

        logger.info(f"  📝 Creating creation audit trail...")

        # Get creator name for audit trail
        creator_name = await self._get_user_display_name(created_by)

        # Query budget allocation to get current (after) state
        # IMPORTANT: Drafts update reserved_amount, not allocated_amount!
        before_reserved = Decimal(0)
        after_reserved = Decimal(0)
        before_allocated = Decimal(0)
        after_allocated = Decimal(0)
        before_available = Decimal(0)
        after_available = Decimal(0)

        if proposal.aop_project_id and proposal.category == 'budgeted':
            try:
                fiscal_year_int = proposal.fiscal_year if isinstance(proposal.fiscal_year, int) else int(proposal.fiscal_year)
                budget_allocation = await self._budget_repo.find_one(
                    account_id=proposal.account_id,
                    aop_project_id=proposal.aop_project_id,
                    fiscal_year=fiscal_year_int,
                    is_active=True
                )

                if budget_allocation:
                    # Current state is AFTER (budget already updated)
                    after_reserved = budget_allocation.reserved  # Draft reserves budget!
                    after_allocated = budget_allocation.allocated_amount  # No change for draft
                    after_available = budget_allocation.available_budget

                    # Before state = current - proposal amount (for reserved)
                    before_reserved = after_reserved - proposal.amount
                    before_allocated = after_allocated  # No change for draft
                    before_available = after_available + proposal.amount

                    logger.info(
                        f"  📊 Budget state: "
                        f"reserved {before_reserved} → {after_reserved}, "
                        f"allocated {before_allocated} → {after_allocated}, "
                        f"available {before_available} → {after_available}"
                    )
            except Exception as e:
                logger.warning(f"Could not capture budget state for audit: {e}")

        fiscal_year_int = proposal.fiscal_year if isinstance(proposal.fiscal_year, int) else int(proposal.fiscal_year)
        aop_project_year_id = await self._resolve_aop_project_year_id(
            proposal.aop_project_id,
            fiscal_year_int
        )

        movement = CapExBudgetMovement(
            id=uuid4(),
            account_id=proposal.account_id,
            proposal_id=proposal.id,
            movement_type='create',
            from_entity_type=None,
            from_entity_id=None,
            to_entity_type='CapExProposal',
            to_entity_id=proposal.id,
            amount=proposal.amount,
            currency=proposal.currency,
            fiscal_year=proposal.fiscal_year,
            before_reserved=before_reserved,       # Draft reserves budget
            after_reserved=after_reserved,         # Draft reserves budget
            before_allocated=before_allocated,     # No change for draft (stays 0)
            after_allocated=after_allocated,       # No change for draft (stays 0)
            before_available=before_available,
            after_available=after_available,
            cross_util_request_id=None,
            performed_by=created_by,
            performed_at=datetime.now(),
            reason=f"Proposal created as draft - budget reserved by {creator_name}",
            aop_project_year_id=aop_project_year_id,
            context={
                "created_by_name": creator_name,
                "proposal_no": proposal.proposal_no,
                "proposal_name": proposal.name,
                "category": proposal.category,
                "priority": proposal.priority,
                "department_id": str(proposal.department_id) if proposal.department_id else None,
                "aop_project_id": str(proposal.aop_project_id) if proposal.aop_project_id else None,
                "cross_util_type": proposal.cross_util_type,
                "status": proposal.status,
                "currency": proposal.currency
            }
        )

        self.session.add(movement)
        logger.info(f"  ✓ Creation audit trail created: {movement.id}")

    async def _create_proposal_update_audit_trail(
        self,
        proposal: CapExProposal,
        old_amount: Decimal,
        new_amount: Decimal,
        updated_by: UUID
    ):
        """
        Create audit trail for proposal amount update.
        Shows budget adjustment in movements list.
        """
        from core_platform.entities.finance.capex.budget_movement import CapExBudgetMovement
        from uuid import uuid4
        from decimal import Decimal

        logger.info(f"  📝 Creating update audit trail...")

        # Get updater name for audit trail
        updater_name = await self._get_user_display_name(updated_by)

        # Query budget allocation to get current state
        before_allocated = Decimal(0)
        after_allocated = Decimal(0)
        before_available = Decimal(0)
        after_available = Decimal(0)

        if proposal.aop_project_id and proposal.category == 'budgeted':
            try:
                fiscal_year_int = proposal.fiscal_year if isinstance(proposal.fiscal_year, int) else int(proposal.fiscal_year)
                budget_allocation = await self._budget_repo.find_one(
                    account_id=proposal.account_id,
                    aop_project_id=proposal.aop_project_id,
                    fiscal_year=fiscal_year_int,
                    is_active=True
                )

                if budget_allocation:
                    # Current state is AFTER (budget already adjusted)
                    after_allocated = budget_allocation.allocated_amount
                    after_available = budget_allocation.available_budget

                    # Before state = current - (new - old)
                    amount_diff = new_amount - old_amount
                    before_allocated = after_allocated - amount_diff
                    before_available = after_available + amount_diff

                    logger.info(
                        f"  📊 Audit state: "
                        f"allocated {before_allocated} → {after_allocated}, "
                        f"available {before_available} → {after_available}"
                    )
            except Exception as e:
                logger.warning(f"Could not capture budget state for audit: {e}")

        fiscal_year_int = proposal.fiscal_year if isinstance(proposal.fiscal_year, int) else int(proposal.fiscal_year)
        aop_project_year_id = await self._resolve_aop_project_year_id(
            proposal.aop_project_id,
            fiscal_year_int
        )

        movement = CapExBudgetMovement(
            id=uuid4(),
            account_id=proposal.account_id,
            proposal_id=proposal.id,
            movement_type='adjust',  # ✅ Using allowed type
            from_entity_type='CapExProposal',
            from_entity_id=proposal.id,
            to_entity_type='CapExProposal',
            to_entity_id=proposal.id,
            amount=new_amount,  # New amount
            currency=proposal.currency,
            fiscal_year=proposal.fiscal_year,
            before_allocated=before_allocated,
            after_allocated=after_allocated,
            before_available=before_available,
            after_available=after_available,
            cross_util_request_id=None,
            performed_by=updated_by,
            performed_at=datetime.now(),
            reason=f"Proposal amount adjusted: ₹{old_amount} → ₹{new_amount} by {updater_name}",
            aop_project_year_id=aop_project_year_id,
            context={
                "updated_by_name": updater_name,
                "proposal_no": proposal.proposal_no,
                "proposal_name": proposal.name,
                "old_amount": float(old_amount),
                "new_amount": float(new_amount),
                "amount_diff": float(new_amount - old_amount),
                "status": proposal.status,
                "category": proposal.category
            }
        )

        self.session.add(movement)
        logger.info(f"  ✓ Update audit trail created: {movement.id}")

    async def _create_proposal_deletion_audit_trail(
        self,
        proposal: CapExProposal,
        deleted_by: UUID
    ):
        """
        Create audit trail for proposal deletion.
        Shows budget release in movements list.
        """
        from core_platform.entities.finance.capex.budget_movement import CapExBudgetMovement
        from uuid import uuid4
        from decimal import Decimal

        logger.info(f"  📝 Creating deletion audit trail...")

        # Get deleter name for audit trail
        deleter_name = await self._get_user_display_name(deleted_by)

        # Query budget allocation to get current state (after release)
        before_allocated = Decimal(0)
        after_allocated = Decimal(0)
        before_available = Decimal(0)
        after_available = Decimal(0)

        if proposal.aop_project_id and proposal.category == 'budgeted':
            try:
                fiscal_year_int = proposal.fiscal_year if isinstance(proposal.fiscal_year, int) else int(proposal.fiscal_year)
                budget_allocation = await self._budget_repo.find_one(
                    account_id=proposal.account_id,
                    aop_project_id=proposal.aop_project_id,
                    fiscal_year=fiscal_year_int,
                    is_active=True
                )

                if budget_allocation:
                    # Current state is AFTER (budget already released)
                    after_allocated = budget_allocation.allocated_amount
                    after_available = budget_allocation.available_budget

                    # Before state = current + proposal amount (was allocated before)
                    before_allocated = after_allocated + proposal.amount
                    before_available = after_available - proposal.amount

                    logger.info(
                        f"  📊 Audit state: "
                        f"allocated {before_allocated} → {after_allocated}, "
                        f"available {before_available} → {after_available}"
                    )
            except Exception as e:
                logger.warning(f"Could not capture budget state for audit: {e}")

        fiscal_year_int = proposal.fiscal_year if isinstance(proposal.fiscal_year, int) else int(proposal.fiscal_year)
        aop_project_year_id = await self._resolve_aop_project_year_id(
            proposal.aop_project_id,
            fiscal_year_int
        )

        movement = CapExBudgetMovement(
            id=uuid4(),
            account_id=proposal.account_id,
            proposal_id=proposal.id,
            movement_type='release',  # ✅ Using allowed type
            from_entity_type='CapExProposal',
            from_entity_id=proposal.id,
            to_entity_type=None,
            to_entity_id=None,
            amount=proposal.amount,
            currency=proposal.currency,
            fiscal_year=proposal.fiscal_year,
            before_allocated=before_allocated,
            after_allocated=after_allocated,
            before_available=before_available,
            after_available=after_available,
            cross_util_request_id=None,
            performed_by=deleted_by,
            performed_at=datetime.now(),
            reason=f"Proposal deleted/cancelled by {deleter_name} - budget released",
            aop_project_year_id=aop_project_year_id,
            context={
                "deleted_by_name": deleter_name,
                "proposal_no": proposal.proposal_no,
                "proposal_name": proposal.name,
                "amount": float(proposal.amount),
                "status": proposal.status,
                "category": proposal.category,
                "deletion_reason": "User initiated deletion"
            }
        )

        self.session.add(movement)
        logger.info(f"  ✓ Deletion audit trail created: {movement.id}")

    async def _create_submission_audit_trail(
        self,
        proposal: CapExProposal,
        submitted_by: UUID,
        workflow_run_id: Optional[str],
        cross_util_request_id: Optional[UUID]
    ):
        """
        Create audit trail for proposal submission.
        """
        from core_platform.entities.finance.capex.budget_movement import CapExBudgetMovement
        from uuid import uuid4
        from decimal import Decimal

        logger.info(f"  📝 Creating submission audit trail...")

        # Get submitter name for audit trail
        submitter_name = await self._get_user_display_name(submitted_by)

        movement = CapExBudgetMovement(
            id=uuid4(),
            account_id=proposal.account_id,
            proposal_id=proposal.id,
            movement_type='submit',
            from_entity_type='CapExProposal',
            from_entity_id=proposal.id,
            to_entity_type='Workflow',
            to_entity_id=UUID(workflow_run_id) if workflow_run_id else None,
            amount=proposal.amount,
            currency=proposal.currency,
            fiscal_year=proposal.fiscal_year,
            before_allocated=Decimal(0),
            after_allocated=Decimal(0),  # Not yet allocated
            cross_util_request_id=cross_util_request_id,
            performed_by=submitted_by,
            performed_at=datetime.now(),
            reason=f"Proposal submitted for approval by {submitter_name}",
            aop_project_year_id=aop_project_year_id,
            context={
                "submitted_by_name": submitter_name,
                "proposal_no": proposal.proposal_no,
                "proposal_name": proposal.name,
                "category": proposal.category,
                "department_id": str(proposal.department_id) if proposal.department_id else None,
                "workflow_run_id": workflow_run_id,
                "cross_util_request_id": str(cross_util_request_id) if cross_util_request_id else None,
                "cross_util_type": proposal.cross_util_type,
                "status": proposal.status,
                "submission_count": proposal.submission_count
            }
        )

        self.session.add(movement)
        logger.info(f"  ✓ Submission audit trail created: {movement.id}")

    @audit_event(
        event_type="proposal.deleted",
        entity_type="proposal",
        extract_entity_id=lambda result: UUID(result.data.get("proposal_id")) if result.data and result.data.get("proposal_id") else None,
        extract_account_id=lambda args, kwargs, result: (
            UUID(result.data.get("account_id"))
            if result.data and result.data.get("account_id")
            else None
        ),
        extract_payload=lambda args, kwargs, result: {
            "proposal_id": result.data.get("proposal_id"),
            "deleted_at": result.data.get("deleted_at"),
            "status": result.data.get("status")
        } if result.data else {},
        extract_actor_id=lambda args, kwargs: kwargs.get("deleted_by")
    )
    @transactional()
    async def delete_proposal(
        self,
        proposal_id: UUID,
        deleted_by: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Soft delete a CapEx proposal.

        Args:
            proposal_id: Proposal ID to delete
            deleted_by: User ID who deleted the proposal

        Returns:
            ServiceResult with deletion status
        """
        try:
            # Get the proposal
            proposal = await self.get_proposal(proposal_id)

            if not proposal:
                return ServiceResult.error_result(
                    message=f"Proposal {proposal_id} not found",
                    errors=["PROPOSAL_NOT_FOUND"]
                )

            # Check if proposal can be deleted (only draft or returned proposals)
            if proposal.status not in ["draft", "returned"]:
                return ServiceResult.error_result(
                    message=f"Cannot delete proposal in {proposal.status} status",
                    errors=["INVALID_STATUS_FOR_DELETION"]
                )

            # Check if proposal is locked
            if proposal.is_locked:
                return ServiceResult.error_result(
                    message="Cannot delete locked proposal",
                    errors=["PROPOSAL_LOCKED"]
                )

            # Release budget allocation before deleting
            await self._release_budget_on_proposal_deletion(
                session=self.session,
                proposal=proposal
            )

            # Create audit trail for deletion (non-blocking)
            try:
                await self._create_proposal_deletion_audit_trail(
                    proposal=proposal,
                    deleted_by=deleted_by
                )
            except Exception as e:
                logger.warning(f"Audit trail creation failed (deletion still succeeded): {e}")

            # Soft delete by setting status to cancelled
            proposal.status = "cancelled"
            proposal.updated_by = deleted_by
            proposal.updated_at = datetime.utcnow()

            # Add deletion metadata
            if not proposal.workflow_state:
                proposal.workflow_state = {}
            proposal.workflow_state.update({
                "deleted_by": str(deleted_by),
                "deleted_at": datetime.utcnow().isoformat(),
                "deletion_reason": "User initiated deletion"
            })

            # FastAPI will commit at end of request

            return ServiceResult.success_result(
                message="Proposal deleted successfully",
                data={
                    "proposal_id": str(proposal_id),
                    "account_id": str(proposal.account_id),
                    "status": "cancelled",
                    "deleted_at": datetime.utcnow().isoformat(),
                    "deleted_by": str(deleted_by)
                }
            )

        except Exception as e:
            logger.error(f"Error deleting proposal {proposal_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to delete proposal",
                errors=[f"Error deleting proposal: {str(e)}"]
            )

    async def get_workflow_status(
        self,
        proposal_id: UUID,
        account_id: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get workflow status for a proposal.

        Args:
            proposal_id: Proposal ID
            account_id: Account ID for validation

        Returns:
            ServiceResult with workflow status information
        """
        try:
            # Get the proposal
            proposal = await self.get_proposal(proposal_id)

            if not proposal:
                return ServiceResult.error_result(
                    message=f"Proposal {proposal_id} not found",
                    errors=["PROPOSAL_NOT_FOUND"]
                )

            # Check if proposal has a workflow run
            if not proposal.workflow_run_id:
                return ServiceResult.success_result(
                    message="No workflow associated with this proposal",
                    data={
                        "proposal_id": str(proposal_id),
                        "workflow_status": "no_workflow",
                        "status": proposal.status,
                        "workflow_run_id": None
                    }
                )

            # Get workflow status from WorkflowRun entity
            from core_platform.repositories.workflow import WorkflowRunRepository
            workflow_run_repo = WorkflowRunRepository(self.session)

            workflow_run = await workflow_run_repo.get_by_id(proposal.workflow_run_id)

            if not workflow_run:
                return ServiceResult.error_result(
                    message="Workflow run not found",
                    errors=["WORKFLOW_RUN_NOT_FOUND"]
                )

            workflow_status = {
                "status": workflow_run.status,
                "started_at": workflow_run.started_at.isoformat() if workflow_run.started_at else None,
                "completed_at": workflow_run.completed_at.isoformat() if workflow_run.completed_at else None,
                "current_step": workflow_run.current_step,
                "error": workflow_run.error_message
            }

            return ServiceResult.success_result(
                message="Workflow status retrieved successfully",
                data={
                    "proposal_id": str(proposal_id),
                    "workflow_run_id": str(proposal.workflow_run_id),
                    "proposal_status": proposal.status,
                    "workflow": workflow_status
                }
            )

        except Exception as e:
            logger.error(f"Error getting workflow status for proposal {proposal_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get workflow status",
                errors=[f"Error getting workflow status: {str(e)}"]
            )

    async def get_proposal_timeline(
        self,
        proposal_id: UUID,
        account_id: UUID
    ) -> ServiceResult:
        """
        Get visual timeline of proposal lifecycle events.

        Returns a chronological list of all significant events in the proposal's history.

        Args:
            proposal_id: ID of the proposal
            account_id: Account context for access control

        Returns:
            ServiceResult with timeline events
        """
        try:
            # Get the proposal
            proposal = await self.get_proposal(proposal_id)

            if not proposal:
                return ServiceResult.error_result(
                    message=f"Proposal {proposal_id} not found",
                    errors=["PROPOSAL_NOT_FOUND"]
                )

            timeline_events = []

            # Event 1: Proposal Created
            timeline_events.append({
                "type": "created",
                "timestamp": proposal.created_at.isoformat() if proposal.created_at else None,
                "user_id": str(proposal.created_by) if proposal.created_by else None,
                "user_name": await self._get_user_display_name(proposal.created_by) if proposal.created_by else "System",
                "description": "Proposal created",
                "icon": "plus-circle",
                "color": "blue",
                "metadata": {
                    "proposal_no": proposal.proposal_no,
                    "title": proposal.title,
                    "amount": float(proposal.amount) if proposal.amount else 0,
                    "currency": proposal.currency or "INR"
                }
            })

            # Event 2: Proposal Submitted
            if proposal.submitted_at:
                timeline_events.append({
                    "type": "submitted",
                    "timestamp": proposal.submitted_at.isoformat(),
                    "user_id": str(proposal.submitted_by) if proposal.submitted_by else None,
                    "user_name": await self._get_user_display_name(proposal.submitted_by) if proposal.submitted_by else "Unknown",
                    "description": "Submitted for approval",
                    "icon": "send",
                    "color": "purple",
                    "metadata": {}
                })

            # Event 3: Approval History
            # TODO: Fetch from WorkflowQueryService.get_workflow_detail() when needed
            # if proposal.workflow_run_id:
            #     Get step_runs and build approval timeline

            # Event 4: Status Changes
            if proposal.status == "APPROVED" and proposal.approved_at:
                timeline_events.append({
                    "type": "status_change",
                    "timestamp": proposal.approved_at.isoformat(),
                    "user_id": str(proposal.approved_by) if proposal.approved_by else None,
                    "user_name": await self._get_user_display_name(proposal.approved_by) if proposal.approved_by else "System",
                    "description": "Proposal fully approved",
                    "icon": "check-square",
                    "color": "green",
                    "metadata": {
                        "status": "APPROVED"
                    }
                })
            elif proposal.status == "REJECTED":
                timeline_events.append({
                    "type": "status_change",
                    "timestamp": proposal.updated_at.isoformat() if proposal.updated_at else None,
                    "user_id": str(proposal.updated_by) if proposal.updated_by else None,
                    "user_name": await self._get_user_display_name(proposal.updated_by) if proposal.updated_by else "System",
                    "description": "Proposal rejected",
                    "icon": "x-square",
                    "color": "red",
                    "metadata": {
                        "status": "REJECTED"
                    }
                })

            # Event 5: Document Uploads (if we have attachment data)
            try:
                from .attachment_service import AttachmentService
                attachment_service = AttachmentService(self.session)

                attachments_result = await attachment_service.list_attachments(
                    entity_type="proposal",
                    entity_id=proposal_id,
                    account_id=account_id
                )

                if attachments_result.success and attachments_result.data:
                    for attachment in attachments_result.data.get("attachments", []):
                        timeline_events.append({
                            "type": "document_uploaded",
                            "timestamp": attachment.get("created_at"),
                            "user_id": attachment.get("uploaded_by_id"),
                            "user_name": attachment.get("uploaded_by_name", "Unknown"),
                            "description": f"Uploaded document: {attachment.get('filename', 'Unknown')}",
                            "icon": "file-text",
                            "color": "gray",
                            "metadata": {
                                "filename": attachment.get("filename"),
                                "file_size": attachment.get("file_size"),
                                "content_type": attachment.get("content_type")
                            }
                        })
            except Exception as e:
                logger.warning(f"Could not fetch attachments: {e}")

            # Sort timeline events by timestamp (most recent first)
            timeline_events.sort(key=lambda x: x["timestamp"] or "", reverse=False)

            return ServiceResult.success_result(
                message="Proposal timeline retrieved successfully",
                data={
                    "proposal_id": str(proposal_id),
                    "proposal_no": proposal.proposal_no,
                    "current_status": proposal.status,
                    "events": timeline_events,
                    "summary": {
                        "created_at": proposal.created_at.isoformat() if proposal.created_at else None,
                        "submitted_at": proposal.submitted_at.isoformat() if proposal.submitted_at else None,
                        "approved_at": proposal.approved_at.isoformat() if proposal.approved_at else None,
                        "days_in_process": (
                            (proposal.approved_at - proposal.created_at).days
                            if proposal.approved_at and proposal.created_at
                            else (datetime.now(timezone.utc) - proposal.created_at).days
                            if proposal.created_at
                            else 0
                        ),
                        "total_events": len(timeline_events)
                    }
                }
            )

        except Exception as e:
            logger.error(f"Error getting proposal timeline for {proposal_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get proposal timeline",
                errors=[f"Error getting timeline: {str(e)}"]
            )

    async def _get_user_display_name(self, user_id: UUID) -> str:
        """Helper to get user display name."""
        if not user_id:
            return "Unknown"

        try:
            from core_platform.services.core.user_service import UserService
            user_service = UserService(self.session)
            user_result = await user_service.get_user_by_id(user_id)

            if user_result.success and user_result.data:
                user = user_result.data
                return user.get("full_name") or user.get("email") or "Unknown"

            return "Unknown"
        except Exception:
            return "Unknown"

    # ========================================
    # Batch Operations for Performance
    # ========================================

    async def _enrich_proposals_batch(
        self,
        proposals: List[CapExProposal],
        workspace: Optional[Workspace] = None
    ) -> List[Dict[str, Any]]:
        """
        Batch enrich proposals to avoid N+1 queries.
        Optimized to minimize database queries.

        Args:
            proposals: List of proposal entities
            workspace: Optional workspace entity

        Returns:
            List of enriched proposal dictionaries
        """
        if not proposals:
            return []

        # Collect all IDs for batch operations
        proposal_ids = [p.id for p in proposals]
        user_ids = set()
        for p in proposals:
            # Audit fields from BaseEntity
            if p.created_by:
                user_ids.add(p.created_by)
            if p.updated_by:
                user_ids.add(p.updated_by)

            # Proposal-specific user fields
            if p.submitted_by:
                user_ids.add(p.submitted_by)
            if p.approved_by:
                user_ids.add(p.approved_by)

        # ========================================
        # Collect Basic Enrichment Data
        # ========================================

        # Collect department IDs for batch lookup
        department_ids = set()
        aop_project_ids = set()
        for p in proposals:
            if p.department_id:
                department_ids.add(p.department_id)
            if p.aop_project_id:
                aop_project_ids.add(p.aop_project_id)

        # Attachment counts - set to 0 to avoid async lazy loading
        # ✅ Clean architecture: Repository should handle eager loading if needed
        # TODO: Add repository method to get attachment counts or eager load attachments
        attachment_counts = {p.id: 0 for p in proposals}

        # ========================================
        # Batch fetch all required data in parallel
        # ========================================

        # ✅ Use mixins for batch fetching (reusable across all services)
        users_map = await self.batch_fetch_users(user_ids)
        departments_map = await self.batch_fetch_departments(department_ids)

        # Always try to fetch workflow runs for proposals
        workflow_runs_map = {}
        workflow_data_map = {}

        if proposals:
            # TODO: Implement batch workflow methods in WorkflowQueryService
            # These methods don't exist and will cause this code to fail:
            # - get_workflow_runs_batch(entity_ids, entity_type)
            # - process_workflow_data_batch(workflow_runs_map)
            # Temporarily commenting out to prevent runtime errors
            pass
            # workflow_service = WorkflowQueryService(self.session)
            # workflow_runs_map = await workflow_service.get_workflow_runs_batch(
            #     entity_ids=proposal_ids,
            #     entity_type='capex_proposal'
            # )
            # if workflow_runs_map:
            #     workflow_data_map = await workflow_service.process_workflow_data_batch(workflow_runs_map)

        # Extract workflow metrics from processed data
        workflow_progress_map = {}
        current_step_map = {}
        workflow_status_map = {}

        for prop_id, workflow_data in workflow_data_map.items():
            workflow_progress_map[prop_id] = workflow_data.get('progress')
            current_step_map[prop_id] = workflow_data.get('current_step')
            workflow_status_map[prop_id] = workflow_data.get('workflow_status')

        # Build enriched results without additional queries
        enriched_proposals = []
        for proposal in proposals:
            # Get all relevant users
            creator = users_map.get(proposal.created_by) if proposal.created_by else None
            updater = users_map.get(proposal.updated_by) if proposal.updated_by else None
            submitter = users_map.get(proposal.submitted_by) if proposal.submitted_by else None
            approver = users_map.get(proposal.approved_by) if proposal.approved_by else None

            # Debug logging for this proposal
            logger.info(f"🔍 Proposal {proposal.id} ({proposal.proposal_no}):")
            logger.info(f"  created_by={proposal.created_by}, creator_found={creator is not None}")
            if creator:
                logger.info(f"  creator_display_name={creator.get('display_name')}")
            else:
                logger.warning(f"  ⚠️ Creator not found in users_map! created_by={proposal.created_by}")

            # Get department name from batch-fetched departments
            department_name = None
            if proposal.department_id and proposal.department_id in departments_map:
                department_name = departments_map[proposal.department_id].name
            elif proposal.department:
                department_name = proposal.department.name
            elif proposal.aop_project and hasattr(proposal.aop_project, 'department_entity'):
                department_name = proposal.aop_project.department_entity.name if proposal.aop_project.department_entity else None


            # ✅ Calculate TAT using common utility
            tat_display = calculate_tat(
                submitted_at=proposal.submitted_at,
                approved_at=proposal.approved_at,
                rejected_at=proposal.updated_at if proposal.status == 'rejected' else None,
                status=proposal.status
            )

            # Build enriched data using pre-calculated values
            enriched = {
                # Core entity
                'proposal': proposal,

                # Organization context
                'workspace_name': workspace.name if workspace else None,
                'department_name': department_name,
                'aop_project_name': proposal.aop_project.name if proposal.aop_project else None,
                'aop_project_currency': proposal.aop_project.currency if proposal.aop_project else None,
                'currency': proposal.currency if hasattr(proposal, 'currency') else 'Lacs',

                # ✅ User names (using common utility)
                'creator_name': get_user_display_name(creator),           # created_by
                'updater_name': get_user_display_name(updater),           # updated_by
                'submitter_name': get_user_display_name(submitter),       # submitted_by
                'requester_name': get_user_display_name(creator),         # Use creator as requester
                'approver_name': get_user_display_name(approver),         # approved_by (final approver)

                # Workflow data (from WorkflowExecutionService)
                'workflow_progress': workflow_progress_map.get(proposal.id),
                'current_step': current_step_map.get(proposal.id),
                'workflow_status': workflow_status_map.get(proposal.id),

                # Attachment data
                'attachment_count': attachment_counts[proposal.id],

                # TAT display
                'tat_display': tat_display,
            }

            enriched_proposals.append(enriched)

        return enriched_proposals


    async def _generate_proposal_number(
        self,
        department_id: UUID,
        fiscal_year: Optional[int] = None
    ) -> str:
        """
        Auto-generate proposal number with department code.

        Format: {DEPT_CODE}-{YYYY}-{XXX}
        Example: AR-2025-001, IT-2025-042

        Args:
            department_id: Department ID
            fiscal_year: Fiscal year (defaults to current year)

        Returns:
            Generated proposal number
        """
        from core_platform.repositories.core.department import DepartmentRepository

        # Get department to extract code
        dept_repo = DepartmentRepository(self.session)
        department = await dept_repo.get_by_id(department_id)

        if not department or not department.code:
            # Fallback if no department or code
            logger.warning(f"Department {department_id} has no code, using generic")
            dept_code = "CPX"
        else:
            dept_code = department.code.upper()

        # Get fiscal year
        year = fiscal_year or datetime.now().year

        # Get next sequence number for this department + year via repository
        pattern = f"{dept_code}-{year}-%"
        count = await self._proposal_repo.count_by_pattern(
            pattern=pattern,
            department_id=department_id
        )

        # Next sequence number
        sequence = count + 1

        # Generate proposal number
        proposal_no = f"{dept_code}-{year}-{sequence:03d}"

        logger.info(
            f"Generated proposal number: {proposal_no}\n"
            f"  Department: {department.name if department else 'Unknown'} ({dept_code})\n"
            f"  Year: {year}\n"
            f"  Sequence: {sequence}"
        )

        return proposal_no


