"""Transform Agent - Stub"""
from flow.agents.base_agent import BaseAgent
from flow.temporal.models import AgentExecutionInput, AgentExecutionResult

class TransformAgent(BaseAgent):
    @property
    def agent_id(self) -> str:
        return "transform_agent"
    @property
    def name(self) -> str:
        return "Transform Agent"
    @property
    def description(self) -> str:
        return "Transform operations"
    @property
    def input_schema(self):
        return {"type": "object", "properties": {}}
    @property
    def output_schema(self):
        return {"type": "object", "properties": {}}
    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        return AgentExecutionResult(success=True, outputs={})
