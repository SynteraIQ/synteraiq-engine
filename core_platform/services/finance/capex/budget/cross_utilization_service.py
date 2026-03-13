"""
Cross-Utilization Service

Business logic for budget reallocation (cross-utilization) across
departments, projects, workspaces, etc.

This service manages:
- Creating cross-utilization requests
- Allocating budgets from donor sources
- Validating allocations
- Executing budget transfers
"""

import logging
from typing import Optional, List, Dict, Any
from uuid import UUID
from decimal import Decimal
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.finance import (
    CrossUtilizationRequest,
    CrossUtilizationAllocation,
    BudgetAllocation
)
from core_platform.entities.playbook import Playbook
from core_platform.repositories.finance import (
    CrossUtilizationRequestRepository,
    CrossUtilizationAllocationRepository,
    BudgetAllocationRepository,
)
from core_platform.repositories import PlaybookRepository
from core_platform.exceptions import (
    ResourceNotFoundException,
    ValidationException,
    BusinessException
)
from core_platform.services.interfaces.service_protocols import ServiceResult


logger = logging.getLogger(__name__)


class CrossUtilizationService:
    """
    Service for managing budget cross-utilization.

    This is a data service - workflow orchestration happens separately.
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.request_repo = CrossUtilizationRequestRepository(session)
        self.allocation_repo = CrossUtilizationAllocationRepository(session)
        self.budget_repo = BudgetAllocationRepository(session)
        self.playbook_repo = PlaybookRepository(session)

        self._budget_mutation_service = None
        self._budget_project_port = None

    @property
    def budget_mutation_service(self):
        """Lazy-load BudgetMutationService for cross-util operations."""
        if self._budget_mutation_service is None:
            from .mutation_service import BudgetMutationService
            from .project_port_adapter import AOPProjectPortAdapter

            if self._budget_project_port is None:
                self._budget_project_port = AOPProjectPortAdapter(self.session)

            self._budget_mutation_service = BudgetMutationService(
                session=self.session,
                project_service=self._budget_project_port,
            )

        return self._budget_mutation_service

    async def _ensure_target_department_allocation(
        self,
        request: CrossUtilizationRequest,
        target_department_id: UUID,
        fiscal_year: int,
        created_by: UUID,
    ) -> BudgetAllocation:
        """Get or create the receiving department allocation for transfers."""
        filters = {
            "account_id": request.account_id,
            "workspace_id": request.workspace_id,
            "department_id": target_department_id,
            "fiscal_year": fiscal_year,
            "is_active": True,
        }

        allocation = await self.budget_repo.find_one(**filters)
        if allocation:
            return allocation

        allocation = await self.budget_repo.create(
            account_id=request.account_id,
            workspace_id=request.workspace_id,
            department_id=target_department_id,
            fiscal_year=fiscal_year,
            budget_type="capex",
            total_budget=Decimal("0"),
            allocated_amount=Decimal("0"),
            reserved=Decimal("0"),
            committed_amount=Decimal("0"),
            spent_amount=Decimal("0"),
            currency="INR",
            entity_type="Department",
            entity_id=target_department_id,
            created_by=created_by,
            updated_by=created_by,
        )

        logger.info(
            "Created target budget allocation for cross-util transfer",
            extra={
                "request_id": str(request.id),
                "department_id": str(target_department_id),
                "fiscal_year": fiscal_year,
                "allocation_id": str(allocation.id),
            },
        )

        return allocation

    async def get_request_id_by_triggering_entity(
        self,
        triggering_entity_type: str,
        triggering_entity_id: UUID
    ) -> Optional[UUID]:
        """
        Get cross-utilization request ID by triggering entity.

        Args:
            triggering_entity_type: Entity type (e.g., "CapExProposal")
            triggering_entity_id: Entity ID

        Returns:
            CrossUtilizationRequest ID or None if not found
        """
        # Delegate to repository
        return await self.request_repo.get_id_by_triggering_entity(
            triggering_entity_type=triggering_entity_type,
            triggering_entity_id=triggering_entity_id
        )

    async def create_request(
        self,
        account_id: UUID,
        workspace_id: UUID,
        playbook_id: UUID,
        triggering_entity_type: str,
        triggering_entity_id: UUID,
        requesting_entity_type: str,
        requesting_entity_id: UUID,
        fiscal_year: int,
        request_type: str,
        requested_amount: Decimal,
        justification: str,
        initiated_by: UUID,
        requesting_department_id: Optional[UUID] = None,
        initiator_selections: Optional[List[Dict[str, Any]]] = None,
        currency_unit: Optional[str] = None
    ) -> CrossUtilizationRequest:
        """
        Create a new cross-utilization request.

        Args:
            account_id: Account ID
            workspace_id: Workspace ID
            playbook_id: Playbook ID (for configuration)
            triggering_entity_type: What initiated this (e.g., "CapExProposal")
            triggering_entity_id: ID of triggering entity
            requesting_entity_type: Who needs budget (e.g., "Department")
            requesting_entity_id: ID of requesting entity
            fiscal_year: Fiscal year for budget tracking
            request_type: "internal" or "external"
            requested_amount: Amount requested
            justification: Why budget is needed
            initiated_by: User who created the request
            requesting_department_id: Optional department context for HOD resolution

        Returns:
            Created CrossUtilizationRequest
        """
        # Validate playbook exists
        playbook = await self.playbook_repo.get_by_id(playbook_id, account_id)
        if not playbook:
            raise ResourceNotFoundException(f"Playbook not found: {playbook_id}")

        # Cross-utilization manifest checks removed - no longer blocking based on playbook config

        # Create request
        request = await self.request_repo.create(
            account_id=account_id,
            workspace_id=workspace_id,
            playbook_id=playbook_id,
            triggering_entity_type=triggering_entity_type,
            triggering_entity_id=triggering_entity_id,
            requesting_entity_type=requesting_entity_type,
            requesting_entity_id=requesting_entity_id,
            requesting_department_id=requesting_department_id,
            fiscal_year=fiscal_year,
            type=request_type,
            requested_amount=requested_amount,
            total_allocated=Decimal("0"),
            justification=justification,
            status="draft",
            initiated_by=initiated_by
        )

        logger.info(
            f"✅ Created cross-utilization request {request.id}: "
            f"{requesting_entity_type} needs ₹{requested_amount:,.0f}"
        )

        # Initialize selections if provided (ONLY for internal cross-util)
        # External cross-util should NOT have initiator selections (source dept has no budget)
        if initiator_selections and currency_unit:
            if request_type == 'external':
                logger.warning(
                    f"⚠️  Ignoring initiator selections for EXTERNAL cross-util request {request.id}. "
                    f"External requests should not have initiator selections (source dept has no budget)."
                )
            else:
                from core_platform.services.finance.capex.budget.selection_update_service import SelectionUpdateService
                selection_service = SelectionUpdateService(self.session)
                await selection_service.initialize_selections(
                    request_id=request.id,
                    initiator_selections=initiator_selections,
                    currency_unit=currency_unit,
                    initiated_by=initiated_by
                )
                logger.info(
                    f"✅ Initialized {len(initiator_selections)} selections for INTERNAL request {request.id}"
                )

        return request

    async def allocate_budgets(
        self,
        request_id: UUID,
        allocations: List[Dict[str, Any]],
        allocated_by: UUID
    ) -> List[CrossUtilizationAllocation]:
        """
        Allocate budgets from donor sources to fulfill the request.

        Args:
            request_id: CrossUtilizationRequest ID
            allocations: List of dicts with donor_budget_id and allocated_amount
            allocated_by: User making the allocation

        Returns:
            List of created CrossUtilizationAllocations

        Raises:
            ValidationException: If allocations don't match requested amount
            BusinessRuleException: If budget constraints violated
        """
        # Get request
        request = await self.request_repo.get_by_id(request_id)
        if not request:
            raise ResourceNotFoundException(f"Request not found: {request_id}")

        # Validate total
        total_allocated = sum(
            Decimal(str(alloc['allocated_amount']))
            for alloc in allocations
        )

        if total_allocated != request.requested_amount:
            raise ValidationException(
                f"Total allocated (₹{total_allocated:,.0f}) must equal "
                f"requested amount (₹{request.requested_amount:,.0f})"
            )

        # Create allocations
        created_allocations = []
        for alloc_data in allocations:
            donor_budget = await self.budget_repo.get_by_id(alloc_data['donor_budget_id'])
            if not donor_budget:
                raise ResourceNotFoundException(
                    f"Donor budget not found: {alloc_data['donor_budget_id']}"
                )

            allocated_amount = Decimal(str(alloc_data['allocated_amount']))

            # Validate donor has enough available budget
            if donor_budget.available_budget < allocated_amount:
                raise BusinessException(
                    f"Insufficient budget in {donor_budget.entity_type or 'budget'} "
                    f"(available: ₹{donor_budget.available_budget:,.0f}, "
                    f"needed: ₹{allocated_amount:,.0f})"
                )

            # Create allocation
            allocation = await self.allocation_repo.create(
                request_id=request_id,
                donor_budget_id=donor_budget.id,
                allocated_amount=allocated_amount,
                status="pending",
                allocated_by=allocated_by,
                donor_name=getattr(donor_budget, 'name', None) or str(donor_budget.id),
                donor_code=getattr(donor_budget, 'code', None),
                donor_available_budget=donor_budget.available_budget
            )
            created_allocations.append(allocation)

        # Update request
        request.total_allocated = total_allocated
        request.status = "allocated"
        await self.request_repo.update_entity(request)

        logger.info(
            f"✅ Allocated ₹{total_allocated:,.0f} from {len(allocations)} sources "
            f"for request {request_id}"
        )

        return created_allocations

    async def execute_budget_transfers(
        self,
        request_id: UUID,
        performed_by: UUID
    ) -> Dict[str, Any]:
        """
        Execute budget transfers for approved cross-util request.

        Orchestrates the budget transfer process:
        1. Get approved allocations
        2. For each allocation, call BudgetMutationService to transfer
        3. Update allocation and request status
        4. Return transfer summary

        Args:
            request_id: CrossUtilizationRequest ID
            performed_by: User performing the transfer

        Returns:
            Dict with transfer summary

        Raises:
            ResourceNotFoundException: If request not found
            BusinessException: If insufficient budget
        """
        from core_platform.exceptions import BusinessException

        logger.info(f"Executing budget transfers for request {request_id}")

        request = await self.request_repo.get_by_id(request_id)
        if not request:
            raise ResourceNotFoundException(f"Request not found: {request_id}")

        target_department_id = getattr(request, "requesting_department_id", None)
        if not target_department_id and str(getattr(request, "requesting_entity_type", "")).lower() == "department":
            target_department_id = request.requesting_entity_id

        if not target_department_id:
            raise BusinessException("Request must have requesting_department_id or target department context")

        fiscal_year_value = getattr(request, "fiscal_year", None)
        fiscal_year: Optional[int]
        if isinstance(fiscal_year_value, int):
            fiscal_year = fiscal_year_value
        elif isinstance(fiscal_year_value, str) and fiscal_year_value:
            try:
                fiscal_year = int(fiscal_year_value.split("-")[0])
            except ValueError:
                fiscal_year = None
        else:
            fiscal_year = None

        if fiscal_year is None:
            from core_platform.utils.fiscal_year import get_current_fiscal_year
            fiscal_year = get_current_fiscal_year()

        target_allocation = await self._ensure_target_department_allocation(
            request=request,
            target_department_id=target_department_id,
            fiscal_year=fiscal_year,
            created_by=performed_by,
        )

        allocations = await self.allocation_repo.find_by_request(request_id)
        approved_allocations = [a for a in allocations if a.status == "approved"]

        if not approved_allocations:
            raise BusinessException(f"No approved allocations found for request {request_id}")

        total_transferred = Decimal(0)
        source_projects: List[UUID] = []
        proposal_id = (
            request.triggering_entity_id
            if getattr(request, "triggering_entity_type", None) == "CapExProposal"
            else None
        )

        for allocation in approved_allocations:
            donor_allocation_id = allocation.donor_budget_id
            if not donor_allocation_id:
                logger.warning(
                    "Allocation missing donor budget id; skipping",
                    extra={"allocation_id": str(allocation.id)},
                )
                continue

            source_project_id = getattr(allocation, "source_project_id", None) or getattr(allocation, "donor_project_id", None)

            try:
                await self.budget_mutation_service.record_transfer(
                    from_allocation_id=donor_allocation_id,
                    to_allocation_id=target_allocation.id,
                    amount=allocation.allocated_amount,
                    performed_by=performed_by,
                    proposal_id=proposal_id,
                    cross_util_request_id=request.id,
                    reason=f"Cross-utilization transfer for request {request_id}",
                )

                allocation.status = "completed"
                allocation.transferred_at = datetime.utcnow()
                allocation.updated_by = performed_by
                await self.allocation_repo.update_entity(allocation)

                total_transferred += allocation.allocated_amount
                if source_project_id:
                    source_projects.append(source_project_id)

                logger.info(
                    "✅ Budget transferred",
                    extra={
                        "allocation_id": str(allocation.id),
                        "from_allocation": str(donor_allocation_id),
                        "to_allocation": str(target_allocation.id),
                        "amount": str(allocation.allocated_amount),
                    },
                )

                await self.budget_mutation_service.release_cross_util_allocation(
                    allocation_id=allocation.id,
                    donor_allocation_id=donor_allocation_id,
                    released_by=performed_by,
                    reason=f"Cross-utilization transfer completed for request {request_id}",
                )
                logger.info("🔓 Released donor reservation after transfer")

            except ValidationException as exc:
                logger.error(
                    "❌ Validation error during budget transfer",
                    extra={"allocation_id": str(allocation.id), "error": str(exc)},
                )
                raise BusinessException(str(exc)) from exc
            except Exception as exc:
                logger.error(
                    "❌ Failed to transfer budget",
                    extra={"allocation_id": str(allocation.id), "error": str(exc)},
                )
                raise BusinessException(f"Budget transfer failed: {exc}") from exc

        request.status = "completed"
        request.completed_at = datetime.utcnow()
        await self.request_repo.update_entity(request)

        logger.info(
            f"🎉 Budget transfer complete | total=₹{total_transferred} | sources={len(source_projects)}"
        )

        return {
            "request_id": str(request_id),
            "total_transferred": float(total_transferred),
            "allocations_count": len(approved_allocations),
            "source_projects": [str(p) for p in source_projects],
            "target_department": str(target_department_id),
            "target_allocation_id": str(target_allocation.id),
        }

    async def get_request_with_allocations(
        self,
        request_id: UUID
    ) -> tuple[CrossUtilizationRequest, List[CrossUtilizationAllocation]]:
        """
        Get request with all its allocations.

        Args:
            request_id: CrossUtilizationRequest ID

        Returns:
            Tuple of (request, allocations)
        """
        request = await self.request_repo.get_by_id(request_id)
        if not request:
            raise ResourceNotFoundException(f"Request not found: {request_id}")

        allocations = await self.allocation_repo.find_by_request(request_id)

        return request, allocations

    async def validate_allocations(
        self,
        request_id: UUID
    ) -> tuple[bool, Optional[str]]:
        """
        Validate that selections/allocations are correct.

        Uses CrossUtilizationRequest.current_selections as the PRIMARY source of truth.

        Args:
            request_id: CrossUtilizationRequest ID

        Returns:
            Tuple of (is_valid, error_message)
        """
        # Load request directly
        request = await self.request_repo.get_by_id(request_id)
        if not request:
            from core_platform.exceptions import ResourceNotFoundException
            raise ResourceNotFoundException(f"Request not found: {request_id}")

        # Validate based on current_selections (PRIMARY source)
        selections = request.current_selections.get('selections', []) if request.current_selections else []

        if not selections:
            return False, "No selections found in current_selections"

        # Calculate total from selections (use amount_abs if available, else amount)
        from decimal import Decimal
        total = Decimal("0")
        for sel in selections:
            amount_abs = sel.get('amount_abs')
            if amount_abs:
                total += Decimal(str(amount_abs))
            else:
                # Fallback to amount (should be in currency units, but we'll use as-is for validation)
                amount = sel.get('amount', 0)
                total += Decimal(str(amount))

        if total < request.requested_amount:
            shortfall = request.requested_amount - total
            return False, f"Shortfall: ₹{shortfall:,.0f}"

        if total > request.requested_amount:
            excess = total - request.requested_amount
            return False, f"Excess allocation: ₹{excess:,.0f}"

        return True, None


    async def allocate_from_projects(
        self,
        request_id: UUID,
        account_id: UUID,
        project_allocations: List[Dict[str, Any]],
        allocated_by: UUID
    ) -> Dict[str, Any]:
        """
        HOD allocates budget from department's AOP projects (INTERNAL flow).

        **Department Scoping**: In typical INTERNAL flow, HOD allocates from their own department.
        However, this method does NOT enforce department restrictions - it's the caller's
        responsibility to filter projects by department.

        **For SPG allocation from ANY department, use allocate_from_any_department() instead.**

        Allows partial or full allocation.
        If total >= requested: allocation_complete = True

        Args:
            request_id: CrossUtilizationRequest ID
            account_id: Account ID for validation
            project_allocations: List of {aop_project_id: UUID, allocated_amount: Decimal}
            allocated_by: User making the allocation (typically HOD)

        Returns:
            ServiceResult with total_allocated, allocation_complete, shortfall

        Raises:
            ResourceNotFoundException: If request not found
            ValidationException: If invalid data

        See Also:
            allocate_from_any_department() - For SPG allocation across multiple departments
        """
        from uuid import uuid4
        from datetime import datetime

        logger.info(
            f"═══════════════════════════════════════════════════════════\n"
            f"📦 ALLOCATE FROM PROJECTS\n"
            f"═══════════════════════════════════════════════════════════\n"
            f"Request ID: {request_id}\n"
            f"Allocated By: {allocated_by}\n"
            f"Allocations Count: {len(project_allocations)}\n"
            f"═══════════════════════════════════════════════════════════"
        )

        # Get request
        request = await self.request_repo.get_by_id(request_id)
        if not request:
            raise ResourceNotFoundException(f"Request not found: {request_id}")

        logger.info(
            f"  Request Info:\n"
            f"    - Type: {request.type}\n"
            f"    - Status: {request.status}\n"
            f"    - Requested: ₹{request.requested_amount:,.2f}\n"
            f"    - Currently Allocated: ₹{request.total_allocated:,.2f}"
        )

        # Determine fiscal year (from current year or request context)
        from core_platform.utils.fiscal_year import get_current_fiscal_year
        fiscal_year = get_current_fiscal_year()

        # Validate
        if not project_allocations or len(project_allocations) == 0:
            raise ValidationException("At least one allocation is required")

        logger.info(f"  Processing {len(project_allocations)} project allocation(s)...")

        # STEP 1: Build enriched selections from project_allocations (BEFORE creating allocations)
        # This is the PRIMARY update point - current_selections is updated FIRST
        enriched_selections = []
        from core_platform.repositories.finance.capex import AOPProjectRepository
        from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository
        from core_platform.repositories.core.department import DepartmentRepository
        aop_repo = AOPProjectRepository(self.session)
        budget_repo = BudgetAllocationRepository(self.session)
        dept_repo = DepartmentRepository(self.session)

        # Get proposal currency (default to Lacs if not available)
        from core_platform.utils.currency_utils import normalize_unit
        proposal_currency = normalize_unit(getattr(request, 'currency_unit', 'Lacs'))

        for idx, alloc_data in enumerate(project_allocations, 1):
            logger.info(f"  [{idx}/{len(project_allocations)}] Processing allocation: {alloc_data}")

            aop_project_id_str = alloc_data.get('aop_project_id')
            allocated_amount = Decimal(str(alloc_data.get('allocated_amount', 0)))

            if not aop_project_id_str:
                raise ValidationException("aop_project_id is required")

            if allocated_amount <= 0:
                raise ValidationException("allocated_amount must be greater than 0")

            # Parse UUID
            try:
                aop_project_id = UUID(aop_project_id_str)
            except (ValueError, AttributeError):
                raise ValidationException(f"Invalid aop_project_id format: {aop_project_id_str}")

            # Get AOP project to get its details
            logger.info(f"    - Fetching AOP project: {aop_project_id}")
            aop_project = await aop_repo.get_by_id(aop_project_id)

            if not aop_project:
                raise ResourceNotFoundException(f"AOP Project not found: {aop_project_id}")

            # Validate department_id is set (required for donor_department_id)
            if not aop_project.department_id:
                raise ValidationException(
                    f"AOP Project {aop_project.name} (ID: {aop_project_id}) does not have a department_id set. "
                    f"This is required for cross-utilization allocations. Please update the project with a valid department."
                )

            logger.info(f"    - AOP Project: {aop_project.name} (Dept: {aop_project.department_id})")

            # Get department info
            department = await dept_repo.get_by_id(aop_project.department_id) if aop_project.department_id else None

            # Convert amount to display units for selection
            from core_platform.utils.currency_utils import to_display
            amount_display = to_display(allocated_amount, proposal_currency)

            # Build enriched selection (single source of truth format)
            enriched_selection = {
                'project_id': str(aop_project_id),
                'aop_project_id': str(aop_project_id),
                'project_name': aop_project.name,
                'project_no': aop_project.project_no or '',
                'department_id': str(aop_project.department_id) if aop_project.department_id else None,
                'department_name': department.name if department else '',
                'department_code': department.code if department else '',
                'amount': float(amount_display),
                'amount_display': float(amount_display),
                'amount_abs': float(allocated_amount),
                'currency_unit': proposal_currency,
                'allocation_status': 'pending',  # Will be updated when allocation is created
                'allocated_by': str(allocated_by) if allocated_by else None,
                'allocated_at': None  # Will be set when allocation is created
            }
            enriched_selections.append(enriched_selection)

        # STEP 2: Update current_selections FIRST (via SelectionUpdateService)
        # This is the PRIMARY update point - current_selections is updated BEFORE allocations are created
        if enriched_selections:
            from core_platform.services.finance.capex.budget.selection_update_service import SelectionUpdateService
            selection_service = SelectionUpdateService(self.session)
            await selection_service.update_selections(
                request_id=request_id,
                new_selections=enriched_selections,
                currency_unit=proposal_currency,
                updated_by=allocated_by,
                resolver='source',  # HOD allocation uses 'source' resolver
                action='updated'
            )
            logger.info(
                f"✅ Updated request.current_selections FIRST with {len(enriched_selections)} selections "
                f"(resolver='source', version incremented) - This is the PRIMARY update point"
            )

            # Reload request to get updated current_selections
            await self.session.refresh(request)

        # STEP 3: Create allocations based on updated current_selections (derived from selections)
        # Allocations are now derived from current_selections, not created independently
        total_allocated = Decimal("0.00")
        created_allocations = []

        # Read from updated current_selections
        selections = request.current_selections.get('selections', []) if request.current_selections else []

        for selection in selections:
            project_id = UUID(selection.get('project_id') or selection.get('aop_project_id'))
            if not project_id:
                logger.warning(f"Selection missing project_id, skipping allocation creation")
                continue

            amount_rupees = Decimal(str(selection.get('amount_abs', 0)))
            if amount_rupees <= 0:
                logger.warning(f"Selection has invalid amount_abs: {amount_rupees}, skipping")
                continue

            # Get AOP project to verify it exists
            aop_project = await aop_repo.get_by_id(project_id)
            if not aop_project:
                logger.warning(f"Project {project_id} not found, skipping allocation")
                continue

            department_id = UUID(selection.get('department_id')) if selection.get('department_id') else None
            if not department_id:
                logger.error(f"Selection missing department_id for project {aop_project.name}, skipping allocation")
                continue

            # Get budget allocation for this AOP project
            allocations, _ = await budget_repo.list_by_filters(
                account_id=account_id,
                entity_type='AOPProject',
                entity_id=project_id,
                fiscal_year=fiscal_year,
                budget_type='capex',
                is_active=True,
                limit=1,
                offset=0
            )

            budget_alloc = allocations[0] if allocations else None
            if not budget_alloc:
                logger.error(
                    f"Budget allocation not found for project {aop_project.name} (ID: {project_id}) "
                    f"for fiscal year {fiscal_year}. Cannot create cross-utilization allocation. Skipping."
                )
                continue

            # Create allocation based on selection from current_selections
            logger.info(f"    - Creating CrossUtilizationAllocation from current_selections...")
            allocation = CrossUtilizationAllocation(
                id=uuid4(),
                account_id=account_id,
                request_id=request_id,
                donor_budget_id=budget_alloc.id,
                donor_department_id=department_id,
                donor_project_id=project_id,
                allocated_amount=amount_rupees,  # From current_selections
                status='pending',
                allocated_by=allocated_by,
                donor_name=aop_project.name,
                donor_code=aop_project.project_no
            )

            self.session.add(allocation)
            created_allocations.append(allocation)
            total_allocated += amount_rupees

            logger.info(
                f"    ✓ Allocation created from current_selections:\n"
                f"      ID: {allocation.id}\n"
                f"      From: {aop_project.name}\n"
                f"      Amount: ₹{amount_rupees:,.2f}\n"
                f"      Running Total: ₹{total_allocated:,.2f}"
            )

            # Reserve budget in donor's budget allocation
            logger.info(f"    - Reserving budget from donor budget allocation...")
            try:
                await self.budget_mutation_service.reserve_cross_util_allocation(
                    allocation_id=allocation.id,
                    donor_allocation_id=budget_alloc.id,
                    amount=amount_rupees,
                    reserved_by=allocated_by,
                    notes=f"Cross-util allocation for request {request_id}",
                    cross_util_request_id=request_id,
                )
                logger.info("    ✓ Budget reserved via BudgetMutationService")
            except Exception as e:
                logger.error(f"    ❌ Failed to reserve budget: {e}")
                raise BusinessException(
                    f"Failed to reserve budget from {aop_project.name}: {str(e)}"
                )

        # Update request total
        request.total_allocated = total_allocated

        # REMOVED: await self.session.flush() ❌
        # FastAPI dependency injection handles session management

        # ========== PHASE 1: Dynamic Injection Preparation ==========
        # Identify unique donor departments for dynamic workflow injection
        logger.info(
            f"\n┌─────────────────────────────────────────────────────────┐\n"
            f"│ 🔄 PREPARING DYNAMIC WORKFLOW INJECTION                 │\n"
            f"└─────────────────────────────────────────────────────────┘"
        )

        # Group allocations by donor department
        donor_depts = {}
        for alloc in created_allocations:
            dept_id = alloc.donor_department_id

            if dept_id not in donor_depts:
                donor_depts[dept_id] = {
                    'department_id': dept_id,
                    'allocations': [],
                    'total_amount': Decimal('0')
                }

            donor_depts[dept_id]['allocations'].append(alloc)
            donor_depts[dept_id]['total_amount'] += alloc.allocated_amount

        logger.info(
            f"  📊 Donor Department Analysis:\n"
            f"    - Unique Departments: {len(donor_depts)}\n"
            f"    - Total Allocations: {len(created_allocations)}"
        )

        # Log injection plan (what WILL be injected in Phase 2)
        for idx, (dept_id, dept_data) in enumerate(donor_depts.items(), 1):
            logger.info(
                f"    [{idx}] Department {dept_id}:\n"
                f"        - Allocations: {len(dept_data['allocations'])}\n"
                f"        - Total Amount: ₹{dept_data['total_amount']:,.2f}\n"
                f"        - Will Create: Donor HOD approval step"
            )

        # Estimate senior approvals needed
        logger.info(
            f"\n  📋 Injection Plan:\n"
            f"    - Donor HOD Steps: {len(donor_depts)}\n"
            f"    - Senior Approval Steps: ~1-4 (based on ₹{request.requested_amount:,.2f} threshold)\n"
            f"    - Total Steps to Inject: ~{len(donor_depts) + 2}\n"
            f"    - Placeholder Will Be: Replaced\n"
            f"    - Subsequent Steps Will Be: Renumbered"
        )

        # NOTE: Donor HOD steps are generated dynamically at runtime by ApprovalMatrixStrategy.expand()
        # when the approval_chain step with resolver='donors' is expanded. No hardcoded generation needed.
        logger.info(
            f"  ✅ Donor HOD steps will be generated dynamically by ApprovalMatrixStrategy at runtime"
            )

        # Calculate allocation completion
        shortfall = max(Decimal("0"), request.requested_amount - total_allocated)
        allocation_complete = total_allocated >= request.requested_amount

        logger.info(
            f"\n  Allocation Summary:\n"
            f"    - Requested: ₹{request.requested_amount:,.2f}\n"
            f"    - Total Allocated: ₹{total_allocated:,.2f}\n"
            f"    - Shortfall: ₹{shortfall:,.2f}\n"
            f"    - Fully Allocated: {allocation_complete}\n"
            f"    - Allocations Created: {len(created_allocations)}"
        )

        # Update request status based on allocation completion
        # Workflow engine will detect status change and advance workflow accordingly
        if allocation_complete:
            logger.info(
                f"\n┌─────────────────────────────────────────────────────────┐\n"
                f"│ ✅ FULL ALLOCATION ACHIEVED!                            │\n"
                f"│ Status: allocated (workflow will auto-advance)          │\n"
                f"└─────────────────────────────────────────────────────────┘"
            )
            request.status = 'allocated'
            logger.info(f"  ✓ Request status updated to 'allocated'")
        else:
            logger.info(
                f"\n  ⚠️  Partial allocation: ₹{shortfall:,.2f} shortfall remaining\n"
                f"    Workflow will remain pending for additional allocation"
            )

        logger.info(
            f"═══════════════════════════════════════════════════════════\n"
            f"✅ ALLOCATION COMPLETE\n"
            f"═══════════════════════════════════════════════════════════"
        )

        return ServiceResult.success_result(
            data={
                "request_id": str(request_id),
                "total_allocated": float(total_allocated),
                "requested_amount": float(request.requested_amount),
                "allocations_count": len(created_allocations),
                "allocation_complete": allocation_complete,
                "shortfall": float(shortfall),
                "status": request.status,
                "donor_departments_count": len(donor_depts)
            },
            message=f"Allocated ₹{total_allocated:,.2f} from {len(created_allocations)} projects" +
                   (f" - Status: {request.status}" if allocation_complete else f" - Shortfall: ₹{shortfall:,.2f}")
        )

    async def allocate_from_any_department(
        self,
        request_id: UUID,
        account_id: UUID,
        project_allocations: List[Dict[str, Any]],
        allocated_by: UUID,
        allocated_by_role: str = 'spg'
    ) -> Dict[str, Any]:
        """
        SPG allocates budget from projects in ANY department.

        This method enables:
        1. EXTERNAL cross-utilization (SPG allocates from any dept)
        2. INTERNAL shortfall allocation (SPG fills gap from other depts)

        Unlike allocate_from_projects (HOD), this has NO department restriction.

        Args:
            request_id: CrossUtilizationRequest ID
            account_id: Account ID for validation
            project_allocations: List of {aop_project_id: UUID, allocated_amount: Decimal}
            allocated_by: User making the allocation (SPG user)
            allocated_by_role: Role of allocator (default: 'spg')

        Returns:
            ServiceResult with total_allocated, allocation_complete, shortfall

        Raises:
            ResourceNotFoundException: If request not found
            ValidationException: If invalid data
            BusinessException: If allocation fails
        """
        from uuid import uuid4
        from datetime import datetime

        logger.info(
            f"═══════════════════════════════════════════════════════════\n"
            f"🏦 SPG ALLOCATE FROM ANY DEPARTMENT\n"
            f"═══════════════════════════════════════════════════════════\n"
            f"Request ID: {request_id}\n"
            f"Allocated By: {allocated_by} (Role: {allocated_by_role})\n"
            f"Allocations Count: {len(project_allocations)}\n"
            f"═══════════════════════════════════════════════════════════"
        )

        # Get request
        request = await self.request_repo.get_by_id(request_id)
        if not request:
            raise ResourceNotFoundException(f"Request not found: {request_id}")

        logger.info(
            f"  Request Info:\n"
            f"    - Type: {request.type}\n"
            f"    - Status: {request.status}\n"
            f"    - Requested: ₹{request.requested_amount:,.2f}\n"
            f"    - Currently Allocated: ₹{request.total_allocated:,.2f}\n"
            f"    - Allocator Role: {allocated_by_role.upper()}"
        )

        # Determine fiscal year
        from core_platform.utils.fiscal_year import get_current_fiscal_year
        fiscal_year = get_current_fiscal_year()

        # Validate
        if not project_allocations or len(project_allocations) == 0:
            raise ValidationException("At least one allocation is required")

        logger.info(f"  Processing {len(project_allocations)} project allocation(s) (SPG - ANY DEPARTMENT)...")

        # Create allocation records
        total_allocated = Decimal("0.00")
        created_allocations = []

        for idx, alloc_data in enumerate(project_allocations, 1):
            logger.info(f"  [{idx}/{len(project_allocations)}] Processing allocation: {alloc_data}")

            aop_project_id_str = alloc_data.get('aop_project_id')
            allocated_amount = Decimal(str(alloc_data.get('allocated_amount', 0)))

            if not aop_project_id_str:
                raise ValidationException("aop_project_id is required")

            if allocated_amount <= 0:
                raise ValidationException("allocated_amount must be greater than 0")

            # Parse UUID
            try:
                aop_project_id = UUID(aop_project_id_str)
            except (ValueError, AttributeError):
                raise ValidationException(f"Invalid aop_project_id format: {aop_project_id_str}")

            # Get AOP project (can be from ANY department for SPG)
            logger.info(f"    - Fetching AOP project: {aop_project_id} (ANY DEPARTMENT)")
            from core_platform.repositories.finance.capex import AOPProjectRepository
            aop_repo = AOPProjectRepository(self.session)
            aop_project = await aop_repo.get_by_id(aop_project_id)

            if not aop_project:
                raise ResourceNotFoundException(f"AOP Project not found: {aop_project_id}")

            # Validate department_id is set (required for donor_department_id)
            if not aop_project.department_id:
                raise ValidationException(
                    f"AOP Project {aop_project.name} (ID: {aop_project_id}) does not have a department_id set. "
                    f"This is required for cross-utilization allocations. Please update the project with a valid department."
                )

            logger.info(
                f"    - AOP Project: {aop_project.name}\n"
                f"      Department: {aop_project.department_id}\n"
                f"      ✓ SPG can allocate from ANY department"
            )

            # Get budget allocation for this AOP project
            from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository

            budget_repo = BudgetAllocationRepository(self.session)
            allocations, _ = await budget_repo.list_by_filters(
                account_id=account_id,
                entity_type='AOPProject',
                entity_id=aop_project_id,
                fiscal_year=fiscal_year,
                budget_type='capex',
                is_active=True,
                limit=1,
                offset=0
            )

            budget_alloc = allocations[0] if allocations else None

            if not budget_alloc:
                raise ResourceNotFoundException(
                    f"Budget allocation not found for project {aop_project.name}.\n"
                    f"Budget allocations should be created automatically during AOP upload.\n"
                    f"Please re-upload the AOP or contact support."
                )

            logger.info(
                f"    ✓ Found budget allocation:\n"
                f"      ID: {budget_alloc.id}\n"
                f"      Total: ₹{budget_alloc.total_budget:,.2f}\n"
                f"      Available: ₹{budget_alloc.available_budget:,.2f}"
            )

            # Create allocation (marked with SPG role)
            logger.info(f"    - Creating CrossUtilizationAllocation (allocated_by_role: {allocated_by_role})...")
            allocation = CrossUtilizationAllocation(
                id=uuid4(),
                account_id=account_id,
                request_id=request_id,
                donor_budget_id=budget_alloc.id,
                donor_department_id=aop_project.department_id,
                donor_project_id=aop_project.id,
                allocated_amount=allocated_amount,
                status='pending',
                allocated_by=allocated_by,
                donor_name=aop_project.name,
                donor_code=aop_project.project_no
            )

            self.session.add(allocation)
            created_allocations.append(allocation)
            total_allocated += allocated_amount

            logger.info(
                f"    ✓ Allocation created:\n"
                f"      ID: {allocation.id}\n"
                f"      From: {aop_project.name} (Dept: {aop_project.department_id})\n"
                f"      Amount: ₹{allocated_amount:,.2f}\n"
                f"      Running Total: ₹{total_allocated:,.2f}\n"
                f"      Allocated By Role: {allocated_by_role.upper()}"
            )

            # Reserve budget in donor's budget allocation
            logger.info(f"    - Reserving budget from donor budget allocation...")
            try:
                await self.budget_mutation_service.reserve_cross_util_allocation(
                    allocation_id=allocation.id,
                    donor_allocation_id=budget_alloc.id,
                    amount=allocated_amount,
                    reserved_by=allocated_by,
                    notes=f"SPG cross-util allocation for request {request_id}",
                    cross_util_request_id=request_id,
                )
                logger.info("    ✓ Budget reserved via BudgetMutationService")
            except Exception as e:
                logger.error(f"    ❌ Failed to reserve budget: {e}")
                raise BusinessException(
                    f"Failed to reserve budget from {aop_project.name}: {str(e)}"
                )

        # Update request total
        previous_allocated = request.total_allocated or Decimal("0")
        request.total_allocated = previous_allocated + total_allocated

        logger.info(
            f"\n  📊 SPG Allocation Summary:\n"
            f"    - Previous Allocation: ₹{previous_allocated:,.2f}\n"
            f"    - SPG Allocation: ₹{total_allocated:,.2f}\n"
            f"    - New Total: ₹{request.total_allocated:,.2f}"
        )

        # Generate donor HOD steps (SPG allocations may span multiple departments)
        logger.info(
            f"\n┌─────────────────────────────────────────────────────────┐\n"
            f"│ 🔧 GENERATING DONOR HOD APPROVAL STEPS (SPG)            │\n"
            f"└─────────────────────────────────────────────────────────┘"
        )

        # Group allocations by donor department
        donor_depts = {}
        for alloc in created_allocations:
            dept_id = alloc.donor_department_id

            if dept_id not in donor_depts:
                donor_depts[dept_id] = {
                    'department_id': dept_id,
                    'allocations': [],
                    'total_amount': Decimal('0')
                }

            donor_depts[dept_id]['allocations'].append(alloc)
            donor_depts[dept_id]['total_amount'] += alloc.allocated_amount

        logger.info(
            f"  📊 Donor Department Analysis:\n"
            f"    - Unique Departments: {len(donor_depts)}\n"
            f"    - Total Allocations: {len(created_allocations)}"
        )

        # NOTE: Donor HOD steps are generated dynamically at runtime by ApprovalMatrixStrategy.expand()
        # when the approval_chain step with resolver='donors' is expanded. No hardcoded generation needed.
        logger.info(
            f"  ✅ Donor HOD steps will be generated dynamically by ApprovalMatrixStrategy at runtime"
        )

        # Calculate allocation completion
        shortfall = max(Decimal("0"), request.requested_amount - request.total_allocated)
        allocation_complete = request.total_allocated >= request.requested_amount

        logger.info(
            f"\n  Allocation Summary:\n"
            f"    - Requested: ₹{request.requested_amount:,.2f}\n"
            f"    - Total Allocated: ₹{request.total_allocated:,.2f}\n"
            f"    - Shortfall: ₹{shortfall:,.2f}\n"
            f"    - Fully Allocated: {allocation_complete}\n"
            f"    - Allocations Created (SPG): {len(created_allocations)}\n"
            f"    - Unique Donor Departments: {len(donor_depts)}"
        )

        # Update request status based on allocation completion
        if allocation_complete:
            logger.info(
                f"\n┌─────────────────────────────────────────────────────────┐\n"
                f"│ ✅ FULL ALLOCATION ACHIEVED (SPG)!                      │\n"
                f"│ Status: allocated (workflow will auto-advance)          │\n"
                f"└─────────────────────────────────────────────────────────┘"
            )
            request.status = 'allocated'
            logger.info(f"  ✓ Request status updated to 'allocated'")
        else:
            logger.info(
                f"\n  ⚠️  Partial allocation (SPG): ₹{shortfall:,.2f} shortfall remaining\n"
                f"    Workflow will remain pending for additional allocation"
            )

        logger.info(
            f"═══════════════════════════════════════════════════════════\n"
            f"✅ SPG ALLOCATION COMPLETE\n"
            f"═══════════════════════════════════════════════════════════"
        )

        return ServiceResult.success_result(
            data={
                "request_id": str(request_id),
                "total_allocated": float(total_allocated),
                "cumulative_allocated": float(request.total_allocated),
                "requested_amount": float(request.requested_amount),
                "allocations_count": len(created_allocations),
                "allocation_complete": allocation_complete,
                "shortfall": float(shortfall),
                "status": request.status,
                "donor_departments_count": len(donor_depts),
                "allocated_by_role": allocated_by_role
            },
            message=f"SPG allocated ₹{total_allocated:,.2f} from {len(created_allocations)} projects across {len(donor_depts)} department(s)" +
                   (f" - Status: {request.status}" if allocation_complete else f" - Shortfall: ₹{shortfall:,.2f}")
        )

    async def approve_initiator_hod(
        self,
        request_id: UUID,
        approved_by: UUID,
        approved_by_role: str,
        notes: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None
    ) -> CrossUtilizationRequest:
        """
        Approve cross-utilization request by initiator's HOD.

        This is the first approval step for external cross-utilization.

        Args:
            request_id: CrossUtilizationRequest ID
            approved_by: User ID of approving HOD
            approved_by_role: Business role ("HOD", "ACTING_HOD", "DELEGATED")
            notes: Optional approval notes
            context: Optional approval context (delegation info, conditions, etc.)

        Returns:
            Updated CrossUtilizationRequest

        Raises:
            ResourceNotFoundException: If request not found
            ValidationException: If request not in correct status
        """
        logger.info(
            f"═══════════════════════════════════════════════════════════\n"
            f"✅ INITIATOR HOD APPROVAL\n"
            f"═══════════════════════════════════════════════════════════\n"
            f"Request ID: {request_id}\n"
            f"Approved By: {approved_by}\n"
            f"Role: {approved_by_role}\n"
            f"═══════════════════════════════════════════════════════════"
        )

        # Get request
        request = await self.request_repo.get_by_id(request_id)
        if not request:
            raise ResourceNotFoundException(f"Request not found: {request_id}")

        # Validate status
        if request.status != 'draft':
            raise ValidationException(
                f"Request must be in 'draft' status for initiator HOD approval (current: {request.status})"
            )

        # Validate type
        if request.type != 'external':
            raise ValidationException(
                "Initiator HOD approval is only for external cross-utilization"
            )

        # Update request
        from datetime import datetime
        request.approved_by_initiator_hod = approved_by
        request.approved_by_initiator_hod_role = approved_by_role
        request.approved_by_initiator_hod_at = datetime.utcnow()
        request.initiator_hod_notes = notes
        request.initiator_hod_context = context or {}
        request.status = 'pending_allocation'  # Ready for budget allocation

        await self.request_repo.update_entity(request)

        logger.info(
            f"  ✓ Initiator HOD approval recorded\n"
            f"    Status: {request.status}\n"
            f"    Next: Budget allocation"
        )

        return request

    async def approve_donor_hod(
        self,
        allocation_id: UUID,
        approved_by: UUID,
        approved_by_role: str,
        notes: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None
    ) -> CrossUtilizationAllocation:
        """
        Approve cross-utilization allocation by donor department's HOD.

        This converts the reservation to an actual allocation and triggers budget transfer.

        Args:
            allocation_id: CrossUtilizationAllocation ID
            approved_by: User ID of approving donor HOD
            approved_by_role: Business role ("HOD", "ACTING_HOD", "DELEGATED")
            notes: Optional approval notes
            context: Optional approval context

        Returns:
            Updated CrossUtilizationAllocation

        Raises:
            ResourceNotFoundException: If allocation not found
            ValidationException: If allocation not in correct status
        """
        logger.info(
            f"═══════════════════════════════════════════════════════════\n"
            f"✅ DONOR HOD APPROVAL\n"
            f"═══════════════════════════════════════════════════════════\n"
            f"Allocation ID: {allocation_id}\n"
            f"Approved By: {approved_by}\n"
            f"Role: {approved_by_role}\n"
            f"═══════════════════════════════════════════════════════════"
        )

        # Get allocation
        allocation = await self.allocation_repo.get_by_id(allocation_id)
        if not allocation:
            raise ResourceNotFoundException(f"Allocation not found: {allocation_id}")

        # Validate status
        if allocation.status != 'pending':
            raise ValidationException(
                f"Allocation must be in 'pending' status for donor HOD approval (current: {allocation.status})"
            )

        # Update allocation
        from datetime import datetime
        allocation.approved_by_donor_hod = approved_by
        allocation.approved_by_donor_hod_role = approved_by_role
        allocation.approved_by_donor_hod_at = datetime.utcnow()
        allocation.donor_hod_notes = notes
        allocation.donor_hod_context = context or {}
        allocation.status = 'approved'

        await self.allocation_repo.update_entity(allocation)

        logger.info(f"  ✓ Donor HOD approval recorded for allocation {allocation_id}")

        # IMPORTANT: DON'T convert reservation yet!
        # Budget stays in RESERVED state until final workflow approval.
        #
        # Budget Lifecycle:
        # 1. Allocation created → donor.reserved += amount
        # 2. Donor HOD approves → donor.reserved (no change, stays reserved!)
        # 3. Final approval → donor.reserved -= amount, transfer executes
        # 4. If rejected → donor.reserved -= amount (release)
        #
        # Conversion happens in CrossUtilWorkflowLifecycleHandler on workflow completion.
        # This ensures budget can be properly released if senior approver rejects.

        logger.info(
            f"  ℹ️  Budget remains in RESERVED state until final workflow approval\n"
            f"     (Conversion will happen on workflow completion)"
        )

        # Check if all allocations for this request are approved
        request_id = allocation.request_id
        request = await self.request_repo.get_by_id(request_id)
        all_allocations = await self.allocation_repo.find_by_request(request_id)

        all_approved = all(alloc.status == 'approved' for alloc in all_allocations)

        if all_approved:
            logger.info(
                f"\n  🎉 ALL DONOR HODs APPROVED!\n"
                f"    Request {request_id} ready for senior approvals"
            )
            request.status = 'approved_by_donors'
            await self.request_repo.update_entity(request)
        else:
            pending_count = sum(1 for alloc in all_allocations if alloc.status == 'pending')
            logger.info(
                f"  ⏳ Waiting for {pending_count} more donor HOD approval(s)"
            )

        return allocation

    async def get_pending_allocations(
        self,
        department_id: Optional[UUID] = None,
        department_ids: Optional[List[UUID]] = None
    ) -> List[CrossUtilizationAllocation]:
        """
        Get pending allocations for donor HOD approval.

        Args:
            department_id: Optional filter by a specific donor department
            department_ids: Optional filter by a set of donor departments (for non-admin scoping)

        Returns:
            List of pending CrossUtilizationAllocations
        """
        # Delegate to repository
        allocations = await self._allocation_repo.list_pending(
            department_id=department_id,
            department_ids=department_ids
        )

        logger.info(
            f"Found {len(allocations)} pending allocation(s)" +
            (f" for department {department_id}" if department_id else "")
        )

        return allocations

    async def reject_donor_hod(
        self,
        allocation_id: UUID,
        rejected_by: UUID,
        rejected_by_role: str,
        reason: str,
        context: Optional[Dict[str, Any]] = None
    ) -> CrossUtilizationAllocation:
        """
        Reject cross-utilization allocation by donor department's HOD.

        This releases the budget reservation and may trigger re-allocation.

        Args:
            allocation_id: CrossUtilizationAllocation ID
            rejected_by: User ID of rejecting donor HOD
            rejected_by_role: Business role
            reason: Rejection reason (required)
            context: Optional rejection context

        Returns:
            Updated CrossUtilizationAllocation

        Raises:
            ResourceNotFoundException: If allocation not found
            ValidationException: If allocation not in correct status or reason missing
        """
        if not reason or not reason.strip():
            raise ValidationException("Rejection reason is required")

        logger.info(
            f"═══════════════════════════════════════════════════════════\n"
            f"❌ DONOR HOD REJECTION\n"
            f"═══════════════════════════════════════════════════════════\n"
            f"Allocation ID: {allocation_id}\n"
            f"Rejected By: {rejected_by}\n"
            f"Role: {rejected_by_role}\n"
            f"Reason: {reason}\n"
            f"═══════════════════════════════════════════════════════════"
        )

        # Get allocation
        allocation = await self.allocation_repo.get_by_id(allocation_id)
        if not allocation:
            raise ResourceNotFoundException(f"Allocation not found: {allocation_id}")

        # Validate status
        if allocation.status != 'pending':
            raise ValidationException(
                f"Allocation must be in 'pending' status for rejection (current: {allocation.status})"
            )

        # Update allocation
        from datetime import datetime
        allocation.status = 'rejected'
        allocation.donor_hod_notes = reason
        allocation.donor_hod_context = context or {}
        allocation.approved_by_donor_hod_at = datetime.utcnow()  # Track when rejected

        await self.allocation_repo.update_entity(allocation)

        logger.info(f"  ✓ Donor HOD rejection recorded for allocation {allocation_id}")

        # Release budget reservation
        logger.info(f"  - Releasing budget reservation...")
        try:
            await self.budget_mutation_service.release_cross_util_allocation(
                allocation_id=allocation_id,
                donor_allocation_id=allocation.donor_budget_id,
                released_by=rejected_by,
                reason=f"Donor HOD rejected: {reason}",
            )
            logger.info(f"    ✓ Budget reservation released")
        except Exception as e:
            logger.error(f"    ❌ Failed to release reservation: {e}")
            # Don't fail the rejection, but log the error

        # Update request status
        request_id = allocation.request_id
        request = await self.request_repo.get_by_id(request_id)
        request.status = 'partially_rejected'
        await self.request_repo.update_entity(request)

        logger.info(
            f"  ⚠️  Request {request_id} status: partially_rejected\n"
            f"    May need re-allocation from different projects"
        )

        return allocation

