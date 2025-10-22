"""
Start Agent - Workflow Entry Point

This agent marks the beginning of a workflow execution.
"""
from datetime import datetime
from typing import Dict, Any
from flow.agents.base_agent import BaseAgent
from flow.temporal.models import AgentExecutionInput, AgentExecutionResult


class StartAgent(BaseAgent):
    """Workflow entry point"""
    
    @property
    def agent_id(self) -> str:
        return "start"
    
    @property
    def name(self) -> str:
        return "Start"
    
    @property
    def description(self) -> str:
        return "Workflow starting point - marks the beginning of workflow execution"
    
    @property
    def icon(self) -> str:
        return "play-circle"
    
    @property
    def category(self) -> str:
        return "control"
    
    @property
    def is_start_node(self) -> bool:
        return True
    
    @property
    def output_ports(self) -> list[str]:
        return ["started"]
    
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
                "started_at": {
                    "type": "string",
                    "description": "ISO timestamp when workflow started"
                }
            }
        }
    
    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        """Mark workflow as started"""
        
        return AgentExecutionResult(
            success=True,
            outputs={"started_at": datetime.utcnow().isoformat()},
            error=None,
            metadata={"node_type": "start"}
        )

