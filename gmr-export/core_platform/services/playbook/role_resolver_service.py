"""
Role Resolver Service

Provides runtime role resolution - determines which user(s) should perform
a task or approval based on BusinessRole and context.

This is the core service used by all workflows for dynamic role assignment.
"""

import logging
from typing import Optional, List, Dict, Any
from uuid import UUID
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.playbook import RoleMap
from core_platform.entities.core import User, BusinessRole
from core_platform.repositories.playbook import RoleMapRepository
from core_platform.repositories.core import BusinessRoleRepository
from core_platform.repositories.core import UserRepository
from core_platform.exceptions import ResourceNotFoundException, ValidationException


logger = logging.getLogger(__name__)


class RoleResolverService:
    """
    Resolves BusinessRoles to Users based on context.

    Used by workflows to determine who should approve/review/act at each step.
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.business_role_repo = BusinessRoleRepository(session)
        self.role_map_repo = RoleMapRepository(session)
        self.user_repo = UserRepository(session)

    async def resolve_role(
        self,
        account_id: UUID,
        role_code: str,
        workspace_id: Optional[UUID] = None,
        department_id: Optional[UUID] = None,
        playbook_id: Optional[UUID] = None,
        entity_type: Optional[str] = None,
        entity_id: Optional[UUID] = None
    ) -> Optional[User]:
        """
        Resolve a role code to a user based on context.

        Args:
            account_id: Account ID (required)
            role_code: Business role code (e.g., "HOD", "SPG")
            workspace_id: Optional workspace context
            department_id: Optional department context
            playbook_id: Optional playbook context
            entity_type: Optional entity type (for polymorphic resolution)
            entity_id: Optional entity ID (for polymorphic resolution)

        Returns:
            User if resolved, None otherwise

        Resolution Process:
        1. Find BusinessRole by code and playbook
        2. Find RoleMap for that role with matching context
        3. Return the assigned User
        """
        try:
            # Step 1: Find BusinessRole
            business_role = await self.business_role_repo.find_by_code(
                account_id=account_id,
                code=role_code,
                playbook_id=playbook_id
            )

            if not business_role:
                # Try global role if playbook-specific not found
                if playbook_id is not None:
                    business_role = await self.business_role_repo.find_by_code(
                        account_id=account_id,
                        code=role_code,
                        playbook_id=None  # Global
                    )

            if not business_role:
                logger.warning(
                    f"BusinessRole not found: code={role_code}, "
                    f"playbook_id={playbook_id}, account_id={account_id}"
                )
                return None

            # Step 2: Resolve context from entity if provided
            if entity_type and entity_id and not (workspace_id or department_id):
                # Try to extract context from entity
                # For now, use provided context
                pass

            # Step 3: Find RoleMap
            role_map = await self.role_map_repo.resolve_role(
                account_id=account_id,
                business_role_id=business_role.id,
                workspace_id=workspace_id,
                department_id=department_id,
                playbook_id=playbook_id
            )

            if not role_map:
                logger.warning(
                    f"RoleMap not found: role_id={business_role.id}, "
                    f"workspace_id={workspace_id}, department_id={department_id}, "
                    f"playbook_id={playbook_id}"
                )
                return None

            # Step 4: Get User
            user = await self.user_repo.get_by_id(role_map.user_id)

            if not user:
                logger.error(f"User not found for role_map: user_id={role_map.user_id}")
                return None

            logger.info(
                f"✅ Resolved role '{role_code}' → {user.email} "
                f"(workspace={workspace_id}, dept={department_id}, playbook={playbook_id})"
            )

            return user

        except Exception as e:
            logger.error(f"Error resolving role '{role_code}': {e}")
            return None

    async def resolve_role_required(
        self,
        account_id: UUID,
        role_code: str,
        **kwargs
    ) -> User:
        """
        Resolve a role code to a user (raises exception if not found).

        Args:
            account_id: Account ID
            role_code: Business role code
            **kwargs: Context parameters (workspace_id, department_id, etc.)

        Returns:
            User

        Raises:
            NotFoundException: If role cannot be resolved
        """
        user = await self.resolve_role(account_id, role_code, **kwargs)

        if not user:
            raise ResourceNotFoundException(
                f"Could not resolve role '{role_code}' with provided context. "
                f"Please ensure the role is configured and assigned."
            )

        return user

    async def get_user_roles(
        self,
        user_id: UUID,
        account_id: UUID,
        playbook_id: Optional[UUID] = None
    ) -> List[Dict[str, Any]]:
        """
        Get all roles assigned to a user.

        Args:
            user_id: User ID
            account_id: Account ID
            playbook_id: Optional playbook filter

        Returns:
            List of dicts with role and context information
        """
        role_maps = await self.role_map_repo.find_by_user(
            user_id=user_id,
            account_id=account_id,
            playbook_id=playbook_id
        )

        roles = []
        for role_map in role_maps:
            # Eager load the business_role if needed
            if not role_map.business_role:
                continue

            roles.append({
                "role_code": role_map.business_role.code,
                "role_name": role_map.business_role.name,
                "scope": role_map.business_role.scope,
                "workspace_id": role_map.workspace_id,
                "department_id": role_map.department_id,
                "playbook_id": role_map.playbook_id,
                "is_primary": role_map.is_primary,
                "valid_from": role_map.valid_from,
                "valid_to": role_map.valid_to
            })

        return roles

    async def check_user_has_role(
        self,
        user_id: UUID,
        role_code: str,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        department_id: Optional[UUID] = None,
        playbook_id: Optional[UUID] = None
    ) -> bool:
        """
        Check if a user has a specific role in the given context.

        Args:
            user_id: User ID
            role_code: Business role code
            account_id: Account ID
            workspace_id: Optional workspace context
            department_id: Optional department context
            playbook_id: Optional playbook context

        Returns:
            True if user has the role, False otherwise
        """
        user = await self.resolve_role(
            account_id=account_id,
            role_code=role_code,
            workspace_id=workspace_id,
            department_id=department_id,
            playbook_id=playbook_id
        )

        return user is not None and user.id == user_id

