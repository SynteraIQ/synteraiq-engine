"""
RBAC Validation Utilities

Centralized validation logic for RBAC operations including
scope validation, permission format checking, and role constraints.
"""

from typing import Optional, List, Dict, Any, Union
from uuid import UUID
import re

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories import UserRepository, RoleRepository, WorkspaceRepository
from core_platform.utils.logging import get_logger
from api_gateway.utils.error_responses import APIErrorResponse, RBACErrorResponse

logger = get_logger(__name__)


class RBACValidation:
    """Centralized validation utilities for RBAC operations."""
    
    # Valid scopes for role assignments
    VALID_SCOPES = ["account", "workspace", "resource"]
    
    # Permission key pattern: resource.action (with optional wildcards)
    PERMISSION_KEY_PATTERN = re.compile(r'^[a-z0-9_*]+(\.[a-z0-9_*]+)*$')
    
    @classmethod
    def validate_uuid_format(cls, value: str, field_name: str) -> UUID:
        """
        Validate UUID format and convert to UUID object.
        
        Args:
            value: String value to validate
            field_name: Name of the field for error messages
            
        Returns:
            UUID object
            
        Raises:
            HTTPException: If UUID format is invalid
        """
        try:
            return UUID(value)
        except (ValueError, TypeError):
            raise APIErrorResponse.invalid_uuid_error(field_name, str(value))
    
    @classmethod
    def validate_scope_requirements(
        cls,
        scope: str,
        workspace_id: Optional[UUID] = None,
        resource_type: Optional[str] = None,
        resource_id: Optional[UUID] = None
    ) -> None:
        """
        Validate scope and its requirements.
        
        Args:
            scope: Role assignment scope
            workspace_id: Workspace ID (required for workspace scope)
            resource_type: Resource type (required for resource scope)
            resource_id: Resource ID (required for resource scope)
            
        Raises:
            HTTPException: If scope validation fails
        """
        # Validate scope value
        if scope not in cls.VALID_SCOPES:
            raise RBACErrorResponse.invalid_scope(scope, cls.VALID_SCOPES)
        
        # Validate workspace scope requirements
        if scope == "workspace":
            if not workspace_id:
                raise APIErrorResponse.validation_error(
                    message="Workspace ID is required for workspace scope",
                    field="workspace_id",
                    details={
                        "scope": scope,
                        "required_fields": ["workspace_id"]
                    }
                )
        
        # Validate resource scope requirements
        elif scope == "resource":
            missing_fields = []
            if not resource_type:
                missing_fields.append("resource_type")
            if not resource_id:
                missing_fields.append("resource_id")
            
            if missing_fields:
                raise APIErrorResponse.validation_error(
                    message=f"Resource scope requires: {', '.join(missing_fields)}",
                    details={
                        "scope": scope,
                        "required_fields": ["resource_type", "resource_id"],
                        "missing_fields": missing_fields
                    }
                )
    
    @classmethod
    def validate_permission_key_format(cls, permission_key: str) -> None:
        """
        Validate permission key format.
        
        Args:
            permission_key: Permission key to validate
            
        Raises:
            HTTPException: If permission key format is invalid
        """
        if not permission_key or not isinstance(permission_key, str):
            raise APIErrorResponse.validation_error(
                message="Permission key must be a non-empty string",
                field="permission_key",
                details={"provided_value": permission_key}
            )
        
        # Check basic format
        if not cls.PERMISSION_KEY_PATTERN.match(permission_key.lower()):
            raise APIErrorResponse.validation_error(
                message="Invalid permission key format",
                field="permission_key",
                details={
                    "provided_value": permission_key,
                    "expected_format": "resource.action (e.g., 'proposal.approve')",
                    "pattern": "^[a-z0-9_*]+(\\.[a-z0-9_*]+)*$"
                },
                suggestions=[
                    "Use lowercase letters, numbers, and underscores only",
                    "Separate resource and action with a dot (.)",
                    "Example: 'proposal.approve', 'user.create', 'admin.*'"
                ]
            )
        
        # Check structure (at least resource.action, except for wildcards)
        if '.' not in permission_key and permission_key != '*':
            raise APIErrorResponse.validation_error(
                message="Permission key should contain at least one dot",
                field="permission_key",
                details={
                    "provided_value": permission_key,
                    "expected_format": "resource.action"
                },
                suggestions=[
                    "Use format: resource.action (e.g., 'user.read')",
                    "Use '*' for global wildcard"
                ]
            )
    
    @classmethod
    async def validate_user_exists(cls, session: AsyncSession, user_id: UUID) -> Dict[str, Any]:
        """
        Validate that user exists and return user info.
        
        Args:
            session: Database session
            user_id: User ID to validate
            
        Returns:
            User information dictionary
            
        Raises:
            HTTPException: If user not found
        """
        user_repo = UserRepository(session)
        user = await user_repo.get_by_id(user_id)
        
        if not user:
            raise APIErrorResponse.not_found_error(
                resource="User",
                resource_id=str(user_id),
                suggestions=[
                    "Verify the user ID is correct",
                    "Check if the user exists in the system"
                ]
            )
        
        return {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "is_active": getattr(user, 'is_active', True)
        }
    
    @classmethod
    async def validate_role_exists(cls, session: AsyncSession, role_id: UUID) -> Dict[str, Any]:
        """
        Validate that role exists and return role info.
        
        Args:
            session: Database session
            role_id: Role ID to validate
            
        Returns:
            Role information dictionary
            
        Raises:
            HTTPException: If role not found
        """
        role_repo = RoleRepository(session)
        role = await role_repo.get_by_id(role_id)
        
        if not role:
            raise RBACErrorResponse.role_not_found(str(role_id))
        
        return {
            "id": role.id,
            "name": role.name,
            "slug": role.slug,
            "description": role.description,
            "is_active": getattr(role, 'is_active', True)
        }
    
    @classmethod
    async def validate_workspace_exists(
        cls,
        session: AsyncSession,
        workspace_id: UUID,
        account_id: UUID
    ) -> Dict[str, Any]:
        """
        Validate that workspace exists within the account.
        
        Args:
            session: Database session
            workspace_id: Workspace ID to validate
            account_id: Account ID for context
            
        Returns:
            Workspace information dictionary
            
        Raises:
            HTTPException: If workspace not found or not in account
        """
        workspace_repo = WorkspaceRepository(session)
        workspace = await workspace_repo.get_by_id(workspace_id)
        
        if not workspace:
            raise APIErrorResponse.not_found_error(
                resource="Workspace",
                resource_id=str(workspace_id),
                suggestions=[
                    "Verify the workspace ID is correct",
                    "Check if the workspace exists in your account"
                ]
            )
        
        # Validate workspace belongs to account
        if workspace.account_id != account_id:
            raise APIErrorResponse.permission_denied_error(
                permission="workspace.access",
                context=f"workspace {workspace_id} in account {account_id}"
            )
        
        return {
            "id": workspace.id,
            "name": workspace.name,
            "slug": workspace.slug,
            "account_id": workspace.account_id
        }
    
    @classmethod
    def validate_pagination_params(
        cls,
        page: int,
        page_size: int,
        max_page_size: int = 100
    ) -> Dict[str, int]:
        """
        Validate pagination parameters.
        
        Args:
            page: Page number
            page_size: Items per page
            max_page_size: Maximum allowed page size
            
        Returns:
            Validated pagination parameters
            
        Raises:
            HTTPException: If pagination parameters are invalid
        """
        if page < 1:
            raise APIErrorResponse.validation_error(
                message="Page number must be >= 1",
                field="page",
                details={"provided_value": page, "minimum": 1}
            )
        
        if page_size < 1:
            raise APIErrorResponse.validation_error(
                message="Page size must be >= 1",
                field="page_size",
                details={"provided_value": page_size, "minimum": 1}
            )
        
        if page_size > max_page_size:
            raise APIErrorResponse.validation_error(
                message=f"Page size cannot exceed {max_page_size}",
                field="page_size",
                details={
                    "provided_value": page_size,
                    "maximum": max_page_size
                }
            )
        
        return {
            "page": page,
            "page_size": page_size,
            "offset": (page - 1) * page_size
        }
    
    @classmethod
    def validate_search_params(cls, search: Optional[str]) -> Optional[str]:
        """
        Validate and sanitize search parameters.
        
        Args:
            search: Search query string
            
        Returns:
            Sanitized search string or None
            
        Raises:
            HTTPException: If search parameters are invalid
        """
        if search is None:
            return None
        
        # Basic sanitization
        search = search.strip()
        
        if not search:
            return None
        
        # Length validation
        if len(search) < 2:
            raise APIErrorResponse.validation_error(
                message="Search query must be at least 2 characters",
                field="search",
                details={
                    "provided_length": len(search),
                    "minimum_length": 2
                }
            )
        
        if len(search) > 100:
            raise APIErrorResponse.validation_error(
                message="Search query cannot exceed 100 characters",
                field="search",
                details={
                    "provided_length": len(search),
                    "maximum_length": 100
                }
            )
        
        return search


