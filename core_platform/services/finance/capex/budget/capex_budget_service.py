"""
CapEx Budget Service

Handles all CapEx budget-related operations:
1. Budget Allocations - View current budget status
2. Budget Movements - Complete audit trail
3. Budget Availability Check - For proposal validation

All methods return ServiceResult for consistent error handling.
"""

import logging
from typing import Optional, Dict, Any, List
from uuid import UUID
from datetime import datetime
from decimal import Decimal
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, desc, func
from sqlalchemy.orm import joinedload, selectinload

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.entities.finance.budget_allocation import BudgetAllocation
from core_platform.entities.finance.capex.budget_movement import CapExBudgetMovement
from core_platform.entities.finance.capex.aop_project import AOPProject, AOPProjectYear
from core_platform.entities.core.department import Department
from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository
from core_platform.repositories.finance.capex.capex_proposal import CapExProposalRepository
from core_platform.repositories.finance.capex.aop_project import AOPProjectRepository
from core_platform.repositories.finance.capex.aop_project_year import AOPProjectYearRepository
from core_platform.exceptions import ResourceNotFoundException
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class BudgetStatus:
    """Budget availability status for a proposal."""
    required: Decimal
    available: Decimal
    shortfall: Decimal
    has_sufficient: bool
    fiscal_year: int
    department_id: Optional[UUID]


