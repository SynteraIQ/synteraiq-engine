"""
Budget-related tools for LangChain
"""

from typing import Dict, Any, Optional, Type
from langchain.tools import BaseTool
from pydantic import BaseModel, Field
from core_platform.utils.logging import get_logger
from ..utils import LocaleAwareFormatter

class GetProjectBudgetInput(BaseModel):
    project_name: str = Field(description="Name of the project to get budget for")
    workspace_id: str = Field(description="Workspace ID for multi-tenant isolation")
    account_id: str = Field(description="Account ID for multi-tenant isolation")

class GetProjectBudgetTool(BaseTool):
    name: str = "get_project_budget"
    description: str = "Get budget information for a specific project including allocated, spent, and remaining amounts"
    args_schema: Type[BaseModel] = GetProjectBudgetInput
    
    # Define logger and aop_service as properly typed Pydantic fields
    logger: Any = Field(default=None, exclude=True)
    aop_service: Any = Field(default=None, exclude=True)
    
    def __init__(self, aop_service=None, **kwargs):
        super().__init__(**kwargs)
        self.aop_service = aop_service
        self.logger = get_logger(__name__)
    
    def _run(self, project_name: str, workspace_id: str, account_id: str) -> str:
        """Get project budget synchronously (required by BaseTool)"""
        # For now, return a simple response
        # In production, you'd call the actual service
        formatter = LocaleAwareFormatter()
        return f"Project '{project_name}' budget: {formatter.format_amount(500000)} allocated, {formatter.format_amount(300000)} spent, {formatter.format_amount(200000)} remaining"
    
    async def _arun(self, project_name: str, workspace_id: str, account_id: str) -> str:
        """Get project budget asynchronously"""
        try:
            if self.logger:
                self.logger.info(f"Getting budget for project: {project_name} in workspace: {workspace_id} with account: {account_id}")
            
            # Use actual AOP service if available
            if self.aop_service:
                # Get all projects in the workspace
                projects_result = await self.aop_service.list_projects(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    limit=100
                )
                
                # Check if the result is successful and extract data
                if not projects_result.success:
                    return f"Error fetching projects: {projects_result.message}"
                
                projects = projects_result.data.get('items', []) if projects_result.data else []
                
                self.logger.info(f"Projects in workspace {workspace_id}: {len(projects)}")
                
                # Find project by name (case-insensitive search)
                matching_projects = [
                    p for p in projects 
                    if project_name.lower() in p.name.lower()
                ]
                
                self.logger.info(f"Found {len(matching_projects)} matching projects")
                
                if matching_projects:
                    project = matching_projects[0]  # Take first match
                    
                    # Calculate budget metrics
                    total_budget = getattr(project, 'total_budget', 0) or 0
                    spent_budget = getattr(project, 'spent_budget', 0) or 0
                    remaining_budget = total_budget - spent_budget
                    
                    # Get currency information from project, department, or account
                    project_currency = None
                    department_currency = None
                    account_currency = None
                    
                    # First try to get currency from project itself
                    try:
                        if hasattr(project, 'currency') and project.currency:
                            project_currency = project.currency
                            self.logger.info(f"Using project currency: {project_currency}")
                    except (AttributeError, TypeError):
                        self.logger.info("Project currency not available")
                    
                    # Fallback to department currency if project currency not available
                    if not project_currency:
                        try:
                            if (hasattr(project, 'department_entity') and 
                                project.department_entity and 
                                hasattr(project.department_entity, 'currency') and
                                project.department_entity.currency):
                                department_currency = project.department_entity.currency
                                self.logger.info(f"Using department currency: {department_currency}")
                        except (AttributeError, TypeError):
                            self.logger.info("Department currency not available")

                    # Create formatter with currency context - project currency takes priority
                    formatter = LocaleAwareFormatter(
                        account_data={'currency': account_currency} if account_currency else None,
                        department_data={'currency': project_currency or department_currency} if (project_currency or department_currency) else None
                    )
                    
                    return f"""Project '{project.name}' (ID: {project.project_no}):
- Total Budget: {formatter.format_amount(total_budget)}
- Spent Budget: {formatter.format_amount(spent_budget)}
- Remaining Budget: {formatter.format_amount(remaining_budget)}
- Status: {project.status}
- Department: {project.department_entity.name if project.department_entity else 'Unknown'}"""
                    
                else:
                    # Return all available projects so AI can see what's available
                    project_list = "\n".join([
                        f"- {p.name} (ID: {p.project_no}, Status: {p.status}, Department: {p.department_entity.name if p.department_entity else 'Unknown'})"
                        for p in projects[:15]  # Show first 15 projects
                    ])
                    
                    return f"""No project found matching '{project_name}' in workspace {workspace_id}.

Available projects in this workspace:
{project_list}

Total projects in workspace: {len(projects)}

Please try searching with a different project name or check the list above."""
            
        except Exception as e:
            error_msg = f"Error getting budget for project '{project_name}': {str(e)}"
            if self.logger:
                self.logger.error(error_msg)
            return error_msg

