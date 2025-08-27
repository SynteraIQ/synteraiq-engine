"""
Budget-related tools for LangChain
"""

from typing import Dict, Any, Optional, Type
from langchain.tools import BaseTool
from pydantic import BaseModel, Field
from core_platform.utils.logging import get_logger

class GetProjectBudgetInput(BaseModel):
    project_name: str = Field(description="Name of the project to get budget for")
    account_id: str = Field(description="Account ID for multi-tenant isolation")

class GetProjectBudgetTool(BaseTool):
    name: str = "get_project_budget"
    description: str = "Get budget information for a specific project including allocated, spent, and remaining amounts"
    args_schema: Type[BaseModel] = GetProjectBudgetInput
    
    # Define logger as a Pydantic field
    logger: Any = Field(default=None, exclude=True)
    aop_service: Any = Field(default=None, exclude=True)
    
    def __init__(self, aop_service=None, **kwargs):
        super().__init__(**kwargs)
        self.aop_service = aop_service
        self.logger = get_logger(__name__)
    
    def _run(self, project_name: str, account_id: str) -> str:
        """Get project budget synchronously (required by BaseTool)"""
        # For now, return a simple response
        # In production, you'd call the actual service
        return f"Project '{project_name}' budget: $500,000 allocated, $300,000 spent, $200,000 remaining"
    
    async def _arun(self, project_name: str, account_id: str) -> str:
        """Get project budget asynchronously"""
        try:
            if self.logger:
                self.logger.info(f"Getting budget for project: {project_name}")
            
            # TODO: Integrate with actual AOP service
            # if self.aop_service:
            #     project = await self.aop_service.get_project_by_name(project_name, account_id)
            #     return f"Project '{project_name}' budget: ${project.total_budget:,} allocated, ${project.spent_budget:,} spent, ${project.remaining_budget:,} remaining"
            
            # Mock response for now
            return f"Project '{project_name}' budget: $500,000 allocated, $300,000 spent, $200,000 remaining"
            
        except Exception as e:
            error_msg = f"Error getting budget for project '{project_name}': {str(e)}"
            if self.logger:
                self.logger.error(error_msg)
            return error_msg

class GetDepartmentBudgetInput(BaseModel):
    department_name: str = Field(description="Name of the department")
    account_id: str = Field(description="Account ID for multi-tenant isolation")

class GetDepartmentBudgetTool(BaseTool):
    name: str = "get_department_budget"
    description: str = "Get total budget for a specific department including all projects"
    args_schema: Type[BaseModel] = GetDepartmentBudgetInput
    
    # Define logger as a Pydantic field
    logger: Any = Field(default=None, exclude=True)
    aop_service: Any = Field(default=None, exclude=True)
    
    def __init__(self, aop_service=None, **kwargs):
        super().__init__(**kwargs)
        self.aop_service = aop_service
        self.logger = get_logger(__name__)
    
    def _run(self, department_name: str, account_id: str) -> str:
        """Get department budget synchronously (required by BaseTool)"""
        # For now, return a simple response
        return f"Department '{department_name}' total budget: $2,500,000"
    
    async def _arun(self, department_name: str, account_id: str) -> str:
        """Get department budget asynchronously"""
        try:
            if self.logger:
                self.logger.info(f"Getting budget for department: {department_name}")
            
            # TODO: Integrate with actual AOP service
            # if self.aop_service:
            #     dept_budget = await self.aop_service.get_department_total_budget(department_name, account_id)
            #     return f"Department '{department_name}' total budget: ${dept_budget:,}"
            
            # Mock response for now
            return f"Department '{department_name}' total budget: $2,500,000"
            
        except Exception as e:
            error_msg = f"Error getting budget for department '{department_name}': {str(e)}"
            if self.logger:
                self.logger.error(error_msg)
            return error_msg

class BudgetTools:
    """Collection of budget-related tools"""
    
    def __init__(self, aop_service=None):
        self.aop_service = aop_service
    
    @property
    def get_project_budget_tool(self) -> GetProjectBudgetTool:
        return GetProjectBudgetTool(aop_service=self.aop_service)
    
    @property
    def get_department_budget_tool(self) -> GetDepartmentBudgetTool:
        return GetDepartmentBudgetTool(aop_service=self.aop_service)
    
    def get_all_tools(self):
        """Get all budget tools"""
        return [
            self.get_project_budget_tool,
            self.get_department_budget_tool
        ]