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
    BudgetAllocationRepository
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

        # Import here to avoid circular dependency
        from core_platform.services.finance.budget_tracking_service import BudgetTrackingService
        self.budget_tracking = BudgetTrackingService(session)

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
        from sqlalchemy import select

        result = await self.session.execute(
            select(CrossUtilizationRequest.id).where(
                CrossUtilizationRequest.triggering_entity_type == triggering_entity_type,
                CrossUtilizationRequest.triggering_entity_id == triggering_entity_id
            )
        )
        return result.scalar_one_or_none()

    async def create_request(
        self,
        account_id: UUID,
        workspace_id: UUID,
        playbook_id: UUID,
        triggering_entity_type: str,
        triggering_entity_id: UUID,
        requesting_entity_type: str,
        requesting_entity_id: UUID,
        request_type: str,
        requested_amount: Decimal,
        justification: str,
        initiated_by: UUID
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
            request_type: "internal" or "external"
            requested_amount: Amount requested
            justification: Why budget is needed
            initiated_by: User who created the request

        Returns:
            Created CrossUtilizationRequest
        """
        # Validate playbook exists
        playbook = await self.playbook_repo.get_by_id(playbook_id)
        if not playbook:
            raise ResourceNotFoundException(f"Playbook not found: {playbook_id}")

        # Validate cross-utilization is enabled
        manifest = playbook.manifest or {}
        cu_config = manifest.get('cross_utilization', {})
        if not cu_config.get('enabled', False):
            raise BusinessException(
                f"Cross-utilization is not enabled for playbook '{playbook.name}'"
            )

        # Validate request type
        if request_type == 'internal' and not cu_config.get('allow_internal', True):
            raise BusinessException("Internal cross-utilization is not allowed")

        if request_type == 'external' and not cu_config.get('allow_external', True):
            raise BusinessException("External cross-utilization is not allowed")

        # Create request
        request = await self.request_repo.create(
            account_id=account_id,
            workspace_id=workspace_id,
            playbook_id=playbook_id,
            triggering_entity_type=triggering_entity_type,
            triggering_entity_id=triggering_entity_id,
            requesting_entity_type=requesting_entity_type,
            requesting_entity_id=requesting_entity_id,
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
        2. For each allocation, call BudgetService to transfer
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
        from core_platform.services.finance.capex.capex_budget_service import CapExBudgetService
        from core_platform.exceptions import BusinessException

        logger.info(f"Executing budget transfers for request {request_id}")

        # 1. Get request
        request = await self.request_repo.get_by_id(request_id)
        if not request:
            raise ResourceNotFoundException(f"Request not found: {request_id}")

        if not request.requesting_department_id:
            raise BusinessException("Request must have requesting_department_id")

        # 2. Get all approved allocations
        allocations = await self.allocation_repo.find_by_request(request_id)
        approved_allocations = [a for a in allocations if a.status == "approved"]

        if not approved_allocations:
            raise BusinessException(f"No approved allocations found for request {request_id}")

        # 3. Execute transfers using BudgetService
        budget_service = CapExBudgetService(self.session)
        total_transferred = Decimal(0)
        source_projects = []

        for allocation in approved_allocations:
            if not allocation.source_project_id:
                logger.warning(f"Allocation {allocation.id} has no source_project_id, skipping")
                continue

            try:
                # ✅ Delegate budget transfer to BudgetService
                transfer_result = await budget_service.transfer_budget(
                    from_project_id=allocation.source_project_id,
                    to_department_id=request.requesting_department_id,
                    amount=allocation.allocated_amount,
                    allocation_id=allocation.id,
                    fiscal_year=request.fiscal_year,
                    performed_by=performed_by
                )

                # Update allocation status
                allocation.status = "completed"
                allocation.transferred_at = datetime.now(timezone.utc)
                await self.allocation_repo.update_entity(allocation)

                # Track totals
                total_transferred += allocation.allocated_amount
                source_projects.append(allocation.source_project_id)

                logger.info(f"✅ Transferred ₹{allocation.allocated_amount} from project {allocation.source_project_id}")

            except Exception as e:
                logger.error(f"❌ Failed to transfer from {allocation.source_project_id}: {str(e)}")
                raise BusinessException(f"Budget transfer failed: {str(e)}")

        # 4. Update request status
        request.status = "completed"
        request.completed_at = datetime.now(timezone.utc)
        await self.request_repo.update_entity(request)

        logger.info(
            f"🎉 Budget transfer complete | "
            f"total=₹{total_transferred} | "
            f"sources={len(source_projects)}"
        )

        return {
            "request_id": str(request_id),
            "total_transferred": float(total_transferred),
            "allocations_count": len(approved_allocations),
            "source_projects": [str(p) for p in source_projects],
            "target_department": str(request.requesting_department_id)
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
        Validate that allocations are correct.

        Args:
            request_id: CrossUtilizationRequest ID

        Returns:
            Tuple of (is_valid, error_message)
        """
        request, allocations = await self.get_request_with_allocations(request_id)

        if not allocations:
            return False, "No allocations found"

        total = sum(alloc.allocated_amount for alloc in allocations)

        if total < request.requested_amount:
            shortfall = request.requested_amount - total
            return False, f"Shortfall: ₹{shortfall:,.0f}"

        if total > request.requested_amount:
            excess = total - request.requested_amount
            return False, f"Excess allocation: ₹{excess:,.0f}"

        return True, None

    async def _complete_spg_workflow_step(
        self,
        request_id: UUID,
        completed_by: UUID
    ) -> None:
        """
        Complete the SPG workflow step after allocations are saved.

        Finds the workflow step by cross_util_request_id in metadata
        and marks it as completed.
        """
        from sqlalchemy import select, and_
        from core_platform.entities.workflow.workflow_step import WorkflowStep

        # Find SPG step for this cross-util request
        # The step has: step_id='cross_util_spg' AND context.metadata.cross_util_request_id=request_id
        stmt = select(WorkflowStep).where(
            and_(
                WorkflowStep.step_id == 'cross_util_spg',
                WorkflowStep.context['metadata']['cross_util_request_id'].astext == str(request_id)
            )
        )

        result = await self.session.execute(stmt)
        spg_step = result.scalar_one_or_none()

        if not spg_step:
            logger.warning(f"SPG workflow step not found for request {request_id}")
            return

        # Complete the step
        spg_step.status = 'completed'
        spg_step.completed_by = completed_by
        spg_step.completed_at = datetime.utcnow()
        spg_step.result = {
            'action': 'allocated_budget_sources',
            'auto_completed': True
        }

        await self.session.flush()
        logger.info(f"✅ Completed SPG workflow step {spg_step.id}")

    async def allocate_from_projects(
        self,
        request_id: UUID,
        account_id: UUID,
        project_allocations: List[Dict[str, Any]],
        allocated_by: UUID
    ) -> Dict[str, Any]:
        """
        HOD allocates budget from department's AOP projects.

        Allows partial or full allocation.
        If total >= requested: should_auto_complete_spg = True

        Args:
            request_id: CrossUtilizationRequest ID
            account_id: Account ID for validation
            project_allocations: List of {aop_project_id: UUID, allocated_amount: Decimal}
            allocated_by: User making the allocation (HOD)

        Returns:
            Dict with total_allocated, should_auto_complete_spg, shortfall

        Raises:
            ResourceNotFoundException: If request not found
            ValidationException: If invalid data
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
        fiscal_year = datetime.now().year

        # Validate
        if not project_allocations or len(project_allocations) == 0:
            raise ValidationException("At least one allocation is required")

        logger.info(f"  Processing {len(project_allocations)} project allocation(s)...")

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

            # Get AOP project to get its details
            logger.info(f"    - Fetching AOP project: {aop_project_id}")
            from core_platform.repositories.finance.capex.aop_project import AOPProjectRepository
            aop_repo = AOPProjectRepository(self.session)
            aop_project = await aop_repo.get_by_id(aop_project_id)

            if not aop_project:
                raise ResourceNotFoundException(f"AOP Project not found: {aop_project_id}")

            logger.info(f"    - AOP Project: {aop_project.name} (Dept: {aop_project.department_id})")

            # Get budget allocation for this AOP project
            # Budget allocations are now auto-created when AOP is uploaded!
            from core_platform.entities.finance.budget_allocation import BudgetAllocation
            from sqlalchemy import select, and_

            stmt = select(BudgetAllocation).where(
                and_(
                    BudgetAllocation.aop_project_id == aop_project_id,
                    BudgetAllocation.fiscal_year == fiscal_year,
                    BudgetAllocation.budget_type == 'capex',
                    BudgetAllocation.is_active == True
                )
            )
            result = await self.session.execute(stmt)
            budget_alloc = result.scalar_one_or_none()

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

            # Create allocation
            logger.info(f"    - Creating CrossUtilizationAllocation...")
            allocation = CrossUtilizationAllocation(
                id=uuid4(),
                account_id=account_id,
                request_id=request_id,
                donor_budget_id=budget_alloc.id,  # Use the budget allocation ID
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
                f"      From: {aop_project.name}\n"
                f"      Amount: ₹{allocated_amount:,.2f}\n"
                f"      Running Total: ₹{total_allocated:,.2f}"
            )

            # Reserve budget in donor's budget allocation
            logger.info(f"    - Reserving budget from donor budget allocation...")
            try:
                result = await self.budget_tracking.reserve_budget(
                    budget_allocation_id=budget_alloc.id,
                    amount=allocated_amount,
                    entity_type='CrossUtilizationAllocation',
                    entity_id=allocation.id,
                    reserved_by=allocated_by,
                    notes=f"Cross-util allocation for request {request_id}",
                    expires_in_days=None  # No expiration for cross-util
                )
                if result.success:
                    reservation = result.data
                    logger.info(
                        f"    ✓ Budget reserved:\n"
                        f"      Reservation ID: {reservation.id}\n"
                        f"      Budget now reserved: ₹{budget_alloc.reserved:,.2f}"
                    )
                else:
                    raise BusinessException(result.message)
            except Exception as e:
                logger.error(f"    ❌ Failed to reserve budget: {e}")
                raise BusinessException(
                    f"Failed to reserve budget from {aop_project.name}: {str(e)}"
                )

        # Update request total
        request.total_allocated = total_allocated

        await self.session.flush()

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

        logger.info(
            f"\n  ⚠️  NOTE: Phase 1 - Dynamic injection logged but not executed\n"
            f"    Full injection will be implemented in Phase 2"
        )

        # TODO: Phase 2 - Implement actual injection
        # 1. Get workflow
        # 2. Remove placeholder
        # 3. Create donor HOD steps
        # 4. Create senior approval steps
        # 5. Renumber subsequent steps
        # 6. Activate first donor HOD

        # Calculate shortfall and auto-complete flag
        shortfall = max(Decimal("0"), request.requested_amount - total_allocated)
        should_auto_complete_spg = total_allocated >= request.requested_amount

        logger.info(
            f"\n  Allocation Summary:\n"
            f"    - Requested: ₹{request.requested_amount:,.2f}\n"
            f"    - Total Allocated: ₹{total_allocated:,.2f}\n"
            f"    - Shortfall: ₹{shortfall:,.2f}\n"
            f"    - Fully Allocated: {should_auto_complete_spg}\n"
            f"    - Allocations Created: {len(created_allocations)}"
        )

        # PHASE 1: Auto-complete SPG workflow step if fully allocated
        # See: docs/CROSS_UTIL_SPG_ALLOCATION_INTEGRATION.md
        step_completed = False
        if should_auto_complete_spg:
            logger.info(
                f"\n┌─────────────────────────────────────────────────────────┐\n"
                f"│ ✅ FULL ALLOCATION ACHIEVED!                            │\n"
                f"│ Auto-completing SPG workflow step...                    │\n"
                f"└─────────────────────────────────────────────────────────┘"
            )
            try:
                await self._complete_spg_workflow_step(request_id, allocated_by)
                request.status = 'allocated'
                step_completed = True
                logger.info(f"  ✓ SPG step completed, request status: allocated")
            except Exception as e:
                logger.warning(f"  ⚠️  Could not auto-complete SPG step: {e}")
                # Continue anyway - allocation is saved
        else:
            logger.info(
                f"\n  ⚠️  Partial allocation: ₹{shortfall:,.2f} shortfall remaining\n"
                f"    SPG workflow step will remain pending for additional allocation"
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
                "should_auto_complete_spg": should_auto_complete_spg,
                "shortfall": float(shortfall),
                "step_completed": step_completed,
                "status": request.status,
                "dynamic_injection": {
                    "donor_departments_count": len(donor_depts),
                    "estimated_donor_hod_steps": len(donor_depts),
                    "estimated_senior_steps": "1-4",
                    "phase": "logged_only",
                    "will_inject_in_phase_2": True
                }
            },
            message=f"Allocated ₹{total_allocated:,.2f} from {len(created_allocations)} projects" +
                   (" - SPG step completed" if step_completed else "") +
                   f" | {len(donor_depts)} donor dept(s) identified for injection"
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
        request.status = 'pending_spg'  # Move to SPG allocation

        await self.request_repo.update_entity(request)

        logger.info(
            f"  ✓ Initiator HOD approval recorded\n"
            f"    Status: {request.status}\n"
            f"    Next: SPG allocation"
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

        # Convert reservation to actual allocation using budget tracking service
        logger.info(f"  - Converting budget reservation to allocation...")
        try:
            await self.budget_tracking.convert_reservation_to_allocation(
                entity_type='CrossUtilizationAllocation',
                entity_id=allocation_id,
                converted_by=approved_by,
                reason=f"Donor HOD approved cross-util allocation (notes: {notes or 'none'})"
            )
            logger.info(f"    ✓ Budget reservation converted to allocation")
        except Exception as e:
            logger.error(f"    ❌ Failed to convert reservation: {e}")
            # Don't fail the approval, but log the error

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
        department_id: Optional[UUID] = None
    ) -> List[CrossUtilizationAllocation]:
        """
        Get pending allocations for donor HOD approval.

        Args:
            department_id: Optional filter by donor department

        Returns:
            List of pending CrossUtilizationAllocations
        """
        from sqlalchemy import select, and_

        conditions = [CrossUtilizationAllocation.status == 'pending']

        if department_id:
            conditions.append(CrossUtilizationAllocation.donor_department_id == department_id)

        stmt = select(CrossUtilizationAllocation).where(and_(*conditions))
        result = await self.session.execute(stmt)
        allocations = result.scalars().all()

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

        This releases the budget reservation and may trigger re-allocation by SPG.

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
            await self.budget_tracking.release_reservation(
                entity_type='CrossUtilizationAllocation',
                entity_id=allocation_id,
                released_by=rejected_by,
                reason=f"Donor HOD rejected: {reason}"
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
            f"    SPG may need to re-allocate from different projects"
        )

        return allocation