class GetDepartmentBudgetInput(BaseModel):
    department_name: str = Field(description="Name of the department")
    workspace_id: str = Field(description="Workspace ID for multi-tenant isolation")
    account_id: str = Field(description="Account ID for multi-tenant isolation")

class GetDepartmentBudgetTool(BaseTool):
    name: str = "get_department_budget"
    description: str = "Get total budget for a specific department including all projects"
    args_schema: Type[BaseModel] = GetDepartmentBudgetInput
    
    # Define logger and aop_service as properly typed Pydantic fields
    logger: Any = Field(default=None, exclude=True)
    aop_service: Any = Field(default=None, exclude=True)
    
    def __init__(self, aop_service=None, **kwargs):
        super().__init__(**kwargs)
        self.aop_service = aop_service
        self.logger = get_logger(__name__)
    
    def _run(self, department_name: str, workspace_id: str, account_id: str) -> str:
        """Get department budget synchronously (required by BaseTool)"""
        # For now, return a simple response
        formatter = LocaleAwareFormatter()
        return f"Department '{department_name}' total budget: {formatter.format_amount(2500000)}"
    
    async def _arun(self, department_name: str, workspace_id: str, account_id: str) -> str:
        """Get department budget asynchronously"""
        try:
            if self.logger:
                self.logger.info(f"Getting budget for department: {department_name} in workspace: {workspace_id} with account: {account_id}")
            
            # Use actual AOP service if available
            if self.aop_service:
                # Get all projects in the workspace
                projects_result = await self.aop_service.list_projects(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    limit=100
                )
                
                # Check if the result is successful and extract data
                if not projects_result.success:
                    return f"Error fetching projects: {projects_result.message}"
                
                projects = projects_result.data.get('items', []) if projects_result.data else []
                
                # Filter projects by department
                dept_projects = [
                    p for p in projects 
                    if p.department_entity and department_name.lower() in p.department_entity.name.lower()
                ]
                
                if dept_projects:
                    # Calculate department totals
                    dept_total_budget = sum(getattr(p, 'total_budget', 0) or 0 for p in dept_projects)
                    dept_spent_budget = sum(getattr(p, 'spent_budget', 0) or 0 for p in dept_projects)
                    dept_remaining_budget = dept_total_budget - dept_spent_budget
                    
                    # Get currency from first project (project currency takes priority over department)
                    effective_currency = None
                    try:
                        if dept_projects:
                            first_project = dept_projects[0]
                            # Try project currency first
                            if hasattr(first_project, 'currency') and first_project.currency:
                                effective_currency = first_project.currency
                            # Fallback to department currency
                            elif (hasattr(first_project, 'department_entity') and
                                  first_project.department_entity and 
                                  hasattr(first_project.department_entity, 'currency') and
                                  first_project.department_entity.currency):
                                effective_currency = first_project.department_entity.currency
                    except (AttributeError, TypeError, IndexError):
                        # Fall back to default currency if there's any issue
                        effective_currency = None
                    
                    # Create formatter with currency context
                    formatter = LocaleAwareFormatter(
                        department_data={'currency': effective_currency} if effective_currency else None
                    )
                    
                    # Individual project details
                    project_details = "\n".join([
                        f"  • {p.name}: {formatter.format_amount(getattr(p, 'total_budget', 0) or 0)}"
                        for p in dept_projects
                    ])
                    
                    return f"""Department '{department_name}' Budget Summary:
- Total Department Budget: {formatter.format_amount(dept_total_budget)}
- Total Spent: {formatter.format_amount(dept_spent_budget)}
- Total Remaining: {formatter.format_amount(dept_remaining_budget)}
- Number of Projects: {len(dept_projects)}

Individual Project Budgets:
{project_details}"""

                else:
                    # Show all available departments if none match
                    all_departments = set()
                    for p in projects:
                        if p.department_entity:
                            all_departments.add(p.department_entity.name)
                    
                    dept_list = "\n".join([f"- {dept}" for dept in sorted(all_departments)])
                    
                    return f"""No projects found for department '{department_name}' in workspace {workspace_id}.

Available departments in this workspace:
{dept_list}

Total projects in workspace: {len(projects)}

Please try searching with a different department name or check the list above."""
                        
        except Exception as e:
            error_msg = f"Error getting budget for department '{department_name}': {str(e)}"
            if self.logger:
                self.logger.error(error_msg)
            return error_msg

