"""
Proposal-related tools for LangChain
"""

from typing import Dict, Any, Optional, Type
from langchain.tools import BaseTool
from pydantic import BaseModel, Field
from core_platform.utils.logging import get_logger

class ListAOPProjectsInput(BaseModel):
    workspace_id: str = Field(description="Workspace ID to list AOP projects for")
    account_id: str = Field(description="Account ID for multi-tenant isolation")

class ListAOPProjectsTool(BaseTool):
    name: str = "list_aop_projects"
    description: str = "List all AOP projects in a workspace for proposal context and project selection"
    args_schema: Type[BaseModel] = ListAOPProjectsInput
    
    logger: Any = Field(default=None, exclude=True)
    aop_service: Any = Field(default=None, exclude=True)
    
    def __init__(self, aop_service=None, **kwargs):
        super().__init__(**kwargs)
        self.aop_service = aop_service
        self.logger = get_logger(__name__)
    
    def _run(self, workspace_id: str, account_id: str) -> str:
        """List AOP projects synchronously"""
        return "Use async version for actual data"
    
    async def _arun(self, workspace_id: str, account_id: str) -> str:
        """List all AOP projects in a workspace for proposal context"""
        try:
            if self.logger:
                self.logger.info(f"Listing AOP projects for workspace: {workspace_id}")
            
            if self.aop_service:
                projects_result = await self.aop_service.list_projects(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    limit=100
                )
                
                # Check if the result is successful and extract data
                if not projects_result.success:
                    return f"Error fetching AOP projects: {projects_result.message}"
                
                projects = projects_result.data.get('items', []) if projects_result.data else []
                
                if projects:
                    # Group projects by department
                    dept_projects = {}
                    for p in projects:
                        dept_name = p.department_entity.name if p.department_entity else 'Unknown'
                        if dept_name not in dept_projects:
                            dept_projects[dept_name] = []
                        dept_projects[dept_name].append(p)
                    
                    # Create project list for proposal context
                    project_list = []
                    for dept_name, dept_proj_list in sorted(dept_projects.items()):
                        project_list.append(f"\n📁 {dept_name}:")
                        
                        for p in sorted(dept_proj_list, key=lambda x: x.name):
                            budget = getattr(p, 'total_budget', 0) or 0
                            spent = getattr(p, 'spent_budget', 0) or 0
                            remaining = budget - spent
                            project_list.append(
                                f"  • {p.name} (ID: {p.project_no})"
                                f"\n    Budget: ${budget:,.2f} | Spent: ${spent:,.2f} | Remaining: ${remaining:,.2f}"
                                f"\n    Status: {p.status}"
                            )
                    
                    project_summary = "\n".join(project_list)
                    
                    return f"""📊 AOP Projects Available for Proposals - Workspace {workspace_id}

📈 Total Projects: {len(projects)}
🏢 Departments: {len(dept_projects)}

{project_summary}

---
💡 These projects can be referenced when creating or discussing CapEx proposals."""
                else:
                    return f"No AOP projects found in workspace {workspace_id}"
            
            return "Mock: 5 AOP projects available for proposals"
            
        except Exception as e:
            error_msg = f"Error listing AOP projects: {str(e)}"
            if self.logger:
                self.logger.error(error_msg)
            return error_msg

class ListProposalsInput(BaseModel):
    workspace_id: str = Field(description="Workspace ID to list proposals for")
    account_id: str = Field(description="Account ID for multi-tenant isolation")
    status: Optional[str] = Field(default=None, description="Filter by proposal status")

