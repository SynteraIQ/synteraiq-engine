"""Concrete implementation of BudgetMutationPort."""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Optional
from uuid import UUID
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from .interfaces import BudgetMutationPort, AOPProjectPort
from .mixins import BudgetMovementMixin, AuditLoggingMixin, MovementContext
from core_platform.repositories.finance import (
    BudgetAllocationRepository,
    BudgetReservationRepository,
)
from core_platform.repositories.finance.capex import (
    CapExBudgetMovementRepository,
)
from core_platform.entities.finance.capex.budget_movement import CapExBudgetMovement
from core_platform.entities.finance.budget_reservation import BudgetReservation
from core_platform.exceptions import ValidationException, ResourceNotFoundException


class BudgetMutationService(BudgetMutationPort, BudgetMovementMixin, AuditLoggingMixin):
    """Handles all CapEx budget mutations (reserve, release, allocate, transfer)."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        allocation_repo: Optional[BudgetAllocationRepository] = None,
        reservation_repo: Optional[BudgetReservationRepository] = None,
        movement_repo: Optional[CapExBudgetMovementRepository] = None,
        project_service: Optional[AOPProjectPort] = None,
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self.session = session
        self.allocation_repo = allocation_repo or BudgetAllocationRepository(session)
        self.reservation_repo = reservation_repo or BudgetReservationRepository(session)
        self.movement_repo = movement_repo or CapExBudgetMovementRepository(session)
        if project_service is None:
            raise ValueError("AOP project service must be provided")
        self.project_service = project_service
        self.logger = logger or logging.getLogger(__name__)

    async def reserve_proposal_budget(
        self,
        proposal_id: UUID,
        allocation_id: UUID,
        amount: Decimal,
        reserved_by: UUID,
        notes: Optional[str] = None,
        check_availability: bool = True,
    ) -> None:
        """Reserve budget for a draft/pending proposal."""
        if amount <= 0:
            raise ValidationException("Reservation amount must be positive")

        allocation = await self.allocation_repo.get_by_id(allocation_id)
        if not allocation:
            raise ResourceNotFoundException(f"Budget allocation {allocation_id} not found")

        # Only check availability if requested (skip for cross-util over-reservation)
        if check_availability:
            if allocation.available_budget < amount:
                raise ValidationException(
                    f"Insufficient budget. Available: {allocation.available_budget}, required: {amount}"
                )

        reservation = BudgetReservation(
            budget_allocation_id=allocation_id,
            reservation_type="proposal",
            entity_type="CapExProposal",
            entity_id=proposal_id,
            amount=amount,
            account_id=allocation.account_id,
            reserved_by=reserved_by,
            notes=notes,
        )
        self.session.add(reservation)

        before_reserved = allocation.reserved
        before_available = allocation.available_budget
        allocation.reserved += amount

        movement = self.build_movement(
            movement_type="reserve",
            budget_allocation_id=allocation_id,
            account_id=allocation.account_id,
            performed_by=reserved_by,
            amount=amount,
            currency=allocation.currency,
            fiscal_year=allocation.fiscal_year,
            context=MovementContext(
                before_reserved=before_reserved,
                after_reserved=allocation.reserved,
                before_allocated=allocation.allocated_amount,
                after_allocated=allocation.allocated_amount,
                before_available=before_available,
                after_available=allocation.available_budget,
            ),
            proposal_id=proposal_id,
            reason=notes or "Proposal budget reserved",
            extra={"reservation_id": "pending"},
        )
        self.session.add(movement)

        # TODO: [TECHNICAL DEBT] Remove this AOP update when refactoring to single source of truth
        # See docs/architecture/BUDGET_TRACKING_REFACTORING.md
        # Currently updates both budget_allocations (source of truth) and aop_project_years (reporting layer)
        # This creates dual tracking issues. Target: Make aop_project_years a computed/derived view.
        # Update project year reserved amount
        if allocation.aop_project_id:
            await self.project_service.adjust_reserved_amount(
                allocation.aop_project_id,
                allocation.fiscal_year,
                amount,
            )

        self.log_info(
            "Budget reserved",
            proposal_id=str(proposal_id),
            allocation_id=str(allocation_id),
            amount=str(amount),
        )

    async def adjust_reserved_proposal_budget(
        self,
        proposal_id: UUID,
        allocation_id: UUID,
        old_amount: Decimal,
        new_amount: Decimal,
        adjusted_by: UUID,
        notes: Optional[str] = None,
        check_availability: bool = True,
    ) -> None:
        delta = new_amount - old_amount
        if delta == 0:
            return

        allocation = await self.allocation_repo.get_by_id(allocation_id)
        if not allocation:
            raise ResourceNotFoundException(f"Budget allocation {allocation_id} not found")

        updated_reserved = allocation.reserved + delta
        if updated_reserved < 0:
            raise ValidationException("Reserved amount would become negative after adjustment")

        # Only check availability if requested (skip for cross-util over-reservation)
        if check_availability:
            if delta > 0 and allocation.available_budget < delta:
                raise ValidationException(
                    f"Insufficient budget. Available: {allocation.available_budget}, required: {delta}"
                )

        before_reserved = allocation.reserved
        before_available = allocation.available_budget

        allocation.reserved = updated_reserved

        movement = self.build_movement(
            movement_type="adjust",
            budget_allocation_id=allocation_id,
            account_id=allocation.account_id,
            performed_by=adjusted_by,
            amount=abs(delta),
            currency=allocation.currency,
            fiscal_year=allocation.fiscal_year,
            context=MovementContext(
                before_reserved=before_reserved,
                after_reserved=allocation.reserved,
                before_allocated=allocation.allocated_amount,
                after_allocated=allocation.allocated_amount,
                before_available=before_available,
                after_available=allocation.available_budget,
            ),
            proposal_id=proposal_id,
            reason=notes or "Proposal reservation adjusted",
            extra={"delta": str(delta)},
        )
        self.session.add(movement)

        # TODO: [TECHNICAL DEBT] Remove this AOP update when refactoring to single source of truth
        # See docs/architecture/BUDGET_TRACKING_REFACTORING.md
        if allocation.aop_project_id:
            await self.project_service.adjust_reserved_amount(
                allocation.aop_project_id,
                allocation.fiscal_year,
                delta,
            )

        self.log_info(
            "Budget reservation adjusted",
            proposal_id=str(proposal_id),
            allocation_id=str(allocation_id),
            delta=str(delta),
        )

    async def release_proposal_budget(
        self,
        proposal_id: UUID,
        allocation_id: UUID,
        released_by: UUID,
        reason: str,
    ) -> None:
        reservation = await self.reservation_repo.find_active_by_entity(
            entity_type="CapExProposal",
            entity_id=proposal_id,
        )
        if not reservation:
            # Nothing to release
            return

        allocation = await self.allocation_repo.get_by_id(allocation_id)
        if not allocation:
            raise ResourceNotFoundException(f"Budget allocation {allocation_id} not found")

        before_reserved = allocation.reserved
        before_available = allocation.available_budget

        allocation.reserved -= reservation.amount
        if allocation.reserved < 0:
            allocation.reserved = Decimal("0")

        reservation.status = "released"
        reservation.released_at = datetime.now()
        reservation.notes = reason

        movement = self.build_movement(
            movement_type="release",
            budget_allocation_id=allocation_id,
            account_id=allocation.account_id,
            performed_by=released_by,
            amount=reservation.amount,
            currency=allocation.currency,
            fiscal_year=allocation.fiscal_year,
            context=MovementContext(
                before_reserved=before_reserved,
                after_reserved=allocation.reserved,
                before_allocated=allocation.allocated_amount,
                after_allocated=allocation.allocated_amount,
                before_available=before_available,
                after_available=allocation.available_budget,
            ),
            proposal_id=proposal_id,
            reason=reason,
            extra={"reservation_id": str(reservation.id)},
        )
        self.session.add(movement)

        if allocation.aop_project_id:
            await self.project_service.adjust_reserved_amount(
                allocation.aop_project_id,
                allocation.fiscal_year,
                -reservation.amount,
            )

        self.log_info(
            "Budget reservation released",
            proposal_id=str(proposal_id),
            allocation_id=str(allocation_id),
            amount=str(reservation.amount),
        )

    async def allocate_proposal_budget(
        self,
        proposal_id: UUID,
        allocation_id: UUID,
        allocated_by: UUID,
        notes: Optional[str] = None,
    ) -> None:
        reservation = await self.reservation_repo.find_active_by_entity(
            entity_type="CapExProposal",
            entity_id=proposal_id,
        )
        if not reservation:
            return

        allocation = await self.allocation_repo.get_by_id(allocation_id)
        if not allocation:
            raise ResourceNotFoundException(f"Budget allocation {allocation_id} not found")

        before_reserved = allocation.reserved
        before_allocated = allocation.allocated_amount
        before_available = allocation.available_budget

        allocation.reserved -= reservation.amount
        if allocation.reserved < 0:
            allocation.reserved = Decimal("0")

        allocation.allocated_amount += reservation.amount

        reservation.status = "converted"
        reservation.released_at = datetime.now()
        reservation.notes = notes

        movement = self.build_movement(
            movement_type="allocate",
            budget_allocation_id=allocation_id,
            account_id=allocation.account_id,
            performed_by=allocated_by,
            amount=reservation.amount,
            currency=allocation.currency,
            fiscal_year=allocation.fiscal_year,
            context=MovementContext(
                before_reserved=before_reserved,
                after_reserved=allocation.reserved,
                before_allocated=before_allocated,
                after_allocated=allocation.allocated_amount,
                before_available=before_available,
                after_available=allocation.available_budget,
            ),
            proposal_id=proposal_id,
            reason=notes or "Proposal approved - reservation converted",
            extra={"reservation_id": str(reservation.id)},
        )
        self.session.add(movement)

        # TODO: [TECHNICAL DEBT] Remove these AOP updates when refactoring to single source of truth
        # See docs/architecture/BUDGET_TRACKING_REFACTORING.md
        # This converts reserved→allocated in both tables (dual update)
        if allocation.aop_project_id:
            await self.project_service.adjust_reserved_amount(
                allocation.aop_project_id,
                allocation.fiscal_year,
                -reservation.amount,
            )
            await self.project_service.adjust_allocated_amount(
                allocation.aop_project_id,
                allocation.fiscal_year,
                reservation.amount,
            )

        self.log_info(
            "Budget allocation confirmed",
            proposal_id=str(proposal_id),
            allocation_id=str(allocation_id),
            amount=str(reservation.amount),
        )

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
        if amount <= 0:
            raise ValidationException("Transfer amount must be positive")

        donor = await self.allocation_repo.get_by_id(from_allocation_id)
        recipient = await self.allocation_repo.get_by_id(to_allocation_id)

        if not donor:
            raise ResourceNotFoundException(f"Donor allocation {from_allocation_id} not found")
        if not recipient:
            raise ResourceNotFoundException(f"Recipient allocation {to_allocation_id} not found")

        if donor.allocated_amount < amount:
            raise ValidationException(
                f"Donor allocation has insufficient allocated amount (allocated={donor.allocated_amount}, required={amount})"
            )

        donor_before_allocated = donor.allocated_amount
        donor_before_available = donor.available_budget

        recipient_before_allocated = recipient.allocated_amount
        recipient_before_available = recipient.available_budget

        donor.allocated_amount -= amount
        recipient.allocated_amount += amount

        donor_movement = self.build_movement(
            movement_type="transfer_out",
            budget_allocation_id=from_allocation_id,
            account_id=donor.account_id,
            performed_by=performed_by,
            amount=amount,
            currency=donor.currency,
            fiscal_year=donor.fiscal_year,
            context=MovementContext(
                before_reserved=donor.reserved,
                after_reserved=donor.reserved,
                before_allocated=donor_before_allocated,
                after_allocated=donor.allocated_amount,
                before_available=donor_before_available,
                after_available=donor.available_budget,
            ),
            proposal_id=proposal_id,
            reason=reason or "Budget transferred out",
            extra={"cross_util_request_id": str(cross_util_request_id) if cross_util_request_id else None},
            from_entity={"type": "BudgetAllocation", "id": from_allocation_id, "name": donor.category},
            to_entity={"type": "BudgetAllocation", "id": to_allocation_id, "name": recipient.category},
        )

        recipient_movement = self.build_movement(
            movement_type="transfer_in",
            budget_allocation_id=to_allocation_id,
            account_id=recipient.account_id,
            performed_by=performed_by,
            amount=amount,
            currency=recipient.currency,
            fiscal_year=recipient.fiscal_year,
            context=MovementContext(
                before_reserved=recipient.reserved,
                after_reserved=recipient.reserved,
                before_allocated=recipient_before_allocated,
                after_allocated=recipient.allocated_amount,
                before_available=recipient_before_available,
                after_available=recipient.available_budget,
            ),
            proposal_id=proposal_id,
            reason=reason or "Budget transferred in",
            extra={"cross_util_request_id": str(cross_util_request_id) if cross_util_request_id else None},
            from_entity={"type": "BudgetAllocation", "id": from_allocation_id, "name": donor.category},
            to_entity={"type": "BudgetAllocation", "id": to_allocation_id, "name": recipient.category},
        )

        self.session.add(donor_movement)
        self.session.add(recipient_movement)

        # TODO: [TECHNICAL DEBT] Remove these AOP updates when refactoring to single source of truth
        # See docs/architecture/BUDGET_TRACKING_REFACTORING.md
        # This transfers allocated amounts between projects in both tables (dual update)
        if donor.aop_project_id:
            await self.project_service.adjust_allocated_amount(
                donor.aop_project_id,
                donor.fiscal_year,
                -amount,
            )
        if recipient.aop_project_id:
            await self.project_service.adjust_allocated_amount(
                recipient.aop_project_id,
                recipient.fiscal_year,
                amount,
            )

        self.log_info(
            "Budget transferred",
            from_allocation_id=str(from_allocation_id),
            to_allocation_id=str(to_allocation_id),
            amount=str(amount),
        )

    async def reserve_cross_util_allocation(
        self,
        allocation_id: UUID,
        donor_allocation_id: UUID,
        amount: Decimal,
        reserved_by: UUID,
        notes: Optional[str] = None,
        cross_util_request_id: Optional[UUID] = None,
    ) -> None:
        if amount <= 0:
            raise ValidationException("Reservation amount must be positive")

        donor_allocation = await self.allocation_repo.get_by_id(donor_allocation_id)
        if not donor_allocation:
            raise ResourceNotFoundException(f"Budget allocation {donor_allocation_id} not found")

        if donor_allocation.available_budget < amount:
            raise ValidationException(
                f"Insufficient budget. Available: {donor_allocation.available_budget}, required: {amount}"
            )

        reservation = BudgetReservation(
            budget_allocation_id=donor_allocation_id,
            reservation_type="cross_util_allocation",
            entity_type="CrossUtilizationAllocation",
            entity_id=allocation_id,
            amount=amount,
            account_id=donor_allocation.account_id,
            reserved_by=reserved_by,
            notes=notes,
        )
        self.session.add(reservation)

        before_reserved = donor_allocation.reserved
        before_available = donor_allocation.available_budget
        donor_allocation.reserved += amount

        movement = self.build_movement(
            movement_type="reserve",
            budget_allocation_id=donor_allocation_id,
            account_id=donor_allocation.account_id,
            performed_by=reserved_by,
            amount=amount,
            currency=donor_allocation.currency,
            fiscal_year=donor_allocation.fiscal_year,
            context=MovementContext(
                before_reserved=before_reserved,
                after_reserved=donor_allocation.reserved,
                before_allocated=donor_allocation.allocated_amount,
                after_allocated=donor_allocation.allocated_amount,
                before_available=before_available,
                after_available=donor_allocation.available_budget,
            ),
            proposal_id=None,
            reason=notes or "Cross-utilization allocation reserved",
            extra={
                "cross_util_allocation_id": str(allocation_id),
                "cross_util_request_id": str(cross_util_request_id) if cross_util_request_id else None,
            },
        )
        self.session.add(movement)

        if donor_allocation.aop_project_id:
            await self.project_service.adjust_reserved_amount(
                donor_allocation.aop_project_id,
                donor_allocation.fiscal_year,
                amount,
            )

        self.log_info(
            "Cross-utilization allocation reserved",
            allocation_id=str(allocation_id),
            donor_allocation_id=str(donor_allocation_id),
            amount=str(amount),
        )

    async def release_cross_util_allocation(
        self,
        allocation_id: UUID,
        donor_allocation_id: UUID,
        released_by: UUID,
        reason: str,
    ) -> None:
        reservation = await self.reservation_repo.find_active_by_entity(
            entity_type="CrossUtilizationAllocation",
            entity_id=allocation_id,
        )
        if not reservation:
            return

        donor_allocation = await self.allocation_repo.get_by_id(donor_allocation_id)
        if not donor_allocation:
            raise ResourceNotFoundException(f"Budget allocation {donor_allocation_id} not found")

        before_reserved = donor_allocation.reserved
        before_available = donor_allocation.available_budget

        donor_allocation.reserved -= reservation.amount
        if donor_allocation.reserved < 0:
            donor_allocation.reserved = Decimal("0")

        reservation.status = "released"
        reservation.released_at = datetime.now()
        reservation.notes = reason

        movement = self.build_movement(
            movement_type="release",
            budget_allocation_id=donor_allocation_id,
            account_id=donor_allocation.account_id,
            performed_by=released_by,
            amount=reservation.amount,
            currency=donor_allocation.currency,
            fiscal_year=donor_allocation.fiscal_year,
            context=MovementContext(
                before_reserved=before_reserved,
                after_reserved=donor_allocation.reserved,
                before_allocated=donor_allocation.allocated_amount,
                after_allocated=donor_allocation.allocated_amount,
                before_available=before_available,
                after_available=donor_allocation.available_budget,
            ),
            proposal_id=None,
            reason=reason,
            extra={
                "cross_util_allocation_id": str(allocation_id),
                "reservation_id": str(reservation.id),
            },
        )
        self.session.add(movement)

        if donor_allocation.aop_project_id:
            await self.project_service.adjust_reserved_amount(
                donor_allocation.aop_project_id,
                donor_allocation.fiscal_year,
                -reservation.amount,
            )

        self.log_info(
            "Cross-utilization allocation reservation released",
            allocation_id=str(allocation_id),
            donor_allocation_id=str(donor_allocation_id),
            amount=str(reservation.amount),
        )
