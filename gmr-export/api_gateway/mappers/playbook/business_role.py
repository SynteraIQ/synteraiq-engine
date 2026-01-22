"""
BusinessRole & RoleMap Mapper - Maps entities to response contracts
"""

from typing import List

from core_platform.entities.playbook import RoleMap
from core_platform.entities.core import BusinessRole
from api_gateway.contracts.v1.finance.capex.cross_utilization import (
    BusinessRoleResponse,
    RoleMapResponse
)


class BusinessRoleMapper:
    """Maps BusinessRole entities to response contracts"""

    @staticmethod
    def to_response(role: BusinessRole) -> BusinessRoleResponse:
        """
        Convert BusinessRole entity to BusinessRoleResponse.

        Args:
            role: BusinessRole entity

        Returns:
            BusinessRoleResponse instance
        """
        return BusinessRoleResponse(
            id=role.id,
            account_id=role.account_id,
            playbook_id=role.playbook_id,
            code=role.code,
            name=role.name,
            category=role.category,
            scope=role.scope,
            description=role.description,
            user_count=getattr(role, 'user_count', None),
            created_at=role.created_at
        )

    @staticmethod
    def to_list(roles: List[BusinessRole]) -> List[BusinessRoleResponse]:
        """Convert list of roles to list of responses."""
        return [BusinessRoleMapper.to_response(role) for role in roles]


class RoleMapMapper:
    """Maps RoleMap entities to response contracts"""

    @staticmethod
    def to_response(role_map: RoleMap) -> RoleMapResponse:
        """
        Convert RoleMap entity to RoleMapResponse.

        Args:
            role_map: RoleMap entity

        Returns:
            RoleMapResponse instance
        """
        return RoleMapResponse(
            id=role_map.id,
            account_id=role_map.account_id,
            workspace_id=role_map.workspace_id,
            department_id=role_map.department_id,
            playbook_id=role_map.playbook_id,
            business_role_id=role_map.business_role_id,
            user_id=role_map.user_id,
            valid_from=role_map.valid_from,
            valid_to=role_map.valid_to,
            is_primary=role_map.is_primary,
            notes=role_map.notes,
            created_at=role_map.created_at
        )

    @staticmethod
    def to_list(role_maps: List[RoleMap]) -> List[RoleMapResponse]:
        """Convert list of role maps to list of responses."""
        return [RoleMapMapper.to_response(rm) for rm in role_maps]

