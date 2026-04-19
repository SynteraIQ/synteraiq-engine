"""
Workflow Step Assignment Types

Polymorphic assignment design for type-safe, clean step configuration.
Uses discriminated unions for maximum type safety.
"""

from enum import Enum
from typing import Optional, Any, Union, List, Literal
from uuid import UUID
from pydantic import BaseModel, Field


# ========== Polymorphic Assignment Models ==========

class UserAssignment(BaseModel):
    """
    Direct user assignment by ID.

    Use when: Specific users must handle the step
    Examples:
    - CEO must approve all proposals > ₹50 Cr
    - Specific committee members
    - Named approvers in contract
    """
    type: Literal["user"] = "user"
    users: List[UUID] = Field(description="List of assigned user UUIDs")


class RoleAssignment(BaseModel):
    """
    System/platform role assignment.

    Use when: Any user with a system role can handle it
    Examples:
    - Any 'admin' user
    - Any 'hod' (Head of Department)
    - Any 'manager' in workspace
    """
    type: Literal["role"] = "role"
    role_slug: str = Field(description="System role slug (admin, hod, manager)")


class BusinessRoleAssignment(BaseModel):
    """
    Domain-specific functional role assignment.

    Use when: Functional position must approve (organizational chart)
    Examples:
    - CFO approval for budget
    - CTO approval for tech purchases
    - Legal Head review for contracts
    - HR Head approval for hiring
    """
    type: Literal["business_role"] = "business_role"
    role_code: str = Field(description="Business role code (CFO, VP, GM, CTO, etc.)")
    role_id: Optional[UUID] = Field(None, description="Business role UUID (for faster resolution)")
    role_name: Optional[str] = Field(None, description="Display name (Chief Financial Officer)")

    # Cross-utilization support (optional fields for runtime resolution)
    resolver: Optional[str] = Field(None, description="Resolver code (source, donors, strategic)")
    context: Optional[Any] = Field(None, description="Resolution context for runtime assignment")


class DynamicAssignment(BaseModel):
    """
    Runtime resolution from entity properties.

    Use when: Assignment depends on entity context
    Examples:
    - Proposal creator (entity.created_by)
    - Department head (entity.department.head)
    - Project manager (entity.project.manager)
    - Vendor account manager (entity.vendor.account_manager)
    """
    type: Literal["dynamic"] = "dynamic"
    path: str = Field(description="Dot notation path (entity.department.head)")


class NoAssignment(BaseModel):
    """
    No assignment - auto-executed or system step.

    Use when: No human action needed
    Examples:
    - Trigger step (auto-completed on submission)
    - Budget validation (system checks)
    - Send notification (automated)
    - Update status (system action)
    """
    type: Literal["none"] = "none"


# ========== Discriminated Union ==========
Assignment = Union[
    UserAssignment,
    RoleAssignment,
    BusinessRoleAssignment,
    DynamicAssignment,
    NoAssignment
]


# ========== Legacy Enum (Backward Compatibility) ==========

class AssignmentType(str, Enum):
    """
    How step assignees are determined.

    Supports all assignment strategies across all playbooks.
    """

    USER = "user"
    """
    Direct user assignment by ID.

    Use when: Specific users must handle the step
    Examples:
    - CEO must approve all proposals > ₹50 Cr
    - Specific committee members
    - Named approvers in contract

    Requires: assigned_to_users (list of UUIDs)
    Resolution: Direct - no lookup needed
    """

    ROLE = "role"
    """
    System/platform role assignment.

    Use when: Any user with a system role can handle it
    Examples:
    - Any 'admin' user
    - Any 'hod' (Head of Department)
    - Any 'manager' in workspace

    Requires: assigned_to_role (string - role slug)
    Resolution: Query users table by role_slug and workspace
    """

    BUSINESS_ROLE = "business_role"
    """
    Domain-specific functional role.

    Use when: Functional position must approve (organizational chart)
    Examples:
    - CFO approval for budget
    - CTO approval for tech purchases
    - Legal Head review for contracts
    - HR Head approval for hiring

    Requires: assigned_to_business_role (string - role name)
    Resolution: Query business_roles table by role name
    """

    DYNAMIC = "dynamic"
    """
    Runtime resolution from entity properties.

    Use when: Assignment depends on entity context
    Examples:
    - Proposal creator (entity.created_by)
    - Department head (entity.department.head)
    - Project manager (entity.project.manager)
    - Vendor account manager (entity.vendor.account_manager)

    Requires: assigned_to_dynamic (string - dot notation path)
    Resolution: Navigate entity properties at runtime
    """

    NONE = "none"
    """
    No assignment - auto-executed or system step.

    Use when: No human action needed
    Examples:
    - Trigger step (auto-completed on submission)
    - Budget validation (system checks)
    - Send notification (automated)
    - Update status (system action)

    Requires: Nothing
    Resolution: Empty list []
    """


