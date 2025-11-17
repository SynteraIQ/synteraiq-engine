"""
Budget movement agent tool.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from core_platform.services.finance.capex import BudgetQueryService

from .base import BaseTool, ToolContext, ToolExecutionError, ToolInput, ToolOutput
from .utils import extract_phrase_after, format_inr


class ListBudgetMovementsInput(ToolInput):
    proposal_id: Optional[UUID] = None
    movement_type: Optional[str] = None
    fiscal_year: Optional[int] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    limit: int = 50
    offset: int = 0


class ListBudgetMovementsOutput(ToolOutput):
    movements: List[Dict[str, Any]]
    total: int
    metadata: Dict[str, Any] = {}
    applied_filters: Optional[Dict[str, Any]] = None


class ListBudgetMovementsTool(BaseTool):
    """Return recent CapEx budget movements."""

    name = "list_budget_movements"
    description = "List budget transfers and reservations for CapEx proposals."
    required_permissions: tuple[str, ...] = ()
    input_model = ListBudgetMovementsInput
    output_model = ListBudgetMovementsOutput

    def __init__(self, budget_service: BudgetQueryService):
        self._budget_service = budget_service

    async def run(self, payload: ListBudgetMovementsInput, context: ToolContext) -> ListBudgetMovementsOutput:
        start_date = self._parse_date(payload.start_date)
        end_date = self._parse_date(payload.end_date)

        result = await self._budget_service.list_budget_movements(
            account_id=context.account_id,
            proposal_id=payload.proposal_id,
            movement_type=payload.movement_type,
            fiscal_year=payload.fiscal_year,
            start_date=start_date,
            end_date=end_date,
            limit=payload.limit,
            offset=payload.offset,
        )

        if not result.success:
            raise ToolExecutionError(
                result.message,
                code="BUDGET_MOVEMENTS_ERROR",
                details={"errors": result.errors},
            )

        data = result.data or {}
        movements = data.get("movements", [])

        return ListBudgetMovementsOutput(
            movements=movements,
            total=data.get("total_count", len(movements)),
            metadata={
                "limit": data.get("limit", payload.limit),
                "offset": data.get("offset", payload.offset),
                "has_more": data.get("has_more", False),
            },
        )

    def match_intent(self, message: str) -> Optional[Dict[str, Any]]:
        lower = message.lower()
        if "budget" not in lower or not any(
            word in lower for word in ("movement", "transfer", "shift", "reallocation", "reservation")
        ):
            return None

        payload: Dict[str, Any] = {}

        movement_type = extract_phrase_after(
            message,
            "movement",
            stop_words={"for", "on", "in", "of", "type"},
        )
        if movement_type:
            payload["movement_type"] = movement_type.split()[0]

        return payload

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        movements = result.get("movements") if isinstance(result, dict) else None
        if not movements:
            return "I couldn't find any budget movements for that request."

        total = result.get("total", len(movements))
        lines = [f"Found {total} budget movement{'s' if total != 1 else ''}:", ""]

        for movement in movements[:5]:
            amount = movement.get("amount")
            formatted_amount = format_inr(amount)
            movement_type = (movement.get("movement_type") or "movement").replace("_", " ").title()
            performed_at = movement.get("performed_at")
            if performed_at:
                try:
                    performed_at = datetime.fromisoformat(performed_at).strftime("%d %b %Y")
                except ValueError:
                    performed_at = str(performed_at)

            from_entity = movement.get("from_entity_name") or movement.get("from_entity_type") or "Unknown source"
            to_entity = movement.get("to_entity_name") or movement.get("to_entity_type") or "Unknown target"

            lines.append(
                f"• {movement_type} of {formatted_amount} on {performed_at or 'an unknown date'} "
                f"(from {from_entity} → {to_entity})"
            )

        if total > 5:
            lines.append("")
            lines.append(f"…and {total - 5} more movements.")

        return "\n".join(lines)

    @staticmethod
    def _parse_date(value: Optional[str]) -> Optional[datetime]:
        if value is None or isinstance(value, datetime):
            return value

        for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f"):
            try:
                return datetime.strptime(value, fmt)
            except ValueError:
                continue
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None
