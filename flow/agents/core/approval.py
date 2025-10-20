"""
Approval Agent

Handles human approval steps in workflows.
This is a placeholder - actual approvals are handled by workflow signals.
"""

from typing import Dict, Any
import logging

from flow.agents.base_agent import BaseAgent
from flow.temporal.models import AgentExecutionInput, AgentExecutionResult

logger = logging.getLogger(__name__)


class ApprovalAgent(BaseAgent):
    """
    Approval agent for human approval steps.
    
    Note: This agent is a placeholder. Actual approval handling
    is done by the workflow via signals. This agent is only called
    after an approval decision is made.
    """
    
    @property
    def agent_id(self) -> str:
        return "approval_agent"
    
    @property
    def name(self) -> str:
        return "Approval Agent"
    
    @property
    def description(self) -> str:
        return "Handles human approval steps with configurable approvers and timeout"
    
    @property
    def input_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "required": ["approvers"],
            "properties": {
                "approvers": {
                    "type": "array",
                    "items": {"type": "string", "format": "uuid"},
                    "minItems": 1,
                    "description": "List of user IDs who can approve"
                },
                "approval_type": {
                    "type": "string",
                    "enum": ["any", "all", "threshold"],
                    "default": "any",
                    "description": "Type of approval required"
                },
                "threshold": {
                    "type": "integer",
                    "minimum": 1,
                    "description": "Number of approvals required (for threshold type)"
                },
                "timeout_hours": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 168,
                    "default": 48,
                    "description": "Hours before approval times out"
                }
            }
        }
    
    @property
    def output_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "required": ["decision", "decided_by"],
            "properties": {
                "decision": {
                    "type": "string",
                    "enum": ["approved", "rejected"]
                },
                "decided_by": {
                    "type": "string",
                    "format": "uuid"
                },
                "comment": {
                    "type": "string"
                },
                "decided_at": {
                    "type": "string",
                    "format": "date-time"
                }
            }
        }
    
    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        """
        Execute approval logic.
        
        Note: This is a placeholder. The actual approval waiting
        is handled by the workflow via signals.
        """
        logger.info(
            f"Approval agent executed (placeholder)",
            extra={
                "step_id": input.step_id,
                "approvers": input.inputs.get("approvers")
            }
        )
        
        # In practice, this agent is never called directly.
        # The workflow handles approval via signals.
        # This is just here for schema validation and documentation.
        
        return AgentExecutionResult(
            success=True,
            outputs={
                "decision": "approved",
                "decided_by": input.inputs.get("approvers", [""])[0],
                "comment": "Approval processed",
                "decided_at": "2025-10-20T12:00:00Z"
            },
            error=None,
            metadata={"approval_type": input.inputs.get("approval_type", "any")}
        )