class ListProposalsTool(BaseTool):
    name: str = "list_proposals"
    description: str = "List all CapEx proposals in a workspace with their status, amounts, and workflow information"
    args_schema: Type[BaseModel] = ListProposalsInput
    
    logger: Any = Field(default=None, exclude=True)
    proposal_service: Any = Field(default=None, exclude=True)
    
    def __init__(self, proposal_service=None, **kwargs):
        super().__init__(**kwargs)
        self.proposal_service = proposal_service
        self.logger = get_logger(__name__)
    
    def _run(self, workspace_id: str, account_id: str, status: Optional[str] = None) -> str:
        """List proposals synchronously"""
        return "Use async version for actual data"
    
    async def _arun(self, workspace_id: str, account_id: str, status: Optional[str] = None) -> str:
        """List all CapEx proposals in a workspace"""
        try:
            if self.logger:
                self.logger.info(f"Listing proposals for workspace: {workspace_id}, status: {status}")
            
            if self.proposal_service:
                proposals_result = await self.proposal_service.list_proposals(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    status=status,
                    limit=50
                )
                
                # Check if the result is successful and extract data
                if not proposals_result.success:
                    return f"Error fetching proposals: {proposals_result.message}"
                
                proposals = proposals_result.data.get('items', []) if proposals_result.data else []
                
                if proposals:
                    # Group proposals by status
                    status_proposals = {}
                    for p in proposals:
                        status = p.status or 'unknown'
                        if status not in status_proposals:
                            status_proposals[status] = []
                        status_proposals[status].append(p)
                    
                    # Calculate totals
                    total_amount = sum(getattr(p, 'total_amount', 0) or 0 for p in proposals)
                    total_proposals = len(proposals)
                    
                    # Create proposal list
                    proposal_list = []
                    for status, status_prop_list in sorted(status_proposals.items()):
                        status_total = sum(getattr(p, 'total_amount', 0) or 0 for p in status_prop_list)
                        proposal_list.append(f"\n📋 {status.upper()} Proposals ({len(status_prop_list)}):")
                        
                        for p in sorted(status_prop_list, key=lambda x: x.created_at, reverse=True):
                            amount = getattr(p, 'total_amount', 0) or 0
                            created_date = p.created_at.strftime('%Y-%m-%d') if p.created_at else 'Unknown'
                            proposal_list.append(
                                f"  • {p.title} (ID: {p.id})"
                                f"\n    Amount: ${amount:,.2f} | Created: {created_date}"
                                f"\n    Category: {p.category} | Priority: {p.priority}"
                            )
                    
                    proposal_summary = "\n".join(proposal_list)
                    
                    return f"""📊 CapEx Proposals - Workspace {workspace_id}

💰 Total Amount: ${total_amount:,.2f}
📈 Total Proposals: {total_proposals}
📋 Status Breakdown: {len(status_proposals)} different statuses

{proposal_summary}

---
💡 Use this information to understand proposal status, amounts, and workflow progress."""
                else:
                    return f"No proposals found in workspace {workspace_id}"
            
            return "Mock: 3 proposals found (2 draft, 1 pending_approval)"
            
        except Exception as e:
            error_msg = f"Error listing proposals: {str(e)}"
            if self.logger:
                self.logger.error(error_msg)
            return error_msg

class ListApprovalsInput(BaseModel):
    workspace_id: str = Field(description="Workspace ID to list approvals for")
    account_id: str = Field(description="Account ID for multi-tenant isolation")
    status: Optional[str] = Field(default=None, description="Filter by approval status")

