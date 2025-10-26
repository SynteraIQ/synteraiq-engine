"""
Budget Transfer Agent

Agent for executing budget transfers in cross-utilization workflow.
Uses CrossUtilWorkflowHelper for business logic.

Pattern:
  Agent (thin) → Helper (business logic) → Repository → DB
"""
from uuid import UUID
from typing import Optional
import logging

from flow.agents.base_agent import BaseAgent
from flow.temporal.models import AgentExecutionInput, AgentExecutionResult
from core_platform.db.async_session import get_async_session_context
from core_platform.services.finance.helpers import CrossUtilWorkflowHelper

logger = logging.getLogger(__name__)


class BudgetTransferAgent(BaseAgent):
    """
    Agent for executing budget transfers.
    
    Uses CrossUtilWorkflowHelper for actual business logic.
    Executes approved cross-utilization budget allocations.
    """
    
    @property
    def agent_id(self) -> str:
        return "budget_transfer_agent"
    
    @property
    def name(self) -> str:
        return "Budget Transfer"
    
    @property
    def description(self) -> str:
        return "Execute approved budget transfers for cross-utilization"
    
    @property
    def domain(self) -> str:
        return "finance"
    
    @property
    def input_schema(self):
        return {
            "type": "object",
            "properties": {
                "request_id": {
                    "type": "string",
                    "format": "uuid",
                    "description": "Cross-utilization request UUID"
                }
            },
            "required": ["request_id"]
        }
    
    @property
    def output_schema(self):
        return {
            "type": "object",
            "properties": {
                "total_transferred": {
                    "type": "string",
                    "description": "Total amount transferred (as string)"
                },
                "allocations_count": {
                    "type": "integer",
                    "description": "Number of allocations processed"
                },
                "source_projects": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Source project IDs"
                },
                "target_department": {
                    "type": "string",
                    "description": "Target department ID"
                }
            },
            "required": ["total_transferred", "allocations_count"]
        }
    
    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        """
        Execute budget transfers using CrossUtilWorkflowHelper.
        
        Input Sources (priority order):
        1. input.inputs.get("request_id") - Explicit from workflow step
        2. input.entity_id - From workflow context
        3. input.context.get("cross_util_request_id") - From context
        
        Returns:
        - AgentExecutionResult with transfer summary
        - success=True if transfers completed
        - success=False if error occurred
        """
        try:
            # Extract request ID (try multiple sources)
            request_id_str: Optional[str] = None
            
            # Priority 1: Explicit input
            if "request_id" in input.inputs:
                request_id_str = str(input.inputs["request_id"])
                logger.info(f"Using request_id from inputs: {request_id_str}")
            
            # Priority 2: Entity ID (if entity_type is CrossUtilizationRequest)
            elif input.entity_type == "CrossUtilizationRequest" and input.entity_id:
                request_id_str = str(input.entity_id)
                logger.info(f"Using entity_id as request_id: {request_id_str}")
            
            # Priority 3: Context
            elif input.context.get("cross_util_request_id"):
                request_id_str = str(input.context["cross_util_request_id"])
                logger.info(f"Using context cross_util_request_id: {request_id_str}")
            
            # Validation
            if not request_id_str:
                logger.error("request_id not found in any input source")
                return AgentExecutionResult(
                    success=False,
                    outputs={},
                    error="request_id is required but not found in input, entity_id, or context"
                )
            
            # Convert to UUID
            try:
                request_id = UUID(request_id_str)
            except ValueError as e:
                logger.error(f"Invalid UUID format: {request_id_str}")
                return AgentExecutionResult(
                    success=False,
                    outputs={},
                    error=f"Invalid request_id format: {request_id_str}"
                )
            
            logger.info(f"Executing budget transfers for request: {request_id}")
            
            # Use helper for business logic
            async with get_async_session_context() as session:
                helper = CrossUtilWorkflowHelper(session)
                
                # Call helper (contains all business logic)
                result = await helper.transfer_budgets(request_id)
                
                logger.info(
                    f"Budget transfers complete | "
                    f"total=₹{result.total_transferred} | "
                    f"allocations={result.allocations_count} | "
                    f"sources={len(result.source_projects)}"
                )
                
                # Transform to Temporal-safe outputs
                outputs = {
                    "total_transferred": str(result.total_transferred),
                    "allocations_count": result.allocations_count,
                    "source_projects": [str(p) for p in result.source_projects],
                    "target_department": str(result.target_department)
                }
                
                return AgentExecutionResult(
                    success=True,
                    outputs=outputs
                )
        
        except Exception as e:
            logger.error(
                f"Budget transfer failed for request {request_id_str}: {str(e)}",
                exc_info=True
            )
            return AgentExecutionResult(
                success=False,
                outputs={},
                error=f"Budget transfer failed: {str(e)}"
            )

