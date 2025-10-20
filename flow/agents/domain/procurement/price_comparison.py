"""price comparison Agent - Stub"""
from flow.agents.base_agent import BaseAgent
from flow.temporal.models import AgentExecutionInput, AgentExecutionResult

class PricecomparisonAgent(BaseAgent):
    @property
    def agent_id(self) -> str:
        return "price_comparison_agent"
    @property
    def name(self) -> str:
        return "Price Comparison"
    @property
    def description(self) -> str:
        return "Procurement agent"
    @property
    def domain(self) -> str:
        return "procurement"
    @property
    def input_schema(self):
        return {"type": "object", "properties": {}}
    @property
    def output_schema(self):
        return {"type": "object", "properties": {}}
    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        return AgentExecutionResult(success=True, outputs={})