class ListApprovalsTool(BaseTool):
    name: str = "list_approvals"
    description: str = "List all approval requests and their status for proposals in a workspace"
    args_schema: Type[BaseModel] = ListApprovalsInput
    
    logger: Any = Field(default=None, exclude=True)
    approval_service: Any = Field(default=None, exclude=True)
    
    def __init__(self, approval_service=None, **kwargs):
        super().__init__(**kwargs)
        self.approval_service = approval_service
        self.logger = get_logger(__name__)
    
    def _run(self, workspace_id: str, account_id: str, status: Optional[str] = None) -> str:
        """List approvals synchronously"""
        return "Use async version for actual data"
    
    async def _arun(self, workspace_id: str, account_id: str, status: Optional[str] = None) -> str:
        """List all approval requests in a workspace"""
        try:
            if self.logger:
                self.logger.info(f"Listing approvals for workspace: {workspace_id}, status: {status}")
            
            if self.approval_service:
                approvals_result = await self.approval_service.list_user_approvals(
                    user_id=account_id,  # Using account_id as user_id for now
                    workspace_id=workspace_id,
                    status=status,
                    limit=50
                )
                
                # Check if the result is successful and extract data
                if not approvals_result.success:
                    return f"Error fetching approvals: {approvals_result.message}"
                
                approvals = approvals_result.data.get('items', []) if approvals_result.data else []
                
                if approvals:
                    # Group approvals by status
                    status_approvals = {}
                    for a in approvals:
                        status = a.status or 'unknown'
                        if status not in status_approvals:
                            status_approvals[status] = []
                        status_approvals[status].append(a)
                    
                    # Calculate totals
                    total_approvals = len(approvals)
                    pending_approvals = len([a for a in approvals if a.status == 'pending'])
                    
                    # Create approval list
                    approval_list = []
                    for status, status_app_list in sorted(status_approvals.items()):
                        approval_list.append(f"\n🔍 {status.upper()} Approvals ({len(status_app_list)}):")
                        
                        for a in sorted(status_app_list, key=lambda x: x.created_at, reverse=True):
                            created_date = a.created_at.strftime('%Y-%m-%d') if a.created_at else 'Unknown'
                            proposal_title = a.proposal.title if a.proposal else 'Unknown Proposal'
                            approval_list.append(
                                f"  • {proposal_title} (Approval ID: {a.id})"
                                f"\n    Requested: {created_date} | Approver: {a.approver.name if a.approver else 'Unknown'}"
                                f"\n    Amount: ${getattr(a.proposal, 'total_amount', 0) or 0:,.2f}"
                            )
                    
                    approval_summary = "\n".join(approval_list)
                    
                    return f"""🔍 Approval Requests - Workspace {workspace_id}

📋 Total Approvals: {total_approvals}
⏳ Pending Approvals: {pending_approvals}
📊 Status Breakdown: {len(status_approvals)} different statuses

{approval_summary}

---
💡 Use this information to track approval progress and understand workflow bottlenecks."""
                else:
                    return f"No approval requests found in workspace {workspace_id}"
            
            return "Mock: 2 approval requests found (1 pending, 1 approved)"
            
        except Exception as e:
            error_msg = f"Error listing approvals: {str(e)}"
            if self.logger:
                self.logger.error(error_msg)
            return error_msg

class GetProposalContextInput(BaseModel):
    workspace_id: str = Field(description="Workspace ID to get comprehensive proposal context")
    account_id: str = Field(description="Account ID for multi-tenant isolation")

