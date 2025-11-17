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
from core_platform.dynamic_components.component_builder import build_dynamic_component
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
    dynamic_components: List[Dict[str, Any]] = Field(default_factory=list)
    applied_filters: Optional[Dict[str, Any]] = None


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
            account_id = payload.account_id or context.account_id

            result = await self._service.list_departments_with_result(
                account_id=account_id,
                workspace_id=payload.workspace_id,
                search_term=payload.search_term,
                parent_department_id=payload.parent_department_id,
                limit=50
            )

            if not result.success or not result.data:
                raise ToolExecutionError(
                    result.message or "Failed to list departments",
                    code="DEPT_LIST_ERROR",
                    details={"errors": result.errors}
                )

            departments_data = result.data.get("departments", [])
            total_count = result.data.get("total_count", 0)

            # Build dynamic component for departments table
            dynamic_components: List[Dict[str, Any]] = []
            if departments_data:
                dynamic_components.append(
                    build_dynamic_component(
                        component_type="departments-table",
                        data=departments_data,
                    )
                )

            return ListDepartmentsOutput(
                departments=departments_data,
                total_count=total_count,
                metadata=result.metadata or {},
                dynamic_components=dynamic_components
            )
        except ToolExecutionError:
            raise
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
        departments = result.get("departments", [])
        lines = [f"Found {total} department(s):"]
        for i, dept in enumerate(departments[:10], 1):
            name = dept.get("name", "Unknown")
            code = dept.get("code", "")
            member_count = dept.get("member_count", 0)
            lines.append(f"{i}. {name} ({code}) - {member_count} members")
        if total > 10:
            lines.append(f"... and {total - 10} more")
        return "\n".join(lines)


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
    dynamic_components: List[Dict[str, Any]] = Field(default_factory=list)
    applied_filters: Optional[Dict[str, Any]] = None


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

        result = await self._service.get_department_detail_with_result(
            department_id=payload.department_id,
            department_name=payload.department_name,
            account_id=context.account_id
        )

        if not result.success or not result.data:
            raise ToolExecutionError(
                result.message or "Failed to get department details",
                code="DEPT_DETAIL_ERROR",
                details={"errors": result.errors}
            )

        department_data = result.data.get("department", {})
        members_data = result.data.get("members", [])
        sub_departments_data = result.data.get("sub_departments", [])
        member_count = result.data.get("member_count", 0)

        # Build dynamic component for department details
        dynamic_components: List[Dict[str, Any]] = []
        if department_data:
            department_card_data = {
                **department_data,
                "members": members_data,
                "sub_departments": sub_departments_data,
                "member_count": member_count,
            }
            dynamic_components.append(
                build_dynamic_component(
                    component_type="department-details-card",
                    data=department_card_data,
                )
            )

        return GetDepartmentDetailOutput(
            department=department_data,
            members=members_data,
            sub_departments=sub_departments_data,
            member_count=member_count,
            dynamic_components=dynamic_components
        )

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
    dynamic_components: List[Dict[str, Any]] = Field(default_factory=list)
    applied_filters: Optional[Dict[str, Any]] = None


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
        result = await self._service.get_department_members_with_result(
            department_id=payload.department_id,
            include_sub_departments=payload.include_sub_departments
        )

        if not result.success or not result.data:
            raise ToolExecutionError(
                result.message or "Failed to get department members",
                code="DEPT_MEMBERS_ERROR",
                details={"errors": result.errors}
            )

        members_data = result.data.get("members", [])
        total_count = result.data.get("total_count", 0)

        # Build dynamic component for department members
        dynamic_components: List[Dict[str, Any]] = []
        if members_data:
            dynamic_components.append(
                build_dynamic_component(
                    component_type="department-members-list",
                    data=members_data,
                )
            )

        return GetDepartmentMembersOutput(
            members=members_data,
            total_count=total_count,
            dynamic_components=dynamic_components
        )

    def match_intent(self, message: str) -> Optional[Dict[str, Any]]:
        lower = message.lower()
        if "department" not in lower or "member" not in lower:
            return None
        return {}
