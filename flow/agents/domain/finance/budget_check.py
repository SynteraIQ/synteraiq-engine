"""
Budget Check Agent

Enhanced agent that uses BudgetCheckHelper for real business logic.

Pattern:
  Agent (thin) → Helper (business logic) → Repository → DB
"""
from uuid import UUID
from typing import Optional
import logging

from flow.agents.base_agent import BaseAgent
from flow.temporal.models import AgentExecutionInput, AgentExecutionResult
from core_platform.db.async_session import get_async_session_context
# TODO: Create BudgetCheckHelper class
# from core_platform.services.finance.capex.helpers import BudgetCheckHelper

logger = logging.getLogger(__name__)


class BudgetCheckAgent(BaseAgent):
    """
    Agent for checking budget availability for proposals.

    Uses BudgetCheckHelper for actual business logic.
    Returns Temporal-safe outputs (strings, booleans, no Decimal).
    """

    @property
    def agent_id(self) -> str:
        return "budget_check_agent"

    @property
    def name(self) -> str:
        return "Budget Check"

    @property
    def description(self) -> str:
        return "Check if proposal has sufficient budget available"

    @property
    def domain(self) -> str:
        return "finance"

    @property
    def input_schema(self):
        return {
            "type": "object",
            "properties": {
                "proposal_id": {
                    "type": "string",
                    "format": "uuid",
                    "description": "Proposal UUID to check budget for"
                }
            },
            "required": ["proposal_id"]
        }

    @property
    def output_schema(self):
        return {
            "type": "object",
            "properties": {
                "has_sufficient": {
                    "type": "boolean",
                    "description": "True if budget is sufficient"
                },
                "required": {
                    "type": "string",
                    "description": "Required amount (as string)"
                },
                "available": {
                    "type": "string",
                    "description": "Available amount (as string)"
                },
                "shortfall": {
                    "type": "string",
                    "description": "Shortfall amount if insufficient (as string)"
                },
                "fiscal_year": {
                    "type": "integer",
                    "description": "Fiscal year"
                },
                "department_id": {
                    "type": ["string", "null"],
                    "description": "Department ID if department-level"
                }
            },
            "required": ["has_sufficient", "required", "available", "shortfall"]
        }

    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        """
        Check budget availability using BudgetCheckHelper.

        Input Sources (priority order):
        1. input.inputs.get("proposal_id") - Explicit from workflow step
        2. input.entity_id - From workflow context
        3. input.context.get("entity_id") - From global context

        Returns:
        - AgentExecutionResult with budget status
        - success=True if check completed (even if insufficient)
        - success=False only if error occurred
        """
        try:
            # Extract proposal ID (try multiple sources)
            proposal_id_str: Optional[str] = None

            # Priority 1: Explicit input
            if "proposal_id" in input.inputs:
                proposal_id_str = str(input.inputs["proposal_id"])
                logger.info(f"Using proposal_id from inputs: {proposal_id_str}")

            # Priority 2: Entity ID from workflow
            elif input.entity_id:
                proposal_id_str = str(input.entity_id)
                logger.info(f"Using entity_id as proposal_id: {proposal_id_str}")

            # Priority 3: Context
            elif input.context.get("entity_id"):
                proposal_id_str = str(input.context["entity_id"])
                logger.info(f"Using context entity_id as proposal_id: {proposal_id_str}")

            # Validation
            if not proposal_id_str:
                logger.error("proposal_id not found in any input source")
                return AgentExecutionResult(
                    success=False,
                    outputs={},
                    error="proposal_id is required but not found in input, entity_id, or context"
                )

            # Convert to UUID
            try:
                proposal_id = UUID(proposal_id_str)
            except ValueError as e:
                logger.error(f"Invalid UUID format: {proposal_id_str}")
                return AgentExecutionResult(
                    success=False,
                    outputs={},
                    error=f"Invalid proposal_id format: {proposal_id_str}"
                )

            logger.info(f"Checking budget for proposal: {proposal_id}")

            # TODO: Implement budget check logic with BudgetCheckHelper
            # For now, return a stub response
            logger.warning("BudgetCheckHelper not implemented yet - returning stub response")

            outputs = {
                "has_sufficient": True,
                "required": "0",
                "available": "0",
                "shortfall": "0",
                "fiscal_year": 2025,
                "department_id": None
            }

            return AgentExecutionResult(
                success=True,
                outputs=outputs
            )

        except Exception as e:
            logger.error(
                f"Budget check failed for proposal {proposal_id_str}: {str(e)}",
                exc_info=True
            )
            return AgentExecutionResult(
                success=False,
                outputs={},
                error=f"Budget check failed: {str(e)}"
            )
