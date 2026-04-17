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
from core_platform.utils.currency_utils import format_currency, to_absolute, normalize_unit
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
from core_platform.services.finance.capex.budget.cross_utilization_service import CrossUtilizationService
from core_platform.repositories.finance.capex.aop.aop_project import AOPProjectRepository
from core_platform.repositories.core.department import DepartmentRepository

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
        self._budget_mutation_service = None
        self._budget_project_port = None
        self._budget_service = None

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

    @property
    def budget_service(self):
        """Lazy-load BudgetQueryService for clean architecture access to budget data."""
        if self._budget_service is None:
            from ..budget.query_service import BudgetQueryService
            self._budget_service = BudgetQueryService(self.session)

        return self._budget_service

    @property
    def budget_mutation_service(self):
        """Lazy-load BudgetMutationService with its required ports."""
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

    def _convert_from_absolute_rupees(self, amount_abs: Decimal, currency: str) -> Decimal:
        """
        Convert absolute rupees to display currency unit.

        Reverse of _convert_to_absolute_rupees.

        Args:
            amount_abs: Amount in absolute rupees
            currency: Target unit (Lacs, L, Cr, Crores, INR, etc.) - case-insensitive

        Returns:
            Amount in target currency unit
        """
        # Normalize currency (case-insensitive, strip whitespace)
        normalized = currency.strip().upper() if currency else 'INR'

        # Check for Lacs/Lakhs variants
        if normalized in ['LACS', 'L', 'LAC', 'LAKHS', 'LAKH']:
            return amount_abs / Decimal('100000')  # 1 Lakh = 1,00,000
        # Check for Crores variants
        elif normalized in ['CR', 'CRORES', 'CRORE']:
            return amount_abs / Decimal('10000000')  # 1 Crore = 1,00,00,000
        else:
            # Default: assume already in rupees (INR, Rupees, etc.)
            return amount_abs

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

    async def _reserve_budget_on_proposal_creation(
        self,
        proposal: CapExProposal,
        reserved_by: UUID,
    ) -> None:
        """
        Reserve budget when a proposal is created as draft.

        Flow:
        1. For budgeted proposals (has aop_project_id):
           - Look up AOPProjectYear (source of truth)
           - Update AOPProjectYear.reserved_amount
           - Find or create BudgetAllocation for tracking
        2. For unbudgeted proposals:
           - If aop_project_id: Find/create project-scoped BudgetAllocation (same row as AOP sync)
           - Else if department_id: Find/create BudgetAllocation with entity_type='Department'
           - Else if playbook_id: Find/create BudgetAllocation with entity_type='Playbook'

        Delegates the actual mutation to BudgetMutationService so that
        repositories stay encapsulated and the same logic is reused by
        workflow + cross-util flows.
        """
        logger.info("=" * 80)
        logger.info("💰 RESERVING BUDGET ON PROPOSAL CREATION")
        logger.info("=" * 80)
        logger.info(f"  Proposal ID: {proposal.id}")
        logger.info(f"  Proposal No: {proposal.proposal_no}")
        logger.info(f"  Amount (proposal): ₹{proposal.amount:,.2f} {proposal.currency}")
        logger.info(f"  AOP Project ID: {proposal.aop_project_id}")
        logger.info(f"  Department ID: {proposal.department_id}")
        logger.info(f"  Playbook ID: {proposal.playbook_id}")

        try:
            # Use current fiscal year (proposal.fiscal_year is not reliable)
            from core_platform.utils.fiscal_year import get_current_fiscal_year
            fiscal_year_int = get_current_fiscal_year()

            logger.info(f"  Using current fiscal year: {fiscal_year_int}")

            # NO conversion to absolute rupees - work directly in account currency unit
            proposal_amount = proposal.amount  # Already in account currency unit
            is_cross_util = proposal.is_cross_util
            allocation_id: Optional[UUID] = None

            # ========================================================================
            # FLOW 1: Budgeted Proposals (category=budgeted and has aop_project_id)
            # ========================================================================
            if proposal.category == "budgeted" and proposal.aop_project_id:
                logger.info("📊 Budgeted proposal - using AOPProjectYear as source of truth")

                # Step 1: Look up AOPProjectYear (source of truth)
                aop_year_result = await self.budget_service.find_aop_project_year(
                    aop_project_id=proposal.aop_project_id,
                    fiscal_year=fiscal_year_int,
                )

                if not aop_year_result.success:
                    logger.warning(
                        "⚠️ AOPProjectYear not found for budgeted proposal",
                        extra={
                            "proposal_id": str(proposal.id),
                            "aop_project_id": str(proposal.aop_project_id),
                            "fiscal_year": fiscal_year_int,
                            "error": aop_year_result.message,
                        },
                    )
                    return

                aop_year_data = aop_year_result.data
                available_amount_abs = Decimal(str(aop_year_data.get("available_amount", 0)))

                # Convert proposal amount to absolute rupees for shortfall calculation
                # AOPProjectYear stores amounts in absolute rupees
                proposal_amount_abs = self._convert_to_absolute_rupees(
                    proposal_amount,
                    proposal.currency or "Lacs"
                )

                # Step 2: Find or create BudgetAllocation for tracking
                # BudgetAllocation should exist (created during AOP upload), but create if missing
                allocation_result = await self.budget_service.find_budget_allocation_by_filters(
                    account_id=proposal.account_id,
                    workspace_id=proposal.workspace_id,
                    department_id=proposal.department_id,
                    fiscal_year=fiscal_year_int,
                    aop_project_id=proposal.aop_project_id,
                )

                if not allocation_result.success:
                    logger.info(
                        "📝 BudgetAllocation not found for budgeted proposal - creating it",
                        extra={
                            "proposal_id": str(proposal.id),
                            "aop_project_id": str(proposal.aop_project_id),
                        },
                    )
                    # Create BudgetAllocation for this AOP project year
                    allocation_result = await self._create_budget_allocation_for_aop_project(
                        account_id=proposal.account_id,
                        workspace_id=proposal.workspace_id,
                        aop_project_id=proposal.aop_project_id,
                        department_id=proposal.department_id,
                        fiscal_year=fiscal_year_int,
                        planned_amount=Decimal(str(aop_year_data.get("planned", 0))),
                        allocated_amount=Decimal(str(aop_year_data.get("allocated_amount", 0))),
                        created_by=reserved_by,
                    )

                if allocation_result.success:
                    allocation_id = UUID(allocation_result.data["id"])
                else:
                    logger.error(
                        "❌ Failed to find or create BudgetAllocation for budgeted proposal",
                        extra={
                            "proposal_id": str(proposal.id),
                            "aop_project_id": str(proposal.aop_project_id),
                            "error": allocation_result.message,
                        },
                    )
                    return

                # Always calculate shortfall for budgeted proposals
                shortfall_abs = max(Decimal("0"), proposal_amount_abs - available_amount_abs)

                # If shortfall exists, cross-util type MUST be selected
                if shortfall_abs > 0 and (not proposal.cross_util_type or proposal.cross_util_type == 'none'):
                    shortfall_display = self._convert_from_absolute_rupees(shortfall_abs, proposal.currency or "Lacs")
                    raise ValidationException(
                        f"Budget shortfall of {shortfall_display} {proposal.currency or 'Lacs'} detected. "
                        f"You must select Cross-Utilization type (Internal or External) to cover the shortfall."
                    )

                # For cross-util, store shortfall for tracking
                if is_cross_util:
                    # Convert shortfall back to account currency unit for storage
                    shortfall = self._convert_from_absolute_rupees(
                        shortfall_abs,
                        proposal.currency or "Lacs"
                    )
                    proposal.budget_shortfall = shortfall
                    logger.info(
                        "💰 Cross-util: Shortfall calculated (will be covered by donors)",
                        extra={
                            "proposal_id": str(proposal.id),
                            "full_amount": str(proposal_amount),
                            "available_in_aop_abs": str(available_amount_abs),
                            "shortfall": str(shortfall),
                            "shortfall_abs": str(shortfall_abs),
                            "currency": proposal.currency or "Lacs",
                        },
                    )

            # ========================================================================
            # FLOW 2: Unbudgeted Proposals (category=unbudgeted; may have aop_project_id for project link)
            # ========================================================================
            else:
                logger.info("📋 Unbudgeted proposal - using BudgetAllocation")

                # Derive department from unbudgeted project if not set
                if not proposal.department_id and proposal.aop_project_id:
                    try:
                        aop_project = await self._aop_repo.get_by_id(proposal.aop_project_id)
                        if aop_project and aop_project.department_id:
                            proposal.department_id = aop_project.department_id
                            logger.info(f"  → Department derived from unbudgeted project: {proposal.department_id}")
                    except Exception as e:
                        logger.warning(f"  Could not derive department from project {proposal.aop_project_id}: {e}")

                project_allocation_result: Optional[ServiceResult] = None

                # Prefer project-scoped row when linked to an AOP project (matches AOP sync + insights).
                if proposal.aop_project_id:
                    project_allocation_result = await self._ensure_unbudgeted_aop_project_budget_allocation(
                        proposal=proposal,
                        fiscal_year=fiscal_year_int,
                        created_by=reserved_by,
                    )
                    if project_allocation_result.success:
                        allocation_id = UUID(project_allocation_result.data["id"])
                        logger.info(
                            "  → Reserving from AOP project BudgetAllocation",
                            extra={
                                "proposal_id": str(proposal.id),
                                "allocation_id": str(allocation_id),
                                "aop_project_id": str(proposal.aop_project_id),
                            },
                        )

                if not allocation_id:
                    if (
                        proposal.aop_project_id
                        and project_allocation_result
                        and not project_allocation_result.success
                    ):
                        logger.warning(
                            "⚠️ Failed project-scoped BudgetAllocation for unbudgeted proposal; "
                            "falling back to department/playbook pool if possible",
                            extra={
                                "proposal_id": str(proposal.id),
                                "aop_project_id": str(proposal.aop_project_id),
                                "error": project_allocation_result.message,
                            },
                        )

                    # Determine entity type and entity_id
                    if proposal.department_id:
                        entity_type = "Department"
                        entity_id = proposal.department_id
                        logger.info(f"  → Reserving from Department budget: {proposal.department_id}")
                    elif proposal.playbook_id:
                        entity_type = "Playbook"
                        entity_id = proposal.playbook_id
                        logger.info(f"  → Reserving from Playbook budget: {proposal.playbook_id}")
                    else:
                        logger.warning(
                            "⚠️ Unbudgeted proposal has no department_id or playbook_id - cannot reserve budget",
                            extra={"proposal_id": str(proposal.id)},
                        )
                        return

                    # Find or create BudgetAllocation
                    dept_or_playbook_result = await self._find_or_create_budget_allocation(
                        account_id=proposal.account_id,
                        workspace_id=proposal.workspace_id,
                        entity_type=entity_type,
                        entity_id=entity_id,
                        department_id=proposal.department_id if entity_type == "Department" else None,
                        fiscal_year=fiscal_year_int,
                        created_by=reserved_by,
                    )

                    if not dept_or_playbook_result.success:
                        logger.warning(
                            "⚠️ Failed to find or create BudgetAllocation for unbudgeted proposal",
                            extra={
                                "proposal_id": str(proposal.id),
                                "entity_type": entity_type,
                                "entity_id": str(entity_id),
                                "error": dept_or_playbook_result.message,
                            },
                        )
                        return

                    allocation_id = UUID(dept_or_playbook_result.data["id"])

            # ========================================================================
            # Reserve budget via BudgetMutationService
            # ========================================================================
            if allocation_id:
                # BUG FIX: proposal.currency is currency code ("INR"), not unit ("LACS")
                currency_code = proposal.currency or "INR"
                if currency_code == "INR":
                    currency_unit = "LACS"  # Default display unit for INR
                else:
                    currency_unit = currency_code  # For other currencies, use as-is

                await self.budget_mutation_service.reserve_proposal_budget(
                    proposal_id=proposal.id,
                    allocation_id=allocation_id,
                    amount=proposal_amount,  # In account currency unit
                    reserved_by=reserved_by,
                    aop_project_id=proposal.aop_project_id,
                    fiscal_year=fiscal_year_int,
                    notes=f"Proposal {proposal.proposal_no or proposal.id} created as draft"
                        + (" (cross-util: includes shortfall to be covered by donors)" if is_cross_util else ""),
                    currency_unit=currency_unit,  # Pass correct currency unit for conversion
                )

                logger.info(
                    "✅ Budget reserved via BudgetMutationService",
                    extra={
                        "proposal_id": str(proposal.id),
                        "allocation_id": str(allocation_id),
                        "amount": str(proposal_amount),
                        "currency": proposal.currency or "Lacs",
                    },
                )
            else:
                logger.error(
                    "❌ No allocation_id available for budget reservation",
                    extra={"proposal_id": str(proposal.id)},
                )

        except Exception as exc:  # pragma: no cover - defensive logging
            logger.error(
                "❌ Failed to reserve budget for proposal",
                extra={"proposal_id": str(proposal.id)},
                exc_info=True,
            )

    async def _find_or_create_budget_allocation(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID],
        entity_type: str,
        entity_id: UUID,
        department_id: Optional[UUID],
        fiscal_year: int,
        created_by: UUID,
    ) -> ServiceResult:
        """
        Find or create BudgetAllocation for Department or Playbook.

        Args:
            account_id: Account ID
            workspace_id: Workspace ID (optional)
            entity_type: 'Department' or 'Playbook'
            entity_id: Department ID or Playbook ID
            department_id: Department ID (for Department entity_type)
            fiscal_year: Fiscal year
            created_by: User ID creating the allocation

        Returns:
            ServiceResult with BudgetAllocation data
        """
        from core_platform.entities.finance.budget_allocation import BudgetAllocation

        try:
            # Try to find existing allocation
            allocations, _ = await self._budget_repo.list_by_filters(
                account_id=account_id,
                workspace_id=workspace_id,
                entity_type=entity_type,
                entity_id=entity_id,
                department_id=department_id,
                fiscal_year=fiscal_year,
                budget_type="capex",
                is_active=True,
                limit=1,
                offset=0,
            )

            if allocations:
                allocation = allocations[0]
                logger.info(
                    f"✓ Found existing BudgetAllocation for {entity_type}",
                    extra={
                        "allocation_id": str(allocation.id),
                        "entity_type": entity_type,
                        "entity_id": str(entity_id),
                    },
                )
                return ServiceResult.success_result(
                    message="BudgetAllocation found",
                    data={
                        "id": str(allocation.id),
                        "account_id": str(allocation.account_id),
                        "workspace_id": str(allocation.workspace_id) if allocation.workspace_id else None,
                        "department_id": str(allocation.department_id) if allocation.department_id else None,
                        "fiscal_year": allocation.fiscal_year,
                        "budget_type": allocation.budget_type,
                        "total_budget": float(allocation.total_budget),
                        "allocated_amount": float(allocation.allocated_amount or 0),
                        "reserved": float(allocation.reserved or 0),
                        "available_budget": float(allocation.available_budget),
                        "currency": allocation.currency or "INR",
                        "entity_type": allocation.entity_type,
                        "entity_id": str(allocation.entity_id) if allocation.entity_id else None,
                    }
                )

            # Create new allocation
            logger.info(
                f"Creating new BudgetAllocation for {entity_type}",
                extra={
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "fiscal_year": fiscal_year,
                },
            )

            allocation = BudgetAllocation(
                account_id=account_id,
                workspace_id=workspace_id,
                department_id=department_id,
                entity_type=entity_type,
                entity_id=entity_id,
                fiscal_year=fiscal_year,
                budget_type="capex",
                total_budget=Decimal("0"),  # Start with 0 - can be updated later
                allocated_amount=Decimal("0"),
                reserved=Decimal("0"),
                committed_amount=Decimal("0"),
                spent_amount=Decimal("0"),
                currency="INR",
                is_active=True,
                created_by=created_by,
                updated_by=created_by,
            )

            self.session.add(allocation)
            await self.session.flush()  # Flush to get the ID

            try:
                from core_platform.services.audit.entity_audit_writers import write_budget_allocation_audit
                await write_budget_allocation_audit(
                    session=self.session,
                    allocation=allocation,
                    action="create",
                    performed_by=created_by
                )
            except Exception as e:
                logger.warning("Entity audit write failed (budget still created): %s", e, exc_info=True)

            logger.info(
                f"✓ Created new BudgetAllocation for {entity_type}",
                extra={
                    "allocation_id": str(allocation.id),
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                },
            )

            return ServiceResult.success_result(
                message="BudgetAllocation created",
                data={
                    "id": str(allocation.id),
                    "account_id": str(allocation.account_id),
                    "workspace_id": str(allocation.workspace_id) if allocation.workspace_id else None,
                    "department_id": str(allocation.department_id) if allocation.department_id else None,
                    "fiscal_year": allocation.fiscal_year,
                    "budget_type": allocation.budget_type,
                    "total_budget": float(allocation.total_budget),
                    "allocated_amount": float(allocation.allocated_amount or 0),
                    "reserved": float(allocation.reserved or 0),
                    "available_budget": float(allocation.available_budget),
                    "currency": allocation.currency or "INR",
                    "entity_type": allocation.entity_type,
                    "entity_id": str(allocation.entity_id) if allocation.entity_id else None,
                }
            )

        except Exception as exc:
            logger.error(
                f"Failed to find or create BudgetAllocation for {entity_type}",
                extra={
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "fiscal_year": fiscal_year,
                },
                exc_info=True,
            )
            return ServiceResult.error_result(
                message=f"Failed to find or create BudgetAllocation: {exc}",
                errors=["UNEXPECTED_ERROR", str(exc)]
            )

    async def _ensure_unbudgeted_aop_project_budget_allocation(
        self,
        proposal: CapExProposal,
        fiscal_year: int,
        created_by: UUID,
    ) -> ServiceResult:
        """
        Find or create the project-scoped BudgetAllocation for an unbudgeted proposal
        that is linked to an AOP project.

        Without this, reserves/allocations hit the department pool (aop_project_id NULL),
        so the Budget IQ table shows no project number and misleading available amounts.
        """
        from sqlalchemy.exc import IntegrityError

        from core_platform.entities.finance.budget_allocation import BudgetAllocation
        from core_platform.utils.currency_utils import to_display

        pid = proposal.aop_project_id
        if not pid:
            return ServiceResult.error_result(
                message="No aop_project_id on proposal",
                errors=["NO_AOP_PROJECT"],
            )

        existing = await self._budget_repo.find_by_aop_project_and_year(
            aop_project_id=pid,
            fiscal_year=fiscal_year,
        )
        if existing:

            def _row_data(alloc: BudgetAllocation) -> Dict[str, Any]:
                return {
                    "id": str(alloc.id),
                    "account_id": str(alloc.account_id),
                    "workspace_id": str(alloc.workspace_id) if alloc.workspace_id else None,
                    "department_id": str(alloc.department_id) if alloc.department_id else None,
                    "fiscal_year": alloc.fiscal_year,
                    "budget_type": alloc.budget_type,
                    "total_budget": float(alloc.total_budget),
                    "allocated_amount": float(alloc.allocated_amount or 0),
                    "reserved": float(alloc.reserved or 0),
                    "available_budget": float(alloc.available_budget),
                    "currency": alloc.currency or "INR",
                    "entity_type": alloc.entity_type,
                    "entity_id": str(alloc.entity_id) if alloc.entity_id else None,
                    "aop_project_id": str(alloc.aop_project_id) if alloc.aop_project_id else None,
                }

            return ServiceResult.success_result(
                message="BudgetAllocation found",
                data=_row_data(existing),
            )

        project = await self._aop_repo.find_by_id(pid, account_id=proposal.account_id)
        if not project:
            return ServiceResult.error_result(
                message="AOP project not found for account",
                errors=["AOP_PROJECT_NOT_FOUND"],
            )

        year = await self._aop_year_repo.find_by_project_and_year(pid, fiscal_year)

        currency_code = project.currency or "INR"
        currency_unit = "LACS" if currency_code.upper() == "INR" else currency_code

        planned_abs = Decimal(str(year.planned or 0)) if year else Decimal(0)
        alloc_abs = Decimal(str(year.allocated_amount or 0)) if year else Decimal(0)
        res_abs = Decimal(str(year.reserved_amount or 0)) if year else Decimal(0)

        total_budget = to_display(planned_abs, currency_unit)
        allocated_from_aop = to_display(alloc_abs, currency_unit)
        reserved_from_aop = to_display(res_abs, currency_unit)

        budget_alloc = BudgetAllocation(
            account_id=project.account_id,
            workspace_id=project.workspace_id,
            department_id=project.department_id,
            entity_type="Project",
            entity_id=project.id,
            fiscal_year=fiscal_year,
            budget_type="capex",
            category="project_budget",
            total_budget=total_budget,
            allocated_amount=allocated_from_aop,
            reserved=reserved_from_aop,
            spent_amount=Decimal(0),
            currency=currency_unit,
            is_active=True,
            aop_project_id=project.id,
            description=f"Budget for AOP Project: {project.name} ({project.project_no})",
            created_by=created_by,
            updated_by=created_by,
        )

        try:
            async with self.session.begin_nested():
                self.session.add(budget_alloc)
                await self.session.flush()
        except IntegrityError:
            existing = await self._budget_repo.find_by_aop_project_and_year(
                aop_project_id=pid,
                fiscal_year=fiscal_year,
            )
            if existing:
                return ServiceResult.success_result(
                    message="BudgetAllocation found after concurrent create",
                    data={
                        "id": str(existing.id),
                        "account_id": str(existing.account_id),
                        "workspace_id": str(existing.workspace_id) if existing.workspace_id else None,
                        "department_id": str(existing.department_id) if existing.department_id else None,
                        "fiscal_year": existing.fiscal_year,
                        "budget_type": existing.budget_type,
                        "total_budget": float(existing.total_budget),
                        "allocated_amount": float(existing.allocated_amount or 0),
                        "reserved": float(existing.reserved or 0),
                        "available_budget": float(existing.available_budget),
                        "currency": existing.currency or "INR",
                        "entity_type": existing.entity_type,
                        "entity_id": str(existing.entity_id) if existing.entity_id else None,
                        "aop_project_id": str(existing.aop_project_id) if existing.aop_project_id else None,
                    },
                )
            return ServiceResult.error_result(
                message="BudgetAllocation insert conflict and row still missing",
                errors=["INTEGRITY_ERROR"],
            )

        try:
            from core_platform.services.audit.entity_audit_writers import write_budget_allocation_audit

            await write_budget_allocation_audit(
                session=self.session,
                allocation=budget_alloc,
                action="create",
                performed_by=created_by,
            )
        except Exception as e:
            logger.warning(
                "Entity audit write failed (budget still created): %s",
                e,
                exc_info=True,
            )

        logger.info(
            "✓ Ensured project-scoped BudgetAllocation for unbudgeted proposal",
            extra={
                "allocation_id": str(budget_alloc.id),
                "aop_project_id": str(pid),
                "fiscal_year": fiscal_year,
            },
        )

        return ServiceResult.success_result(
            message="BudgetAllocation created",
            data={
                "id": str(budget_alloc.id),
                "account_id": str(budget_alloc.account_id),
                "workspace_id": str(budget_alloc.workspace_id) if budget_alloc.workspace_id else None,
                "department_id": str(budget_alloc.department_id) if budget_alloc.department_id else None,
                "fiscal_year": budget_alloc.fiscal_year,
                "budget_type": budget_alloc.budget_type,
                "total_budget": float(budget_alloc.total_budget),
                "allocated_amount": float(budget_alloc.allocated_amount or 0),
                "reserved": float(budget_alloc.reserved or 0),
                "available_budget": float(budget_alloc.available_budget),
                "currency": budget_alloc.currency or "INR",
                "entity_type": budget_alloc.entity_type,
                "entity_id": str(budget_alloc.entity_id) if budget_alloc.entity_id else None,
                "aop_project_id": str(budget_alloc.aop_project_id) if budget_alloc.aop_project_id else None,
            },
        )

    async def _create_budget_allocation_for_aop_project(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID],
        aop_project_id: UUID,
        department_id: Optional[UUID],
        fiscal_year: int,
        planned_amount: Decimal,
        allocated_amount: Decimal,
        created_by: UUID,
    ) -> ServiceResult:
        """
        Create BudgetAllocation for an AOP project year.

        This is used when BudgetAllocation doesn't exist (should be created during AOP upload,
        but we create it here as a fallback).

        Args:
            account_id: Account ID
            workspace_id: Workspace ID (optional)
            aop_project_id: AOP Project ID
            department_id: Department ID (optional)
            fiscal_year: Fiscal year
            planned_amount: Planned budget from AOPProjectYear
            allocated_amount: Allocated amount from AOPProjectYear
            created_by: User ID creating the allocation

        Returns:
            ServiceResult with BudgetAllocation data
        """
        from core_platform.entities.finance.budget_allocation import BudgetAllocation

        try:
            logger.info(
                "Creating BudgetAllocation for AOP project",
                extra={
                    "aop_project_id": str(aop_project_id),
                    "fiscal_year": fiscal_year,
                    "planned_amount": str(planned_amount),
                },
            )

            allocation = BudgetAllocation(
                account_id=account_id,
                workspace_id=workspace_id,
                department_id=department_id,
                entity_type="AOPProject",
                entity_id=aop_project_id,
                aop_project_id=aop_project_id,
                fiscal_year=fiscal_year,
                budget_type="capex",
                category="project_budget",
                total_budget=planned_amount,
                allocated_amount=allocated_amount,
                reserved=Decimal("0"),
                committed_amount=Decimal("0"),
                spent_amount=Decimal("0"),
                currency="INR",
                is_active=True,
                created_by=created_by,
                updated_by=created_by,
            )

            self.session.add(allocation)
            await self.session.flush()  # Flush to get the ID

            logger.info(
                "✓ Created BudgetAllocation for AOP project",
                extra={
                    "allocation_id": str(allocation.id),
                    "aop_project_id": str(aop_project_id),
                },
            )

            return ServiceResult.success_result(
                message="BudgetAllocation created",
                data={
                    "id": str(allocation.id),
                    "account_id": str(allocation.account_id),
                    "workspace_id": str(allocation.workspace_id) if allocation.workspace_id else None,
                    "department_id": str(allocation.department_id) if allocation.department_id else None,
                    "fiscal_year": allocation.fiscal_year,
                    "budget_type": allocation.budget_type,
                    "total_budget": float(allocation.total_budget),
                    "allocated_amount": float(allocation.allocated_amount or 0),
                    "reserved": float(allocation.reserved or 0),
                    "available_budget": float(allocation.available_budget),
                    "currency": allocation.currency or "INR",
                    "aop_project_id": str(allocation.aop_project_id) if allocation.aop_project_id else None,
                }
            )

        except Exception as exc:
            logger.error(
                "Failed to create BudgetAllocation for AOP project",
                extra={
                    "aop_project_id": str(aop_project_id),
                    "fiscal_year": fiscal_year,
                },
                exc_info=True,
            )
            return ServiceResult.error_result(
                message=f"Failed to create BudgetAllocation: {exc}",
                errors=["UNEXPECTED_ERROR", str(exc)]
            )

    async def _update_budget_on_proposal_update(
        self,
        proposal: CapExProposal,
        old_amount: Decimal,
        new_amount: Decimal,
        updated_by: UUID
    ) -> None:
        """
        Adjust budget reservation when an editable proposal changes amount.
        """
        logger.info("=" * 80)
        logger.info("💰 UPDATING BUDGET RESERVATION ON PROPOSAL AMOUNT CHANGE")
        logger.info("=" * 80)
        logger.info(f"  Proposal ID: {proposal.id}")
        logger.info(f"  Proposal No: {proposal.proposal_no}")
        logger.info(f"  Status: {proposal.status}")
        logger.info(f"  Old Amount: ₹{old_amount:,.2f} {proposal.currency}")
        logger.info(f"  New Amount: ₹{new_amount:,.2f} {proposal.currency}")

        if proposal.status not in ["returned", "on_hold"]:
            logger.info(
                f"  ⏭️ Skipped budget adjustment for status '{proposal.status}' "
                f"(only returned/on_hold adjust reserved budget; drafts have no reservation)",
                extra={"proposal_id": str(proposal.id)},
            )
            return

        # Work directly in account currency unit - NO conversion to absolute rupees
        amount_diff = new_amount - old_amount

        if amount_diff == 0:
            logger.info("  No budget adjustment required (amount unchanged)")
            return

        logger.info(
            f"  Difference: {amount_diff:,.2f} {proposal.currency or 'Lacs'}"
        )
        logger.info("")

        try:
            fiscal_year_value = proposal.fiscal_year
            fiscal_year_int = (
                fiscal_year_value
                if isinstance(fiscal_year_value, int)
                else int(str(fiscal_year_value).split("-")[0])
            )

            filter_kwargs = {
                "account_id": proposal.account_id,
                "workspace_id": proposal.workspace_id,
                "department_id": proposal.department_id,
                "fiscal_year": fiscal_year_int,
                "aop_project_id": proposal.aop_project_id,
                "is_active": True,
            }

            allocation = await self._budget_repo.find_one(**filter_kwargs)

            if not allocation:
                logger.warning(
                    "⚠️ No budget allocation found for proposal adjustment",
                    extra={"proposal_id": str(proposal.id)},
                )
                return

            await self.budget_mutation_service.adjust_reserved_proposal_budget(
                proposal_id=proposal.id,
                allocation_id=allocation.id,
                old_amount=old_amount,  # In account currency unit
                new_amount=new_amount,  # In account currency unit
                adjusted_by=updated_by,
                aop_project_id=proposal.aop_project_id,
                fiscal_year=fiscal_year_int,
                notes=(
                    f"Proposal {proposal.proposal_no or proposal.id} amount updated"
                ),
            )

            logger.info(
                "✅ Budget reservation adjusted",
                extra={
                    "proposal_id": str(proposal.id),
                    "allocation_id": str(allocation.id),
                    "amount_diff": str(amount_diff),
                },
            )

        except Exception:  # pragma: no cover - defensive logging
            logger.error(
                "❌ Failed to adjust budget reservation",
                extra={"proposal_id": str(proposal.id)},
                exc_info=True,
            )

    async def _release_budget_on_proposal_deletion(
        self,
        proposal: CapExProposal,
        released_by: UUID,
        reason: Optional[str] = None,
    ) -> None:
        """
        Release any outstanding reservation when a draft/returned proposal is removed.
        """
        logger.info("=" * 80)
        logger.info("💸 RELEASING BUDGET ON PROPOSAL DELETION")
        logger.info("=" * 80)
        logger.info(f"  Proposal ID: {proposal.id}")
        logger.info(f"  Proposal No: {proposal.proposal_no}")
        logger.info(f"  Status: {proposal.status}")

        allowed_statuses = {"draft", "pending_approval", "submitted", "returned"}
        if proposal.status not in allowed_statuses:
            logger.info(
                f"  ⏭️ Skipped release for status '{proposal.status}'",
                extra={"proposal_id": str(proposal.id)},
            )
            return

        try:
            # Use find_by_proposal_context which properly handles None values
            from core_platform.utils.fiscal_year import get_current_fiscal_year

            fiscal_year_int = get_current_fiscal_year()

            allocation = await self._budget_repo.find_by_proposal_context(
                account_id=proposal.account_id,
                workspace_id=proposal.workspace_id,
                department_id=proposal.department_id,
                aop_project_id=proposal.aop_project_id,
                fiscal_year=fiscal_year_int,
                playbook_id=proposal.playbook_id
            )

            if not allocation:
                logger.warning(
                    f"⚠️ No budget allocation found while releasing proposal | "
                    f"account_id={proposal.account_id}, fiscal_year={fiscal_year_int}, "
                    f"department_id={proposal.department_id}, aop_project_id={proposal.aop_project_id}, "
                    f"workspace_id={proposal.workspace_id}",
                    extra={"proposal_id": str(proposal.id)},
                )
                return

            await self.budget_mutation_service.release_proposal_budget(
                proposal_id=proposal.id,
                allocation_id=allocation.id,
                released_by=released_by,
                reason=reason
                or f"Proposal {proposal.proposal_no or proposal.id} deleted/cancelled",
                aop_project_id=proposal.aop_project_id,
                fiscal_year=fiscal_year_int,  # Use current fiscal year, not proposal.fiscal_year
            )

            logger.info(
                "✅ Released proposal reservation",
                extra={
                    "proposal_id": str(proposal.id),
                    "allocation_id": str(allocation.id),
                },
            )

        except Exception:  # pragma: no cover - defensive logging
            logger.error(
                "❌ Failed to release proposal reservation",
                extra={"proposal_id": str(proposal.id)},
                exc_info=True,
            )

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
                aop_years = await aop_year_repo.list_by_project(aop_project_id)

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
        5. Allow None for maximum flexibility (no hardcoded fallback)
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

        # Strategy 5: Allow None (most flexible - let business logic decide)
        # No hardcoded "General" fallback - department should be explicitly set or remain None
        self.logger.info("No department resolved, allowing None for maximum flexibility")
        return None

    async def _enrich_initiator_selections(
        self,
        initiator_selections: List[Dict[str, Any]],
        currency_unit: str
    ) -> List[Dict[str, Any]]:
        """
        Enrich initiator selections with department and project metadata.

        Args:
            initiator_selections: Raw selections from proposal
            currency_unit: Currency unit for the selections

        Returns:
            Enriched selections with full metadata
        """
        enriched = []
        aop_repo = AOPProjectRepository(self.session)
        dept_repo = DepartmentRepository(self.session)

        for selection in initiator_selections:
            if isinstance(selection, dict):
                project_id = selection.get('project_id')
                aop_project_id = selection.get('aop_project_id') or selection.get('project_id')
                department_id = selection.get('department_id')
                project_name = selection.get('project_name', '')
                department_name = selection.get('department_name', '')
                department_code = selection.get('department_code', '')
                project_no = selection.get('project_no', '')
            else:
                project_id = getattr(selection, 'project_id', None)
                aop_project_id = getattr(selection, 'aop_project_id', None) or getattr(selection, 'project_id', None)
                department_id = getattr(selection, 'department_id', None)
                project_name = getattr(selection, 'project_name', '')
                department_name = getattr(selection, 'department_name', '')
                department_code = getattr(selection, 'department_code', '')
                project_no = getattr(selection, 'project_no', '')

            if aop_project_id:
                try:
                    aop_project = await aop_repo.get_by_id(UUID(str(aop_project_id)))
                    if aop_project:
                        project_name = aop_project.name or project_name
                        project_no = aop_project.project_no or project_no
                        if aop_project.department_id:
                            department_id = aop_project.department_id
                except Exception as e:
                    self.logger.warning(f"Failed to load AOP project {aop_project_id}: {e}")

            if department_id:
                try:
                    department = await dept_repo.get_by_id(UUID(str(department_id)))
                    if department:
                        department_name = department.name or department_name
                        department_code = department.code or department_code
                except Exception as e:
                    self.logger.warning(f"Failed to load department {department_id}: {e}")

            enriched_selection = {
                'project_id': str(project_id) if project_id else None,
                'aop_project_id': str(aop_project_id) if aop_project_id else None,
                'project_name': project_name,
                'project_no': project_no,
                'department_id': str(department_id) if department_id else None,
                'department_name': department_name,
                'department_code': department_code,
                'amount': selection.get('amount') if isinstance(selection, dict) else getattr(selection, 'amount', 0),
                'amount_display': selection.get('amount_display') or selection.get('amount') if isinstance(selection, dict) else getattr(selection, 'amount_display', None) or getattr(selection, 'amount', 0),
            }
            enriched.append(enriched_selection)

        selections_with_dept = sum(1 for s in enriched if s.get('department_id'))
        self.logger.info(
            f"✅ Enriched {len(enriched)} selections: {selections_with_dept} with department_id, "
            f"{len(enriched) - selections_with_dept} without department_id"
        )

        return enriched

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

        # Filter out fields that are passed explicitly as constructor arguments
        # Note: API-level fields like idempotency_key are already filtered by contract.to_service_dict()
        explicit_fields = {
            'name', 'description', 'amount', 'category', 'priority', 'justification',
            'account_id', 'workspace_id', 'aop_project_id', 'department_id',
            'status', 'proposal_no', 'fiscal_year', 'created_by', 'currency',
            # Dual-value helper fields should not be passed to the ORM constructor
            'total_budget_abs', 'total_budget_display_value', 'total_budget_currency_unit',
            'budget_available_abs', 'budget_available_display_value', 'budget_available_currency_unit',
            'budget_reserved_abs', 'budget_reserved_display_value', 'budget_reserved_currency_unit',
            'budget_allocated_abs', 'budget_allocated_display_value', 'budget_allocated_currency_unit',
            # Cross-util selections stored in CrossUtilizationRequest, not Proposal
            'cross_util_initiator_selections',
        }
        filtered_additional = {
            k: v for k, v in additional_data.items()
            if k not in explicit_fields
        }

        # Extract cross-util data for creating CrossUtilizationRequest
        # Note: cross_util_initiator_selections is in explicit_fields, so it's excluded from filtered_additional
        # We need to extract it directly from additional_data before filtering
        cross_util_type = filtered_additional.get('cross_util_type')
        cross_util_initiator_selections = additional_data.get('cross_util_initiator_selections')

        # Log for debugging
        self.logger.info(
            f"🔍 Cross-util check: type={cross_util_type}, "
            f"has_selections={bool(cross_util_initiator_selections)}, "
            f"selections_count={len(cross_util_initiator_selections) if cross_util_initiator_selections else 0}, "
            f"selections_data={cross_util_initiator_selections}"
        )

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

        # Extract playbook_id from filtered_additional if present (should be there from router)
        playbook_id = filtered_additional.pop('playbook_id', None)
        if not playbook_id:
            self.logger.warning(
                "playbook_id not provided in proposal data - this should come from router context",
                extra={
                    'account_id': str(account_id),
                    'workspace_id': str(workspace_id),
                    'proposal_name': name
                }
            )
            # For backward compatibility, try to get from additional_data
            playbook_id = additional_data.get('playbook_id')

        if not playbook_id:
            return ServiceResult.error_result(
                message="playbook_id is required for proposal creation",
                errors=["MISSING_PLAYBOOK_ID"]
            )

        # Prefer client/playbook FY; fall back to calendar FY (April–March convention)
        from core_platform.utils.fiscal_year import get_current_fiscal_year

        fy_raw = additional_data.get("fiscal_year")
        if fy_raw is not None:
            try:
                fiscal_year = int(fy_raw)
            except (TypeError, ValueError):
                fiscal_year = get_current_fiscal_year()
        else:
            fiscal_year = get_current_fiscal_year()

        proposal = CapExProposal(
            name=name,
            description=description,
            amount=requested_amount,
            currency=currency,
            category=category,
            priority=priority,
            justification=justification,
            account_id=account_id,
            workspace_id=workspace_id,
            aop_project_id=aop_project_id,
            department_id=resolved_department_id,
            status="draft",
            proposal_no=proposal_no,
            fiscal_year=fiscal_year,
            created_by=created_by,
            playbook_id=playbook_id,
            **filtered_additional
        )

        session.add(proposal)
        await session.flush()  # Flush to get proposal.id

        # Create CrossUtilizationRequest immediately if cross-util proposal
        # Create even for drafts without selections (selections can be added later)
        # Skip if cross_util_type is None, empty string, or 'none'
        if cross_util_type and cross_util_type not in (None, '', 'none'):
            cross_util_service = CrossUtilizationService(session)

            # BUG FIX: currency is currency code ("INR"), not unit ("LACS")
            currency_code = currency or "INR"
            if currency_code == "INR":
                currency_unit = "LACS"
            else:
                currency_unit = currency_code

            requested_amount_absolute = to_absolute(requested_amount, currency_unit)

            # Enrich selections if provided, otherwise use empty list
            enriched_selections = []
            if cross_util_initiator_selections:
                self.logger.info(
                    f"🔍 Enriching {len(cross_util_initiator_selections)} selections before creating CrossUtilRequest"
                )
                enriched_selections = await self._enrich_initiator_selections(
                    cross_util_initiator_selections,
                    currency_unit  # Pass currency unit, not code
                )
                self.logger.info(
                    f"🔍 After enrichment: {len(enriched_selections)} selections ready for storage"
                )
            else:
                self.logger.info("⚠️ No selections provided - creating CrossUtilRequest without selections")

            self.logger.info(
                f"🔍 Creating CrossUtilRequest with initiator_selections={bool(enriched_selections)}, "
                f"count={len(enriched_selections) if enriched_selections else 0}"
            )
            cross_util_request = await cross_util_service.create_request(
                account_id=account_id,
                workspace_id=workspace_id,
                playbook_id=playbook_id,
                triggering_entity_type='CapExProposal',
                triggering_entity_id=proposal.id,
                requesting_entity_type='Department',
                requesting_entity_id=resolved_department_id,
                fiscal_year=proposal.fiscal_year,
                request_type=cross_util_type,
                requested_amount=requested_amount_absolute,
                justification=justification or f"Budget shortfall for proposal {proposal_no}",
                initiated_by=created_by,
                requesting_department_id=resolved_department_id,
                initiator_selections=enriched_selections if enriched_selections else (cross_util_initiator_selections if cross_util_initiator_selections else None),
                currency_unit=currency
            )
            await session.flush()  # Flush to ensure CrossUtilizationRequest is persisted
            await session.refresh(proposal)  # Refresh to load cross_util_request relationship
            self.logger.info(f"✅ Created CrossUtilizationRequest {cross_util_request.id} for proposal {proposal.id} (draft: {proposal.status == 'draft'})")

        # NOTE: Budget reservation is intentionally NOT done at draft-create time.
        # Reserving budget happens only when the proposal is actually submitted
        # (via WorkflowSubmissionService.submit_proposal_to_workflow) so that
        # "Save as Draft" does not affect the available budget numbers.

        # Write to entity audit table (capex_proposal_audits) for Version History
        try:
            await self._write_proposal_entity_audit(
                session=session,
                proposal=proposal,
                action="create",
                performed_by=created_by
            )
        except Exception as e:
            logger.warning(f"Entity audit write failed (proposal still created): {e}", exc_info=True)

        return ServiceResult.success_result(
            message="Proposal created successfully",
            data=proposal
        )

    async def get_proposal(
        self,
        proposal_id: UUID,
        workspace_id: Optional[UUID] = None,
        session: Optional[AsyncSession] = None,
        account_id: Optional[UUID] = None,
        restrict_to_department_ids: Optional[List[UUID]] = None,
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

        if proposal and restrict_to_department_ids is not None:
            if (
                proposal.department_id is None
                or proposal.department_id not in restrict_to_department_ids
            ):
                return None

        return proposal

    async def get_proposal_with_result(
        self,
        proposal_id: UUID,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None,
        restrict_to_department_ids: Optional[List[UUID]] = None,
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
        proposal = await self.get_proposal(
            proposal_id,
            workspace_id,
            None,
            account_id,
            restrict_to_department_ids=restrict_to_department_ids,
        )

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

    async def get_proposal_by_number_with_result(
        self,
        proposal_no: str,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None,
        restrict_to_department_ids: Optional[List[UUID]] = None,
    ) -> ServiceResult[CapExProposal]:
        """
        Get a CapEx proposal by its proposal number - ServiceResult wrapper.

        This is useful for agent tools that only know the human-friendly proposal
        number (e.g., CEO_OFFICE-2025-006) instead of the internal UUID.
        """
        if not account_id:
            return ServiceResult.error_result(
                message="Account context is required to look up proposals by number",
                errors=["MISSING_ACCOUNT_ID"],
            )

        proposal = await self._proposal_repo.find_by_proposal_no(
            proposal_no=proposal_no,
            account_id=account_id,
        )

        if not proposal:
            return ServiceResult.error_result(
                message=f"Proposal with number {proposal_no} not found",
                errors=["PROPOSAL_NOT_FOUND"],
            )

        if workspace_id and proposal.workspace_id and proposal.workspace_id != workspace_id:
            return ServiceResult.error_result(
                message="Proposal does not belong to the current workspace",
                errors=["WORKSPACE_MISMATCH"],
            )

        if restrict_to_department_ids is not None:
            if (
                proposal.department_id is None
                or proposal.department_id not in restrict_to_department_ids
            ):
                return ServiceResult.error_result(
                    message=f"Proposal with number {proposal_no} not found",
                    errors=["PROPOSAL_NOT_FOUND"],
                )

        enriched_proposals = await self._enrich_proposals_batch([proposal])
        enriched_proposal = enriched_proposals[0] if enriched_proposals else proposal

        return ServiceResult.success_result(
            message="Proposal retrieved successfully",
            data=enriched_proposal,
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

    async def get_matching_proposal_by_name(
        self,
        proposal_name: str,
        account_id: UUID,
        workspace_id: Optional[UUID] = None
    ) -> Optional[CapExProposal]:
        """
        Find a proposal by name using case-insensitive matching.

        Uses the list_proposals method to retrieve all proposals and finds
        the first one matching the given name (case-insensitive substring match).

        Args:
            proposal_name: Name or partial name to search for (case-insensitive)
            account_id: Account ID to filter proposals
            workspace_id: Optional workspace ID to filter proposals

        Returns:
            CapExProposal entity if found, None otherwise
        """
        try:
            logger.info(f"Searching for proposal with name: {proposal_name} in workspace: {workspace_id}")

            # Get all proposals using list_proposals
            proposals_result = await self.list_proposals(
                account_id=account_id,
                workspace_id=workspace_id,
                limit=100  # Match the limit used in GetProposalDetailsTool
            )

            if not proposals_result.success:
                logger.error(f"Error fetching proposals: {proposals_result.message}")
                return None

            proposals = proposals_result.data.get('items', []) if proposals_result.data else []

            # Find proposal by name (case-insensitive bidirectional substring search)
            matching_proposals = []
            for p in proposals:
                # Handle nested proposal structure - proposals come from enriched data
                proposal_entity = p.get('proposal')
                if proposal_entity:
                    title = getattr(proposal_entity, 'name', '').lower()
                    # Bidirectional match: search term in title OR title in search term
                    if proposal_name.lower() in title or title in proposal_name.lower():
                        matching_proposals.append(proposal_entity)

            if matching_proposals:
                # Return the first match (most relevant based on list order)
                logger.info(f"Found {len(matching_proposals)} matching proposal(s), returning first match")
                return matching_proposals[0]

            logger.info(f"No proposals found matching name: {proposal_name}")
            return None

        except Exception as e:
            logger.error(f"Error searching for proposal by name: {e}", exc_info=True)
            return None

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
        department_ids: Optional[List[UUID]] = None,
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
                department_ids=department_ids,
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
                category=category,
                department_id=department_id,
                department_ids=department_ids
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
                message=f"Failed to list proposals: {str(e)}",
                errors=["LIST_PROPOSALS_ERROR"]
            )

    @log_timing("get_metadata")
    async def get_metadata(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        department_ids: Optional[List[UUID]] = None,
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get metadata for filtering proposals.

        Args:
            account_id: Account UUID
            workspace_id: Optional workspace UUID for filtering
            department_ids: When set (non-admin), restrict aggregates to proposals in these departments

        Returns:
            ServiceResult with metadata dictionary
        """
        try:
            metadata = await self._proposal_repo.get_filter_metadata(
                account_id=account_id,
                workspace_id=workspace_id,
                department_ids=department_ids,
            )

            return ServiceResult.success_result(
                message="Proposal metadata retrieved successfully",
                data=metadata
            )
        except Exception as e:
            logger.error(f"Error getting proposal metadata: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to get proposal metadata: {str(e)}",
                errors=["GET_METADATA_ERROR"]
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

        # Only allow non-system updates if proposal is in draft, returned, or on_hold status
        # (on_hold is unlocked so initiator/GM can edit and attach documents)
        if not is_system_update and proposal.status not in ["draft", "returned", "on_hold"]:
            logger.warning(f"[STATUS CHECK] Cannot update proposal in {proposal.status} status")
            raise ValueError(f"Cannot update proposal in {proposal.status} status")

        # Track amount changes for budget adjustment
        old_amount = proposal.amount if hasattr(proposal, 'amount') else None
        amount_changed = False

        # Extract cross_util_initiator_selections for separate handling
        cross_util_selections = updates.pop('cross_util_initiator_selections', None)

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

        # Update CrossUtilizationRequest selections if provided
        if cross_util_selections is not None and proposal.cross_util_request:
            from core_platform.services.finance.capex.budget.selection_update_service import SelectionUpdateService
            selection_service = SelectionUpdateService(self.session)

            enriched_selections = await self._enrich_initiator_selections(
                cross_util_selections,
                proposal.currency or "Lacs"
            )

            await selection_service.update_selections(
                request_id=proposal.cross_util_request.id,
                new_selections=enriched_selections,
                currency_unit=proposal.currency or "Lacs",
                updated_by=updated_by,
                resolver='initiator',
                action='updated'
            )
            self.logger.info(f"✅ Updated CrossUtilizationRequest selections for proposal {proposal.id}")
        elif cross_util_selections is not None and not proposal.cross_util_request:
            self.logger.warning(f"⚠️ Cannot update selections: CrossUtilizationRequest not found for proposal {proposal.id}")

        # Update budget allocation if amount changed
        if amount_changed and old_amount is not None:
            await self._update_budget_on_proposal_update(
                proposal=proposal,
                old_amount=old_amount,
                new_amount=proposal.amount,
                updated_by=updated_by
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

        # Write to entity audit table (capex_proposal_audits) for Version History
        try:
            await self._write_proposal_entity_audit(
                session=session,
                proposal=proposal,
                action="update",
                performed_by=updated_by
            )
        except Exception as e:
            logger.warning(f"Entity audit write failed (update still succeeded): {e}", exc_info=True)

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
    # Audit Trail Methods
    # ============================================================================

    async def _write_proposal_entity_audit(
        self,
        session: AsyncSession,
        proposal: CapExProposal,
        action: str,
        performed_by: UUID,
        old_values: Optional[Dict[str, Any]] = None
    ) -> None:
        """
        Write one row to capex_proposal_audits for Version History.
        Non-blocking: log and skip on error so create/update still succeed.
        """
        from uuid import uuid4
        from core_platform.entities.audit.finance.capex.capex_proposal import CapExProposalAudit

        # Build new_values snapshot (JSON-serializable)
        def _snapshot(p: CapExProposal) -> Dict[str, Any]:
            return {
                "id": str(p.id),
                "name": p.name,
                "proposal_no": p.proposal_no,
                "status": p.status,
                "amount": float(p.amount) if p.amount is not None else None,
                "currency": getattr(p, "currency", None),
                "category": p.category,
                "priority": p.priority,
                "workspace_id": str(p.workspace_id) if p.workspace_id else None,
                "account_id": str(p.account_id) if p.account_id else None,
                "created_by": str(p.created_by) if p.created_by else None,
                "department_id": str(p.department_id) if p.department_id else None,
                "aop_project_id": str(p.aop_project_id) if p.aop_project_id else None,
                "playbook_id": str(p.playbook_id) if getattr(p, "playbook_id", None) else None,
            }

        # workspace_id required on entity; use zero UUID for account-level
        _ZERO = UUID("00000000-0000-0000-0000-000000000000")
        ws_id = proposal.workspace_id if proposal.workspace_id else _ZERO

        from core_platform.services.audit.entity_audit_writers import safe_audit_write
        audit = CapExProposalAudit(
            id=uuid4(),
            entity_id=proposal.id,
            proposal_id=proposal.id,
            proposal_no=proposal.proposal_no,
            action=action,
            performed_by=performed_by,
            performed_at=datetime.now(timezone.utc),
            old_values=old_values,
            new_values=_snapshot(proposal),
            workspace_id=ws_id,
            account_id=proposal.account_id,
            playbook_id=getattr(proposal, "playbook_id", None),
        )
        await safe_audit_write(session, audit)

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

        # Draft creation does NOT reserve budget — record the creation event
        # with zero budget movement. Reservation happens on submit.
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
            before_reserved=Decimal(0),
            after_reserved=Decimal(0),
            before_allocated=Decimal(0),
            after_allocated=Decimal(0),
            before_available=Decimal(0),
            after_available=Decimal(0),
            cross_util_request_id=None,
            performed_by=created_by,
            performed_at=datetime.now(),
            reason=f"Proposal created as draft by {creator_name} (no budget reserved yet)",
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
                proposal=proposal,
                released_by=deleted_by,
                reason="Proposal deleted"
            )

            # Delete CrossUtilizationRequest if exists
            if proposal.cross_util_request:
                from core_platform.repositories.finance.capex.budget.cross_utilization_request import (
                    CrossUtilizationRequestRepository
                )
                cross_util_repo = CrossUtilizationRequestRepository(self.session)
                await cross_util_repo.delete_by_id(proposal.cross_util_request.id, soft=True)
                self.logger.info(f"✅ Deleted CrossUtilizationRequest {proposal.cross_util_request.id} for proposal {proposal_id}")

            # Create audit trail for deletion (non-blocking)
            try:
                await self._create_proposal_deletion_audit_trail(
                    proposal=proposal,
                    deleted_by=deleted_by
                )
            except Exception as e:
                logger.warning(f"Audit trail creation failed (deletion still succeeded): {e}")

            # Actually delete the proposal from database (soft delete via deleted_at timestamp)
            # Note: This properly deletes the record, not just changing status
            # Only draft/returned proposals can be deleted, so this is safe
            await self._proposal_repo.delete(proposal_id)

            logger.info(
                f"✅ Proposal {proposal_id} deleted successfully",
                extra={
                    "proposal_id": str(proposal_id),
                    "proposal_no": proposal.proposal_no,
                    "deleted_by": str(deleted_by)
                }
            )

            return ServiceResult.success_result(
                message="Proposal deleted successfully",
                data={
                    "proposal_id": str(proposal_id),
                    "deleted": True,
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

        # Fetch attachment counts for all proposals in batch
        from core_platform.repositories.finance.capex.proposal.attachment_repository import AttachmentRepository
        attachment_repo = AttachmentRepository(self.session)
        proposal_ids = [p.id for p in proposals]
        account_id = proposals[0].account_id if proposals else None
        if account_id and proposal_ids:
            attachment_counts = await attachment_repo.get_attachment_counts_for_proposals(
                proposal_ids=proposal_ids,
                account_id=account_id
            )
        else:
            attachment_counts = {p.id: 0 for p in proposals}

        # ========================================
        # Batch fetch all required data in parallel
        # ========================================

        # Resolve final approver / completion time from workflow when proposal row is missing them
        from sqlalchemy import and_, select
        from core_platform.entities.workflow.step_run import StepRun
        from core_platform.constants import STEP_STATUS_COMPLETED

        wr_ids = list(
            {
                p.workflow_run_id
                for p in proposals
                if p.status == "approved"
                and p.workflow_run_id
                and (not p.approved_by or not p.approved_at)
            }
        )
        final_actor_by_wr = {}
        final_completed_at_by_wr = {}
        if wr_ids:
            stmt = (
                select(
                    StepRun.workflow_run_id,
                    StepRun.actor_id,
                    StepRun.sequence,
                    StepRun.completed_at,
                )
                .where(
                    and_(
                        StepRun.workflow_run_id.in_(wr_ids),
                        StepRun.step_type.in_(["approval", "approval_chain"]),
                        StepRun.status == STEP_STATUS_COMPLETED,
                        StepRun.actor_id.isnot(None),
                    )
                )
                .order_by(StepRun.workflow_run_id, StepRun.sequence.desc())
            )
            res = await self.session.execute(stmt)
            seen_wr: set = set()
            for row in res:
                wr_id = row.workflow_run_id
                if wr_id in seen_wr:
                    continue
                seen_wr.add(wr_id)
                final_actor_by_wr[wr_id] = row.actor_id
                final_completed_at_by_wr[wr_id] = row.completed_at
                if row.actor_id:
                    user_ids.add(row.actor_id)

        # ✅ Use mixins for batch fetching (reusable across all services)
        users_map = await self.batch_fetch_users(user_ids)
        departments_map = await self.batch_fetch_departments(department_ids)

        # Batch fetch budget info for AOP projects using AOPProjectYear as source of truth
        budget_info_map = {}
        if aop_project_ids:
            import asyncio
            from core_platform.services.finance.capex.budget.query_service import BudgetQueryService
            from core_platform.utils.fiscal_year import get_current_fiscal_year
            budget_service = BudgetQueryService(self.session)
            current_fy = get_current_fiscal_year()
            account_id = proposals[0].account_id if proposals else None
            workspace_id = proposals[0].workspace_id if proposals else None

            # Fetch budget info for all projects in parallel
            async def fetch_budget_info(project_id: UUID):
                budget_result = await budget_service.get_project_budget_info(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    fiscal_year=current_fy,
                    project_id=project_id
                )
                if budget_result.success and budget_result.data:
                    return project_id, budget_result.data
                return project_id, None

            # Fetch all in parallel
            results = await asyncio.gather(*[fetch_budget_info(pid) for pid in aop_project_ids])
            budget_info_map = {pid: data for pid, data in results if data is not None}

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
            resolved_approver_id = proposal.approved_by
            if (
                not resolved_approver_id
                and proposal.status == "approved"
                and proposal.workflow_run_id
            ):
                resolved_approver_id = final_actor_by_wr.get(proposal.workflow_run_id)
            approver = users_map.get(resolved_approver_id) if resolved_approver_id else None

            # Debug logging for this proposal
            logger.debug(f"🔍 Proposal {proposal.id} ({proposal.proposal_no}):")
            logger.debug(f"  created_by={proposal.created_by}, creator_found={creator is not None}")
            if creator:
                logger.debug(f"  creator_display_name={creator.get('display_name')}")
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

            # Get budget info for this proposal's AOP project (using AOPProjectYear as source of truth)
            budget_info = None
            if proposal.aop_project_id:
                budget_info = budget_info_map.get(proposal.aop_project_id)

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

            # Budget data from AOPProjectYear (source of truth)
            # Budget info already contains absolute values and pre-formatted display values
            if budget_info and budget_info.get('current_year'):
                current_year = budget_info['current_year']
                # Values are already in absolute rupees from AOPProjectYear
                enriched['budget_available'] = current_year.get('available')
                enriched['budget_allocated'] = current_year.get('allocated')
                enriched['budget_reserved'] = current_year.get('reserved')
                # Pre-formatted display values from backend (no need for frontend formatting)
                enriched['budget_available_display'] = current_year.get('available_display')
                enriched['budget_allocated_display'] = current_year.get('allocated_display')
                enriched['budget_reserved_display'] = current_year.get('reserved_display')
            else:
                # No budget info available (unbudgeted proposal or project not found)
                enriched['budget_available'] = None
                enriched['budget_allocated'] = None
                enriched['budget_reserved'] = None
                enriched['budget_available_display'] = None
                enriched['budget_allocated_display'] = None
                enriched['budget_reserved_display'] = None

            # Total AOP project budget (all years) — from BudgetQueryService, not proposal.total_budget alone
            if budget_info:
                enriched["aop_project_total_budget"] = budget_info.get("total_budget")
                enriched["aop_project_total_budget_display"] = budget_info.get(
                    "total_budget_display"
                )

            wf_final_at = None
            if (
                proposal.status == "approved"
                and not proposal.approved_at
                and proposal.workflow_run_id
            ):
                wf_final_at = final_completed_at_by_wr.get(proposal.workflow_run_id)
            if wf_final_at is not None:
                enriched["workflow_final_approval_at"] = wf_final_at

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

        # Get fiscal year - use backend utility if not provided
        if fiscal_year is None:
            from core_platform.utils.fiscal_year import get_current_fiscal_year
            year = get_current_fiscal_year()
        else:
            year = fiscal_year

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


