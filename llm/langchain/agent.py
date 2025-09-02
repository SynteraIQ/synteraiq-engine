"""
LangChain agent for chat interactions
"""

from typing import Dict, Any, List
from langchain.agents import AgentExecutor, create_openai_tools_agent
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain.tools import BaseTool
from .config import LangChainConfig
from .tool_registry import ToolRegistry
from core_platform.utils.logging import get_logger

class LangChainAgent:
    """LangChain agent for business chat interactions"""
    
    def __init__(self, session):
        self.session = session
        self.logger = get_logger(__name__)
        self.config = LangChainConfig()
        self.tool_registry = ToolRegistry(session)
    
    async def process_message(
        self,
        message: str,
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Process message using LangChain agent"""
        
        try:
            # Get agent type from context
            agent_type = context.get('agent_type', 'general')
            
            # Get available tools based on user permissions and agent type
            user_capabilities = context.get('capabilities', [])

            self.logger.info(f"User capabilities: {user_capabilities}")
            self.logger.info(f"Agent type: {agent_type}")

            available_tools = self.tool_registry.get_tools_by_permissions(user_capabilities, agent_type)
            

            self.logger.info(f"available_tools: {available_tools}")

            if not available_tools:
                self.logger.warning(f"No tools available for user capabilities and agent type: {agent_type}")
                return {"error": "No tools available", "fallback": True}
            
            # Create and execute agent
            agent = await self._create_agent(available_tools, context)
            result = await agent.ainvoke({
                "input": message,
                "chat_history": context.get("chat_history", [])
            })
            
            return {
                "success": True,
                "output": result["output"],
                "tools_used": result.get("intermediate_steps", []),
                "fallback": False
            }
            
        except Exception as e:
            self.logger.error(f"LangChain agent failed: {e}")
            return {"error": str(e), "fallback": True}
    
    async def _create_agent(self, tools: List[BaseTool], context: Dict[str, Any]):
        """Create LangChain agent with tools"""
        
        # Get LLM model
        llm = self.config.get_default_model()
        
        # Create prompt template with context values
        system_prompt = self._get_system_prompt(context)
        
        # Create prompt template
        prompt = ChatPromptTemplate.from_messages([
            ("system", system_prompt),
            MessagesPlaceholder(variable_name="chat_history"),
            ("human", "{input}"),
            MessagesPlaceholder(variable_name="agent_scratchpad"),
        ])
        
        # Create agent
        agent = create_openai_tools_agent(llm, tools, prompt)
        
        # Create executor with context
        executor = AgentExecutor(
            agent=agent,
            tools=tools,
            verbose=True,
            handle_parsing_errors=True,
            max_iterations=5
        )
        
        return executor

    def _get_system_prompt(self, context: Dict[str, Any]) -> str:
        """Get system prompt for LangChain agent"""
        agent_type = context.get('agent_type', 'general')
        
        base_prompt = f"""You are a helpful business assistant for SynteraIQ, a platform that manages CapEx proposals, workflows, and financial planning.

    You have access to tools that can help with:
    - Getting project budgets and financial information
    - Searching for projects and departments
    - Workflow management and approval processes
    - User information and team management

    Always use the available tools when appropriate to provide accurate, up-to-date information.
    If you're unsure about specific data, use the tools to look it up.

    IMPORTANT: When calling tools, you MUST provide these values:
    - account_id: {context.get('account_id', 'unknown')}
    - workspace_id: {context.get('workspace_id', 'unknown')}

    User Context:
    - User ID: {context.get('user_id', 'unknown')}
    - Account: {context.get('account_id', 'unknown')}
    - Workspace: {context.get('workspace_id', 'unknown')}
    - Capabilities: {', '.join(context.get('capabilities', []))}
    - Agent Type: {agent_type}"""
        
        if agent_type == "proposals":
            proposal_guidance = """
    PROPOSAL TOOLS GUIDANCE:
    You are a proposal-focused assistant. When users ask about proposals, approvals, or project context:
    
    1. For comprehensive proposal context: Use `get_proposal_context` tool first
    2. For AOP projects available for proposals: Use `list_aop_projects` tool
    3. For proposal status and amounts: Use `list_proposals` tool
    4. For approval workflow status: Use `list_approvals` tool
    5. For detailed information about a specific proposal: Use `get_proposal_details` tool
    
    Always provide complete context including:
    - Available AOP projects and their budgets
    - Current proposal status and amounts
    - Approval workflow progress
    - Department and project relationships
    - Detailed proposal information when requested
    
    Help users understand their proposal landscape and make informed decisions."""
            return base_prompt + proposal_guidance
        else:
            budget_guidance = """
    BUDGET TOOLS GUIDANCE:
    When users ask about budgets, projects, or financial information:
    
    1. For comprehensive workspace overview: Use `get_workspace_budget_summary` tool
    2. For all projects with budgets: Use `list_workspace_projects` tool  
    3. For specific project details: Use `get_project_budget` tool
    4. For department summaries: Use `get_department_budget` tool
    
    Always provide complete financial context including:
    - Total budgets, spent amounts, and remaining amounts
    - Number of projects and departments
    - Individual project breakdowns when relevant
    - Department-level summaries when requested"""
            return base_prompt + budget_guidance + """
    
    Be helpful, accurate, and use tools when needed. If a tool fails, provide a helpful response based on your knowledge."""