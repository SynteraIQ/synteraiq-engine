"""Budget Check Agent - Stub"""
from flow.agents.base_agent import BaseAgent
from flow.temporal.models import AgentExecutionInput, AgentExecutionResult

class BudgetCheckAgent(BaseAgent):
    @property
    def agent_id(self) -> str:
        return "budget_check_agent"
    @property
    def name(self) -> str:
        return "Budget Check"
    @property
    def description(self) -> str:
        return "Check budget availability"
    @property
    def domain(self) -> str:
        return "finance"
    @property
    def input_schema(self):
        return {"type": "object", "properties": {"amount": {"type": "number"}}}
    @property
    def output_schema(self):
        return {"type": "object", "properties": {"available": {"type": "boolean"}}}
    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        return AgentExecutionResult(success=True, outputs={"available": True})