class PermissionValidation:
    """Specialized validation for permission-related operations."""
    
    @classmethod
    def validate_permission_batch(cls, permissions: List[str]) -> List[str]:
        """
        Validate a batch of permission keys.
        
        Args:
            permissions: List of permission keys to validate
            
        Returns:
            List of validated permission keys
            
        Raises:
            HTTPException: If any permission key is invalid
        """
        if not permissions or not isinstance(permissions, list):
            raise APIErrorResponse.validation_error(
                message="Permissions must be a non-empty list",
                field="permissions",
                details={"provided_type": type(permissions).__name__}
            )
        
        if len(permissions) > 50:  # Reasonable limit for batch operations
            raise APIErrorResponse.validation_error(
                message="Cannot check more than 50 permissions at once",
                field="permissions",
                details={
                    "provided_count": len(permissions),
                    "maximum_count": 50
                }
            )
        
        validated_permissions = []
        for i, permission in enumerate(permissions):
            try:
                RBACValidation.validate_permission_key_format(permission)
                validated_permissions.append(permission)
            except HTTPException as e:
                # Add context about which permission in the batch failed
                error_detail = e.detail
                error_detail["batch_index"] = i
                error_detail["batch_size"] = len(permissions)
                raise HTTPException(status_code=e.status_code, detail=error_detail)
        
        return validated_permissions