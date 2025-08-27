"""
Tool registry for LangChain integration
"""

from typing import List, Dict, Any
from langchain.tools import BaseTool
from .tools import BudgetTools
from core_platform.utils.logging import get_logger

class ToolRegistry:
    """Central registry for all chat tools"""
    
    def __init__(self, session):
        self.session = session
        self.logger = get_logger(__name__)
        self._initialize_tools()
    
    def _initialize_tools(self):
        """Initialize all tool collections"""
        # TODO: Pass actual services when they're available
        self.budget_tools = BudgetTools()
        # self.project_tools = ProjectTools()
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
            available_tools.extend(self.budget_tools.get_all_tools())
            # available_tools.extend(self.project_tools.get_all_tools())
        
        # if 'workflow_management' in user_capabilities:
        #     available_tools.extend(self.workflow_tools.get_all_tools())
        
        # if 'user_management' in user_capabilities:
        #     available_tools.extend(self.user_tools.get_all_tools())
        
        # Always include basic tools
        if not available_tools:
            available_tools = self.get_all_tools()
        
        return available_tools