class ListWorkspaceProjectsInput(BaseModel):
    workspace_id: str = Field(description="Workspace ID to list projects for")
    account_id: str = Field(description="Account ID for multi-tenant isolation")

class ListWorkspaceProjectsTool(BaseTool):
    name: str = "list_workspace_projects"
    description: str = "List all projects in a specific workspace with their basic information and budget details"
    args_schema: Type[BaseModel] = ListWorkspaceProjectsInput
    
    logger: Any = Field(default=None, exclude=True)
    aop_service: Any = Field(default=None, exclude=True)
    
    def __init__(self, aop_service=None, **kwargs):
        super().__init__(**kwargs)
        self.aop_service = aop_service
        self.logger = get_logger(__name__)
    
    def _run(self, workspace_id: str, account_id: str) -> str:
        """List workspace projects synchronously"""
        return "Use async version for actual data"
    
    async def _arun(self, workspace_id: str, account_id: str) -> str:
        """List all projects in a workspace with comprehensive budget information"""
        try:
            if self.logger:
                self.logger.info(f"Listing projects for workspace: {workspace_id}")
            
            if self.aop_service:
                projects_result = await self.aop_service.list_projects(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    limit=100
                )
                
                # Check if the result is successful and extract data
                if not projects_result.success:
                    return f"Error fetching projects: {projects_result.message}"
                
                projects = projects_result.data.get('items', []) if projects_result.data else []
                
                if projects:
                    # Calculate workspace totals
                    total_workspace_budget = sum(getattr(p, 'total_budget', 0) or 0 for p in projects)
                    total_workspace_spent = sum(getattr(p, 'spent_budget', 0) or 0 for p in projects)
                    total_workspace_remaining = total_workspace_budget - total_workspace_spent
                    
                    # Get currency from first available project or department
                    workspace_currency = None
                    for p in projects:
                        try:
                            # Try project currency first
                            if hasattr(p, 'currency') and p.currency:
                                workspace_currency = p.currency
                                break
                            # Fallback to department currency
                            elif p.department_entity and hasattr(p.department_entity, 'currency'):
                                workspace_currency = p.department_entity.currency
                                break
                        except (AttributeError, TypeError):
                            # Continue to next project if there's any issue
                            continue
                    
                    # Create formatter with currency context
                    formatter = LocaleAwareFormatter(
                        department_data={'currency': workspace_currency} if workspace_currency else None
                    )
                    
                    # Group projects by department
                    dept_projects = {}
                    for p in projects:
                        dept_name = p.department_entity.name if p.department_entity else 'Unknown'
                        if dept_name not in dept_projects:
                            dept_projects[dept_name] = []
                        dept_projects[dept_name].append(p)
                    
                    # Create detailed project list with budgets
                    project_list = []
                    for dept_name, dept_proj_list in sorted(dept_projects.items()):
                        dept_total = sum(getattr(p, 'total_budget', 0) or 0 for p in dept_proj_list)
                        project_list.append(f"\n📁 {dept_name} (Total: {formatter.format_amount(dept_total)}):")
                        
                        for p in sorted(dept_proj_list, key=lambda x: x.name):
                            budget = getattr(p, 'total_budget', 0) or 0
                            spent = getattr(p, 'spent_budget', 0) or 0
                            remaining = budget - spent
                            project_list.append(
                                f"  • {p.name} (ID: {p.project_no})"
                                f"\n    Budget: {formatter.format_amount(budget)} | Spent: {formatter.format_amount(spent)} | Remaining: {formatter.format_amount(remaining)}"
                                f"\n    Status: {p.status}"
                            )
                    
                    project_summary = "\n".join(project_list)
                    
                    return f"""📊 Workspace {workspace_id} - Complete Project Budget Summary

💰 Total Workspace Budget: {formatter.format_amount(total_workspace_budget)}
💸 Total Spent: {formatter.format_amount(total_workspace_spent)}
💵 Total Remaining: {formatter.format_amount(total_workspace_remaining)}
📈 Number of Projects: {len(projects)}
🏢 Number of Departments: {len(dept_projects)}

{project_summary}

---
💡 You can ask me about:
- Individual project budgets
- Department budget summaries
- Total workspace financial overview
- Project status and details"""
                else:
                    return f"No projects found in workspace {workspace_id}"
            
            return "Mock: 5 projects found in workspace (Engineering, IT, Marketing, Sales, Operations)"
            
        except Exception as e:
            error_msg = f"Error listing workspace projects: {str(e)}"
            if self.logger:
                self.logger.error(error_msg)
            return error_msg

