"""
Department Management Tools

Tools for querying departments and their members.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import Field

from core_platform.services.core.department_service import DepartmentService
from ..base import BaseTool, ToolContext, ToolExecutionError, ToolInput, ToolOutput

logger = logging.getLogger(__name__)


class ListDepartmentsInput(ToolInput):
    """Input for listing departments."""
    account_id: Optional[UUID] = None
    workspace_id: Optional[UUID] = None
    search_term: Optional[str] = None
    parent_department_id: Optional[UUID] = None


class ListDepartmentsOutput(ToolOutput):
    """Output for list departments."""
    departments: List[Dict[str, Any]] = Field(default_factory=list)
    total_count: int = 0
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ListDepartmentsTool(BaseTool):
    """List departments in the organization."""
    name = "list_departments"
    description = "List departments in the organization"
    required_permissions = ("departments.read",)
    input_model = ListDepartmentsInput
    output_model = ListDepartmentsOutput
    
    def __init__(self, department_service: DepartmentService):
        self._service = department_service
    
    async def run(self, payload: ListDepartmentsInput, context: ToolContext) -> ListDepartmentsOutput:
        try:
            # TODO: DepartmentService needs list_with_result() method
            logger.warning("ListDepartmentsTool: stub implementation", extra={"request_id": context.request_id})
            return ListDepartmentsOutput(departments=[], total_count=0, metadata={"status": "stub"})
        except Exception as exc:
            raise ToolExecutionError(f"Failed to list departments: {exc}", code="DEPT_LIST_ERROR") from exc
    
    def match_intent(self, message: str) -> Optional[Dict[str, Any]]:
        lower = message.lower()
        if "department" not in lower and "dept" not in lower:
            return None
        if not any(w in lower for w in ("list", "show", "all")):
            return None
        return {}
    
    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        total = result.get("total_count", 0)
        if total == 0:
            return "No departments found."
        return f"Found {total} department(s)"


class GetDepartmentDetailInput(ToolInput):
    """Input for getting department details."""
    department_id: Optional[UUID] = None
    department_name: Optional[str] = None


class GetDepartmentDetailOutput(ToolOutput):
    """Output for get department detail."""
    department: Dict[str, Any] = Field(default_factory=dict)
    members: List[Dict[str, Any]] = Field(default_factory=list)
    sub_departments: List[Dict[str, Any]] = Field(default_factory=list)
    member_count: int = 0


class GetDepartmentDetailTool(BaseTool):
    """Get detailed information about a department."""
    name = "get_department_detail"
    description = "Get detailed information about a department including members"
    required_permissions = ("departments.read",)
    input_model = GetDepartmentDetailInput
    output_model = GetDepartmentDetailOutput
    
    def __init__(self, department_service: DepartmentService):
        self._service = department_service
    
    async def run(self, payload: GetDepartmentDetailInput, context: ToolContext) -> GetDepartmentDetailOutput:
        if not payload.department_id and not payload.department_name:
            raise ToolExecutionError("department_id or department_name required", code="MISSING_IDENTIFIER")
        
        # TODO: Service implementation
        logger.warning("GetDepartmentDetailTool: stub implementation", extra={"request_id": context.request_id})
        return GetDepartmentDetailOutput(department={}, members=[], sub_departments=[], member_count=0)
    
    def match_intent(self, message: str) -> Optional[Dict[str, Any]]:
        lower = message.lower()
        if "department" not in lower:
            return None
        if not any(w in lower for w in ("detail", "info", "about")):
            return None
        return {}


class GetDepartmentMembersInput(ToolInput):
    """Input for getting department members."""
    department_id: UUID
    include_sub_departments: bool = False


class GetDepartmentMembersOutput(ToolOutput):
    """Output for get department members."""
    members: List[Dict[str, Any]] = Field(default_factory=list)
    total_count: int = 0


class GetDepartmentMembersTool(BaseTool):
    """Get all members of a department."""
    name = "get_department_members"
    description = "Get all members of a department"
    required_permissions = ("departments.read", "users.read")
    input_model = GetDepartmentMembersInput
    output_model = GetDepartmentMembersOutput
    
    def __init__(self, department_service: DepartmentService):
        self._service = department_service
    
    async def run(self, payload: GetDepartmentMembersInput, context: ToolContext) -> GetDepartmentMembersOutput:
        # TODO: Service implementation
        logger.warning("GetDepartmentMembersTool: stub implementation", extra={"request_id": context.request_id})
        return GetDepartmentMembersOutput(members=[], total_count=0)
    
    def match_intent(self, message: str) -> Optional[Dict[str, Any]]:
        lower = message.lower()
        if "department" not in lower or "member" not in lower:
            return None
        return {}

