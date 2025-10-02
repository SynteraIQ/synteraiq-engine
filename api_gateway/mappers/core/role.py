"""
Role Mapper - Transforms role entities to response contracts

Following the architecture pattern:
- Service returns entities or dictionaries
- Mapper transforms to response contracts
- No business logic, only transformation
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime

from core_platform.entities.core.rbac import Role, UserRole
from api_gateway.contracts.v1.core.role import (
    RoleResponse,
    RoleListResponse,
    UserRoleResponse,
    RoleAssignmentResponse,
    RolePermissionsResponse
)


class RoleMapper:
    """Mapper for transforming role entities to response models"""
    
    @staticmethod
    def to_response_dict(role: Role) -> Dict[str, Any]:
        """Transform a Role entity to dictionary (no Pydantic)"""
        # Extract permission keys from role_permissions relationship
        permission_keys = []
        if hasattr(role, 'role_permissions') and role.role_permissions:
            # Use a set to ensure uniqueness, then convert back to sorted list
            unique_permissions = set(rp.permission.key for rp in role.role_permissions if rp.permission)
            permission_keys = sorted(list(unique_permissions))

        response = {
            "id": str(role.id),
            "name": role.name,
            "description": role.description,
            "permissions": permission_keys,
            "is_system_role": role.is_system,
            "is_active": getattr(role, 'is_active', True),  # Default to True if not present
            "account_id": str(role.account_id) if role.account_id else None,
            "created_at": role.created_at.isoformat() if role.created_at else None,
            "updated_at": role.updated_at.isoformat() if role.updated_at else None,
            "created_by": str(role.created_by) if role.created_by else None,
            "updated_by": str(role.updated_by) if role.updated_by else None
        }

        # Include user_count if it's attached to the role entity
        if hasattr(role, 'user_count'):
            response["user_count"] = role.user_count

        return response
    
    @staticmethod
    def to_dict(role: Role) -> Dict[str, Any]:
        """Alias for to_response_dict for backward compatibility"""
        return RoleMapper.to_response_dict(role)
    
    @staticmethod
    def to_response(role: Role) -> RoleResponse:
        """Transform a Role entity to RoleResponse (legacy - uses Pydantic)"""
        # Extract permission keys from role_permissions relationship
        permission_keys = []
        if hasattr(role, 'role_permissions') and role.role_permissions:
            # workaround since there are duplicated permissions in the db
            # Use a set to ensure uniqueness, then convert back to sorted list
            unique_permissions = set(rp.permission.key for rp in role.role_permissions if rp.permission)
            permission_keys = sorted(list(unique_permissions))

        return RoleResponse(
            id=role.id,
            name=role.name,
            description=role.description,
            permissions=permission_keys,
            is_system_role=role.is_system,
            is_active=getattr(role, 'is_active', True),
            account_id=role.account_id,
            created_at=role.created_at,
            updated_at=role.updated_at,
            created_by=role.created_by,
            updated_by=role.updated_by
        )
    
    @staticmethod
    def to_list_response(roles: List[Role]) -> Dict[str, Any]:
        """Transform a list of Role entities to list response dict"""
        return {
            "items": [RoleMapper.to_response_dict(role) for role in roles],
            "total": len(roles)
        }
    
    @staticmethod
    def to_list_response_pydantic(roles: List[Role]) -> RoleListResponse:
        """Transform a list of Role entities to RoleListResponse (legacy Pydantic)"""
        return RoleListResponse(
            items=[RoleMapper.to_response(role) for role in roles],
            total=len(roles)
        )
    
    @staticmethod
    def to_user_role_response(
        user_role: UserRole,
        role_name: Optional[str] = None
    ) -> UserRoleResponse:
        """Transform a UserRole entity to UserRoleResponse"""
        return UserRoleResponse(
            user_id=user_role.user_id,
            role_id=user_role.role_id,
            role_name=role_name or "Unknown",
            scope=user_role.scope,
            workspace_id=user_role.workspace_id,
            assigned_by=user_role.assigned_by,
            assigned_at=user_role.assigned_at
        )
    
    @staticmethod
    def to_assignment_response(
        success: bool,
        message: str,
        user_id: UUID,
        role_id: UUID,
        role_name: Optional[str] = None
    ) -> RoleAssignmentResponse:
        """Create a RoleAssignmentResponse"""
        return RoleAssignmentResponse(
            success=success,
            message=message,
            user_id=user_id,
            role_id=role_id,
            role_name=role_name
        )
    
    @staticmethod
    def to_permissions_response(
        user_id: UUID,
        roles: List[Role],
        all_permissions: List[str]
    ) -> RolePermissionsResponse:
        """Create a RolePermissionsResponse with user's permissions"""
        # Deduplicate permissions
        effective_permissions = list(set(all_permissions))
        effective_permissions.sort()
        
        return RolePermissionsResponse(
            user_id=user_id,
            roles=[RoleMapper.to_response(role) for role in roles],
            all_permissions=all_permissions,
            effective_permissions=effective_permissions
        )
    
    @staticmethod
    def from_service_result(result: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform service layer result to response format
        
        This is useful when the service returns a dictionary
        instead of entities.
        """
        # Handle different result structures
        if "role" in result:
            result["role"] = RoleMapper.to_response(result["role"])
        
        if "roles" in result:
            result["roles"] = [
                RoleMapper.to_response(role) for role in result["roles"]
            ]
        
        if "user_roles" in result:
            result["user_roles"] = [
                RoleMapper.to_user_role_response(ur) 
                for ur in result["user_roles"]
            ]
        
        return result