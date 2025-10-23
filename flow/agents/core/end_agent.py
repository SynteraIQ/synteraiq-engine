"""
End Agent - Workflow Completion Point

This agent marks the completion of a workflow execution.
"""
from datetime import datetime
from typing import Dict, Any
from flow.agents.base_agent import BaseAgent
from flow.temporal.models import AgentExecutionInput, AgentExecutionResult


class EndAgent(BaseAgent):
    """Workflow completion point"""
    
    @property
    def agent_id(self) -> str:
        return "end"
    
    @property
    def name(self) -> str:
        return "End"
    
    @property
    def description(self) -> str:
        return "Workflow completion point - marks the end of workflow execution"
    
    @property
    def icon(self) -> str:
        return "check-circle"
    
    @property
    def category(self) -> str:
        return "control"
    
    @property
    def is_end_node(self) -> bool:
        return True
    
    @property
    def output_ports(self) -> list[str]:
        return []  # End node has no outputs
    
    @property
    def input_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {},
            "additionalProperties": False
        }
    
    @property
    def output_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "completed_at": {
                    "type": "string",
                    "description": "ISO timestamp when workflow completed"
                }
            }
        }
    
    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        """Mark workflow as completed"""
        
        return AgentExecutionResult(
            success=True,
            outputs={"completed_at": datetime.utcnow().isoformat()},
            error=None,
            metadata={"node_type": "end"}
        )

