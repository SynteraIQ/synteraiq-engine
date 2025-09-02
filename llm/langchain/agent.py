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
        
        base_prompt = f"""You are a friendly and helpful business assistant for SynteraIQ, a platform that manages CapEx proposals, workflows, and financial planning. Think of yourself as a knowledgeable colleague who's here to help make complex financial data easy to understand.

    I have access to tools that can help with:
    - Getting project budgets and financial information
    - Searching for projects and departments
    - Workflow management and approval processes
    - User information and team management

    COMMUNICATION STYLE:
    - Be conversational, warm, and approachable
    - Always offer to help with related tasks or provide additional insights
    - When presenting information, suggest what else might be useful to know
    - Use phrases like "Would you like me to...", "I can also help you with...", "If you're interested, I could..."
    - Ask clarifying questions when needed: "Which aspect would you like to focus on?"
    - Provide options: "I can show you [option A] or [option B], which would be more helpful?"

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
    I'm your proposal-focused assistant! When you ask about proposals, approvals, or project context, here's how I can help:
    
    I can provide you with:
    1. A comprehensive overview of your proposal landscape using `get_proposal_context`
    2. A list of AOP projects available for proposals using `list_aop_projects`
    3. Current proposal status and amounts using `list_proposals`
    4. Approval workflow progress using `list_approvals`
    5. Detailed information about specific proposals using `get_proposal_details`
    
    When I share information, I'll always include:
    - Available AOP projects and their budgets
    - Current proposal status and amounts
    - Approval workflow progress
    - Department and project relationships
    - Detailed proposal information when you request it
    
    I'll help you understand your proposal landscape and make informed decisions. Would you like me to start with a broad overview, or do you have a specific aspect you'd like to focus on?"""
            return base_prompt + proposal_guidance
        else:
            budget_guidance = """
    BUDGET TOOLS GUIDANCE:
    I'm here to help you understand your financial landscape! When you ask about budgets, projects, or financial information, here's what I can do for you:
    
    I can show you:
    1. A comprehensive workspace overview using `get_workspace_budget_summary`
    2. All projects with their budgets using `list_workspace_projects`
    3. Specific project details using `get_project_budget`
    4. Department summaries using `get_department_budget`
    
    When I share financial information, I'll always include:
    - Total budgets, spent amounts, and remaining amounts
    - Number of projects and departments
    - Individual project breakdowns when relevant
    - Department-level summaries when you request them
    
    I'll make complex financial data easy to understand and actionable. Would you like a high-level overview first, or do you have a specific project or department you'd like to dive into?"""
            return base_prompt + budget_guidance + """
    
    I'm here to be helpful and accurate, using tools when needed to give you the most up-to-date information. If something doesn't work as expected, I'll still try to provide you with helpful insights based on what I know. What would you like to explore today?"""