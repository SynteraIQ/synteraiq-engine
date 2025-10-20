"""vendor verification Agent - Stub"""
from flow.agents.base_agent import BaseAgent
from flow.temporal.models import AgentExecutionInput, AgentExecutionResult

class VendorverificationAgent(BaseAgent):
    @property
    def agent_id(self) -> str:
        return "vendor_verification_agent"
    @property
    def name(self) -> str:
        return "Vendor Verification"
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