class CapExBudgetService(BaseService):
    """
    Service for CapEx budget operations.

    Responsibilities:
    - View budget allocations (read-only)
    - View budget movements audit trail (read-only)
    - Check budget availability

    Note: Budget modifications happen automatically through:
    - AOP Upload → Creates allocations
    - Proposal Submit → Reserves budget
    - Proposal Approval → Allocates budget
    - Proposal Rejection → Releases budget
    """

    def __init__(self, session: AsyncSession):
        super().__init__(session)
        self._budget_repo = BudgetAllocationRepository(session)
        self._proposal_repo = CapExProposalRepository(session)
        self._aop_project_repo = AOPProjectRepository(session)
        self._aop_year_repo = AOPProjectYearRepository(session)

    def get_service_name(self) -> str:
        return "CapExBudgetService"

    # ========== Budget Allocations Methods ==========

    async def list_budget_allocations(
        self,
        account_id: UUID,
        fiscal_year: int,
        department_id: Optional[UUID] = None,
        budget_type: str = "capex"
    ) -> ServiceResult:
        """
        Get list of budget allocations for CapEx.

        Returns all budget allocations with current status and summary totals.
        """
        try:
            logger.info(
                f"Fetching budget allocations\n"
                f"  Account: {account_id}\n"
                f"  Fiscal Year: {fiscal_year}\n"
                f"  Department: {department_id}\n"
                f"  Budget Type: {budget_type}"
            )

            # Build query
            stmt = select(BudgetAllocation).where(
                and_(
                    BudgetAllocation.account_id == account_id,
                    BudgetAllocation.fiscal_year == fiscal_year,
                    BudgetAllocation.budget_type == budget_type,
                    BudgetAllocation.is_active == True
                )
            ).options(
                selectinload(BudgetAllocation.aop_project).selectinload(AOPProject.department_entity),
                selectinload(BudgetAllocation.department)
            )

            # Filter by department if provided
            if department_id:
                stmt = stmt.where(BudgetAllocation.department_id == department_id)

            # Order by department, then project
            stmt = stmt.order_by(BudgetAllocation.department_id, BudgetAllocation.aop_project_id)

            result = await self.session.execute(stmt)
            allocations = result.scalars().all()

            # Format response
            allocations_data = []
            total_budget = Decimal('0')
            total_allocated = Decimal('0')
            total_reserved = Decimal('0')
            total_available = Decimal('0')

            for allocation in allocations:
                project = allocation.aop_project
                department = allocation.department or (project.department_entity if project else None)

                alloc_data = {
                    "id": str(allocation.id),
                    "department_id": str(allocation.department_id) if allocation.department_id else None,
                    "department_name": department.name if department else "N/A",
                    "aop_project_id": str(allocation.aop_project_id) if allocation.aop_project_id else None,
                    "aop_project_name": project.name if project else "N/A",
                    "aop_project_no": project.project_no if project else None,
                    "fiscal_year": allocation.fiscal_year,
                    "budget_type": allocation.budget_type,
                    "total": float(allocation.total_budget),
                    "allocated_amount": float(allocation.allocated_amount),
                    "reserved": float(allocation.reserved),
                    "available_budget": float(allocation.available_budget),
                    "currency": allocation.currency or "INR",
                    # Display formatted
                    "total_display": self._format_amount(allocation.total_budget),
                    "allocated_display": self._format_amount(allocation.allocated_amount),
                    "reserved_display": self._format_amount(allocation.reserved),
                    "available_display": self._format_amount(allocation.available_budget),
                    # Percentages
                    "allocated_percent": (float(allocation.allocated_amount) / float(allocation.total_budget) * 100) if allocation.total_budget > 0 else 0,
                    "reserved_percent": (float(allocation.reserved) / float(allocation.total_budget) * 100) if allocation.total_budget > 0 else 0,
                    "available_percent": (float(allocation.available_budget) / float(allocation.total_budget) * 100) if allocation.total_budget > 0 else 0,
                }

                allocations_data.append(alloc_data)

                # Accumulate totals
                total_budget += allocation.total_budget
                total_allocated += allocation.allocated_amount
                total_reserved += allocation.reserved
                total_available += allocation.available_budget

            logger.info(f"Found {len(allocations)} budget allocations")

            return ServiceResult.success_result(
                message="Budget allocations retrieved successfully",
                data={
                    "allocations": allocations_data,
                    "total_count": len(allocations_data),
                    "summary": {
                        "total_budget": float(total_budget),
                        "total_allocated": float(total_allocated),
                        "total_reserved": float(total_reserved),
                        "total_available": float(total_available),
                        "total_budget_display": self._format_amount(total_budget),
                        "total_allocated_display": self._format_amount(total_allocated),
                        "total_reserved_display": self._format_amount(total_reserved),
                        "total_available_display": self._format_amount(total_available),
                    }
                }
            )

        except Exception as e:
            logger.error(f"Error fetching budget allocations: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to fetch budget allocations: {str(e)}",
                errors=["FETCH_ERROR"]
            )

    async def get_budget_allocation(
        self,
        allocation_id: UUID,
        account_id: UUID
    ) -> ServiceResult:
        """
        Get detailed information about a specific budget allocation.
        """
        try:
            stmt = select(BudgetAllocation).where(
                and_(
                    BudgetAllocation.id == allocation_id,
                    BudgetAllocation.account_id == account_id
                )
            ).options(
                selectinload(BudgetAllocation.aop_project),
                selectinload(BudgetAllocation.department_entity)
            )

            result = await self.session.execute(stmt)
            allocation = result.scalar_one_or_none()

            if not allocation:
                return ServiceResult.error_result(
                    message="Budget allocation not found",
                    errors=["NOT_FOUND"]
                )

            project = allocation.aop_project
            department = allocation.department_entity or (project.department_entity if project else None)

            data = {
                "id": str(allocation.id),
                "department_id": str(allocation.department_id) if allocation.department_id else None,
                "department_name": department.name if department else None,
                "aop_project_id": str(allocation.aop_project_id) if allocation.aop_project_id else None,
                "aop_project_name": project.name if project else None,
                "aop_project_no": project.project_no if project else None,
                "fiscal_year": allocation.fiscal_year,
                "budget_type": allocation.budget_type,
                "total": float(allocation.total),
                "allocated_amount": float(allocation.allocated_amount),
                "reserved": float(allocation.reserved),
                "available_budget": float(allocation.available_budget),
                "currency": allocation.currency or "INR",
                "created_at": allocation.created_at.isoformat() if allocation.created_at else None,
                "updated_at": allocation.updated_at.isoformat() if allocation.updated_at else None,
                # Display formatted
                "total_display": self._format_amount(allocation.total),
                "allocated_display": self._format_amount(allocation.allocated_amount),
                "reserved_display": self._format_amount(allocation.reserved),
                "available_display": self._format_amount(allocation.available_budget),
            }

            return ServiceResult.success_result(
                message="Budget allocation retrieved successfully",
                data=data
            )

        except Exception as e:
            logger.error(f"Error fetching budget allocation {allocation_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to fetch budget allocation: {str(e)}",
                errors=["FETCH_ERROR"]
            )

    # ========== Budget Movements Methods ==========

    async def list_budget_movements(
        self,
        account_id: UUID,
        proposal_id: Optional[UUID] = None,
        project_id: Optional[UUID] = None,
        department_id: Optional[UUID] = None,
        movement_type: Optional[str] = None,
        fiscal_year: Optional[int] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 100,
        offset: int = 0
    ) -> ServiceResult:
        """
        Get complete audit trail of budget movements.

        Returns chronological list of all budget operations with filters.
        """
        try:
            logger.info(
                f"Fetching budget movements\n"
                f"  Proposal: {proposal_id}\n"
                f"  Project: {project_id}\n"
                f"  Department: {department_id}\n"
                f"  Type: {movement_type}\n"
                f"  Fiscal Year: {fiscal_year}\n"
                f"  Limit: {limit}, Offset: {offset}"
            )

            # Build query with join to filter by account
            from core_platform.entities.finance.capex.capex_proposal import CapExProposal

            stmt = select(CapExBudgetMovement).join(
                CapExProposal,
                CapExBudgetMovement.proposal_id == CapExProposal.id
            ).where(
                CapExProposal.account_id == account_id
            )

            # Apply filters
            if proposal_id:
                stmt = stmt.where(CapExBudgetMovement.proposal_id == proposal_id)

            if movement_type:
                stmt = stmt.where(CapExBudgetMovement.movement_type == movement_type)

            if fiscal_year:
                stmt = stmt.where(CapExBudgetMovement.fiscal_year == fiscal_year)

            if start_date:
                stmt = stmt.where(CapExBudgetMovement.performed_at >= start_date)

            if end_date:
                stmt = stmt.where(CapExBudgetMovement.performed_at <= end_date)

            # Order by most recent first
            stmt = stmt.order_by(desc(CapExBudgetMovement.performed_at))

            # Get total count before pagination
            count_stmt = select(func.count()).select_from(stmt.alias())
            count_result = await self.session.execute(count_stmt)
            total_count = count_result.scalar() or 0

            # Apply pagination
            stmt = stmt.limit(limit).offset(offset)

            # Load relationships
            stmt = stmt.options(
                joinedload(CapExBudgetMovement.proposal),
                joinedload(CapExBudgetMovement.performed_by_user)
            )

            # Execute
            result = await self.session.execute(stmt)
            movements = result.scalars().all()

            # Format response
            movements_data = []
            for movement in movements:
                movements_data.append({
                    "id": str(movement.id),
                    "proposal_id": str(movement.proposal_id),
                    "proposal_no": movement.proposal.proposal_no if movement.proposal else None,
                    "movement_type": movement.movement_type,
                    "from_entity_type": movement.from_entity_type,
                    "from_entity_id": str(movement.from_entity_id) if movement.from_entity_id else None,
                    "from_entity_name": movement.from_entity_name,
                    "to_entity_type": movement.to_entity_type,
                    "to_entity_id": str(movement.to_entity_id) if movement.to_entity_id else None,
                    "to_entity_name": movement.to_entity_name,
                    "amount": float(movement.amount),
                    "currency": movement.currency,
                    "fiscal_year": movement.fiscal_year,
                    "before_allocated": float(movement.before_allocated) if movement.before_allocated else None,
                    "after_allocated": float(movement.after_allocated) if movement.after_allocated else None,
                    "before_reserved": float(movement.before_reserved) if movement.before_reserved else None,
                    "after_reserved": float(movement.after_reserved) if movement.after_reserved else None,
                    "before_available": float(movement.before_available) if movement.before_available else None,
                    "after_available": float(movement.after_available) if movement.after_available else None,
                    "reason": movement.reason,
                    "context": movement.context,
                    "performed_by": str(movement.performed_by),
                    "performed_by_name": movement.performed_by_user.full_name if movement.performed_by_user else None,
                    "performed_at": movement.performed_at.isoformat(),
                    "performed_at_display": movement.performed_at.strftime("%b %d, %Y %I:%M %p"),
                    # Display formatted amounts
                    "amount_display": self._format_amount(movement.amount),
                    "before_allocated_display": self._format_amount(movement.before_allocated) if movement.before_allocated else None,
                    "after_allocated_display": self._format_amount(movement.after_allocated) if movement.after_allocated else None,
                    "before_available_display": self._format_amount(movement.before_available) if movement.before_available else None,
                    "after_available_display": self._format_amount(movement.after_available) if movement.after_available else None,
                })

            logger.info(f"Found {len(movements)} budget movements (total: {total_count})")

            return ServiceResult.success_result(
                message="Budget movements retrieved successfully",
                data={
                    "movements": movements_data,
                    "total_count": total_count,
                    "limit": limit,
                    "offset": offset,
                    "has_more": (offset + len(movements)) < total_count
                }
            )

        except Exception as e:
            logger.error(f"Error fetching budget movements: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to fetch budget movements: {str(e)}",
                errors=["FETCH_ERROR"]
            )

    async def get_budget_movement(
        self,
        movement_id: UUID,
        account_id: UUID
    ) -> ServiceResult:
        """
        Get detailed information about a specific budget movement.
        """
        try:
            stmt = select(CapExBudgetMovement).where(
                and_(
                    CapExBudgetMovement.id == movement_id,
                    CapExBudgetMovement.account_id == account_id
                )
            ).options(
                joinedload(CapExBudgetMovement.proposal),
                joinedload(CapExBudgetMovement.performed_by_user)
            )

            result = await self.session.execute(stmt)
            movement = result.scalar_one_or_none()

            if not movement:
                return ServiceResult.error_result(
                    message="Budget movement not found",
                    errors=["NOT_FOUND"]
                )

            # Format response
            data = {
                "id": str(movement.id),
                "proposal_id": str(movement.proposal_id),
                "proposal_no": movement.proposal.proposal_no if movement.proposal else None,
                "proposal_name": movement.proposal.name if movement.proposal else None,
                "movement_type": movement.movement_type,
                "from_entity_type": movement.from_entity_type,
                "from_entity_id": str(movement.from_entity_id) if movement.from_entity_id else None,
                "from_entity_name": movement.from_entity_name,
                "to_entity_type": movement.to_entity_type,
                "to_entity_id": str(movement.to_entity_id) if movement.to_entity_id else None,
                "to_entity_name": movement.to_entity_name,
                "amount": float(movement.amount),
                "currency": movement.currency,
                "fiscal_year": movement.fiscal_year,
                "before_allocated": float(movement.before_allocated) if movement.before_allocated else None,
                "after_allocated": float(movement.after_allocated) if movement.after_allocated else None,
                "before_reserved": float(movement.before_reserved) if movement.before_reserved else None,
                "after_reserved": float(movement.after_reserved) if movement.after_reserved else None,
                "before_available": float(movement.before_available) if movement.before_available else None,
                "after_available": float(movement.after_available) if movement.after_available else None,
                "reason": movement.reason,
                "context": movement.context,
                "performed_by": str(movement.performed_by),
                "performed_by_name": movement.performed_by_user.full_name if movement.performed_by_user else None,
                "performed_by_email": movement.performed_by_user.email if movement.performed_by_user else None,
                "performed_at": movement.performed_at.isoformat(),
                "performed_at_display": movement.performed_at.strftime("%b %d, %Y %I:%M %p"),
                # Display formatted amounts
                "amount_display": self._format_amount(movement.amount),
                "before_allocated_display": self._format_amount(movement.before_allocated) if movement.before_allocated else None,
                "after_allocated_display": self._format_amount(movement.after_allocated) if movement.after_allocated else None,
                "before_available_display": self._format_amount(movement.before_available) if movement.before_available else None,
                "after_available_display": self._format_amount(movement.after_available) if movement.after_available else None,
            }

            return ServiceResult.success_result(
                message="Budget movement retrieved successfully",
                data=data
            )

        except Exception as e:
            logger.error(f"Error fetching budget movement {movement_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to fetch budget movement: {str(e)}",
                errors=["FETCH_ERROR"]
            )

    # ========== Budget Check Methods ==========

    async def check_budget_availability(
        self,
        department_id: UUID,
        fiscal_year: int,
        amount: Decimal
    ) -> ServiceResult:
        """
        Check if department has sufficient budget for a proposal amount.

        Used by UI before proposal submission to determine:
        - If cross-utilization is needed
        - What the shortfall amount is
        """
        try:
            logger.info(
                f"Checking budget availability\n"
                f"  Department: {department_id}\n"
                f"  Fiscal Year: {fiscal_year}\n"
                f"  Amount: ₹{amount}"
            )

            # Get available budget
            available_budget = await self._budget_repo.get_department_available_budget(
                department_id=department_id,
                fiscal_year=fiscal_year
            )

            # Calculate shortfall
            shortfall = max(Decimal('0'), amount - available_budget)
            has_sufficient = (shortfall == 0)

            logger.info(
                f"Budget check result\n"
                f"  Required: ₹{amount}\n"
                f"  Available: ₹{available_budget}\n"
                f"  Shortfall: ₹{shortfall}\n"
                f"  Sufficient: {has_sufficient}"
            )

            return ServiceResult.success_result(
                message="Budget check completed",
                data={
                    "has_sufficient": has_sufficient,
                    "required": float(amount),
                    "available": float(available_budget),
                    "shortfall": float(shortfall),
                    "fiscal_year": fiscal_year,
                    "department_id": str(department_id)
                }
            )

        except Exception as e:
            logger.error(f"Budget check failed: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Budget check failed: {str(e)}",
                errors=["BUDGET_CHECK_ERROR"]
            )

    # ========== Helper Methods ==========

    def _format_amount(self, amount) -> str:
        """Format amount in INR with L/Cr notation"""
        if not amount:
            return "₹0"

        amount = Decimal(str(amount))

        if amount >= 10000000:  # 1 crore
            return f"₹{amount/10000000:.2f} Cr"
        elif amount >= 100000:  # 1 lakh
            return f"₹{amount/100000:.2f} L"
        else:
            return f"₹{amount:,.2f}"

    # ========== Budget Availability Check Methods ==========

    async def check_proposal_budget(self, proposal_id: UUID) -> BudgetStatus:
        """
        Check if proposal has sufficient budget.

        Business Logic:
        1. Get proposal required amount
        2. Get department available budget
        3. Calculate shortfall
        4. Return structured result

        Args:
            proposal_id: Proposal UUID

        Returns:
            BudgetStatus with all budget information

        Raises:
            ResourceNotFoundException: If proposal not found
        """
        logger.info(f"Checking budget for proposal {proposal_id}")

        # 1. Get proposal
        proposal = await self._proposal_repo.get_by_id(proposal_id)

        if not proposal:
            raise ResourceNotFoundException(f"Proposal {proposal_id} not found")

        required_amount = proposal.amount
        fiscal_year = proposal.fiscal_year

        # 2. Get available budget from AOP projects
        available_amount = Decimal(0)

        if proposal.department_id:
            # Calculate from AOP project budgets for this department and fiscal year
            available_amount = await self._calculate_department_budget_from_aop(
                department_id=proposal.department_id,
                fiscal_year=fiscal_year
            )
            logger.debug(
                f"Department budget from AOP | "
                f"dept={proposal.department_id} | "
                f"fy={fiscal_year} | "
                f"available=₹{available_amount}"
            )
        else:
            # Account-level proposal (no department)
            # TODO: Implement account-level budget check
            logger.warning("Account-level budget check not yet implemented")
            available_amount = Decimal(0)

        # 3. Calculate shortfall
        shortfall = max(Decimal(0), required_amount - available_amount)
        has_sufficient = (shortfall == 0)

        logger.info(
            f"Budget check complete | "
            f"required=₹{required_amount} | "
            f"available=₹{available_amount} | "
            f"shortfall=₹{shortfall} | "
            f"sufficient={has_sufficient}"
        )

        return BudgetStatus(
            required=required_amount,
            available=available_amount,
            shortfall=shortfall,
            has_sufficient=has_sufficient,
            fiscal_year=fiscal_year,
            department_id=proposal.department_id
        )

    async def _calculate_department_budget_from_aop(
        self,
        department_id: UUID,
        fiscal_year: int
    ) -> Decimal:
        """
        Calculate available budget from AOP projects for a department.

        Budget Available = SUM(aop_project_years.planned)
        WHERE project.department_id = department_id
        AND year.fiscal_year = fiscal_year

        Args:
            department_id: Department UUID
            fiscal_year: Fiscal year

        Returns:
            Total planned budget from AOP projects
        """
        # Query: SUM planned amounts from AOP project years
        # Join with projects to filter by department
        stmt = (
            select(func.coalesce(func.sum(AOPProjectYear.planned), 0))
            .select_from(AOPProjectYear)
            .join(AOPProject, AOPProjectYear.project_id == AOPProject.id)
            .where(
                and_(
                    AOPProject.department_id == department_id,
                    AOPProjectYear.fiscal_year == fiscal_year,
                    AOPProject.deleted_at.is_(None)  # Not deleted
                )
            )
        )

        result = await self.session.execute(stmt)
        total_budget = result.scalar_one()

        logger.info(
            f"Calculated budget from AOP projects | "
            f"dept={department_id} | "
            f"fy={fiscal_year} | "
            f"total=₹{total_budget}"
        )

        return Decimal(str(total_budget))

    async def validate_budget_sufficient(self, proposal_id: UUID) -> bool:
        """
        Quick check if budget is sufficient.

        Args:
            proposal_id: Proposal UUID

        Returns:
            True if budget is sufficient, False otherwise
        """
        status = await self.check_proposal_budget(proposal_id)
        return status.has_sufficient

    # ========== Budget Transfer Methods (for Cross-Utilization) ==========

    async def transfer_budget(
        self,
        from_project_id: UUID,
        to_department_id: UUID,
        amount: Decimal,
        allocation_id: UUID,
        fiscal_year: int,
        performed_by: UUID
    ) -> Dict[str, Any]:
        """
        Execute budget transfer from source project to target department.

        Business Logic:
        1. Validate source has sufficient budget
        2. Deduct from source project's available budget
        3. Add to target department's available budget
        4. Create budget movement record for audit trail
        5. Update allocation status

        Args:
            from_project_id: Source AOP project ID
            to_department_id: Target department ID
            amount: Amount to transfer
            allocation_id: Cross-util allocation ID (for tracking)
            fiscal_year: Fiscal year
            performed_by: User performing the transfer

        Returns:
            Dict with transfer details

        Raises:
            ResourceNotFoundException: If source/target not found
            BusinessException: If insufficient budget
        """
        from core_platform.exceptions import BusinessException

        logger.info(
            f"Transferring budget | "
            f"from_project={from_project_id} | "
            f"to_dept={to_department_id} | "
            f"amount=₹{amount}"
        )

        # 1. Get source project budget
        source_budget = await self._budget_repo.get_by_project_and_year(
            project_id=from_project_id,
            fiscal_year=fiscal_year
        )

        if not source_budget:
            raise ResourceNotFoundException(
                f"Budget not found for project {from_project_id}, FY {fiscal_year}"
            )

        # 2. Validate sufficient budget
        if source_budget.allocated_amount < amount:
            raise BusinessException(
                f"Insufficient budget. Available: ₹{source_budget.allocated_amount}, "
                f"Required: ₹{amount}"
            )

        # 3. Deduct from source
        source_budget.allocated_amount -= amount
        source_budget.committed_amount += amount
        await self._budget_repo.update_entity(source_budget)

        logger.info(f"✅ Deducted ₹{amount} from project {from_project_id}")

        # 4. Add to target department
        target_budget = await self._budget_repo.get_by_department_and_year(
            department_id=to_department_id,
            fiscal_year=fiscal_year
        )

        if target_budget:
            target_budget.allocated_amount += amount
            await self._budget_repo.update_entity(target_budget)
        else:
            # Create new budget allocation for target department
            from core_platform.entities.finance.budget_allocation import BudgetAllocation
            target_budget = BudgetAllocation(
                department_id=to_department_id,
                fiscal_year=fiscal_year,
                budget_type="capex",
                allocated_amount=amount,
                committed_amount=Decimal(0),
                created_by=performed_by
            )
            await self._budget_repo.create(target_budget)

        logger.info(f"✅ Added ₹{amount} to department {to_department_id}")

        # 5. Create budget movement record (audit trail)
        movement = CapExBudgetMovement(
            movement_type="cross_util_transfer",
            from_entity_type="AOPProject",
            from_entity_id=from_project_id,
            to_entity_type="Department",
            to_entity_id=to_department_id,
            amount=amount,
            currency="LACS",  # TODO: Get from source budget
            cross_util_allocation_id=allocation_id,
            fiscal_year=fiscal_year,
            performed_by=performed_by,
            performed_at=datetime.now(timezone.utc),
            reason="Cross-utilization budget transfer"
        )

        self.session.add(movement)

        return {
            "from_project_id": str(from_project_id),
            "to_department_id": str(to_department_id),
            "amount_transferred": float(amount),
            "allocation_id": str(allocation_id),
            "movement_id": str(movement.id)
        }

