"""
Tool registry for LangChain integration
"""

from typing import List, Dict, Any
from langchain.tools import BaseTool
from .tools import BudgetTools
from core_platform.utils.logging import get_logger
from core_platform.services.finance.capex.aop_project_service import AOPProjectService

class ToolRegistry:
    """Central registry for all chat tools"""
    
    def __init__(self, session):
        self.session = session
        self.logger = get_logger(__name__)
        self._initialize_tools()
    
    def _initialize_tools(self):
        """Initialize all tool collections with actual services"""
        # Create actual AOP service
        self.aop_service = AOPProjectService(self.session)
        
        # Pass the service to tools
        self.budget_tools = BudgetTools(aop_service=self.aop_service)
        # self.project_tools = ProjectTools(aop_service=self.aop_service)
        # self.workflow_tools = WorkflowTools()
        # self.user_tools = UserTools()
    
    def get_all_tools(self) -> List[BaseTool]:
        """Get all available tools"""
        all_tools = []
        all_tools.extend(self.budget_tools.get_all_tools())
        # all_tools.extend(self.project_tools.get_all_tools())
        # all_tools.extend(self.workflow_tools.get_all_tools())
        # all_tools.extend(self.user_tools.get_all_tools())
        return all_tools
    
    def get_tools_by_permissions(self, user_capabilities: List[str]) -> List[BaseTool]:
        """Get tools based on user permissions"""
        available_tools = []
        
        if 'capex_proposals' in user_capabilities:
            tools = self.budget_tools.get_all_tools()
            # No need to attach context anymore since tools get account_id as parameter
            available_tools.extend(tools)
        
        # Always include basic tools
        if not available_tools:
            available_tools = self.get_all_tools()
        
        return available_tools