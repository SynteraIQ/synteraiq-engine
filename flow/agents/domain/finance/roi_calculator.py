"""roi calculator Agent - Stub"""
from flow.agents.base_agent import BaseAgent
from flow.temporal.models import AgentExecutionInput, AgentExecutionResult

class RoicalculatorAgent(BaseAgent):
    @property
    def agent_id(self) -> str:
        return "roi_calculator_agent"
    @property
    def name(self) -> str:
        return "Roi Calculator"
    @property
    def description(self) -> str:
        return "Finance agent"
    @property
    def domain(self) -> str:
        return "finance"
    @property
    def input_schema(self):
        return {"type": "object", "properties": {}}
    @property
    def output_schema(self):
        return {"type": "object", "properties": {}}
    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        return AgentExecutionResult(success=True, outputs={})
