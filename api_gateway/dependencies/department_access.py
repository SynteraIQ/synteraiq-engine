"""
Department access control helpers.

Provides a single reusable function that encapsulates the department-scoping
pattern used across all finance/capex routers:

  - Admin users (get_user_accessible_departments returns None): no restriction.
  - Non-admin users: restricted to their active DepartmentMembership rows.
    - If caller supplied a department_id filter, validate it is in their list.
    - If no filter supplied, automatically scope to their accessible departments.
  - Non-admin users with NO department memberships: sees nothing (empty result).

This module scopes **data reads** (lists, aggregates, single-entity checks via
restrict_to_department_ids). It does **not** authorize workflow **approve/reject**
actions; those use WorkflowPermissionResolver + RoleMap (see
core_platform/services/workflow/utils/permission_resolver.py).

Usage in a router:
    from api_gateway.dependencies.department_access import resolve_department_access

    effective_id, effective_ids = await resolve_department_access(
        session, current_user.id, requested_department_id
    )
    # Pass effective_id / effective_ids to the service call.
"""

from typing import List, Optional, Tuple
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.core.user_context_service import UserContextService


# Sentinel: a list with a single impossible UUID used to guarantee zero results
# when a non-admin user has no department memberships configured.
_ZERO_ACCESS: List[UUID] = []


async def resolve_department_access(
    session: AsyncSession,
    user_id: UUID,
    requested_department_id: Optional[UUID] = None,
) -> Tuple[Optional[UUID], Optional[List[UUID]]]:
    """
    Resolve effective department filter(s) for the calling user.

    Returns:
        (effective_department_id, effective_department_ids)

        - Both None              : admin user — service applies no dept filter.
        - effective_dept_id only : caller requested a specific dept and has access.
        - effective_dept_ids     : no specific dept requested; scope to user's depts.
          If effective_dept_ids == [] the caller should return an empty result set.

    Raises:
        HTTPException 403 if the caller requests a department they cannot access.
    """
    user_ctx = UserContextService(session)
    # None → admin (no restriction); [] or [ids] → non-admin
    accessible_dept_ids = await user_ctx.get_user_accessible_departments(user_id)

    # Admin: None means "all departments" — no filter applied
    if accessible_dept_ids is None:
        return requested_department_id, None

    # Non-admin with explicit department filter
    if requested_department_id is not None:
        if requested_department_id not in accessible_dept_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to this department",
            )
        return requested_department_id, None

    # Non-admin (including empty membership list) → scope to their departments.
    # If accessible_dept_ids == [] the service will receive an empty IN() clause
    # and return zero rows, which is the correct behaviour.
    return None, accessible_dept_ids