class GetProposalContextTool(BaseTool):
    name: str = "get_proposal_context"
    description: str = "Get comprehensive context for proposal-related questions including projects, proposals, and approvals"
    args_schema: Type[BaseModel] = GetProposalContextInput
    
    logger: Any = Field(default=None, exclude=True)
    aop_service: Any = Field(default=None, exclude=True)
    proposal_service: Any = Field(default=None, exclude=True)
    approval_service: Any = Field(default=None, exclude=True)
    
    def __init__(self, aop_service=None, proposal_service=None, approval_service=None, **kwargs):
        super().__init__(**kwargs)
        self.aop_service = aop_service
        self.proposal_service = proposal_service
        self.approval_service = approval_service
        self.logger = get_logger(__name__)
    
    def _run(self, workspace_id: str, account_id: str) -> str:
        """Get proposal context synchronously"""
        return "Use async version for actual data"
    
    async def _arun(self, workspace_id: str, account_id: str) -> str:
        """Get comprehensive proposal context from all services"""
        try:
            if self.logger:
                self.logger.info(f"Getting comprehensive proposal context for workspace: {workspace_id}")
            
            context_parts = []
            
            # Get AOP Projects
            if self.aop_service:
                try:
                    projects_result = await self.aop_service.list_projects(
                        account_id=account_id,
                        workspace_id=workspace_id,
                        limit=50
                    )
                    
                    if projects_result.success:
                        projects = projects_result.data.get('items', []) if projects_result.data else []
                        total_projects = len(projects)
                        total_budget = sum(getattr(p, 'total_budget', 0) or 0 for p in projects)
                        
                        context_parts.append(f"""📊 AOP PROJECTS OVERVIEW:
- Total Projects: {total_projects}
- Total Budget: ${total_budget:,.2f}
- Available for proposals and budget allocation""")
                    else:
                        context_parts.append("📊 AOP PROJECTS: Error fetching data")
                except Exception as e:
                    context_parts.append(f"📊 AOP PROJECTS: Error - {str(e)}")
            
            # Get Proposals
            if self.proposal_service:
                try:
                    proposals_result = await self.proposal_service.list_proposals(
                        account_id=account_id,
                        workspace_id=workspace_id,
                        limit=50
                    )
                    
                    if proposals_result.success:
                        proposals = proposals_result.data.get('items', []) if proposals_result.data else []
                        total_proposals = len(proposals)
                        total_amount = sum(getattr(p, 'total_amount', 0) or 0 for p in proposals)
                        
                        # Count by status
                        status_counts = {}
                        for p in proposals:
                            status = p.status or 'unknown'
                            status_counts[status] = status_counts.get(status, 0) + 1
                        
                        status_summary = ", ".join([f"{status}: {count}" for status, count in status_counts.items()])
                        
                        context_parts.append(f"""📋 PROPOSALS OVERVIEW:
- Total Proposals: {total_proposals}
- Total Amount: ${total_amount:,.2f}
- Status Breakdown: {status_summary}""")
                    else:
                        context_parts.append("📋 PROPOSALS: Error fetching data")
                except Exception as e:
                    context_parts.append(f"📋 PROPOSALS: Error - {str(e)}")
            
            # Get Approvals
            if self.approval_service:
                try:
                    approvals_result = await self.approval_service.list_user_approvals(
                        user_id=account_id,  # Using account_id as user_id for now
                        workspace_id=workspace_id,
                        limit=50
                    )
                    
                    if approvals_result.success:
                        approvals = approvals_result.data.get('items', []) if approvals_result.data else []
                        total_approvals = len(approvals)
                        pending_approvals = len([a for a in approvals if a.status == 'pending'])
                        
                        context_parts.append(f"""🔍 APPROVALS OVERVIEW:
- Total Approvals: {total_approvals}
- Pending Approvals: {pending_approvals}
- Approval workflow status""")
                    else:
                        context_parts.append("🔍 APPROVALS: Error fetching data")
                except Exception as e:
                    context_parts.append(f"🔍 APPROVALS: Error - {str(e)}")
            
            if context_parts:
                context_summary = "\n\n".join(context_parts)
                return f"""🎯 COMPREHENSIVE PROPOSAL CONTEXT - Workspace {workspace_id}

{context_summary}

---
💡 This context provides a complete overview for proposal-related questions and decision making."""
            else:
                return f"No services available to fetch proposal context for workspace {workspace_id}"
            
        except Exception as e:
            error_msg = f"Error getting proposal context: {str(e)}"
            if self.logger:
                self.logger.error(error_msg)
            return error_msg

class ProposalTools:
    """Collection of proposal-related tools"""
    
    def __init__(self, aop_service=None, proposal_service=None, approval_service=None):
        self.aop_service = aop_service
        self.proposal_service = proposal_service
        self.approval_service = approval_service
    
    def get_list_aop_projects_tool(self) -> ListAOPProjectsTool:
        """Get the list AOP projects tool instance"""
        return ListAOPProjectsTool(aop_service=self.aop_service)
    
    def get_list_proposals_tool(self) -> ListProposalsTool:
        """Get the list proposals tool instance"""
        return ListProposalsTool(proposal_service=self.proposal_service)
    
    def get_list_approvals_tool(self) -> ListApprovalsTool:
        """Get the list approvals tool instance"""
        return ListApprovalsTool(approval_service=self.approval_service)
    
    def get_proposal_context_tool(self) -> GetProposalContextTool:
        """Get the proposal context tool instance"""
        return GetProposalContextTool(
            aop_service=self.aop_service,
            proposal_service=self.proposal_service,
            approval_service=self.approval_service
        )
    
    def get_all_tools(self) -> list:
        """Get all proposal tools"""
        return [
            self.get_list_aop_projects_tool(),
            self.get_list_proposals_tool(),
            self.get_list_approvals_tool(),
            self.get_proposal_context_tool()
        ]
