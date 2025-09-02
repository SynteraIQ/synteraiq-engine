"""
Proposal-related tools for LangChain
"""

from typing import Dict, Any, Optional, Type
from langchain.tools import BaseTool
from pydantic import BaseModel, Field
from core_platform.utils.logging import get_logger
from ..utils import LocaleAwareFormatter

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
                        dept_name = p.get('department_entity', {}).get('name', 'Unknown') if p.get('department_entity') else 'Unknown'
                        if dept_name not in dept_projects:
                            dept_projects[dept_name] = []
                        dept_projects[dept_name].append(p)
                    
                    # Get currency from first available project (project currency takes priority)
                    project_currency = None
                    for dept_proj_list in dept_projects.values():
                        for p in dept_proj_list:
                            try:
                                # Try project currency first
                                if hasattr(p, 'currency') and p.currency:
                                    project_currency = p.currency
                                    break
                                # Fallback to department currency
                                elif hasattr(p, 'department_entity') and p.department_entity and hasattr(p.department_entity, 'currency'):
                                    project_currency = p.department_entity.currency
                                    break
                            except (AttributeError, TypeError):
                                continue
                        if project_currency:
                            break
                    
                    formatter = LocaleAwareFormatter(
                        department_data={'currency': project_currency} if project_currency else None
                    )
                    
                    # Create project list for proposal context
                    project_list = []
                    for dept_name, dept_proj_list in sorted(dept_projects.items()):
                        project_list.append(f"\n📁 {dept_name}:")
                        
                        for p in sorted(dept_proj_list, key=lambda x: x.get('name', '')):
                            budget = p.get('total_budget', 0) or 0
                            spent = p.get('spent_budget', 0) or 0
                            remaining = budget - spent
                            project_list.append(
                                f"  • {p.get('name', 'Unknown')} (ID: {p.get('project_no', 'Unknown')})"
                                f"\n    Budget: {formatter.format_amount(budget)} | Spent: {formatter.format_amount(spent)} | Remaining: {formatter.format_amount(remaining)}"
                                f"\n    Status: {p.get('status', 'Unknown')}"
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
                        status = p.get('status') or 'unknown'
                        if status not in status_proposals:
                            status_proposals[status] = []
                        status_proposals[status].append(p)
                    
                    # Calculate totals
                    total_amount = sum(p.get('total_amount', 0) or 0 for p in proposals)
                    total_proposals = len(proposals)
                    
                    # Create proposal list
                    proposal_list = []
                    for status, status_prop_list in sorted(status_proposals.items()):
                        status_total = sum(p.get('total_amount', 0) or 0 for p in status_prop_list)
                        proposal_list.append(f"\n📋 {status.upper()} Proposals ({len(status_prop_list)}):")
                        
                        for p in sorted(status_prop_list, key=lambda x: x.get('created_at', ''), reverse=True):
                            amount = p.get('total_amount', 0) or 0
                            created_date = p.get('created_at', 'Unknown')
                            formatter = LocaleAwareFormatter()
                            
                            if isinstance(created_date, str) and created_date != 'Unknown':
                                # Try to format the date if it's a string
                                try:
                                    from datetime import datetime
                                    dt = datetime.fromisoformat(created_date.replace('Z', '+00:00'))
                                    created_date = formatter.format_date(dt)
                                except:
                                    pass
                            
                            proposal_list.append(
                                f"  • {p.get('title', 'Unknown')} (ID: {p.get('id', 'Unknown')})"
                                f"\n    Amount: {formatter.format_amount(amount)} | Created: {created_date}"
                                f"\n    Category: {p.get('category', 'Unknown')} | Priority: {p.get('priority', 'Unknown')}"
                            )
                    
                    proposal_summary = "\n".join(proposal_list)
                    
                    formatter = LocaleAwareFormatter()
                    
                    return f"""📊 CapEx Proposals - Workspace {workspace_id}

💰 Total Amount: {formatter.format_amount(total_amount)}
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
                        status = a.get('status') or 'unknown'
                        if status not in status_approvals:
                            status_approvals[status] = []
                        status_approvals[status].append(a)
                    
                    # Calculate totals
                    total_approvals = len(approvals)
                    pending_approvals = len([a for a in approvals if a.get('status') == 'pending'])
                    
                    # Create approval list
                    approval_list = []
                    for status, status_app_list in sorted(status_approvals.items()):
                        approval_list.append(f"\n🔍 {status.upper()} Approvals ({len(status_app_list)}):")
                        
                        for a in sorted(status_app_list, key=lambda x: x.get('created_at', ''), reverse=True):
                            created_date = a.get('created_at', 'Unknown')
                            formatter = LocaleAwareFormatter()
                            
                            if isinstance(created_date, str) and created_date != 'Unknown':
                                # Try to format the date if it's a string
                                try:
                                    from datetime import datetime
                                    dt = datetime.fromisoformat(created_date.replace('Z', '+00:00'))
                                    created_date = formatter.format_date(dt)
                                except:
                                    pass
                            proposal_title = a.get('proposal', {}).get('title', 'Unknown Proposal') if a.get('proposal') else 'Unknown Proposal'
                            
                            approval_list.append(
                                f"  • {proposal_title} (Approval ID: {a.get('id', 'Unknown')})"
                                f"\n    Requested: {created_date} | Approver: {a.get('approver', {}).get('name', 'Unknown') if a.get('approver') else 'Unknown'}"
                                f"\n    Amount: {formatter.format_amount(a.get('proposal', {}).get('total_amount', 0) or 0)}"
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
                        total_budget = sum(p.get('total_budget', 0) or 0 for p in projects)
                        
                        formatter = LocaleAwareFormatter()
                        context_parts.append(f"""📊 AOP PROJECTS OVERVIEW:
- Total Projects: {total_projects}
- Total Budget: {formatter.format_amount(total_budget)}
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
                        total_amount = sum(p.get('total_amount', 0) or 0 for p in proposals)
                        
                        # Count by status
                        status_counts = {}
                        for p in proposals:
                            status = p.get('status') or 'unknown'
                            status_counts[status] = status_counts.get(status, 0) + 1
                        
                        status_summary = ", ".join([f"{status}: {count}" for status, count in status_counts.items()])
                        
                        formatter = LocaleAwareFormatter()
                        context_parts.append(f"""📋 PROPOSALS OVERVIEW:
- Total Proposals: {total_proposals}
- Total Amount: {formatter.format_amount(total_amount)}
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
                        pending_approvals = len([a for a in approvals if a.get('status') == 'pending'])
                        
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

class GetProposalDetailsInput(BaseModel):
    proposal_name: str = Field(description="Name or title of the proposal to get details for")
    workspace_id: str = Field(description="Workspace ID for multi-tenant isolation")
    account_id: str = Field(description="Account ID for multi-tenant isolation")

class GetProposalDetailsTool(BaseTool):
    name: str = "get_proposal_details"
    description: str = "Get detailed information about a specific proposal by name including status, amounts, workflow, and related data"
    args_schema: Type[BaseModel] = GetProposalDetailsInput
    
    logger: Any = Field(default=None, exclude=True)
    proposal_service: Any = Field(default=None, exclude=True)
    approval_service: Any = Field(default=None, exclude=True)
    
    def __init__(self, proposal_service=None, approval_service=None, **kwargs):
        super().__init__(**kwargs)
        self.proposal_service = proposal_service
        self.approval_service = approval_service
        self.logger = get_logger(__name__)
    
    def _run(self, proposal_name: str, workspace_id: str, account_id: str) -> str:
        """Get proposal details synchronously"""
        return "Use async version for actual data"
    
    async def _arun(self, proposal_name: str, workspace_id: str, account_id: str) -> str:
        """Get detailed information about a specific proposal"""
        try:
            if self.logger:
                self.logger.info(f"Getting details for proposal: {proposal_name} in workspace: {workspace_id}")
            
            if self.proposal_service:
                # First, get all proposals to find the matching one
                proposals_result = await self.proposal_service.list_proposals(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    limit=100
                )
                
                if not proposals_result.success:
                    return f"Error fetching proposals: {proposals_result.message}"
                
                proposals = proposals_result.data.get('items', []) if proposals_result.data else []
                
                                # Find proposal by name (case-insensitive search)
                matching_proposals = []
                for p in proposals:
                    # Handle nested proposal structure
                    proposal_obj = p.get('proposal', {})
                    if isinstance(proposal_obj, dict):
                        title = proposal_obj.get('name', '').lower()
                    else:
                        # If it's an object, try to get the name attribute
                        title = getattr(proposal_obj, 'name', '').lower()
                    
                    if proposal_name.lower() in title or title in proposal_name.lower():
                        matching_proposals.append(p)
                
                if matching_proposals:
                    # Take the first match (most relevant)
                    proposal_data = matching_proposals[0]
                    
                    self.logger.info(f"proposal: {proposal_data}")
                    
                    # Extract proposal object and metadata
                    proposal_obj = proposal_data.get('proposal', {})
                    
                    # Get detailed proposal information
                    if isinstance(proposal_obj, dict):
                        proposal_id = proposal_obj.get('id')
                        title = proposal_obj.get('name', 'Unknown')
                        status = proposal_obj.get('status', 'Unknown')
                        category = proposal_obj.get('category', 'Unknown')
                        priority = proposal_obj.get('priority', 'Unknown')
                        total_amount = proposal_obj.get('total_amount', 0) or 0
                        description = proposal_obj.get('description', 'No description available')
                        created_date = proposal_obj.get('created_at', 'Unknown')
                        updated_date = proposal_obj.get('updated_at', 'Unknown')
                    else:
                        # Handle object attributes
                        proposal_id = getattr(proposal_obj, 'id', 'Unknown')
                        title = getattr(proposal_obj, 'name', 'Unknown')
                        status = getattr(proposal_obj, 'status', 'Unknown')
                        category = getattr(proposal_obj, 'category', 'Unknown')
                        priority = getattr(proposal_obj, 'priority', 'Unknown')
                        total_amount = getattr(proposal_obj, 'total_amount', 0) or 0
                        description = getattr(proposal_obj, 'description', 'No description available')
                        created_date = getattr(proposal_obj, 'created_at', 'Unknown')
                        updated_date = getattr(proposal_obj, 'updated_at', 'Unknown')
                    
                    # Get metadata from the wrapper
                    workspace_name = proposal_data.get('workspace_name', 'Unknown')
                    department_name = proposal_data.get('department_name', 'Unknown')
                    aop_project_name = proposal_data.get('aop_project_name', 'Not assigned')
                    creator_name = proposal_data.get('creator_name', 'Unknown')
                    updater_name = proposal_data.get('updater_name', 'Unknown')
                    submitter_name = proposal_data.get('submitter_name', 'Unknown')
                    requester_name = proposal_data.get('requester_name', 'Unknown')
                    approver_name = proposal_data.get('approver_name', 'Unknown')
                    workflow_progress = proposal_data.get('workflow_progress', 'Unknown')
                    current_step = proposal_data.get('current_step', 'Unknown')
                    workflow_status = proposal_data.get('workflow_status', 'Unknown')
                    attachment_count = proposal_data.get('attachment_count', 0)
                    
                    formatter = LocaleAwareFormatter()
                    
                    if isinstance(created_date, str) and created_date != 'Unknown':
                        try:
                            from datetime import datetime
                            dt = datetime.fromisoformat(created_date.replace('Z', '+00:00'))
                            created_date = formatter.format_date(dt)
                        except:
                            pass
                    
                    if isinstance(updated_date, str) and updated_date != 'Unknown':
                        try:
                            from datetime import datetime
                            dt = datetime.fromisoformat(updated_date.replace('Z', '+00:00'))
                            updated_date = formatter.format_date(dt)
                        except:
                            pass
                    
                    if isinstance(updated_date, str) and updated_date != 'Unknown':
                        try:
                            from datetime import datetime
                            dt = datetime.fromisoformat(updated_date.replace('Z', '+00:00'))
                            updated_date = dt.strftime('%Y-%m-%d %H:%M')
                        except:
                            pass
                    
                    # Get creator information
                    creator_name = 'Unknown'
                    if isinstance(proposal_obj, dict):
                        if proposal_obj.get('created_by_user'):
                            creator_name = proposal_obj.get('created_by_user', {}).get('name', 'Unknown')
                    else:
                        # Handle object attributes
                        creator_name = getattr(proposal_obj, 'created_by_user', None)
                        if creator_name:
                            creator_name = getattr(creator_name, 'name', 'Unknown')
                        else:
                            creator_name = 'Unknown'
                    
                    # Get approval information if available
                    approval_info = ""
                    if self.approval_service and proposal_id:
                        try:
                            approvals_result = await self.approval_service.list_user_approvals(
                                user_id=account_id,
                                workspace_id=workspace_id,
                                limit=50
                            )
                            
                            if approvals_result.success:
                                approvals = approvals_result.data.get('items', []) if approvals_result.data else []
                                # Find approvals for this specific proposal
                                proposal_approvals = [a for a in approvals if a.get('proposal', {}).get('id') == proposal_id]
                                
                                if proposal_approvals:
                                    approval_info = "\n\n🔍 APPROVAL STATUS:"
                                    for approval in proposal_approvals:
                                        approval_status = approval.get('status', 'Unknown')
                                        approver_name = approval.get('approver', {}).get('name', 'Unknown') if approval.get('approver') else 'Unknown'
                                        approval_date = approval.get('created_at', 'Unknown')
                                        
                                        if isinstance(approval_date, str) and approval_date != 'Unknown':
                                            try:
                                                from datetime import datetime
                                                dt = datetime.fromisoformat(approval_date.replace('Z', '+00:00'))
                                                approval_date = dt.strftime('%Y-%m-%d')
                                            except:
                                                pass
                                        
                                        approval_info += f"\n  • Status: {approval_status.upper()}"
                                        approval_info += f"\n  • Approver: {approver_name}"
                                        approval_info += f"\n  • Date: {approval_date}"
                                else:
                                    approval_info = "\n\n🔍 APPROVAL STATUS: No approval requests found for this proposal"
                        except Exception as e:
                            approval_info = f"\n\n🔍 APPROVAL STATUS: Error fetching approval data - {str(e)}"
                    
                    # Build detailed response - formatter already created above
                    details = f"""📋 PROPOSAL DETAILS: {title}

🆔 ID: {proposal_id}
💰 Amount: {formatter.format_amount(total_amount)}
📊 Status: {status.upper()}
🏷️ Category: {category}
⚡ Priority: {priority}
🏢 Workspace: {workspace_name}
📁 Department: {department_name}
📂 AOP Project: {aop_project_name}
📎 Attachments: {attachment_count} file(s)

👥 PEOPLE:
• Creator: {creator_name}
• Requester: {requester_name}
• Submitter: {submitter_name if submitter_name != 'Unknown' else 'Not submitted yet'}
• Approver: {approver_name if approver_name != 'Unknown' else 'Not assigned yet'}
• Last Updated by: {updater_name if updater_name != 'Unknown' else creator_name}

📅 TIMELINE:
• Created: {created_date}
• Updated: {updated_date}

🔄 WORKFLOW:
• Progress: {workflow_progress if workflow_progress != 'Unknown' else 'Not started'}
• Current Step: {current_step if current_step != 'Unknown' else 'Not in workflow'}
• Workflow Status: {workflow_status if workflow_status != 'Unknown' else 'Not started'}

📝 Description:
{description}

{approval_info}

---
💡 This provides comprehensive details about the proposal including workflow status and approval progress."""
                    
                    # If there are multiple matches, mention them
                    if len(matching_proposals) > 1:
                        other_matches = []
                        for p in matching_proposals[1:]:
                            proposal_obj = p.get('proposal', {})
                            if isinstance(proposal_obj, dict):
                                title = proposal_obj.get('name', 'Unknown')
                            else:
                                title = getattr(proposal_obj, 'name', 'Unknown')
                            other_matches.append(title)
                        details += f"\n\n💡 Note: Found {len(matching_proposals)} proposals with similar names. Other matches: {', '.join(other_matches)}"
                    
                    return details
                    
                else:
                    # Return available proposals so user can see what's available
                    available_proposals = []
                    for p in proposals[:10]:
                        proposal_obj = p.get('proposal', {})
                        if isinstance(proposal_obj, dict):
                            title = proposal_obj.get('name', 'Unknown')
                        else:
                            title = getattr(proposal_obj, 'name', 'Unknown')
                        available_proposals.append(title)
                    
                    proposal_list = "\n".join([f"  • {title}" for title in available_proposals])
                    
                    return f"""❌ Proposal "{proposal_name}" not found in workspace {workspace_id}.

Available proposals in this workspace:
{proposal_list}

Total proposals in workspace: {len(proposals)}

Please try searching with a different proposal name or check the list above."""
            
            return f"Mock: Detailed information for proposal '{proposal_name}'"
            
        except Exception as e:
            error_msg = f"Error getting proposal details for '{proposal_name}': {str(e)}"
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
    
    def get_proposal_details_tool(self) -> GetProposalDetailsTool:
        """Get the proposal details tool instance"""
        return GetProposalDetailsTool(
            proposal_service=self.proposal_service,
            approval_service=self.approval_service
        )
    
    def get_all_tools(self) -> list:
        """Get all proposal tools"""
        return [
            self.get_list_aop_projects_tool(),
            self.get_list_proposals_tool(),
            self.get_list_approvals_tool(),
            self.get_proposal_context_tool(),
            self.get_proposal_details_tool()
        ]
