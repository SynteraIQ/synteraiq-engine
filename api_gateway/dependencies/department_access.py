"""
Department access control helpers.

Provides a single reusable function that encapsulates the department-scoping
pattern used across all finance/capex routers:

  - Admin users (empty accessible_dept_ids): no restriction, see everything.
  - Non-admin users: restricted to their DepartmentMembership rows.
    - If caller supplied a department_id filter, validate it is in their list.
    - If no filter supplied, automatically scope to their accessible departments.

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


async def resolve_department_access(
    session: AsyncSession,
    user_id: UUID,
    requested_department_id: Optional[UUID] = None,
) -> Tuple[Optional[UUID], Optional[List[UUID]]]:
    """
    Resolve effective department filter(s) for the calling user.

    Returns:
        (effective_department_id, effective_department_ids)

        Exactly one of the two will be non-None when scoping applies:
        - effective_department_id  : caller requested a specific dept and has access.
        - effective_department_ids : no specific dept requested; scope to user's depts.
        - Both None                : admin user — service should apply no dept filter.

    Raises:
        HTTPException 403 if the caller requests a department they cannot access.
    """
    user_ctx = UserContextService(session)
    accessible_dept_ids: List[UUID] = await user_ctx.get_user_accessible_departments(user_id)

    # Admin: empty list means "all departments"
    if not accessible_dept_ids:
        return requested_department_id, None

    # Non-admin with explicit department filter
    if requested_department_id is not None:
        if requested_department_id not in accessible_dept_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to this department",
            )
        return requested_department_id, None

    # Non-admin, no filter supplied → scope to their departments
    return None, accessible_dept_ids
