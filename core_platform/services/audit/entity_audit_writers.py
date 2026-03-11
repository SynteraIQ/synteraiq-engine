"""
Shared helpers to write entity audit rows for Version History.

Used by services and repositories that create/update entities
so Version History UI can list and show versions.
"""

from typing import Any, Dict, Optional
from uuid import UUID, uuid4
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


async def write_budget_allocation_audit(
    session: AsyncSession,
    allocation: Any,
    action: str,
    performed_by: Optional[UUID] = None
) -> None:
    """Write one row to budget_allocation_audit_logs for Version History."""
    from core_platform.entities.audit.finance.budget_allocation import BudgetAllocationAudit

    def _snapshot(a: Any) -> Dict[str, Any]:
        total = getattr(a, "total_budget", None)
        return {
            "id": str(a.id),
            "account_id": str(a.account_id) if getattr(a, "account_id", None) else None,
            "workspace_id": str(a.workspace_id) if getattr(a, "workspace_id", None) else None,
            "department_id": str(a.department_id) if getattr(a, "department_id", None) else None,
            "fiscal_year": getattr(a, "fiscal_year", None),
            "entity_type": getattr(a, "entity_type", None),
            "entity_id": str(a.entity_id) if getattr(a, "entity_id", None) else None,
            "total_budget": str(total) if total is not None else None,
            "allocated_amount": str(getattr(a, "allocated_amount", None)) if getattr(a, "allocated_amount", None) is not None else None,
            "reserved": str(getattr(a, "reserved", None)) if getattr(a, "reserved", None) is not None else None,
            "currency": getattr(a, "currency", None),
        }

    fy = getattr(allocation, "fiscal_year", None)
    et = getattr(allocation, "entity_type", None) or "Budget"
    total = getattr(allocation, "total_budget", None)
    display = f"FY{fy} {et}"
    if total is not None:
        try:
            display += f" ₹{float(total):,.0f}"
        except (TypeError, ValueError):
            display += f" ₹{total}"
    if len(display) > 120:
        display = display[:117] + "..."

    audit = BudgetAllocationAudit(
        id=uuid4(),
        entity_id=allocation.id,
        action=action,
        performed_by=performed_by,
        performed_at=datetime.now(timezone.utc),
        new_values=_snapshot(allocation),
        account_id=getattr(allocation, "account_id", None),
        fiscal_year=fy,
        entity_type=et,
        total_budget=Decimal(str(total)) if total is not None else None,
        budget_display=display,
    )
    session.add(audit)
