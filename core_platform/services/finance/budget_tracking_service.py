"""
Budget Tracking Service

Manages budget reservations, allocations, and transfers with complete audit trail.
Ensures budget integrity across concurrent operations.
"""

import logging
from typing import Optional, Dict, Any
from uuid import UUID, uuid4
from decimal import Decimal
from datetime import datetime, timedelta
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.finance.budget_allocation import BudgetAllocation
from core_platform.entities.finance.budget_reservation import BudgetReservation
from core_platform.entities.finance.capex.budget_movement import CapExBudgetMovement
from core_platform.repositories.finance import (
    BudgetAllocationRepository,
    BudgetReservationRepository
)
from core_platform.repositories.finance.capex.aop import AOPProjectYearRepository
from core_platform.exceptions import (
    ResourceNotFoundException,
    ValidationException
)
from core_platform.services.interfaces.service_protocols import ServiceResult

logger = logging.getLogger(__name__)


class BudgetTrackingService:
    """
    Service for comprehensive budget tracking with reservations.

    Core Operations:
    1. reserve_budget() - Lock budget for pending proposal
    2. release_reservation() - Free budget when proposal rejected
    3. convert_reservation_to_allocation() - Confirm budget when approved
    4. transfer_budget() - Move budget between departments (cross-util)
    5. get_budget_status() - Get current budget state

    Features:
    - Atomic operations with locking
    - Complete before/after audit trail
    - Concurrent operation safety
    - Auto-expiry for stalled proposals
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.budget_repo = BudgetAllocationRepository(session)
        self.reservation_repo = BudgetReservationRepository(session)
        self.aop_year_repo = AOPProjectYearRepository(session)

    async def _get_aop_year_id_for_budget(self, budget: BudgetAllocation) -> Optional[UUID]:
        if not budget or not budget.aop_project_id:
            return None

        project_year = await self.aop_year_repo.find_by_project_and_year(
            project_id=budget.aop_project_id,
            fiscal_year=budget.fiscal_year
        )

        return project_year.id if project_year else None

    async def reserve_budget(
        self,
        budget_allocation_id: UUID,
        amount: Decimal,
        entity_type: str,
        entity_id: UUID,
        reserved_by: UUID,
        notes: Optional[str] = None,
        expires_in_days: Optional[int] = 30
    ) -> ServiceResult:
        """
        Reserve budget for a pending proposal or cross-util allocation.

        Steps:
        1. Check if enough available budget
        2. Create BudgetReservation record
        3. Update BudgetAllocation.reserved
        4. Create CapExBudgetMovement for audit

        Args:
            budget_allocation_id: Which budget to reserve from
            amount: Amount to reserve
            entity_type: 'CapExProposal' or 'CrossUtilizationAllocation'
            entity_id: ID of the entity
            reserved_by: User reserving the budget
            notes: Optional reason
            expires_in_days: Auto-release after N days (default 30)

        Returns:
            ServiceResult with reservation details

        Raises:
            ResourceNotFoundException: Budget allocation not found
            InsufficientBudgetException: Not enough available budget
            ValidationException: Invalid parameters
        """

        logger.info(
            f"═══════════════════════════════════════════════════════════\n"
            f"💰 RESERVE BUDGET\n"
            f"═══════════════════════════════════════════════════════════\n"
            f"Budget Allocation: {budget_allocation_id}\n"
            f"Amount: ₹{amount}\n"
            f"For: {entity_type} ({entity_id})\n"
            f"By: {reserved_by}\n"
            f"═══════════════════════════════════════════════════════════"
        )

        # Validate
        if amount <= 0:
            raise ValidationException("Reservation amount must be positive")

        # Get budget allocation
        budget = await self.budget_repo.get_by_id(budget_allocation_id)
        if not budget:
            raise ResourceNotFoundException(f"Budget allocation {budget_allocation_id} not found")

        # Record state before
        before_reserved = budget.reserved
        before_available = budget.available_budget

        project_year_id = await self._get_aop_year_id_for_budget(budget)

        logger.info(
            f"  Current Budget State:\n"
            f"    Total: ₹{budget.total_budget:,.2f}\n"
            f"    Allocated: ₹{budget.allocated_amount:,.2f}\n"
            f"    Reserved: ₹{before_reserved:,.2f}\n"
            f"    Available: ₹{before_available:,.2f}"
        )

        # Check availability
        if budget.available_budget < amount:
            raise ValidationException(
                f"Insufficient budget. Available: ₹{budget.available_budget}, "
                f"Requested: ₹{amount}, "
                f"Shortfall: ₹{amount - budget.available_budget}"
            )

        # Calculate expiry
        expires_at = None
        if expires_in_days:
            expires_at = datetime.now() + timedelta(days=expires_in_days)

        # Create reservation
        reservation = BudgetReservation(
            id=uuid4(),
            account_id=budget.account_id,
            budget_allocation_id=budget_allocation_id,
            reservation_type="proposal" if entity_type == "CapExProposal" else "cross_util_allocation",
            entity_type=entity_type,
            entity_id=entity_id,
            amount=amount,
            status="active",
            reserved_by=reserved_by,
            expires_at=expires_at,
            notes=notes,
            created_by=reserved_by,
            updated_by=reserved_by
        )

        self.session.add(reservation)

        # Update budget allocation
        budget.reserved += amount

        # Record state after
        after_reserved = budget.reserved
        after_available = budget.available_budget

        # Create audit trail (if entity is a proposal)
        if entity_type == "CapExProposal":
            movement = CapExBudgetMovement(
                id=uuid4(),
                account_id=budget.account_id,
                proposal_id=entity_id,
                movement_type="reserve",
                amount=amount,
                currency=budget.currency,
                budget_allocation_id=budget_allocation_id,
                before_allocated=budget.allocated_amount,
                after_allocated=budget.allocated_amount,
                before_reserved=before_reserved,
                after_reserved=after_reserved,
                before_available=before_available,
                after_available=after_available,
                fiscal_year=budget.fiscal_year,
                performed_by=reserved_by,
                aop_project_year_id=project_year_id,
                reason=notes or "Budget reserved for pending proposal",
                context={
                    "reservation_id": str(reservation.id),
                    "entity_type": entity_type,
                    "expires_at": expires_at.isoformat() if expires_at else None
                }
            )

            self.session.add(movement)

        # Removed: await self.session.flush() ✅ Clean architecture

        logger.info(
            f"  ✅ Reservation Created:\n"
            f"    Reservation ID: {reservation.id}\n"
            f"    Reserved: ₹{before_reserved:,.2f} → ₹{after_reserved:,.2f} (+₹{amount:,.2f})\n"
            f"    Available: ₹{before_available:,.2f} → ₹{after_available:,.2f} (-₹{amount:,.2f})\n"
            f"    Expires: {expires_at.strftime('%Y-%m-%d') if expires_at else 'Never'}"
        )

        logger.info("═══════════════════════════════════════════════════════════")

        return ServiceResult.success_result({
            "reservation_id": str(reservation.id),
            "amount_reserved": float(amount),
            "before_available": float(before_available),
            "after_available": float(after_available),
            "expires_at": expires_at.isoformat() if expires_at else None
        })

    async def release_reservation(
        self,
        reservation_id: UUID,
        released_by: UUID,
        reason: str
    ) -> ServiceResult:
        """
        Release a budget reservation (proposal rejected or cancelled).

        Steps:
        1. Get reservation and validate it's active
        2. Update BudgetAllocation.reserved (decrease)
        3. Mark reservation as released
        4. Create audit trail

        Args:
            reservation_id: Reservation to release
            released_by: User releasing the reservation
            reason: Why it's being released

        Returns:
            ServiceResult with release details
        """

        logger.info(
            f"═══════════════════════════════════════════════════════════\n"
            f"🔓 RELEASE BUDGET RESERVATION\n"
            f"═══════════════════════════════════════════════════════════\n"
            f"Reservation: {reservation_id}\n"
            f"By: {released_by}\n"
            f"Reason: {reason}\n"
            f"═══════════════════════════════════════════════════════════"
        )

        # Get reservation using repository
        reservation = await self.reservation_repo.get_by_id(reservation_id)

        if not reservation:
            raise ResourceNotFoundException(f"Reservation {reservation_id} not found")

        if reservation.status != "active":
            raise ValidationException(f"Reservation is not active (status: {reservation.status})")

        # Get budget allocation
        budget = await self.budget_repo.get_by_id(reservation.budget_allocation_id)
        if not budget:
            raise ResourceNotFoundException(f"Budget allocation not found")

        # Record state before
        before_reserved = budget.reserved
        before_available = budget.available_budget

        project_year_id = await self._get_aop_year_id_for_budget(budget)

        # Update reservation
        reservation.status = "released"
        reservation.released_at = datetime.now()
        reservation.notes = f"{reservation.notes or ''}\nReleased: {reason}".strip()
        reservation.updated_by = released_by

        # Update budget
        budget.reserved -= reservation.amount
        budget.updated_by = released_by

        # Record state after
        after_reserved = budget.reserved
        after_available = budget.available_budget

        # Create audit trail (if entity is a proposal)
        if reservation.entity_type == "CapExProposal":
            movement = CapExBudgetMovement(
                id=uuid4(),
                account_id=budget.account_id,
                proposal_id=reservation.entity_id,
                movement_type="release",
                amount=reservation.amount,
                currency=budget.currency,
                budget_allocation_id=budget.id,
                before_allocated=budget.allocated_amount,
                after_allocated=budget.allocated_amount,
                before_reserved=before_reserved,
                after_reserved=after_reserved,
                before_available=before_available,
                after_available=after_available,
                fiscal_year=budget.fiscal_year,
                performed_by=released_by,
                aop_project_year_id=project_year_id,
                reason=reason,
                context={
                    "reservation_id": str(reservation_id),
                    "original_reserved_by": str(reservation.reserved_by),
                    "original_reserved_at": reservation.reserved_at.isoformat()
                }
            )

            self.session.add(movement)

        # Removed: await self.session.flush() ✅ Clean architecture

        logger.info(
            f"  ✅ Reservation Released:\n"
            f"    Reserved: ₹{before_reserved:,.2f} → ₹{after_reserved:,.2f} (-₹{reservation.amount:,.2f})\n"
            f"    Available: ₹{before_available:,.2f} → ₹{after_available:,.2f} (+₹{reservation.amount:,.2f})"
        )

        logger.info("═══════════════════════════════════════════════════════════")

        return ServiceResult.success_result({
            "reservation_id": str(reservation_id),
            "amount_released": float(reservation.amount),
            "before_available": float(before_available),
            "after_available": float(after_available)
        })

    async def convert_reservation_to_allocation(
        self,
        entity_type: Optional[str] = None,
        entity_id: Optional[UUID] = None,
        converted_by: Optional[UUID] = None,
        reason: Optional[str] = None,
        reservation_id: Optional[UUID] = None,
        approved_by: Optional[UUID] = None
    ) -> ServiceResult:
        """
        Convert reservation to actual allocation (proposal approved).

        Steps:
        1. Get reservation and validate
        2. Update BudgetAllocation: reserved → allocated
        3. Mark reservation as converted
        4. Create audit trail

        Args:
            entity_type: Entity type ('CapExProposal' or 'CrossUtilizationAllocation')
            entity_id: Entity ID
            converted_by: User who approved (triggering the conversion)
            reason: Conversion reason
            reservation_id: (Legacy) Reservation ID directly
            approved_by: (Legacy) User who approved

        Returns:
            ServiceResult with conversion details
        """
        # Handle legacy call pattern
        if reservation_id and approved_by:
            entity_type = None
            entity_id = None
            converted_by = approved_by

        # Handle new call pattern - find reservation by entity
        if entity_type and entity_id:
            logger.info(
                f"═══════════════════════════════════════════════════════════\n"
                f"✅ CONVERT RESERVATION TO ALLOCATION\n"
                f"═══════════════════════════════════════════════════════════\n"
                f"Entity: {entity_type} ({entity_id})\n"
                f"Converted By: {converted_by}\n"
                f"Reason: {reason or 'Approved'}\n"
                f"═══════════════════════════════════════════════════════════"
            )

            # Find active reservation for this entity using repository
            reservation = await self.reservation_repo.find_active_by_entity(
                entity_type=entity_type,
                entity_id=entity_id
            )

            if not reservation:
                logger.warning(f"  ⚠️  No active reservation found for {entity_type} {entity_id}")
                return ServiceResult.success_result({
                    "message": "No reservation to convert",
                    "amount_converted": 0
                })
        else:
            # Legacy: Use reservation_id directly
            logger.info(
                f"═══════════════════════════════════════════════════════════\n"
                f"✅ CONVERT RESERVATION TO ALLOCATION\n"
                f"═══════════════════════════════════════════════════════════\n"
                f"Reservation: {reservation_id}\n"
                f"Approved By: {converted_by}\n"
                f"═══════════════════════════════════════════════════════════"
            )

            reservation = await self.reservation_repo.get_by_id(reservation_id)

            if not reservation:
                raise ResourceNotFoundException(f"Reservation {reservation_id} not found")

        if reservation.status != "active":
            raise ValidationException(f"Can only convert active reservations (status: {reservation.status})")

        # Get budget allocation
        budget = await self.budget_repo.get_by_id(reservation.budget_allocation_id)
        if not budget:
            raise ResourceNotFoundException(f"Budget allocation not found")

        # Record state before
        before_allocated = budget.allocated_amount
        before_reserved = budget.reserved
        before_available = budget.available_budget

        project_year_id = await self._get_aop_year_id_for_budget(budget)

        # Update reservation
        reservation.status = "converted"
        reservation.released_at = datetime.now()
        reservation.updated_by = approved_by

        # Update budget: move from reserved to allocated
        budget.reserved -= reservation.amount
        budget.allocated_amount += reservation.amount
        budget.updated_by = approved_by

        # Record state after
        after_allocated = budget.allocated_amount
        after_reserved = budget.reserved
        after_available = budget.available_budget

        # Create audit trail (if entity is a proposal)
        if reservation.entity_type == "CapExProposal":
            movement = CapExBudgetMovement(
                id=uuid4(),
                account_id=budget.account_id,
                proposal_id=reservation.entity_id,
                movement_type="allocate",
                amount=reservation.amount,
                currency=budget.currency,
                budget_allocation_id=budget.id,
                before_allocated=before_allocated,
                after_allocated=after_allocated,
                before_reserved=before_reserved,
                after_reserved=after_reserved,
                before_available=before_available,
                after_available=after_available,
                fiscal_year=budget.fiscal_year,
                performed_by=approved_by,
                aop_project_year_id=project_year_id,
                reason=reason or "Proposal approved - reservation converted to allocation",
                context={
                    "reservation_id": str(reservation_id),
                    "original_reserved_by": str(reservation.reserved_by),
                    "reserved_at": reservation.reserved_at.isoformat()
                }
            )

            self.session.add(movement)

        # Removed: await self.session.flush() ✅ Clean architecture

        logger.info(
            f"  ✅ Conversion Complete:\n"
            f"    Reserved: ₹{before_reserved:,.2f} → ₹{after_reserved:,.2f} (-₹{reservation.amount:,.2f})\n"
            f"    Allocated: ₹{before_allocated:,.2f} → ₹{after_allocated:,.2f} (+₹{reservation.amount:,.2f})\n"
            f"    Available: ₹{before_available:,.2f} → ₹{after_available:,.2f} (no change)"
        )

        logger.info("═══════════════════════════════════════════════════════════")

        return ServiceResult.success_result({
            "reservation_id": str(reservation_id),
            "amount_allocated": float(reservation.amount),
            "budget_state": {
                "before": {
                    "allocated": float(before_allocated),
                    "reserved": float(before_reserved),
                    "available": float(before_available)
                },
                "after": {
                    "allocated": float(after_allocated),
                    "reserved": float(after_reserved),
                    "available": float(after_available)
                }
            }
        })

    async def transfer_budget(
        self,
        from_budget_id: UUID,
        to_budget_id: UUID,
        amount: Decimal,
        proposal_id: UUID,
        cross_util_request_id: UUID,
        performed_by: UUID,
        reason: Optional[str] = None
    ) -> ServiceResult:
        """
        Transfer budget between departments (cross-utilization).

        Steps:
        1. Get both budget allocations
        2. Decrease donor's allocated amount
        3. Increase recipient's total_budget
        4. Create audit trails for both sides

        Args:
            from_budget_id: Donor budget allocation
            to_budget_id: Recipient budget allocation
            amount: Amount to transfer
            proposal_id: Related proposal
            cross_util_request_id: Cross-util request
            performed_by: User performing transfer
            reason: Transfer reason

        Returns:
            ServiceResult with transfer details
        """

        logger.info(
            f"═══════════════════════════════════════════════════════════\n"
            f"🔄 TRANSFER BUDGET (Cross-Utilization)\n"
            f"═══════════════════════════════════════════════════════════\n"
            f"From: {from_budget_id}\n"
            f"To: {to_budget_id}\n"
            f"Amount: ₹{amount}\n"
            f"Cross-Util Request: {cross_util_request_id}\n"
            f"═══════════════════════════════════════════════════════════"
        )

        # Get both budgets
        from_budget = await self.budget_repo.get_by_id(from_budget_id)
        to_budget = await self.budget_repo.get_by_id(to_budget_id)

        if not from_budget:
            raise ResourceNotFoundException(f"Donor budget {from_budget_id} not found")
        if not to_budget:
            raise ResourceNotFoundException(f"Recipient budget {to_budget_id} not found")

        # Validate donor has enough allocated budget
        if from_budget.allocated_amount < amount:
            raise ValidationException(
                f"Donor budget has insufficient allocated amount. "
                f"Allocated: ₹{from_budget.allocated_amount}, Required: ₹{amount}"
            )

        # Record donor state before
        from_before_allocated = from_budget.allocated_amount
        from_before_available = from_budget.available_budget

        # Record recipient state before
        to_before_allocated = to_budget.allocated_amount
        to_before_available = to_budget.available_budget

        # Transfer: Donor gives, Recipient receives
        # IMPORTANT: Move allocated_amount, NOT total_budget!
        # total_budget is the annual plan and should not change
        from_budget.allocated_amount -= amount
        to_budget.allocated_amount += amount  # ✅ Fixed: was total_budget
        from_budget.updated_by = performed_by
        to_budget.updated_by = performed_by

        # Record states after
        from_after_allocated = from_budget.allocated_amount
        from_after_available = from_budget.available_budget
        to_after_allocated = to_budget.allocated_amount
        to_after_available = to_budget.available_budget

        from_project_year_id = await self._get_aop_year_id_for_budget(from_budget)
        to_project_year_id = await self._get_aop_year_id_for_budget(to_budget)

        # Create donor movement audit
        donor_movement = CapExBudgetMovement(
            id=uuid4(),
            account_id=from_budget.account_id,
            proposal_id=proposal_id,
            movement_type="transfer_out",
            from_entity_type="BudgetAllocation",
            from_entity_id=from_budget_id,
            from_entity_name=f"{from_budget.category or 'Budget'} (Donor)",
            to_entity_type="BudgetAllocation",
            to_entity_id=to_budget_id,
            to_entity_name=f"{to_budget.category or 'Budget'} (Recipient)",
            amount=amount,
            currency=from_budget.currency,
            budget_allocation_id=from_budget_id,
            before_allocated=from_before_allocated,
            after_allocated=from_after_allocated,
            before_reserved=from_budget.reserved,
            after_reserved=from_budget.reserved,
            before_available=from_before_available,
            after_available=from_after_available,
            cross_util_request_id=cross_util_request_id,
            fiscal_year=from_budget.fiscal_year,
            performed_by=performed_by,
            aop_project_year_id=from_project_year_id,
            reason=reason or "Budget transferred to another department",
            context={
                "transfer_direction": "outbound",
                "recipient_budget_id": str(to_budget_id)
            }
        )

        # Create recipient movement audit
        recipient_movement = CapExBudgetMovement(
            id=uuid4(),
            account_id=to_budget.account_id,
            proposal_id=proposal_id,
            movement_type="transfer_in",
            from_entity_type="BudgetAllocation",
            from_entity_id=from_budget_id,
            from_entity_name=f"{from_budget.category or 'Budget'} (Donor)",
            to_entity_type="BudgetAllocation",
            to_entity_id=to_budget_id,
            to_entity_name=f"{to_budget.category or 'Budget'} (Recipient)",
            amount=amount,
            currency=to_budget.currency,
            budget_allocation_id=to_budget_id,
            before_allocated=to_budget.allocated_amount,
            after_allocated=to_budget.allocated_amount,
            before_reserved=to_budget.reserved,
            after_reserved=to_budget.reserved,
            before_available=to_before_available,
            after_available=to_after_available,
            cross_util_request_id=cross_util_request_id,
            fiscal_year=to_budget.fiscal_year,
            performed_by=performed_by,
            aop_project_year_id=to_project_year_id,
            reason=reason or "Budget received from another department",
            context={
                "transfer_direction": "inbound",
                "donor_budget_id": str(from_budget_id)
            }
        )

        self.session.add(donor_movement)
        self.session.add(recipient_movement)

        # Removed: await self.session.flush() ✅ Clean architecture

        logger.info(
            f"  ✅ Transfer Complete:\n"
            f"    Donor:\n"
            f"      Allocated: ₹{from_before_allocated:,.2f} → ₹{from_after_allocated:,.2f} (-₹{amount:,.2f})\n"
            f"      Available: ₹{from_before_available:,.2f} → ₹{from_after_available:,.2f} (+₹{amount:,.2f})\n"
            f"    Recipient:\n"
            f"      Allocated: ₹{to_before_allocated:,.2f} → ₹{to_after_allocated:,.2f} (+₹{amount:,.2f})\n"
            f"      Available: ₹{to_before_available:,.2f} → ₹{to_after_available:,.2f} (+₹{amount:,.2f})"
        )

        logger.info("═══════════════════════════════════════════════════════════")

        return ServiceResult.success_result({
            "amount_transferred": float(amount),
            "donor": {
                "budget_id": str(from_budget_id),
                "before_allocated": float(from_before_allocated),
                "after_allocated": float(from_after_allocated),
                "available": float(from_after_available)
            },
            "recipient": {
                "budget_id": str(to_budget_id),
                "before_allocated": float(to_before_allocated),
                "after_allocated": float(to_after_allocated),
                "available": float(to_after_available)
            }
        })

    async def get_budget_status(
        self,
        budget_allocation_id: UUID
    ) -> ServiceResult:
        """
        Get current budget status with all reservations.

        Returns:
            ServiceResult with complete budget status
        """

        budget = await self.budget_repo.get_by_id(budget_allocation_id)
        if not budget:
            raise ResourceNotFoundException(f"Budget allocation {budget_allocation_id} not found")

        # Get active reservations
        stmt = select(BudgetReservation).where(
            and_(
                BudgetReservation.budget_allocation_id == budget_allocation_id,
                BudgetReservation.status == "active"
            )
        )
        result = await self.session.execute(stmt)
        active_reservations = result.scalars().all()

        return ServiceResult.success_result({
            "budget_allocation_id": str(budget_allocation_id),
            "total_budget": float(budget.total_budget),
            "allocated": float(budget.allocated_amount),
            "reserved": float(budget.reserved),
            "available": float(budget.available_budget),
            "active_reservations": [
                {
                    "id": str(r.id),
                    "entity_type": r.entity_type,
                    "entity_id": str(r.entity_id),
                    "amount": float(r.amount),
                    "reserved_at": r.reserved_at.isoformat(),
                    "expires_at": r.expires_at.isoformat() if r.expires_at else None
                }
                for r in active_reservations
            ]
        })