class AssignmentResolutionContext:
    """
    Context for resolving assignments at runtime.

    Provides access to entity, workspace, account for resolution.
    """

    def __init__(
        self,
        entity: Any,
        entity_type: str,
        workspace_id: Optional[UUID],
        account_id: UUID,
        session: Any  # AsyncSession
    ):
        self.entity = entity
        self.entity_type = entity_type
        self.workspace_id = workspace_id
        self.account_id = account_id
        self.session = session


async def resolve_assignment(
    assignment_type: AssignmentType,
    assignment_config: dict,
    context: AssignmentResolutionContext
) -> list[str]:
    """
    Resolve step assignment to actual user IDs.

    This is the central resolution logic used at workflow submission time.

    Args:
        assignment_type: Type of assignment
        assignment_config: Assignment configuration (role, users, dynamic path, etc.)
        context: Resolution context (entity, workspace, session)

    Returns:
        List of user ID strings

    Raises:
        ValueError: If assignment cannot be resolved
    """
    from sqlalchemy import select
    from core_platform.entities.core.user import User
    from core_platform.repositories.core.user import UserRepository
    from core_platform.repositories.core.business_role import BusinessRoleRepository
    import logging

    logger = logging.getLogger(__name__)
    from core_platform.constants import USER_STATUS_ACTIVE

    if assignment_type == AssignmentType.USER:
        # Direct user assignment — only account-active users
        raw_ids = assignment_config.get('assigned_to_users', [])
        if not raw_ids:
            return []
        uuid_list = [UUID(str(uid)) if not isinstance(uid, UUID) else uid for uid in raw_ids]
        res = await context.session.execute(
            select(User.id).where(
                User.id.in_(uuid_list),
                User.status == USER_STATUS_ACTIVE,
            )
        )
        return [str(row[0]) for row in res.all()]

    elif assignment_type == AssignmentType.ROLE:
        # System role assignment
        role_slug = assignment_config.get('assigned_to_role')
        if not role_slug:
            raise ValueError("assigned_to_role is required for ROLE type")

        user_repo = UserRepository(context.session)
        users = await user_repo.get_users_by_role_slug_and_workspace(
            role_slug=role_slug,
            account_id=context.account_id,
            workspace_id=context.workspace_id
        )

        if not users:
            logger.warning(
                f"No users found with role '{role_slug}' in workspace {context.workspace_id}"
            )
            return []

        return [str(u.id) for u in users]

    elif assignment_type == AssignmentType.BUSINESS_ROLE:
        # Business role assignment
        business_role = assignment_config.get('assigned_to_business_role')
        if not business_role:
            raise ValueError("assigned_to_business_role is required for BUSINESS_ROLE type")

        business_role_repo = BusinessRoleRepository(context.session)
        users = await business_role_repo.get_users_by_role(
            role=business_role,
            account_id=context.account_id
        )

        if not users:
            logger.warning(
                f"No users found with business role '{business_role}' in account {context.account_id}"
            )
            return []

        return [str(u.id) for u in users]

    elif assignment_type == AssignmentType.DYNAMIC:
        # Dynamic assignment from entity
        dynamic_path = assignment_config.get('assigned_to_dynamic')
        if not dynamic_path:
            raise ValueError("assigned_to_dynamic is required for DYNAMIC type")

        resolved = _resolve_dynamic_path(context.entity, dynamic_path)

        if not resolved:
            logger.warning(
                f"Dynamic path '{dynamic_path}' resolved to empty for entity {context.entity_type}"
            )
            return []

        return resolved

    elif assignment_type == AssignmentType.NONE:
        # No assignment
        return []

    else:
        raise ValueError(f"Unknown assignment type: {assignment_type}")


def _resolve_dynamic_path(entity: Any, path: str) -> list[str]:
    """
    Resolve dynamic assignment path to user IDs.

    Supports dot notation:
    - "entity.created_by" → entity.created_by
    - "entity.department.head" → entity.department.head
    - "entity.project.manager" → entity.project.manager

    Args:
        entity: Entity object
        path: Dot notation path (e.g., "entity.department.head")

    Returns:
        List of user ID strings
    """
    parts = path.split('.')

    # Skip 'entity' prefix if present
    if parts[0] == 'entity':
        parts = parts[1:]

    current = entity

    # Navigate the path
    for part in parts:
        if current is None:
            return []

        current = getattr(current, part, None)

        if current is None:
            return []

    # Handle different return types
    if isinstance(current, list):
        # List of users
        return [str(u.id) if hasattr(u, 'id') else str(u) for u in current]
    elif isinstance(current, UUID):
        # UUID directly
        return [str(current)]
    elif hasattr(current, 'id'):
        # User object
        return [str(current.id)]
    else:
        # Scalar (assume it's a UUID string)
        return [str(current)]

