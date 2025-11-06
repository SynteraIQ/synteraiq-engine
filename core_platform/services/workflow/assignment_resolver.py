"""
Assignment Resolver Service

Dynamically resolves workflow step assignments to actual user IDs at runtime.
This ensures that organizational changes (role assignments, promotions, etc.)
are immediately reflected in approval permissions.

Design Philosophy:
- Resolve assignments at QUERY TIME, not at step creation time
- Always use CURRENT organizational structure
- Support all assignment types: USER, ROLE, BUSINESS_ROLE, DYNAMIC
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.playbook.role_map import RoleMapRepository
from core_platform.repositories.core.user_role import UserRoleRepository


class AssignmentResolver:
    """
    Resolves workflow step assignments to actual user IDs dynamically.

    This service ensures that:
    1. New users with roles immediately see their approvals
    2. Removed users immediately lose approval access
    3. Organizational changes are reflected in real-time

    Architecture:
    - Uses repositories for data access (no direct DB queries)
    - Resolves at query time, not at step creation time
    - Always reflects current organizational structure
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.role_map_repo = RoleMapRepository(session)
        self.user_role_repo = UserRoleRepository(session)

    async def resolve_assignment(
        self,
        step_config: Dict[str, Any],
        context: Optional[Dict[str, Any]] = None,
        account_id: Optional[UUID] = None
    ) -> List[UUID]:
        """
        Resolve assignment configuration to actual user IDs.

        Args:
            step_config: Step configuration with assignment fields
            context: Additional context for dynamic resolution
            account_id: Account ID for scope resolution

        Returns:
            List of user IDs currently assigned to this step
        """
        assignment_type = step_config.get('assigned_to_type')

        if assignment_type == 'user':
            return await self._resolve_user_assignment(step_config)
        elif assignment_type == 'business_role':
            return await self._resolve_business_role_assignment(step_config, account_id)
        elif assignment_type == 'role':
            return await self._resolve_system_role_assignment(step_config, account_id)
        elif assignment_type == 'dynamic':
            return await self._resolve_dynamic_assignment(step_config, context)
        else:
            return []

    async def _resolve_user_assignment(self, step_config: Dict[str, Any]) -> List[UUID]:
        """
        Resolve USER assignment type.

        Direct user IDs - just return them.
        """
        user_ids = step_config.get('assigned_to_users', [])
        # Convert strings to UUIDs if needed
        return [UUID(uid) if isinstance(uid, str) else uid for uid in user_ids]

    async def _resolve_business_role_assignment(
        self,
        step_config: Dict[str, Any],
        account_id: Optional[UUID] = None
    ) -> List[UUID]:
        """
        Resolve BUSINESS_ROLE assignment type.

        Query current users with this business role via RoleMapRepository.
        Example: "CFO", "HOD", "SPG"
        """
        import logging
        logger = logging.getLogger(__name__)

        business_role_name = step_config.get('assigned_to_business_role')
        if not business_role_name or not account_id:
            logger.debug(f"No business role or account_id provided: role={business_role_name}, account={account_id}")
            return []

        logger.info(f"🔍 Resolving business role assignment: role={business_role_name}, account={account_id}")

        # Use repository to get users with this business role
        # TODO: Add workspace/department filtering based on context
        user_ids = await self.role_map_repo.get_user_ids_by_business_role_name(
            business_role_name=business_role_name,
            account_id=account_id
        )

        logger.info(f"✅ Found {len(user_ids)} user(s) with business role '{business_role_name}': {[str(uid) for uid in user_ids]}")

        return user_ids

    async def _resolve_system_role_assignment(
        self,
        step_config: Dict[str, Any],
        account_id: Optional[UUID] = None
    ) -> List[UUID]:
        """
        Resolve ROLE assignment type.

        Query current users with this system role via UserRoleRepository.
        Example: "admin", "finance_manager", "procurement_officer"
        """
        role_slug = step_config.get('assigned_to_role')
        if not role_slug or not account_id:
            return []

        # Use repository to get users with this system role
        user_ids = await self.user_role_repo.get_user_ids_by_role_slug(
            role_slug=role_slug,
            account_id=account_id
        )

        return user_ids

    async def _resolve_dynamic_assignment(
        self,
        step_config: Dict[str, Any],
        context: Optional[Dict[str, Any]]
    ) -> List[UUID]:
        """
        Resolve DYNAMIC assignment type.

        Use dot notation to extract user ID from context/entity.
        Example: "entity.department.head" → department.head_id
        """
        dynamic_path = step_config.get('assigned_to_dynamic')
        if not dynamic_path or not context:
            return []

        # Navigate the dot notation path
        value = context
        for key in dynamic_path.split('.'):
            if isinstance(value, dict):
                value = value.get(key)
            elif hasattr(value, key):
                value = getattr(value, key)
            else:
                return []

            if value is None:
                return []

        # Convert to list of UUIDs
        if isinstance(value, list):
            return [UUID(uid) if isinstance(uid, str) else uid for uid in value]
        elif isinstance(value, (str, UUID)):
            return [UUID(value) if isinstance(value, str) else value]
        else:
            return []

    async def is_user_assigned(
        self,
        user_id: UUID,
        step_config: Dict[str, Any],
        context: Optional[Dict[str, Any]] = None,
        account_id: Optional[UUID] = None
    ) -> bool:
        """
        Check if a specific user is assigned to this step.

        Args:
            user_id: User ID to check
            step_config: Step configuration
            context: Additional context for dynamic resolution
            account_id: Account ID for scope resolution

        Returns:
            True if user is currently assigned to this step
        """
        assigned_users = await self.resolve_assignment(step_config, context, account_id)
        return user_id in assigned_users
