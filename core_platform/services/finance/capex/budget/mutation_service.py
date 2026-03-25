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
from core_platform.repositories.finance.capex.aop import (
    AOPProjectYearRepository,
)
from core_platform.entities.finance.capex.budget_movement import CapExBudgetMovement
from core_platform.entities.finance.budget_reservation import BudgetReservation
from core_platform.exceptions import ValidationException, ResourceNotFoundException


class BudgetMutationService(BudgetMutationPort, BudgetMovementMixin, AuditLoggingMixin):
    """
    Handles all CapEx budget mutations (reserve, release, allocate, transfer).

    **ARCHITECTURE - AOPProjectYear as Source of Truth**:
    - AOPProjectYear.allocated_amount and reserved_amount are updated directly
    - BudgetAllocation tables are kept for historical tracking and audit trail
    - Both tables are updated in each mutation for consistency

    **SYNCHRONIZATION REQUIREMENT**:
    - BudgetAllocation MUST stay in sync with AOPProjectYear for historical purposes
    - When AOPProjectYear changes, BudgetAllocation must be updated to match
    - BudgetMovement records are created for all changes (audit trail)
    - Currency conversion: AOPProjectYear (absolute rupees) ↔ BudgetAllocation (account currency units)
    """

    def __init__(
        self,
        session: AsyncSession,
        *,
        allocation_repo: Optional[BudgetAllocationRepository] = None,
        reservation_repo: Optional[BudgetReservationRepository] = None,
        movement_repo: Optional[CapExBudgetMovementRepository] = None,
        aop_year_repo: Optional[AOPProjectYearRepository] = None,
        project_service: Optional[AOPProjectPort] = None,
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self.session = session
        self.allocation_repo = allocation_repo or BudgetAllocationRepository(session)
        self.reservation_repo = reservation_repo or BudgetReservationRepository(session)
        self.movement_repo = movement_repo or CapExBudgetMovementRepository(session)
        self.aop_year_repo = aop_year_repo or AOPProjectYearRepository(session)
        if project_service is None:
            raise ValueError("AOP project service must be provided")
        self.project_service = project_service
        self.logger = logger or logging.getLogger(__name__)

    async def _update_aop_year_reserved(
        self,
        aop_project_id: Optional[UUID],
        fiscal_year: Optional[int],
        delta: Decimal,
    ) -> None:
        """
        Update reserved_amount on AOPProjectYear.

        Args:
            aop_project_id: AOP project ID (skip if None - unbudgeted proposal)
            fiscal_year: Fiscal year to update
            delta: Amount to add (positive) or subtract (negative)
        """
        if not aop_project_id or not fiscal_year:
            self.log_info(
                "Skipping AOPProjectYear update - unbudgeted proposal",
                aop_project_id=str(aop_project_id) if aop_project_id else None,
                fiscal_year=fiscal_year,
            )
            return

        aop_year = await self.aop_year_repo.find_by_project_and_year(
            project_id=aop_project_id,
            fiscal_year=fiscal_year,
        )

        if not aop_year:
            self.logger.error(
                f"❌ AOPProjectYear not found for project {aop_project_id}, fiscal_year {fiscal_year} | "
                f"Cannot update reserved_amount. This will cause budget inconsistency!"
            )
            return

        before_reserved = aop_year.reserved_amount or Decimal("0")
        new_reserved = before_reserved + delta

        # Prevent negative reserved
        if new_reserved < 0:
            new_reserved = Decimal("0")

        aop_year.reserved_amount = new_reserved

        self.log_info(
            "AOPProjectYear reserved_amount updated",
            aop_project_id=str(aop_project_id),
            fiscal_year=fiscal_year,
            before=str(before_reserved),
            after=str(new_reserved),
            delta=str(delta),
        )

    async def _update_aop_year_allocated(
        self,
        aop_project_id: Optional[UUID],
        fiscal_year: Optional[int],
        delta: Decimal,
    ) -> None:
        """
        Update allocated_amount on AOPProjectYear.

        Args:
            aop_project_id: AOP project ID (skip if None - unbudgeted proposal)
            fiscal_year: Fiscal year to update
            delta: Amount to add (positive) or subtract (negative)
        """
        if not aop_project_id or not fiscal_year:
            self.log_info(
                "Skipping AOPProjectYear allocated update - unbudgeted proposal",
                aop_project_id=str(aop_project_id) if aop_project_id else None,
                fiscal_year=fiscal_year,
            )
            return

        aop_year = await self.aop_year_repo.find_by_project_and_year(
            project_id=aop_project_id,
            fiscal_year=fiscal_year,
        )

        if not aop_year:
            self.logger.error(
                f"❌ AOPProjectYear not found for project {aop_project_id}, fiscal_year {fiscal_year} | "
                f"Cannot update allocated_amount. This will cause budget inconsistency!"
            )
            return

        before_allocated = aop_year.allocated_amount or Decimal("0")
        new_allocated = before_allocated + delta

        # Prevent negative allocated
        if new_allocated < 0:
            new_allocated = Decimal("0")

        aop_year.allocated_amount = new_allocated

        self.log_info(
            "AOPProjectYear allocated_amount updated",
            aop_project_id=str(aop_project_id),
            fiscal_year=fiscal_year,
            before=str(before_allocated),
            after=str(new_allocated),
            delta=str(delta),
        )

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
        """
        Reserve budget for a draft/pending proposal.

        Always reserves the requested amount, even if it causes negative available budget.
        No availability checks - allows over-reservation.

        Args:
            proposal_id: Proposal ID
            allocation_id: Budget allocation ID
            amount: Amount in account currency unit (e.g., Lacs)
            reserved_by: User ID reserving the budget
            aop_project_id: Optional AOP project ID (for budgeted proposals)
            fiscal_year: Optional fiscal year
            notes: Optional notes
            currency_unit: Currency unit of the amount (e.g., "Lacs", "L", "Crores", "Cr")
                          If None, will try to infer from allocation.currency
        """
        if amount <= 0:
            raise ValidationException("Reservation amount must be positive")

        allocation = await self.allocation_repo.get_by_id(allocation_id)
        if not allocation:
            raise ResourceNotFoundException(f"Budget allocation {allocation_id} not found")

        # Determine currency unit for conversion
        # AOPProjectYear stores amounts in absolute rupees, so we need to convert
        # BUG FIX: allocation.currency is "INR" (currency code), not "LACS" (currency unit)
        # For INR, default to LACS as the display unit
        unit = currency_unit
        if not unit:
            currency_code = allocation.currency or "INR"
            # Map currency code to default display unit
            if currency_code == "INR":
                unit = "LACS"  # Default display unit for INR
            else:
                unit = currency_code  # For other currencies, use as-is

        # Convert amount to absolute rupees for AOPProjectYear update
        # BudgetAllocation stores in account currency unit, so keep original amount for that
        amount_abs = self.to_absolute(amount, unit)

        reservation = BudgetReservation(
            budget_allocation_id=allocation_id,
            reservation_type="proposal",
            entity_type="CapExProposal",
            entity_id=proposal_id,
            amount=amount,  # Store in account currency unit
            account_id=allocation.account_id,
            reserved_by=reserved_by,
            notes=notes,
        )
        self.session.add(reservation)

        # STEP 1: Update AOPProjectYear.reserved_amount FIRST (source of truth)
        # This must happen before BudgetAllocation update
        # AOPProjectYear stores in absolute rupees, so use converted amount
        if aop_project_id and fiscal_year:
            await self._update_aop_year_reserved(
                aop_project_id=aop_project_id,
                fiscal_year=fiscal_year,
                delta=amount_abs,  # Converted to absolute rupees
            )

        # STEP 2: Update BudgetAllocation.reserved (for tracking/audit)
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
        aop_project_id: Optional[UUID] = None,
        fiscal_year: Optional[int] = None,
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

        # Check availability if requested (skip for cross-util over-reservation)
        # Only budgeted proposals (with aop_project_id) have budget checks
        # Unbudgeted proposals skip budget availability check entirely
        if check_availability and delta > 0 and aop_project_id and fiscal_year:
            aop_year = await self.aop_year_repo.find_by_project_and_year(
                project_id=aop_project_id,
                fiscal_year=fiscal_year,
            )
            if aop_year:
                # BUG FIX: Convert delta to absolute rupees for comparison
                currency_code = allocation.currency or "INR"
                if currency_code == "INR":
                    unit = "LACS"
                else:
                    unit = currency_code
                delta_abs = self.to_absolute(delta, unit)

                if aop_year.available_amount < delta_abs:
                    raise ValidationException(
                        f"Insufficient budget in AOP year {fiscal_year}. "
                        f"Available: {aop_year.available_amount} rupees, required: {delta_abs} rupees ({delta} {unit})"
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

        # Update AOPProjectYear.reserved_amount (source of truth)
        # BUG FIX: Convert delta from Lakhs to absolute rupees
        if aop_project_id and fiscal_year:
            currency_code = allocation.currency or "INR"
            if currency_code == "INR":
                unit = "LACS"
            else:
                unit = currency_code
            delta_abs = self.to_absolute(delta, unit)

            await self._update_aop_year_reserved(
                aop_project_id=aop_project_id,
                fiscal_year=fiscal_year,
                delta=delta_abs,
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
        aop_project_id: Optional[UUID] = None,
        fiscal_year: Optional[int] = None,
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

        released_amount = reservation.amount

        allocation.reserved -= released_amount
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
            amount=released_amount,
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

        # Update AOPProjectYear.reserved_amount (source of truth) - decrease
        # BUG FIX: Convert released_amount from Lakhs to absolute rupees
        if aop_project_id and fiscal_year:
            currency_code = allocation.currency or "INR"
            if currency_code == "INR":
                unit = "LACS"
            else:
                unit = currency_code
            released_amount_abs = self.to_absolute(released_amount, unit)

            await self._update_aop_year_reserved(
                aop_project_id=aop_project_id,
                fiscal_year=fiscal_year,
                delta=-released_amount_abs,
            )

            # Reconcile BudgetAllocation from AOPProjectYear as a safety net
            try:
                await self.sync_budget_allocation_from_aop(
                    aop_project_id=aop_project_id,
                    fiscal_year=fiscal_year,
                    synced_by=released_by,
                    reason="Auto-sync after budget release",
                )
            except Exception:
                self.logger.warning(
                    "⚠️ Post-release reconciliation failed (non-fatal)",
                    exc_info=True,
                )

        self.log_info(
            "Budget reservation released",
            proposal_id=str(proposal_id),
            allocation_id=str(allocation_id),
            amount=str(released_amount),
        )

    async def allocate_proposal_budget(
        self,
        proposal_id: UUID,
        allocation_id: UUID,
        allocated_by: UUID,
        aop_project_id: Optional[UUID] = None,
        fiscal_year: Optional[int] = None,
        notes: Optional[str] = None,
    ) -> None:
        self.logger.info(
            f"🔍 [BUDGET-ALLOCATE] METHOD ENTRY: allocate_proposal_budget | "
            f"proposal_id={proposal_id}, allocation_id={allocation_id}, "
            f"aop_project_id={aop_project_id}, fiscal_year={fiscal_year}"
        )

        reservation = await self.reservation_repo.find_active_by_entity(
            entity_type="CapExProposal",
            entity_id=proposal_id,
        )
        if not reservation:
            # Check if there are any reservations (even inactive ones) for debugging
            from core_platform.entities.finance.budget_reservation import BudgetReservation
            from sqlalchemy import select, and_
            stmt = select(BudgetReservation).where(
                and_(
                    BudgetReservation.entity_type == "CapExProposal",
                    BudgetReservation.entity_id == proposal_id
                )
            )
            all_reservations = await self.session.execute(stmt)
            all_reservations_list = list(all_reservations.scalars().all())

            self.logger.error(
                f"❌ [BUDGET-ALLOCATE] No active reservation found for proposal {proposal_id}, "
                f"cannot allocate budget. "
                f"Found {len(all_reservations_list)} total reservation(s): "
                f"{[(str(r.id), r.status) for r in all_reservations_list]}"
            )
            return

        self.logger.info(
            f"🔍 [BUDGET-ALLOCATE] Found active reservation | "
            f"reservation_id={reservation.id}, amount={reservation.amount}, "
            f"allocation_id={reservation.budget_allocation_id}"
        )

        allocation = await self.allocation_repo.get_by_id(allocation_id)
        if not allocation:
            raise ResourceNotFoundException(f"Budget allocation {allocation_id} not found")

        before_reserved = allocation.reserved
        before_allocated = allocation.allocated_amount
        before_available = allocation.available_budget

        # allocated_amount is in account currency units (from reservation.amount)
        allocated_amount = reservation.amount

        # STEP 1: Update AOPProjectYear FIRST (source of truth for budgeted proposals)
        # - Decrease reserved_amount
        # - Increase allocated_amount
        # AOPProjectYear stores in absolute rupees, so convert allocated_amount
        if aop_project_id and fiscal_year:
            # Determine currency unit for conversion
            # BUG FIX: allocation.currency is "INR" (currency code), not "LACS" (currency unit)
            # For INR, default to LACS as the display unit
            currency_code = allocation.currency or "INR"
            if currency_code == "INR":
                unit = "LACS"  # Default display unit for INR
            else:
                unit = currency_code  # For other currencies, use as-is

            # Convert allocated_amount to absolute rupees for AOPProjectYear
            allocated_amount_abs = self.to_absolute(allocated_amount, unit)

            self.logger.info(
                f"🔍 [BUDGET-ALLOCATE] Updating AOPProjectYear | "
                f"aop_project_id={aop_project_id}, fiscal_year={fiscal_year}, "
                f"allocated_amount={allocated_amount} {unit} = {allocated_amount_abs} absolute"
            )

            await self._update_aop_year_reserved(
                aop_project_id=aop_project_id,
                fiscal_year=fiscal_year,
                delta=-allocated_amount_abs,  # Converted to absolute rupees
            )
            await self._update_aop_year_allocated(
                aop_project_id=aop_project_id,
                fiscal_year=fiscal_year,
                delta=allocated_amount_abs,  # Converted to absolute rupees
            )

            self.logger.info(
                f"🔍 [BUDGET-ALLOCATE] ✅ AOPProjectYear updated successfully"
            )
        else:
            self.logger.info(
                f"🔍 [BUDGET-ALLOCATE] Skipping AOPProjectYear update | "
                f"aop_project_id={aop_project_id}, fiscal_year={fiscal_year} "
                f"(unbudgeted proposal or missing fiscal year)"
            )

        # STEP 2: Update BudgetAllocation SECOND (for tracking/audit)
        # Update BudgetAllocation (in account currency units)
        allocation.reserved -= allocated_amount
        if allocation.reserved < 0:
            allocation.reserved = Decimal("0")

        allocation.allocated_amount += allocated_amount

        reservation.status = "converted"
        reservation.released_at = datetime.now()
        reservation.notes = notes

        movement = self.build_movement(
            movement_type="allocate",
            budget_allocation_id=allocation_id,
            account_id=allocation.account_id,
            performed_by=allocated_by,
            amount=allocated_amount,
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

        self.log_info(
            "Budget allocation confirmed",
            proposal_id=str(proposal_id),
            allocation_id=str(allocation_id),
            amount=str(allocated_amount),
        )

        # Reconcile BudgetAllocation from AOPProjectYear as a safety net
        if aop_project_id and fiscal_year:
            try:
                await self.sync_budget_allocation_from_aop(
                    aop_project_id=aop_project_id,
                    fiscal_year=fiscal_year,
                    synced_by=allocated_by,
                    reason="Auto-sync after budget allocation",
                )
            except Exception:
                self.logger.warning(
                    "⚠️ Post-allocate reconciliation failed (non-fatal)",
                    exc_info=True,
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

        # Convert amount to absolute rupees for AOPProjectYear updates
        donor_currency_code = donor.currency or "INR"
        if donor_currency_code == "INR":
            donor_unit = "LACS"
        else:
            donor_unit = donor_currency_code
        donor_amount_abs = self.to_absolute(amount, donor_unit)

        recipient_currency_code = recipient.currency or "INR"
        if recipient_currency_code == "INR":
            recipient_unit = "LACS"
        else:
            recipient_unit = recipient_currency_code
        recipient_amount_abs = self.to_absolute(amount, recipient_unit)

        # Update donor AOPProjectYear if budgeted allocation
        if donor.aop_project_id and donor.fiscal_year:
            await self._update_aop_year_allocated(
                aop_project_id=donor.aop_project_id,
                fiscal_year=donor.fiscal_year,
                delta=-donor_amount_abs,  # Decrease donor's allocated
            )

        # Update recipient AOPProjectYear if budgeted allocation
        if recipient.aop_project_id and recipient.fiscal_year:
            await self._update_aop_year_allocated(
                aop_project_id=recipient.aop_project_id,
                fiscal_year=recipient.fiscal_year,
                delta=recipient_amount_abs,  # Increase recipient's allocated
            )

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

        # Convert amount to absolute rupees for AOPProjectYear update
        currency_code = donor_allocation.currency or "INR"
        if currency_code == "INR":
            unit = "LACS"
        else:
            unit = currency_code
        amount_abs = self.to_absolute(amount, unit)

        # Update AOPProjectYear.reserved_amount if this is a budgeted allocation
        if donor_allocation.aop_project_id and donor_allocation.fiscal_year:
            await self._update_aop_year_reserved(
                aop_project_id=donor_allocation.aop_project_id,
                fiscal_year=donor_allocation.fiscal_year,
                delta=amount_abs,
            )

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

        released_amount = reservation.amount

        # Convert amount to absolute rupees for AOPProjectYear update
        currency_code = donor_allocation.currency or "INR"
        if currency_code == "INR":
            unit = "LACS"
        else:
            unit = currency_code
        released_amount_abs = self.to_absolute(released_amount, unit)

        # Update AOPProjectYear.reserved_amount if this is a budgeted allocation
        if donor_allocation.aop_project_id and donor_allocation.fiscal_year:
            await self._update_aop_year_reserved(
                aop_project_id=donor_allocation.aop_project_id,
                fiscal_year=donor_allocation.fiscal_year,
                delta=-released_amount_abs,
            )

        donor_allocation.reserved -= released_amount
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
            amount=released_amount,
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

        self.log_info(
            "Cross-utilization allocation reservation released",
            allocation_id=str(allocation_id),
            donor_allocation_id=str(donor_allocation_id),
            amount=str(reservation.amount),
        )

    async def sync_budget_allocation_from_aop(
        self,
        aop_project_id: UUID,
        fiscal_year: int,
        synced_by: UUID,
        reason: Optional[str] = None,
    ) -> None:
        """
        Sync BudgetAllocation from AOPProjectYear (source of truth).

        This ensures BudgetAllocation stays in sync with AOPProjectYear for historical tracking.
        Creates BudgetMovement record for audit trail.

        Args:
            aop_project_id: AOP project ID
            fiscal_year: Fiscal year to sync
            synced_by: User performing the sync
            reason: Optional reason for sync
        """
        # Get AOPProjectYear (source of truth)
        aop_year = await self.aop_year_repo.find_by_project_and_year(
            project_id=aop_project_id,
            fiscal_year=fiscal_year,
        )

        if not aop_year:
            self.logger.warning(
                f"⚠️  Cannot sync BudgetAllocation - AOPProjectYear not found | "
                f"aop_project_id={aop_project_id}, fiscal_year={fiscal_year}"
            )
            return

        # Get BudgetAllocation for this project year
        allocation = await self.allocation_repo.find_by_aop_project_and_year(
            aop_project_id=aop_project_id,
            fiscal_year=fiscal_year,
        )

        if not allocation:
            self.logger.warning(
                f"⚠️  Cannot sync BudgetAllocation - not found | "
                f"aop_project_id={aop_project_id}, fiscal_year={fiscal_year}"
            )
            return

        # Store before values for movement tracking
        before_total = allocation.total_budget
        before_allocated = allocation.allocated_amount
        before_reserved = allocation.reserved
        before_available = allocation.available_budget

        # Convert AOPProjectYear amounts (absolute rupees) to account currency units
        from core_platform.utils.currency_utils import to_display
        # BUG FIX: allocation.currency is "INR" (currency code), not "LACS" (currency unit)
        currency_code = allocation.currency or "INR"
        if currency_code == "INR":
            unit = "LACS"  # Default display unit for INR
        else:
            unit = currency_code  # For other currencies, use as-is

        allocated_from_aop = to_display(
            Decimal(str(aop_year.allocated_amount or 0)),
            unit
        )
        reserved_from_aop = to_display(
            Decimal(str(aop_year.reserved_amount or 0)),
            unit
        )

        # Update total_budget from AOPProjectYear.planned
        total_from_aop = to_display(
            Decimal(str(aop_year.planned or 0)),
            unit
        )

        # Update BudgetAllocation to match AOPProjectYear
        allocation.total_budget = total_from_aop
        allocation.allocated_amount = allocated_from_aop
        allocation.reserved = reserved_from_aop
        allocation.updated_by = synced_by
        allocation.updated_at = datetime.now()

        # Create BudgetMovement record for audit trail if values changed
        if (before_total != total_from_aop or
            before_allocated != allocated_from_aop or
            before_reserved != reserved_from_aop):

            movement = self.build_movement(
                movement_type="sync_from_aop",
                budget_allocation_id=allocation.id,
                account_id=allocation.account_id,
                performed_by=synced_by,
                amount=Decimal(0),  # No amount change, just sync
                currency=allocation.currency,
                fiscal_year=fiscal_year,
                context=MovementContext(
                    before_reserved=before_reserved,
                    after_reserved=reserved_from_aop,
                    before_allocated=before_allocated,
                    after_allocated=allocated_from_aop,
                    before_available=before_available,
                    after_available=allocation.available_budget,
                ),
                proposal_id=None,  # AOP sync, not proposal-driven
                reason=reason or f"BudgetAllocation synced from AOPProjectYear (FY{fiscal_year})",
                extra={
                    "before_total": str(before_total),
                    "after_total": str(total_from_aop),
                    "aop_planned_abs": str(aop_year.planned or 0),
                    "aop_allocated_abs": str(aop_year.allocated_amount or 0),
                    "aop_reserved_abs": str(aop_year.reserved_amount or 0),
                    "sync_source": "AOPProjectYear",
                }
            )
            self.session.add(movement)

            self.log_info(
                "BudgetAllocation synced from AOPProjectYear",
                aop_project_id=str(aop_project_id),
                fiscal_year=fiscal_year,
                allocation_id=str(allocation.id),
                before_total=str(before_total),
                after_total=str(total_from_aop),
                before_allocated=str(before_allocated),
                after_allocated=str(allocated_from_aop),
                before_reserved=str(before_reserved),
                after_reserved=str(reserved_from_aop),
            )
        else:
            self.logger.debug(
                f"BudgetAllocation already in sync with AOPProjectYear | "
                f"aop_project_id={aop_project_id}, fiscal_year={fiscal_year}"
            )