class GetWorkspaceBudgetSummaryInput(BaseModel):
    workspace_id: str = Field(description="Workspace ID to get budget summary for")
    account_id: str = Field(description="Account ID for multi-tenant isolation")

class GetWorkspaceBudgetSummaryTool(BaseTool):
    name: str = "get_workspace_budget_summary"
    description: str = "Get comprehensive budget summary for entire workspace including totals and department breakdowns"
    args_schema: Type[BaseModel] = GetWorkspaceBudgetSummaryInput
    
    logger: Any = Field(default=None, exclude=True)
    aop_service: Any = Field(default=None, exclude=True)
    
    def __init__(self, aop_service=None, **kwargs):
        super().__init__(**kwargs)
        self.aop_service = aop_service
        self.logger = get_logger(__name__)
    
    def _run(self, workspace_id: str, account_id: str) -> str:
        """Get workspace budget summary synchronously"""
        formatter = LocaleAwareFormatter()
        return f"Mock workspace budget summary: {formatter.format_amount(5000000)} total budget across 5 departments"
    
    async def _arun(self, workspace_id: str, account_id: str) -> str:
        """Get comprehensive workspace budget summary"""
        try:
            if self.logger:
                self.logger.info(f"Getting budget summary for workspace: {workspace_id}")
            
            if self.aop_service:
                projects_result = await self.aop_service.list_projects(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    limit=100
                )
                
                # Check if the result is successful and extract data
                if not projects_result.success:
                    return f"Error fetching projects: {projects_result.message}"
                
                projects = projects_result.data.get('items', []) if projects_result.data else []
                
                if projects:
                    # Calculate workspace totals
                    total_budget = sum(getattr(p, 'total_budget', 0) or 0 for p in projects)
                    total_spent = sum(getattr(p, 'spent_budget', 0) or 0 for p in projects)
                    total_remaining = total_budget - total_spent
                    
                    # Get currency from first available project or department
                    workspace_currency = None
                    for p in projects:
                        try:
                            # Try project currency first
                            if hasattr(p, 'currency') and p.currency:
                                workspace_currency = p.currency
                                break
                            # Fallback to department currency
                            elif p.department_entity and hasattr(p.department_entity, 'currency'):
                                workspace_currency = p.department_entity.currency
                                break
                        except (AttributeError, TypeError):
                            # Continue to next project if there's any issue
                            continue
                    
                    # Create formatter with currency context
                    formatter = LocaleAwareFormatter(
                        department_data={'currency': workspace_currency} if workspace_currency else None
                    )
                    
                    # Group by department and calculate department totals
                    dept_summary = {}
                    for p in projects:
                        dept_name = p.department_entity.name if p.department_entity else 'Unknown'
                        if dept_name not in dept_summary:
                            dept_summary[dept_name] = {
                                'total_budget': 0,
                                'total_spent': 0,
                                'project_count': 0,
                                'projects': []
                            }
                        
                        budget = getattr(p, 'total_budget', 0) or 0
                        spent = getattr(p, 'spent_budget', 0) or 0
                        
                        dept_summary[dept_name]['total_budget'] += budget
                        dept_summary[dept_name]['total_spent'] += spent
                        dept_summary[dept_name]['project_count'] += 1
                        dept_summary[dept_name]['projects'].append({
                            'name': p.name,
                            'budget': budget,
                            'spent': spent,
                            'remaining': budget - spent,
                            'status': p.status
                        })
                    
                    # Create department breakdown
                    dept_breakdown = []
                    for dept_name, dept_data in sorted(dept_summary.items()):
                        remaining = dept_data['total_budget'] - dept_data['total_spent']
                        dept_breakdown.append(
                            f"🏢 {dept_name}:"
                            f"\n   Budget: {formatter.format_amount(dept_data['total_budget'])}"
                            f"\n   Spent: {formatter.format_amount(dept_data['total_spent'])}"
                            f"\n   Remaining: {formatter.format_amount(remaining)}"
                            f"\n   Projects: {dept_data['project_count']}"
                        )
                    
                    dept_summary_text = "\n\n".join(dept_breakdown)
                    
                    return f"""📊 Workspace {workspace_id} - Budget Summary

💰 Total Workspace Budget: {formatter.format_amount(total_budget)}
💸 Total Spent: {formatter.format_amount(total_spent)}
💵 Total Remaining: {formatter.format_amount(total_remaining)}
📈 Total Projects: {len(projects)}
🏢 Total Departments: {len(dept_summary)}

📋 Department Breakdown:
{dept_summary_text}

---
💡 This gives you a complete overview of all financial data in the workspace."""
                else:
                    return f"No projects found in workspace {workspace_id}"
            
            formatter = LocaleAwareFormatter()
            return f"Mock workspace budget summary: {formatter.format_amount(5000000)} total budget across 5 departments"
            
        except Exception as e:
            error_msg = f"Error getting workspace budget summary: {str(e)}"
            if self.logger:
                self.logger.error(error_msg)
            return error_msg

class BudgetTools:
    """Collection of budget-related tools"""
    
    def __init__(self, aop_service=None):
        self.aop_service = aop_service
    
    def get_project_budget_tool(self) -> GetProjectBudgetTool:
        """Get the project budget tool instance"""
        return GetProjectBudgetTool(aop_service=self.aop_service)
    
    def get_department_budget_tool(self) -> GetDepartmentBudgetTool:
        """Get the department budget tool instance"""
        return GetDepartmentBudgetTool(aop_service=self.aop_service)
    
    def get_list_workspace_projects_tool(self) -> ListWorkspaceProjectsTool:
        """Get the list workspace projects tool instance"""
        return ListWorkspaceProjectsTool(aop_service=self.aop_service)
    
    def get_workspace_budget_summary_tool(self) -> GetWorkspaceBudgetSummaryTool:
        """Get the workspace budget summary tool instance"""
        return GetWorkspaceBudgetSummaryTool(aop_service=self.aop_service)
    
    def get_all_tools(self) -> list:
        """Get all budget tools"""
        return [
            self.get_project_budget_tool(),
            self.get_department_budget_tool(),
            self.get_list_workspace_projects_tool(),
            self.get_workspace_budget_summary_tool()
        ]