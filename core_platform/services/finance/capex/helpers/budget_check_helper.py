"""
Budget Check Helper

Helper for checking budget availability for proposals.
Clean separation from main proposal service.
"""

from uuid import UUID
from decimal import Decimal
from dataclasses import dataclass
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.finance.capex.capex_proposal import CapExProposalRepository
from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository
from core_platform.exceptions import ResourceNotFoundException
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class BudgetStatus:
    """Budget availability status for a proposal."""
    required: Decimal
    available: Decimal
    shortfall: Decimal
    has_sufficient: bool
    fiscal_year: int
    department_id: Optional[UUID]


class BudgetCheckHelper:
    """
    Helper for budget availability checks.

    Responsibilities:
    - Calculate department available budget
    - Determine if proposal has sufficient budget
    - Calculate shortfall for cross-utilization
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.proposal_repo = CapExProposalRepository(session)
        self.budget_repo = BudgetAllocationRepository(session)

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
        proposal = await self.proposal_repo.get_by_id(proposal_id)

        if not proposal:
            raise ResourceNotFoundException(f"Proposal {proposal_id} not found")

        required_amount = proposal.amount
        fiscal_year = proposal.fiscal_year

        # 2. Get available budget based on proposal context
        available_amount = Decimal(0)

        if proposal.department_id:
            # Department-level proposal
            available_amount = await self.budget_repo.get_department_available_budget(
                department_id=proposal.department_id,
                fiscal_year=fiscal_year
            )
            logger.debug(
                f"Department budget | "
                f"dept={proposal.department_id} | "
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

