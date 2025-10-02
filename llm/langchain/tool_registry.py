"""
Tool registry for LangChain integration
"""

from typing import List, Dict, Any
from langchain.tools import BaseTool
from .tools import BudgetTools
from .tools.proposal_tools import ProposalTools
from core_platform.utils.logging import get_logger
from core_platform.services.finance.capex.aop_project_service import AOPProjectService
from core_platform.services.finance.capex.aop_upload_service import AOPUploadService
from core_platform.services.finance.capex.proposal_service import CapExProposalService
from core_platform.services.finance.capex.approval_service import ApprovalService

class ToolRegistry:
    """Central registry for all chat tools"""
    
    def __init__(self, session):
        self.session = session
        self.logger = get_logger(__name__)
        self._initialize_tools()
    
    def _initialize_tools(self):
        """Initialize all tool collections with actual services"""
        # Create actual services
        self.aop_service = AOPProjectService(self.session)
        self.aop_upload_service = AOPUploadService(self.session)
        self.proposal_service = CapExProposalService(self.session)
        self.approval_service = ApprovalService(self.session)
        
        # Pass the services to tools
        self.budget_tools = BudgetTools(
            aop_service=self.aop_service,
            aop_upload_service=self.aop_upload_service
        )
        self.proposal_tools = ProposalTools(
            aop_service=self.aop_service,
            proposal_service=self.proposal_service,
            approval_service=self.approval_service
        )
        # self.project_tools = ProjectTools(aop_service=self.aop_service)
        # self.workflow_tools = WorkflowTools()
        # self.user_tools = UserTools()
    
    def get_all_tools(self) -> List[BaseTool]:
        """Get all available tools"""
        all_tools = []
        all_tools.extend(self.budget_tools.get_all_tools())
        all_tools.extend(self.proposal_tools.get_all_tools())
        # all_tools.extend(self.project_tools.get_all_tools())
        # all_tools.extend(self.workflow_tools.get_all_tools())
        # all_tools.extend(self.user_tools.get_all_tools())
        return all_tools
    
    def get_tools_by_permissions(self, user_capabilities: List[str], agent_type: str = "general") -> List[BaseTool]:
        """Get tools based on user permissions and agent type"""
        available_tools = []
        
        # Handle different agent types
        if agent_type == "proposals":
            # For proposals agent, use proposal-specific tools
            if 'capex_proposals' in user_capabilities:
                available_tools.extend(self.proposal_tools.get_all_tools())
            self.logger.info(f"Proposals agent initialized with {len(available_tools)} proposal tools")
        
        elif agent_type == "approvals":
            # For approvals agent, use approval-specific tools (same as proposals but focused on approvals)
            if 'capex_proposals' in user_capabilities:
                available_tools.extend(self.proposal_tools.get_all_tools())
            self.logger.info(f"Approvals agent initialized with {len(available_tools)} approval tools")
        
        elif agent_type == "aop":
            # For AOP agent, use budget/AOP tools with focus on project management
            if 'capex_proposals' in user_capabilities or 'aop_projects' in user_capabilities:
                available_tools.extend(self.budget_tools.get_all_tools())
                # Also include the AOP projects list from proposal tools
                available_tools.append(self.proposal_tools.get_list_aop_projects_tool())
            self.logger.info(f"AOP agent initialized with {len(available_tools)} AOP/budget tools")
        
        else:
            # For general agent, use budget tools
            if 'capex_proposals' in user_capabilities:
                available_tools.extend(self.budget_tools.get_all_tools())
        
        # Always include basic tools if none available
        if not available_tools:
            available_tools = self.get_all_tools()
        
        return available_tools