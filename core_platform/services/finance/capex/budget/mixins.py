"""Reusable helper mixins for CapEx budget services."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, Optional
from uuid import UUID, uuid4

from core_platform.entities.finance.capex.budget_movement import CapExBudgetMovement


@dataclass
class MovementContext:
    """Lightweight wrapper holding before/after values for movement logging."""

    before_reserved: Decimal
    after_reserved: Decimal
    before_allocated: Decimal
    after_allocated: Decimal
    before_available: Decimal
    after_available: Decimal


class RupeeConversionMixin:
    """Helpers to convert between display units (Lakhs/Crores) and absolute rupees."""

    UNIT_TO_MULTIPLIER = {
        "L": Decimal("100000"),
        "LAC": Decimal("100000"),
        "LACS": Decimal("100000"),
        "LAKH": Decimal("100000"),
        "LAKHS": Decimal("100000"),
        "CR": Decimal("10000000"),
        "CRORE": Decimal("10000000"),
        "CRORES": Decimal("10000000"),
    }

    def to_absolute(self, amount: Decimal, unit: Optional[str]) -> Decimal:
        if unit is None:
            return amount
        multiplier = self.UNIT_TO_MULTIPLIER.get(unit.strip().upper())
        if multiplier:
            return amount * multiplier
        return amount

    def format_display(self, amount: Decimal) -> Dict[str, str]:
        """Return dictionary with amount formatted in Lakhs/Crores for UI."""
        lakhs = amount / Decimal("100000")
        crores = amount / Decimal("10000000")
        return {
            "lakhs": f"₹{lakhs:,.2f}L",
            "crores": f"₹{crores:,.2f}Cr",
        }


class BudgetMovementMixin(RupeeConversionMixin):
    """Factory helpers for creating CapExBudgetMovement entries."""

    def build_movement(
        self,
        *,
        movement_type: str,
        budget_allocation_id: Optional[UUID],
        account_id: UUID,
        performed_by: UUID,
        amount: Decimal,
        currency: str,
        fiscal_year: int,
        context: MovementContext,
        proposal_id: Optional[UUID] = None,
        from_entity: Optional[Dict[str, Any]] = None,
        to_entity: Optional[Dict[str, Any]] = None,
        reason: Optional[str] = None,
        extra: Optional[Dict[str, Any]] = None,
    ) -> CapExBudgetMovement:
        now = datetime.now(timezone.utc)
        movement_context: Dict[str, Any] = {
            "before_reserved": str(context.before_reserved),
            "after_reserved": str(context.after_reserved),
            "before_allocated": str(context.before_allocated),
            "after_allocated": str(context.after_allocated),
            "before_available": str(context.before_available),
            "after_available": str(context.after_available),
        }
        if extra:
            movement_context.update(extra)

        movement = CapExBudgetMovement(
            id=uuid4(),
            account_id=account_id,
            proposal_id=proposal_id,
            movement_type=movement_type,
            amount=amount,
            currency=currency,
            budget_allocation_id=budget_allocation_id,
            before_reserved=context.before_reserved,
            after_reserved=context.after_reserved,
            before_allocated=context.before_allocated,
            after_allocated=context.after_allocated,
            before_available=context.before_available,
            after_available=context.after_available,
            fiscal_year=fiscal_year,
            performed_by=performed_by,
            performed_at=now.replace(tzinfo=None),
            reason=reason,
            context=movement_context,
        )

        if from_entity:
            movement.from_entity_type = from_entity.get("type")
            movement.from_entity_id = from_entity.get("id")
            movement.from_entity_name = from_entity.get("name")

        if to_entity:
            movement.to_entity_type = to_entity.get("type")
            movement.to_entity_id = to_entity.get("id")
            movement.to_entity_name = to_entity.get("name")

        return movement


class AuditLoggingMixin:
    """Provide structured logging helpers for budget services."""

    logger = None  # Injected logger

    def log_info(self, message: str, **extra: Any) -> None:
        if self.logger:
            self.logger.info(message, extra=extra or None)

    def log_warning(self, message: str, **extra: Any) -> None:
        if self.logger:
            self.logger.warning(message, extra=extra or None)

    def log_error(self, message: str, **extra: Any) -> None:
        if self.logger:
            self.logger.error(message, extra=extra or None)
