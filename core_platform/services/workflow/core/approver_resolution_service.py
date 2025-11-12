"""
Approver Resolution Service

Business logic for resolving business roles to actual users based on scope.

This is CORE business logic for approval routing in workflows.
"""

from typing import List, Optional
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.core.business_role import BusinessRoleRepository
from core_platform.repositories.playbook.role_map import RoleMapRepository
from core_platform.repositories.core.user import UserRepository
from core_platform.entities.core.user import User
from core_platform.exceptions import ResourceNotFoundException, BusinessException
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class ApproverResolutionService:
    """
    Service for resolving business roles to actual users.

    Scope-aware resolution:
    - department scope → Find role mapping in proposal's department
    - workspace scope → Find role mapping in proposal's workspace
    - account scope → Find role mapping at account level

    Example:
        business_role: GM (scope: department)
        proposal.department_id: Marketing

        Resolution:
        1. Find RoleMap WHERE role=GM AND department=Marketing
        2. Get User from role_map.user_id
        3. Return: [John Doe]
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.business_role_repo = BusinessRoleRepository(session)
        self.role_map_repo = RoleMapRepository(session)
        self.user_repo = UserRepository(session)

    async def resolve_approvers_for_role(
        self,
        business_role_id: UUID,
        department_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None
    ) -> List[User]:
        """
        Resolve actual users for a business role in given context.

        Args:
            business_role_id: Business role UUID
            department_id: Department context (for department-scoped roles)
            workspace_id: Workspace context (for workspace-scoped roles)
            account_id: Account context (for account-scoped roles)

        Returns:
            List of User objects who can approve

        Raises:
            ResourceNotFoundException: If business role not found
            BusinessException: If no approvers found for scope
        """
        logger.info(
            f"Resolving approvers | "
            f"role={business_role_id} | "
            f"dept={department_id} | "
            f"workspace={workspace_id} | "
            f"account={account_id}"
        )

        # 1. Get business role to determine scope
        business_role = await self.business_role_repo.get_by_id(business_role_id)

        if not business_role:
            raise ResourceNotFoundException(f"Business role {business_role_id} not found")

        scope = business_role.scope

        logger.info(f"Business role: {business_role.code} ({business_role.name}) | scope={scope}")

        # 2. Find role mappings based on scope
        role_maps = []

        if scope == "department":
            if not department_id:
                raise BusinessException(
                    f"Department scope role '{business_role.code}' requires department context"
                )

            # Step 1: Try explicit department assignment
            role_maps = await self.role_map_repo.find_by_role_and_department(
                business_role_id=business_role_id,
                department_id=department_id
            )

            # Step 2: If no explicit assignment, try inference from department membership + business role
            if not role_maps:
                logger.info(
                    f"🔍 No explicit {business_role.code} assignment for department {department_id}, "
                    f"trying inference from department membership..."
                )
                role_maps = await self.role_map_repo.find_members_with_business_role_in_department(
                    business_role_id=business_role_id,
                    department_id=department_id,
                    account_id=account_id
                )

                if role_maps:
                    logger.info(
                        f"✅ Inferred {len(role_maps)} {business_role.code}(s) from department membership + business role"
                    )

            context_name = f"department {department_id}"

        elif scope == "workspace":
            if not workspace_id:
                raise BusinessException(
                    f"Workspace scope role '{business_role.code}' requires workspace context"
                )

            role_maps = await self.role_map_repo.find_by_role_and_workspace(
                business_role_id=business_role_id,
                workspace_id=workspace_id
            )

            context_name = f"workspace {workspace_id}"

        elif scope == "account":
            if not account_id:
                raise BusinessException(
                    f"Account scope role '{business_role.code}' requires account context"
                )

            role_maps = await self.role_map_repo.find_by_role_and_account(
                business_role_id=business_role_id,
                account_id=account_id
            )

            context_name = f"account {account_id}"

        else:
            raise BusinessException(f"Unknown scope: {scope}")

        if not role_maps:
            logger.warning(
                f"⚠️ No approvers found for {business_role.code} in {context_name}"
            )
            raise BusinessException(
                f"No {business_role.code} assigned to {context_name}. "
                f"Please assign a user to this role before submitting for approval."
            )

        # 3. Get users and filter to active only
        approvers = []
        for role_map in role_maps:
            user = await self.user_repo.get_by_id(role_map.user_id)

            if user and user.is_active:
                approvers.append(user)
                logger.debug(f"  ✅ Approver: {user.full_name} ({user.email})")
            else:
                logger.warning(f"  ⚠️ User {role_map.user_id} is inactive or not found")

        if not approvers:
            raise BusinessException(
                f"All {business_role.code} users in {context_name} are inactive"
            )

        logger.info(f"✅ Resolved {len(approvers)} active approver(s) for {business_role.code}")

        return approvers

    async def validate_approval_chain_has_approvers(
        self,
        chain_levels: List,
        department_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None
    ) -> dict:
        """
        Validate that all levels in approval chain have approvers.

        Useful for pre-validation before starting workflow.

        Args:
            chain_levels: List of approval levels
            department_id: Department context
            workspace_id: Workspace context
            account_id: Account context

        Returns:
            Dict with validation result and missing roles
        """
        missing_roles = []
        all_valid = True

        for level in chain_levels:
            try:
                approvers = await self.resolve_approvers_for_role(
                    business_role_id=level.business_role_id,
                    department_id=department_id,
                    workspace_id=workspace_id,
                    account_id=account_id
                )

                if not approvers:
                    missing_roles.append({
                        "level": level.level_order,
                        "role_code": level.business_role.code,
                        "scope": level.business_role.scope
                    })
                    all_valid = False

            except BusinessException:
                missing_roles.append({
                    "level": level.level_order,
                    "role_code": level.business_role.code if level.business_role else "Unknown",
                    "scope": level.business_role.scope if level.business_role else "Unknown"
                })
                all_valid = False

        return {
            "valid": all_valid,
            "missing_roles": missing_roles
        }

