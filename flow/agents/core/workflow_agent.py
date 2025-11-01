"""
Workflow Agent - Minimal Autonomous Agent

Dispatches to workflow-specific operations:
- resolve_approvers: Find users for a business role
- match_approval_matrix: Find approval chain for conditions
- check_budget: Check budget availability
- transfer_budgets: Execute budget transfers
- check_spg_needed: Determine if SPG approval required

Self-configuring dispatcher that calls existing enhanced agents/helpers.
"""

from uuid import UUID
from typing import Optional, Dict, Any
from decimal import Decimal
import logging

from flow.agents.base_agent import BaseAgent
from flow.temporal.models import AgentExecutionInput, AgentExecutionResult
from core_platform.db.async_session import get_async_session_context

logger = logging.getLogger(__name__)


class WorkflowAgent(BaseAgent):
    """
    Minimal autonomous workflow operations agent.

    Dispatches to:
    - Enhanced agents (BudgetCheck, BudgetTransfer, ResolveApprovers)
    - Services (ApprovalMatrix, ApproverResolution)
    - Helpers (Budget, CrossUtil)

    Self-configuring based on inputs.operation
    """

    @property
    def agent_id(self) -> str:
        return "workflow_agent"

    @property
    def name(self) -> str:
        return "Generic Workflow Agent"

    @property
    def description(self) -> str:
        return "Minimal autonomous agent for workflow operations (resolve, match, check, transfer)"

    @property
    def domain(self) -> str:
        return "core"

    @property
    def input_schema(self):
        return {
            "type": "object",
            "properties": {
                "operation": {
                    "type": "string",
                    "enum": [
                        "resolve_approvers",
                        "match_approval_matrix",
                        "check_budget",
                        "transfer_budgets",
                        "check_spg_needed"
                    ],
                    "description": "Workflow operation to perform"
                },
                "business_role_code": {"type": "string"},
                "business_role_id": {"type": "string"},
                "department_id": {"type": "string"},
                "workspace_id": {"type": "string"},
                "account_id": {"type": "string"},
                "amount": {"type": "number"},
                "is_budgeted": {"type": "boolean"},
                "proposal_id": {"type": "string"},
                "request_id": {"type": "string"},
                "shortfall": {"type": "number"}
            },
            "required": ["operation"]
        }

    @property
    def output_schema(self):
        return {
            "type": "object",
            "properties": {
                "operation": {"type": "string"},
                "result": {"type": "object"}
            }
        }

    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        """
        Execute workflow operation autonomously.

        Dispatches to appropriate service/helper/agent.
        """
        try:
            operation = input.inputs.get("operation")

            logger.info(f"WorkflowAgent | operation={operation}")

            if operation == "resolve_approvers":
                result = await self._resolve_approvers(input)

            elif operation == "match_approval_matrix":
                result = await self._match_approval_matrix(input)

            elif operation == "check_budget":
                result = await self._check_budget(input)

            elif operation == "transfer_budgets":
                result = await self._transfer_budgets(input)

            elif operation == "check_spg_needed":
                result = await self._check_spg_needed(input)

            else:
                return AgentExecutionResult(
                    success=False,
                    error=f"Unknown operation: {operation}"
                )

            logger.info(f"✅ WorkflowAgent completed | operation={operation}")

            return AgentExecutionResult(
                success=True,
                outputs={
                    "operation": operation,
                    **result
                }
            )

        except Exception as e:
            logger.error(
                f"WorkflowAgent failed | operation={operation} | error={str(e)}",
                exc_info=True
            )
            return AgentExecutionResult(
                success=False,
                error=f"Workflow operation failed: {str(e)}"
            )

    async def _resolve_approvers(self, input: AgentExecutionInput) -> dict:
        """Delegate to ResolveApproversAgent"""
        from flow.agents.core.resolve_approvers import ResolveApproversAgent

        agent = ResolveApproversAgent()
        result = await agent.execute(input)

        if not result.success:
            raise Exception(result.error)

        return result.outputs

    async def _match_approval_matrix(self, input: AgentExecutionInput) -> dict:
        """Match approval matrix using ApprovalMatrixService"""
        from core_platform.services.finance.capex.approval_matrix_service import ApprovalMatrixService

        async with get_async_session_context() as session:
            service = ApprovalMatrixService(session)

            # Extract parameters
            account_id = UUID(input.inputs.get("account_id") or str(input.account_id))
            amount = Decimal(str(input.inputs.get("amount", 0)))
            is_budgeted = input.inputs.get("is_budgeted", True)
            workspace_id = input.inputs.get("workspace_id")
            playbook_id = input.inputs.get("playbook_id")
            department_id = input.inputs.get("department_id")

            # Call service
            result = await service.resolve_approval_chain(
                account_id=account_id,
                amount=amount,
                is_budgeted=is_budgeted,
                workspace_id=UUID(workspace_id) if workspace_id else None,
                playbook_id=UUID(playbook_id) if playbook_id else None,
                department_id=UUID(department_id) if department_id else None
            )

            if not result.success or not result.data:
                return {"matched": False, "chain": None}

            chain = result.data

            return {
                "matched": True,
                "chain_id": str(chain.id),
                "chain_name": chain.name,
                "levels": [
                    {
                        "level_order": level.level_order,
                        "business_role_id": str(level.business_role_id),
                        "business_role_code": level.business_role.code if level.business_role else "Unknown",
                        "sla_hours": level.sla_hours
                    }
                    for level in sorted(chain.levels, key=lambda l: l.level_order)
                ]
            }

    async def _check_budget(self, input: AgentExecutionInput) -> dict:
        """Delegate to BudgetCheckAgent"""
        from flow.agents.domain.finance.budget_check import BudgetCheckAgent

        agent = BudgetCheckAgent()
        result = await agent.execute(input)

        if not result.success:
            raise Exception(result.error)

        return result.outputs

    async def _transfer_budgets(self, input: AgentExecutionInput) -> dict:
        """Delegate to BudgetTransferAgent"""
        from flow.agents.domain.finance.budget_transfer import BudgetTransferAgent

        agent = BudgetTransferAgent()
        result = await agent.execute(input)

        if not result.success:
            raise Exception(result.error)

        return result.outputs

    async def _check_spg_needed(self, input: AgentExecutionInput) -> dict:
        """
        Determine if SPG approval is needed.

        Logic:
        - Internal cross-util: SPG needed if available < requested even after HOD selections
        - External cross-util: SPG always needed
        """
        shortfall = input.inputs.get("shortfall", 0)
        cross_util_type = input.context.get("cross_util_type", "external")

        if cross_util_type == "external":
            # External always needs SPG
            logger.info("External cross-util → SPG required")
            return {
                "spg_required": True,
                "reason": "SPG approval mandatory for external cross-utilization"
            }

        # Internal: Check if shortfall still exists
        # (This is simplified - proper logic would check after HOD selections)
        if shortfall > 0:
            logger.info(f"Internal cross-util with shortfall ₹{shortfall} → SPG required")
            return {
                "spg_required": True,
                "reason": f"Shortfall of ₹{shortfall} requires SPG approval"
            }

        logger.info("Internal cross-util with no shortfall → SPG not required")
        return {
            "spg_required": False,
            "reason": "Budget available after internal reallocation"
        }

