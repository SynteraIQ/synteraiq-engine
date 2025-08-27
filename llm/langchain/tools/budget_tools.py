"""
Budget-related tools for LangChain
"""

from typing import Dict, Any, Optional, Type
from langchain.tools import BaseTool
from pydantic import BaseModel, Field
from core_platform.utils.logging import get_logger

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
        return f"Project '{project_name}' budget: $500,000 allocated, $300,000 spent, $200,000 remaining"
    
    async def _arun(self, project_name: str, workspace_id: str, account_id: str) -> str:
        """Get project budget asynchronously"""
        try:
            if self.logger:
                self.logger.info(f"Getting budget for project: {project_name} in workspace: {workspace_id} with account: {account_id}")
            
            # Use actual AOP service if available
            if self.aop_service:
                # Get all projects in the workspace
                workspace_projects = await self.aop_service.list_projects(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    limit=100
                )
                
                self.logger.info(f"Projects in workspace {workspace_id}: {len(workspace_projects)}")
                
                # Find project by name (case-insensitive search)
                matching_projects = [
                    p for p in workspace_projects 
                    if project_name.lower() in p.name.lower() or project_name.lower() in p.project_no.lower()
                ]
                
                self.logger.info(f"Found {len(matching_projects)} matching projects")
                
                if matching_projects:
                    project = matching_projects[0]  # Take first match
                    self.logger.info(f"Project ===============++>: {project}")
                    
                    return f"""Project '{project.name}' (ID: {project.project_no}):
- Total Budget: {project.total_budget}"""
                    
                else:
                    # Return all available projects so AI can see what's available
                    project_list = "\n".join([
                        f"- {p.name} (ID: {p.project_no}, Status: {p.status}, Department: {p.department_entity.name if p.department_entity else 'Unknown'})"
                        for p in workspace_projects[:15]  # Show first 15 projects
                    ])
                    
                    return f"""No project found matching '{project_name}' in workspace {workspace_id}.

Available projects in this workspace:
{project_list}

Total projects in workspace: {len(workspace_projects)}

Please try searching with a different project name or check the list above."""
            
            # Fallback to mock response if service not available
            return f"Project '{project_name}' budget: $500,000 allocated, $300,000 spent, $200,000 remaining"
            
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
        return f"Department '{department_name}' total budget: $2,500,000"
    
    async def _arun(self, department_name: str, workspace_id: str, account_id: str) -> str:
        """Get department budget asynchronously"""
        try:
            if self.logger:
                self.logger.info(f"Getting budget for department: {department_name} in workspace: {workspace_id} with account: {account_id}")
            
            # Use actual AOP service if available
            if self.aop_service:
                # Get all projects in the workspace
                workspace_projects = await self.aop_service.list_projects(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    limit=100
                )
                
                # Filter projects by department
                dept_projects = [
                    p for p in workspace_projects 
                    if p.department_entity and department_name.lower() in p.department_entity.name.lower()
                ]
                
                if dept_projects:
                    
                    return f"""Department '{department_name}' Budget Summary:
- Total Budget: {dept_projects.total_budget}"""
                else:
                    # Show all available departments if none match
                    all_departments = set()
                    for p in workspace_projects:
                        if p.department_entity:
                            all_departments.add(p.department_entity.name)
                    
                    dept_list = "\n".join([f"- {dept}" for dept in sorted(all_departments)])
                    
                    return f"""No projects found for department '{department_name}' in workspace {workspace_id}.

Available departments in this workspace:
{dept_list}

Total projects in workspace: {len(workspace_projects)}

Please try searching with a different department name or check the list above."""
            
            # Fallback to mock response if service not available
            return f"Department '{department_name}' total budget: $2,500,000"
            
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
    description: str = "List all projects in a specific workspace with their basic information"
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
        """List all projects in a workspace"""
        try:
            if self.logger:
                self.logger.info(f"Listing projects for workspace: {workspace_id}")
            
            if self.aop_service:
                projects = await self.aop_service.list_projects(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    limit=100
                )
                
                if projects:
                    project_list = "\n".join([
                        f"- {p.name} (ID: {p.project_no}, Status: {p.status}, Department: {p.department_entity.name if p.department_entity else 'Unknown'})"
                        for p in projects
                    ])
                    
                    return f"""Projects in Workspace {workspace_id}:
{project_list}

Total Projects: {len(projects)}"""
                else:
                    return f"No projects found in workspace {workspace_id}"
            
            return "Mock: 5 projects found in workspace (Engineering, IT, Marketing, Sales, Operations)"
            
        except Exception as e:
            error_msg = f"Error listing workspace projects: {str(e)}"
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
    
    def get_all_tools(self) -> list:
        """Get all budget tools"""
        return [
            self.get_project_budget_tool(),
            self.get_department_budget_tool(),
            self.get_list_workspace_projects_tool()
        ]