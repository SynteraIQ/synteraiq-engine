"""background check Agent - Stub"""
from flow.agents.base_agent import BaseAgent
from flow.temporal.models import AgentExecutionInput, AgentExecutionResult

class BackgroundcheckAgent(BaseAgent):
    @property
    def agent_id(self) -> str:
        return "background_check_agent"
    @property
    def name(self) -> str:
        return "Background Check"
    @property
    def description(self) -> str:
        return "HR agent"
    @property
    def domain(self) -> str:
        return "hr"
    @property
    def input_schema(self):
        return {"type": "object", "properties": {}}
    @property
    def output_schema(self):
        return {"type": "object", "properties": {}}
    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        return AgentExecutionResult(success=True, outputs={})
