"""Email Agent - Stub"""
from flow.agents.base_agent import BaseAgent
from flow.temporal.models import AgentExecutionInput, AgentExecutionResult

class EmailAgent(BaseAgent):
    @property
    def agent_id(self) -> str:
        return "email_agent"
    @property
    def name(self) -> str:
        return "Email Agent"
    @property
    def description(self) -> str:
        return "Send emails"
    @property
    def input_schema(self):
        return {"type": "object", "properties": {"to": {"type": "string"}}}
    @property
    def output_schema(self):
        return {"type": "object", "properties": {"sent": {"type": "boolean"}}}
    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        return AgentExecutionResult(success=True, outputs={"sent": True})
