"""Abstract ports for CapEx budget services."""

from __future__ import annotations

from abc import ABC, abstractmethod
from decimal import Decimal
from typing import Any, Iterable, Optional
from uuid import UUID

from core_platform.entities.finance.budget_allocation import BudgetAllocation
from core_platform.entities.finance.capex.budget_movement import CapExBudgetMovement
from core_platform.entities.finance.capex.aop_project import AOPProjectYear


class BudgetMutationPort(ABC):
    """Operations that mutate CapEx budget state."""

    @abstractmethod
    async def reserve_proposal_budget(
        self,
        proposal_id: UUID,
        allocation_id: UUID,
        amount: Decimal,
        reserved_by: UUID,
        aop_project_id: Optional[UUID] = None,
        fiscal_year: Optional[int] = None,
        notes: Optional[str] = None,
        currency_unit: Optional[str] = None,
    ) -> None:
        """Reserve budget for a draft/pending proposal.

        Always reserves the requested amount, even if it causes negative available budget.
        No availability checks - allows over-reservation.

        Args:
            aop_project_id: AOP project ID (for updating AOPProjectYear source of truth)
            fiscal_year: Fiscal year (for updating AOPProjectYear source of truth)
            currency_unit: Currency unit of the amount (e.g., "Lacs", "L", "Crores", "Cr")
        """

    @abstractmethod
    async def adjust_reserved_proposal_budget(
        self,
        proposal_id: UUID,
        allocation_id: UUID,
        old_amount: Decimal,
        new_amount: Decimal,
        adjusted_by: UUID,
        aop_project_id: Optional[UUID] = None,
        fiscal_year: Optional[int] = None,
        notes: Optional[str] = None,
        check_availability: bool = True,
    ) -> None:
        """Adjust reservation when proposal amount changes.

        Args:
            aop_project_id: AOP project ID (for updating AOPProjectYear source of truth)
            fiscal_year: Fiscal year (for updating AOPProjectYear source of truth)
            check_availability: If True, validates sufficient budget before adjusting.
                              If False, allows over-reservation (for cross-util proposals).
        """

    @abstractmethod
    async def release_proposal_budget(
        self,
        proposal_id: UUID,
        allocation_id: UUID,
        released_by: UUID,
        reason: str,
        aop_project_id: Optional[UUID] = None,
        fiscal_year: Optional[int] = None,
    ) -> None:
        """Release reserved budget when proposal is cancelled/rejected.

        Args:
            aop_project_id: AOP project ID (for updating AOPProjectYear source of truth)
            fiscal_year: Fiscal year (for updating AOPProjectYear source of truth)
        """

    @abstractmethod
    async def allocate_proposal_budget(
        self,
        proposal_id: UUID,
        allocation_id: UUID,
        allocated_by: UUID,
        aop_project_id: Optional[UUID] = None,
        fiscal_year: Optional[int] = None,
        notes: Optional[str] = None,
    ) -> None:
        """Convert reserved amount to allocation on approval.

        Args:
            aop_project_id: AOP project ID (for updating AOPProjectYear source of truth)
            fiscal_year: Fiscal year (for updating AOPProjectYear source of truth)
        """

    @abstractmethod
    async def record_transfer(
        self,
        from_allocation_id: UUID,
        to_allocation_id: UUID,
        amount: Decimal,
        performed_by: UUID,
        proposal_id: Optional[UUID] = None,
        cross_util_request_id: Optional[UUID] = None,
        reason: Optional[str] = None,
    ) -> None:
        """Record cross-util or manual transfers between allocations."""

    @abstractmethod
    async def reserve_cross_util_allocation(
        self,
        allocation_id: UUID,
        donor_allocation_id: UUID,
        amount: Decimal,
        reserved_by: UUID,
        notes: Optional[str] = None,
        cross_util_request_id: Optional[UUID] = None,
    ) -> None:
        """Reserve donor budget for a cross-utilization allocation."""

    @abstractmethod
    async def release_cross_util_allocation(
        self,
        allocation_id: UUID,
        donor_allocation_id: UUID,
        released_by: UUID,
        reason: str,
    ) -> None:
        """Release donor budget reservation for a cross-utilization allocation."""


class BudgetQueryPort(ABC):
    """Read-only budget views for CapEx."""

    @abstractmethod
    async def list_allocations(
        self,
        *,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        fiscal_year: Optional[int] = None,
        department_id: Optional[UUID] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Iterable[BudgetAllocation]:
        """Return a paginated list of budget allocations matching filters."""

    @abstractmethod
    async def get_allocation(self, allocation_id: UUID) -> BudgetAllocation:
        """Fetch a single allocation with related context."""

    @abstractmethod
    async def list_movements(
        self,
        *,
        account_id: UUID,
        proposal_id: Optional[UUID] = None,
        allocation_id: Optional[UUID] = None,
        movement_type: Optional[str] = None,
        fiscal_year: Optional[int] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Iterable[CapExBudgetMovement]:
        """Return movement history for audit/reporting."""


class AOPProjectPort(ABC):
    """Operations that adjust AOP project year balances.

    Architecture: AOPProjectYear is the source of truth for allocated_amount
    and reserved_amount. These are updated directly by BudgetMutationService
    when proposals are submitted/approved/rejected. BudgetAllocation tables
    are kept for historical tracking and audit trail.
    """

    @abstractmethod
    async def refresh_from_import(
        self,
        project_id: UUID,
        fiscal_year: int,
        planned: Decimal,
        approved: Decimal,
        metadata: Optional[dict[str, Any]] = None,
    ) -> AOPProjectYear:
        """Synchronise project year data after import/admin edit."""
