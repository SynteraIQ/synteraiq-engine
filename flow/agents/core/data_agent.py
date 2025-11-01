"""
Data Agent - Minimal Autonomous Agent

Handles data operations:
- save_selections: Save cross-util selections
- create_crossutil_request: Create cross-util request
- fetch_projects: Fetch projects with budget
- save_data: Generic save operation
- fetch_data: Generic fetch operation

Self-configuring based on operation type.
"""

from uuid import UUID
from typing import Optional, Dict, Any, List
from decimal import Decimal
import logging

from flow.agents.base_agent import BaseAgent
from flow.temporal.models import AgentExecutionInput, AgentExecutionResult
from core_platform.db.async_session import get_async_session_context

logger = logging.getLogger(__name__)


class DataAgent(BaseAgent):
    """
    Minimal autonomous agent for data operations.

    Handles:
    - Creating cross-util requests
    - Saving selections (HOD/initiator picks)
    - Fetching data (projects, budgets, etc.)

    Self-configuring based on inputs.operation
    """

    @property
    def agent_id(self) -> str:
        return "data_agent"

    @property
    def name(self) -> str:
        return "Generic Data Agent"

    @property
    def description(self) -> str:
        return "Minimal autonomous agent for data operations (save, fetch, create)"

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
                        "create_crossutil_request",
                        "save_selections",
                        "fetch_projects",
                        "save_data",
                        "fetch_data"
                    ],
                    "description": "Data operation to perform"
                },
                "data": {
                    "type": "object",
                    "description": "Data payload for operation"
                }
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
        Execute data operation autonomously.

        Dispatches to appropriate service/repository.
        """
        try:
            operation = input.inputs.get("operation")

            logger.info(f"DataAgent | operation={operation}")

            if operation == "create_crossutil_request":
                result = await self._create_crossutil_request(input)

            elif operation == "save_selections":
                result = await self._save_selections(input)

            elif operation == "fetch_projects":
                result = await self._fetch_projects(input)

            elif operation == "save_data":
                result = await self._save_data(input)

            elif operation == "fetch_data":
                result = await self._fetch_data(input)

            else:
                return AgentExecutionResult(
                    success=False,
                    error=f"Unknown operation: {operation}"
                )

            logger.info(f"✅ DataAgent completed | operation={operation}")

            return AgentExecutionResult(
                success=True,
                outputs={
                    "operation": operation,
                    **result
                }
            )

        except Exception as e:
            logger.error(
                f"DataAgent failed | operation={operation} | error={str(e)}",
                exc_info=True
            )
            return AgentExecutionResult(
                success=False,
                error=f"Data operation failed: {str(e)}"
            )

    async def _create_crossutil_request(self, input: AgentExecutionInput) -> dict:
        """Create cross-utilization request"""
        from core_platform.services.finance.capex.cross_utilization_service import CrossUtilizationService
        from core_platform.entities.finance.capex.cross_utilization_request import CrossUtilizationRequest

        async with get_async_session_context() as session:
            service = CrossUtilizationService(session)

            # Extract parameters
            proposal_id = input.inputs.get("proposal_id") or str(input.entity_id)
            cross_util_type = input.inputs.get("type", "external")
            requesting_department_id = input.inputs.get("requesting_department_id")
            initiator_selections = input.inputs.get("initiator_selections")

            # Get proposal to extract data
            from core_platform.repositories.finance.capex.capex_proposal import CapExProposalRepository
            proposal_repo = CapExProposalRepository(session)
            proposal = await proposal_repo.get_by_id(UUID(proposal_id))

            if not proposal:
                raise ValueError(f"Proposal {proposal_id} not found")

            # Create request
            request = CrossUtilizationRequest(
                type=cross_util_type,
                status="pending_hod_selection" if cross_util_type == "external" else "pending_hod_approval",
                requesting_entity_type="CapExProposal",
                requesting_entity_id=UUID(proposal_id),
                requesting_department_id=UUID(requesting_department_id) if requesting_department_id else proposal.department_id,
                requested_amount=proposal.amount,
                justification=proposal.justification or "Budget reallocation for proposal",
                account_id=proposal.account_id,
                workspace_id=proposal.workspace_id,
                playbook_id=proposal.playbook_id,
                created_by=proposal.created_by
            )

            from core_platform.repositories.finance.capex.cross_utilization_request import CrossUtilizationRequestRepository
            request_repo = CrossUtilizationRequestRepository(session)
            created_request = await request_repo.create(request)
            await session.commit()

            logger.info(f"✅ Cross-util request created | id={created_request.id} | type={cross_util_type}")

            return {
                "request_id": str(created_request.id),
                "type": cross_util_type,
                "status": created_request.status
            }

    async def _save_selections(self, input: AgentExecutionInput) -> dict:
        """Save cross-util project selections (from HOD or initiator)"""
        from core_platform.repositories.finance.capex.cross_utilization_allocation import CrossUtilizationAllocationRepository
        from core_platform.entities.finance.capex.cross_utilization_allocation import CrossUtilizationAllocation

        async with get_async_session_context() as session:
            allocation_repo = CrossUtilizationAllocationRepository(session)

            request_id = input.inputs.get("request_id")
            selections = input.inputs.get("selections") or input.context.get("source_selection", {}).get("selected_sources", [])

            if not request_id:
                raise ValueError("request_id is required")

            if not selections:
                raise ValueError("selections are required")

            # Create allocation records
            saved_count = 0
            for selection in selections:
                allocation = CrossUtilizationAllocation(
                    request_id=UUID(request_id),
                    source_project_id=UUID(selection.get("project_id")),
                    allocated_amount=Decimal(str(selection.get("amount", 0))),
                    status="pending_spg_approval",
                    created_by=None  # TODO: Get from context
                )

                await allocation_repo.create(allocation)
                saved_count += 1

            await session.commit()

            logger.info(f"✅ Saved {saved_count} selection(s)")

            return {
                "saved": True,
                "count": saved_count,
                "request_id": request_id
            }

    async def _fetch_projects(self, input: AgentExecutionInput) -> dict:
        """Fetch projects with available budget"""
        from core_platform.repositories.finance.aop_project_repository import AOPProjectRepository
        from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository

        async with get_async_session_context() as session:
            project_repo = AOPProjectRepository(session)
            budget_repo = BudgetAllocationRepository(session)

            department_id = input.inputs.get("department_id")
            fiscal_year = input.inputs.get("fiscal_year")

            if not department_id or not fiscal_year:
                raise ValueError("department_id and fiscal_year are required")

            # Get projects
            projects = await project_repo.find_by_department_and_year(
                department_id=UUID(department_id),
                fiscal_year=fiscal_year
            )

            # Get budget for each
            projects_with_budget = []
            for project in projects:
                available = await budget_repo.get_department_available_budget(
                    department_id=UUID(department_id),
                    fiscal_year=fiscal_year
                )

                if available > 0:
                    projects_with_budget.append({
                        "project_id": str(project.id),
                        "project_name": project.project_name,
                        "available_budget": str(available)
                    })

            logger.info(f"Fetched {len(projects_with_budget)} project(s) with budget")

            return {
                "projects": projects_with_budget,
                "count": len(projects_with_budget)
            }

    async def _save_data(self, input: AgentExecutionInput) -> dict:
        """Generic save operation"""
        # Placeholder for generic save
        data = input.inputs.get("data", {})

        logger.info(f"Generic save | keys={list(data.keys())}")

        return {
            "saved": True,
            "data_keys": list(data.keys())
        }

    async def _fetch_data(self, input: AgentExecutionInput) -> dict:
        """Generic fetch operation"""
        # Placeholder for generic fetch
        fetch_type = input.inputs.get("fetch_type", "unknown")

        logger.info(f"Generic fetch | type={fetch_type}")

        return {
            "fetched": True,
            "type": fetch_type
        }

