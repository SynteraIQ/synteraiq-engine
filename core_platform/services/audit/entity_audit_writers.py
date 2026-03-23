"""
Shared helpers to write entity audit rows for Version History.

Used by services and repositories that create/update entities
so Version History UI can list and show versions.

IMPORTANT: all audit writes use ``safe_audit_write`` which runs the
INSERT inside a SAVEPOINT.  If the audit INSERT fails (e.g. schema
drift, missing columns) the savepoint is rolled back and the pending
object is expunged — the parent transaction is **never** affected.
"""

from typing import Any, Dict, Optional
from uuid import UUID, uuid4
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import make_transient

from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


async def safe_audit_write(session: AsyncSession, audit_obj: Any) -> None:
    """Persist *audit_obj* inside a SAVEPOINT so failures never break the
    caller's transaction.

    If the INSERT fails the object is expunged from the session and the
    error is logged as a warning — but the parent transaction continues.
    """
    try:
        async with session.begin_nested():
            session.add(audit_obj)
            await session.flush()
    except Exception as exc:
        logger.warning(
            "Audit write failed (non-blocking): %s — %s",
            type(audit_obj).__name__,
            exc,
            exc_info=True,
        )
        try:
            if audit_obj in session:
                await session.refresh(audit_obj)
        except Exception:
            pass
        try:
            make_transient(audit_obj)
            session.expunge(audit_obj)
        except Exception:
            pass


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
    await safe_audit_write(session, audit)
