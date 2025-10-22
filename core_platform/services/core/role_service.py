"""
Role Service - Handles all role and permission management

Following the layered architecture:
- Router calls Service
- Service handles business logic
- Service calls Repository
- Service manages its own database sessions
"""

import logging
from typing import List, Optional, Tuple, Dict, Any
from uuid import UUID
from datetime import datetime

from sqlalchemy import select, and_, or_, delete, func
from sqlalchemy.orm import selectinload

from core_platform.db.async_session import AsyncSessionLocal as async_session
from core_platform.utils.database import DatabaseContext
from core_platform.utils.logging import get_logger
from core_platform.services.audit import audit_event
from core_platform.services.audit.event_store_service import EventStoreService
from core_platform.entities.core.rbac import Role, UserRole, Permission, RolePermission
from core_platform.repositories.core.role import RoleRepository
from core_platform.repositories.core.user_role import UserRoleRepository
from core_platform.repositories.core.permission import PermissionRepository
from core_platform.utils.permission_catalog import is_valid_permission, get_permission_metadata
from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.exceptions import (
    ResourceNotFoundException,
    DuplicateResourceException,
    ValidationException
)
from core_platform.services.error_codes import (
    ErrorCode,
    get_error_metadata,
    get_error_message,
    determine_severity
)

logger = get_logger(__name__)


class RoleService(BaseService):
    """Service for managing roles and permissions with clean architecture patterns."""

    def __init__(self, session=None, current_user_id=None, request_id=None, session_id=None):
        """Initialize service with optional context."""
        super().__init__(session, current_user_id, request_id, session_id)

    def get_service_name(self) -> str:
        """Return service name for logging and identification."""
        return "RoleService"

    # ========================================================================
    # Clean Architecture Methods with ServiceResult
    # ========================================================================

    @audit_event(
        event_type="role.created",
        entity_type="role",
        extract_entity_id=lambda result: UUID(result.data["id"]) if result.data.get("id") else None,
        extract_payload=lambda args, kwargs, result: result.data,
        extract_account_id=lambda args, kwargs: UUID(kwargs.get("data", {}).get("account_id")) if kwargs.get("data", {}).get("account_id") else None,
        extract_actor_id=lambda args, kwargs: UUID(kwargs.get("data", {}).get("created_by")) if kwargs.get("data", {}).get("created_by") else None
    )
    async def create(self, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """
        Create a new role using clean architecture patterns.

        Args:
            data: Validated input data from router/contract

        Returns:
            ServiceResult with created role data
        """
        logger.info(
            "Creating role",
            extra={
                'role_name': data.get('name'),
                'account_id': data.get('account_id'),
                'operation': 'create_role'
            }
        )

        try:
            # Validate required fields
            if not data.get('name'):
                raise ValidationException("Role name is required")
            if not data.get('account_id'):
                raise ValidationException("Account ID is required")

            role = await self.create_role(
                name=data['name'],
                account_id=data['account_id'],
                description=data.get('description'),
                permissions=data.get('permissions', []),
                created_by=data.get('created_by') or self.current_user_id
            )

            role_data = {
                "id": str(role.id),
                "name": role.name,
                "slug": role.slug,
                "description": role.description,
                "account_id": str(role.account_id),
                "is_system_role": role.is_system,
                "created_at": role.created_at.isoformat() if role.created_at else None
            }

            return ServiceResult.success_result(
                message="Role created successfully",
                data={"role": role_data},
                metadata={"role_id": str(role.id)}
            )

        except ValidationException as e:
            error_metadata = get_error_metadata(
                ErrorCode.VALIDATION_ERROR,
                context={'role_name': data.get('name')},
                details=str(e)
            )
            logger.warning(
                f"Validation error creating role",
                extra=error_metadata
            )
            return ServiceResult.error_result(
                message=get_error_message(ErrorCode.VALIDATION_ERROR),
                errors=[ErrorCode.VALIDATION_ERROR.value],
                metadata=error_metadata
            )

        except DuplicateResourceException as e:
            error_metadata = get_error_metadata(
                ErrorCode.ROLE_ALREADY_EXISTS,
                context={
                    'role_name': data.get('name'),
                    'account_id': str(data.get('account_id'))
                },
                details=str(e)
            )
            logger.warning(
                f"Duplicate role error",
                extra=error_metadata
            )
            return ServiceResult.error_result(
                message=get_error_message(ErrorCode.ROLE_ALREADY_EXISTS),
                errors=[ErrorCode.ROLE_ALREADY_EXISTS.value],
                metadata=error_metadata
            )

        except Exception as e:
            error_metadata = get_error_metadata(
                ErrorCode.SYSTEM_ERROR,
                context={
                    'operation': 'create_role',
                    'exception_type': type(e).__name__
                },
                details=str(e)
            )
            logger.error(
                f"Unexpected error creating role",
                exc_info=True,
                extra=error_metadata
            )
            return ServiceResult.error_result(
                message=get_error_message(ErrorCode.SYSTEM_ERROR),
                errors=[ErrorCode.SYSTEM_ERROR.value],
                metadata=error_metadata
            )

    async def get_by_id(self, role_id: UUID) -> ServiceResult[Dict[str, Any]]:
        """
        Get role by ID using clean architecture patterns.

        Args:
            role_id: Role UUID

        Returns:
            ServiceResult with role data
        """
        logger.info(
            f"Retrieving role: {role_id}",
            extra={
                'role_id': str(role_id),
                'operation': 'get_role_by_id'
            }
        )

        try:
            role = await self.get_role(role_id)

            if not role:
                error_metadata = get_error_metadata(
                    ErrorCode.ROLE_NOT_FOUND,
                    context={'role_id': str(role_id)}
                )
                return ServiceResult.error_result(
                    message=get_error_message(ErrorCode.ROLE_NOT_FOUND),
                    errors=[ErrorCode.ROLE_NOT_FOUND.value],
                    metadata=error_metadata
                )

            role_data = {
                "id": str(role.id),
                "name": role.name,
                "slug": role.slug,
                "description": role.description,
                "account_id": str(role.account_id) if role.account_id else None,
                "is_system_role": role.is_system,
                "permissions": [rp.permission.key for rp in (role.role_permissions or []) if rp.permission],
                "created_at": role.created_at.isoformat() if role.created_at else None,
                "updated_at": role.updated_at.isoformat() if role.updated_at else None
            }

            return ServiceResult.success_result(
                message="Role retrieved successfully",
                data={"role": role_data},
                metadata={"role_id": str(role_id)}
            )

        except Exception as e:
            error_metadata = get_error_metadata(
                ErrorCode.SYSTEM_ERROR,
                context={
                    'operation': 'get_role_by_id',
                    'role_id': str(role_id),
                    'exception_type': type(e).__name__
                },
                details=str(e)
            )
            logger.error(
                f"Error retrieving role",
                exc_info=True,
                extra=error_metadata
            )
            return ServiceResult.error_result(
                message=get_error_message(ErrorCode.SYSTEM_ERROR),
                errors=[ErrorCode.SYSTEM_ERROR.value],
                metadata=error_metadata
            )

    async def list(self, filters: Optional[Dict[str, Any]] = None) -> ServiceResult[Dict[str, Any]]:
        """
        List roles using clean architecture patterns.

        Args:
            filters: Optional filters (account_id, include_system)

        Returns:
            ServiceResult with list of roles
        """
        logger.info(
            "Listing roles",
            extra={
                'filters': filters,
                'operation': 'list_roles'
            }
        )

        try:
            filters = filters or {}
            roles = await self.list_roles(
                account_id=filters.get('account_id'),
                include_system=filters.get('include_system', True)
            )

            roles_data = []
            for role in roles:
                roles_data.append({
                    "id": str(role.id),
                    "name": role.name,
                    "slug": role.slug,
                    "description": role.description,
                    "account_id": str(role.account_id) if role.account_id else None,
                    "is_system_role": role.is_system,
                    "created_at": role.created_at.isoformat() if role.created_at else None
                })

            return ServiceResult.success_result(
                message="Roles retrieved successfully",
                data={
                    "roles": roles_data,
                    "total": len(roles_data)
                },
                metadata={
                    "filters_applied": list(filters.keys())
                }
            )

        except Exception as e:
            logger.error(f"Error listing roles: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to list roles",
                errors=["SYSTEM_ERROR"],
                metadata={"error_type": type(e).__name__}
            )

    @audit_event(
        event_type="user.role_assigned",
        entity_type="user_role",
        extract_entity_id=lambda result: UUID(result.data.get("id")) if result.data.get("id") else None,
        extract_payload=lambda args, kwargs, result: result.data,
        extract_account_id=lambda args, kwargs: UUID(kwargs.get("data", {}).get("account_id")) if kwargs.get("data", {}).get("account_id") else None,
        extract_actor_id=lambda args, kwargs: UUID(kwargs.get("data", {}).get("assigned_by")) if kwargs.get("data", {}).get("assigned_by") else None
    )
    async def assign_to_user(self, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """
        Assign role to user using clean architecture patterns.

        Args:
            data: Assignment data (user_id, role_id, scope, workspace_id)

        Returns:
            ServiceResult with assignment data
        """
        logger.info(
            "Assigning role to user",
            extra={
                'user_id': data.get('user_id'),
                'role_id': data.get('role_id'),
                'operation': 'assign_role_to_user'
            }
        )

        try:
            # Validate required fields
            if not data.get('user_id'):
                raise ValidationException("User ID is required")
            if not data.get('role_id'):
                raise ValidationException("Role ID is required")

            user_role = await self.assign_role_to_user(
                user_id=data['user_id'],
                role_id=data['role_id'],
                account_id=data['account_id'],  # Account-level only
                assigned_by=data.get('assigned_by') or self.current_user_id
            )

            assignment_data = {
                "id": str(user_role.id),
                "user_id": str(user_role.user_id),
                "role_id": str(user_role.role_id),
                "account_id": str(user_role.account_id),  # Account-level only
                "assigned_at": user_role.assigned_at.isoformat() if user_role.assigned_at else None
            }

            return ServiceResult.success_result(
                message="Role assigned to user successfully",
                data={"assignment": assignment_data},
                metadata={"user_id": str(data['user_id']), "role_id": str(data['role_id'])}
            )

        except ValidationException as e:
            logger.warning(f"Validation error: {e}")
            return ServiceResult.error_result(
                message="Invalid input data",
                errors=[str(e)],
                metadata={"validation_error": True}
            )

        except DuplicateResourceException as e:
            logger.warning(f"Role already assigned: {e}")
            return ServiceResult.warning_result(
                message="Role is already assigned to user",
                warnings=["ROLE_ALREADY_ASSIGNED"],
                metadata={"duplicate_assignment": True}
            )

        except Exception as e:
            logger.error(f"Error assigning role: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to assign role",
                errors=["SYSTEM_ERROR"],
                metadata={"error_type": type(e).__name__}
            )

    async def check_permission(self, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """
        Check user permission using clean architecture patterns.

        Args:
            data: Permission check data (user_id, permission_key, resource_type, resource_id)

        Returns:
            ServiceResult with permission check result
        """
        logger.info(
            "Checking user permission",
            extra={
                'user_id': data.get('user_id'),
                'permission_key': data.get('permission_key'),
                'operation': 'check_user_permission'
            }
        )

        try:
            if not data.get('user_id'):
                raise ValidationException("User ID is required")
            if not data.get('permission_key'):
                raise ValidationException("Permission key is required")

            has_permission, role_names, message = await self.check_user_permission(
                user_id=data['user_id'],
                permission_key=data['permission_key'],
                resource_type=data.get('resource_type'),
                resource_id=data.get('resource_id')
            )

            permission_data = {
                "has_permission": has_permission,
                "role_names": role_names,
                "message": message,
                "permission_key": data['permission_key'],
                "user_id": str(data['user_id'])
            }

            if has_permission:
                return ServiceResult.success_result(
                    message="Permission granted",
                    data=permission_data,
                    metadata={"permission_granted": True}
                )
            else:
                return ServiceResult.warning_result(
                    message="Permission denied",
                    data=permission_data,
                    warnings=["PERMISSION_DENIED"],
                    metadata={"permission_denied": True}
                )

        except ValidationException as e:
            logger.warning(f"Validation error: {e}")
            return ServiceResult.error_result(
                message="Invalid input data",
                errors=[str(e)],
                metadata={"validation_error": True}
            )

        except Exception as e:
            logger.error(f"Error checking permission: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to check permission",
                errors=["SYSTEM_ERROR"],
                metadata={"error_type": type(e).__name__}
            )

    async def get_user_roles_data(self, user_id: UUID) -> ServiceResult[Dict[str, Any]]:
        """
        Get user roles using clean architecture patterns.

        Args:
            user_id: User UUID

        Returns:
            ServiceResult with user roles data
        """
        logger.info(
            f"Getting user roles: {user_id}",
            extra={
                'user_id': str(user_id),
                'operation': 'get_user_roles'
            }
        )

        try:
            roles = await self.get_user_roles(user_id)

            roles_data = []
            for role in roles:
                roles_data.append({
                    "id": str(role.id),
                    "name": role.name,
                    "slug": role.slug,
                    "description": role.description,
                    "is_system_role": role.is_system,
                    "permissions": [rp.permission.key for rp in (role.role_permissions or []) if rp.permission]
                })

            return ServiceResult.success_result(
                message="User roles retrieved successfully",
                data={
                    "roles": roles_data,
                    "total": len(roles_data)
                },
                metadata={"user_id": str(user_id)}
            )

        except Exception as e:
            logger.error(f"Error getting user roles: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get user roles",
                errors=["SYSTEM_ERROR"],
                metadata={"user_id": str(user_id), "error_type": type(e).__name__}
            )

    # ========================================================================
    # Original Methods (kept for backward compatibility)
    @audit_event(
        event_type="role.updated",
        entity_type="role",
        extract_entity_id=lambda result: UUID(result.data["id"]) if result.data.get("id") else None,
        extract_payload=lambda args, kwargs, result: result.data,
        extract_actor_id=lambda args, kwargs: UUID(kwargs.get("data", {}).get("updated_by")) if kwargs.get("data", {}).get("updated_by") else None
    )
    async def update(self, role_id: UUID, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """
        Update an existing role using clean architecture patterns.

        Args:
            role_id: Role ID to update
            data: Validated update data

        Returns:
            ServiceResult with updated role data
        """
        logger.info(
            f"Updating role: {role_id} with data: {data}",
            extra={
                'role_id': str(role_id),
                'operation': 'update_role',
                'has_session': self.session is not None
            }
        )

        try:
            # Use the session provided by the router
            session = self.session

            # Query role directly
            logger.info(f"Looking up role {role_id}")
            stmt = select(Role).where(Role.id == role_id)
            result = await session.execute(stmt)
            role = result.scalar_one_or_none()

            if not role:
                logger.error(f"Role {role_id} not found in database")
                raise ResourceNotFoundException(f"Role {role_id} not found")

            # Don't allow updating system roles
            if role.is_system:
                error_metadata = get_error_metadata(
                    ErrorCode.SYSTEM_ROLE_IMMUTABLE,
                    context={'role_id': str(role_id), 'role_name': role.name}
                )
                logger.warning(
                    f"Attempt to modify system role",
                    extra=error_metadata
                )
                return ServiceResult.error_result(
                    message=get_error_message(ErrorCode.SYSTEM_ROLE_IMMUTABLE),
                    errors=[ErrorCode.SYSTEM_ROLE_IMMUTABLE.value],
                    metadata=error_metadata
                )

            # Update allowed fields
            if 'name' in data:
                role.name = data['name']
            if 'description' in data:
                role.description = data['description']
            if 'updated_by' in data:
                role.updated_by = data['updated_by']

            # Update permissions if provided
            if 'permissions' in data:
                # Delete existing permissions
                await session.execute(
                    delete(RolePermission).where(RolePermission.role_id == role.id)
                )

                # Add new permissions (with auto-create from catalog)
                if data['permissions']:
                    permission_repo = PermissionRepository(session)

                    for perm_key in data['permissions']:
                        # Validate against catalog
                        if not is_valid_permission(perm_key):
                            logger.warning(f"Invalid permission key (not in catalog): {perm_key}")
                            raise ValidationException(f"Invalid permission: {perm_key}. Permission not found in catalog.")

                        # Find or create permission
                        existing_perm = await permission_repo.get_by_key(perm_key, role.account_id)

                        if existing_perm:
                            permission_entity = existing_perm
                            logger.debug(f"Found existing permission: {perm_key}")
                        else:
                            # Auto-create from catalog
                            perm_metadata = get_permission_metadata(perm_key)
                            logger.info(f"Auto-creating permission from catalog: {perm_key}")

                            permission_entity = await permission_repo.create(
                                key=perm_key,
                                description=perm_metadata.get('description', perm_key),
                                account_id=role.account_id,
                                created_by=data.get('updated_by')
                            )

                        # Create new role-permission mapping
                        role_permission = RolePermission(
                            role_id=role.id,
                            permission_id=permission_entity.id
                        )
                        session.add(role_permission)

            await session.commit()

            # Reload with eager loading to avoid lazy load issues
            query = select(Role).options(
                selectinload(Role.role_permissions).selectinload(RolePermission.permission)
            ).where(Role.id == role.id)
            result = await session.execute(query)
            role = result.scalar_one()

            role_data = {
                "id": str(role.id),
                "name": role.name,
                "slug": role.slug,
                "description": role.description,
                "account_id": str(role.account_id) if role.account_id else None,
                "is_system_role": role.is_system,
                "permissions": [rp.permission.key for rp in (role.role_permissions or []) if rp.permission],
                "updated_at": role.updated_at.isoformat() if role.updated_at else None
            }

            return ServiceResult.success_result(
                message="Role updated successfully",
                data={"role": role_data},
                metadata={"role_id": str(role_id)}
            )

        except ResourceNotFoundException as e:
            return ServiceResult.error_result(
                message=str(e),
                errors=["ROLE_NOT_FOUND"],
                metadata={"role_id": str(role_id)}
            )
        except Exception as e:
            logger.error(f"Error updating role: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to update role",
                errors=["SYSTEM_ERROR"],
                metadata={"role_id": str(role_id)}
            )

    @audit_event(
        event_type="role.deleted",
        entity_type="role",
        extract_entity_id=lambda result: UUID(result.data.get("role_id")) if result.data.get("role_id") else None,
        extract_payload=lambda args, kwargs, result: result.data
    )
    async def delete(self, role_id: UUID) -> ServiceResult[Dict[str, Any]]:
        """
        Delete a role (soft delete) using clean architecture patterns.

        Args:
            role_id: Role ID to delete

        Returns:
            ServiceResult with deletion status
        """
        logger.info(
            f"Deleting role: {role_id}",
            extra={
                'role_id': str(role_id),
                'operation': 'delete_role'
            }
        )

        try:
            # Use the session provided by the router
            session = self.session
            role_repo = RoleRepository(session)
            role = await role_repo.get_by_id(role_id)

            if not role:
                raise ResourceNotFoundException(f"Role {role_id} not found")

            # Don't allow deleting system roles
            if role.is_system:
                error_metadata = get_error_metadata(
                    ErrorCode.SYSTEM_ROLE_IMMUTABLE,
                    context={'role_id': str(role_id), 'role_name': role.name}
                )
                logger.warning(
                    f"Attempt to delete system role",
                    extra=error_metadata
                )
                return ServiceResult.error_result(
                    message=get_error_message(ErrorCode.SYSTEM_ROLE_IMMUTABLE),
                    errors=[ErrorCode.SYSTEM_ROLE_IMMUTABLE.value],
                    metadata=error_metadata
                )

            # Check if role is assigned to any users using the helper method
            user_counts = await self.get_role_user_counts([role_id], session)
            assigned_users_count = user_counts.get(role_id, 0)

            if assigned_users_count > 0:
                return ServiceResult.error_result(
                    message="Cannot delete role that is assigned to users",
                    errors=["ROLE_IN_USE"],
                    metadata={
                        "role_id": str(role_id),
                        "assigned_users_count": assigned_users_count
                    }
                )

            # Soft delete
            role.deleted_at = datetime.utcnow()
            await session.commit()

            return ServiceResult.success_result(
                message="Role deleted successfully",
                data={"deleted": True},
                metadata={"role_id": str(role_id)}
            )

        except ResourceNotFoundException as e:
            return ServiceResult.error_result(
                message=str(e),
                errors=["ROLE_NOT_FOUND"],
                metadata={"role_id": str(role_id)}
            )
        except Exception as e:
            logger.error(f"Error deleting role: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to delete role",
                errors=["SYSTEM_ERROR"],
                metadata={"role_id": str(role_id)}
            )

    @audit_event(
        event_type="role.cloned",
        entity_type="role",
        extract_entity_id=lambda result: result.metadata.get("role_id") if result.metadata else None,
        extract_payload=lambda args, kwargs, result: {
            "role_id": result.metadata.get("role_id") if result.metadata else None,
            "source_role_id": result.metadata.get("source_role_id") if result.metadata else None,
            "role_name": result.data.get("role", {}).get("name") if result.data else None,
            "source_role_name": result.data.get("role", {}).get("cloned_from", {}).get("name") if result.data else None,
            "permissions_count": len(result.data.get("role", {}).get("permissions", [])) if result.data else 0
        },
        extract_account_id=lambda args, kwargs: kwargs.get("data", {}).get("account_id"),
        extract_actor_id=lambda args, kwargs: kwargs.get("data", {}).get("created_by")
    )
    async def clone(self, role_id: UUID, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """
        Clone an existing role with a new name.

        Args:
            role_id: Role ID to clone from
            data: New role data (must include name and account_id)

        Returns:
            ServiceResult with cloned role data
        """
        logger.info(
            f"Cloning role: {role_id}",
            extra={
                'role_id': str(role_id),
                'new_name': data.get('name'),
                'operation': 'clone_role'
            }
        )

        try:
            # Validate required fields
            if not data.get('name'):
                raise ValidationException("New role name is required")
            if not data.get('account_id'):
                raise ValidationException("Account ID is required")

            async with DatabaseContext(self.session or async_session, "clone_role") as ctx:
                role_repo = RoleRepository(ctx.session)
                source_role = await role_repo.get_by_id(role_id)

                if not source_role:
                    raise ResourceNotFoundException(f"Source role {role_id} not found")

                # Create new role with same permissions
                new_role = await self.create_role(
                    name=data['name'],
                    account_id=data['account_id'],
                    description=data.get('description', f"Cloned from {source_role.name}"),
                    permissions=[p.key for p in source_role.permissions],
                    created_by=data.get('created_by') or self.current_user_id
                )

                role_data = {
                    "id": str(new_role.id),
                    "name": new_role.name,
                    "slug": new_role.slug,
                    "description": new_role.description,
                    "account_id": str(new_role.account_id),
                    "is_system_role": new_role.is_system,
                    "permissions": [p.key for p in new_role.permissions],
                    "created_at": new_role.created_at.isoformat() if new_role.created_at else None,
                    "cloned_from": {
                        "id": str(source_role.id),
                        "name": source_role.name
                    }
                }

                return ServiceResult.success_result(
                    message=f"Role cloned successfully from {source_role.name}",
                    data={"role": role_data},
                    metadata={
                        "role_id": str(new_role.id),
                        "source_role_id": str(role_id)
                    }
                )

        except (ResourceNotFoundException, ValidationException, DuplicateResourceException) as e:
            return ServiceResult.error_result(
                message=str(e),
                errors=["VALIDATION_ERROR"],
                metadata={"source_role_id": str(role_id)}
            )
        except Exception as e:
            logger.error(f"Error cloning role: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to clone role",
                errors=["SYSTEM_ERROR"],
                metadata={"source_role_id": str(role_id)}
            )

    # ========================================================================

    # ==================== Helper Methods ====================

    async def get_role_user_counts(self, role_ids: List[UUID], session=None) -> Dict[UUID, int]:
        """
        Get user counts for multiple roles efficiently in a single query.

        Args:
            role_ids: List of role IDs to count users for
            session: Optional database session

        Returns:
            Dictionary mapping role_id to user count
        """
        try:
            if not role_ids:
                return {}

            # Use provided session or self.session
            db_session = session or self.session

            # Count users per role efficiently
            query = select(
                UserRole.role_id,
                func.count(UserRole.user_id).label('user_count')
            ).where(
                UserRole.role_id.in_(role_ids),
                UserRole.deleted_at.is_(None)
            ).group_by(UserRole.role_id)

            result = await db_session.execute(query)

            # Convert to dictionary
            user_counts = {}
            for row in result:
                user_counts[row.role_id] = row.user_count

            # Ensure all role_ids have a count (default to 0)
            for role_id in role_ids:
                if role_id not in user_counts:
                    user_counts[role_id] = 0

            return user_counts

        except Exception as e:
            logger.error(f"Error counting users for roles: {e}")
            # Return empty counts on error
            return {role_id: 0 for role_id in role_ids}

    # ==================== Original Role Management ====================

    async def list_roles(
        self,
        account_id: Optional[UUID] = None,
        include_system: bool = True,
        include_user_counts: bool = True
    ) -> List[Role]:
        """List all roles for an account

        Args:
            account_id: Optional account ID for filtering
            include_system: Whether to include system roles
            include_user_counts: Whether to fetch and attach user counts to each role

        Returns:
            List of Role entities (optionally with user_count attribute)
        """
        try:
            async with DatabaseContext(async_session, "list_roles") as ctx:
                query = select(Role).options(
                    selectinload(Role.role_permissions).selectinload(RolePermission.permission)
                )

                if account_id:
                    # Always filter by account_id for tenant isolation
                    query = query.where(Role.account_id == account_id)

                if not include_system:
                    # Exclude system roles if requested
                    query = query.where(Role.is_system == False)

                query = query.where(Role.deleted_at.is_(None))
                result = await ctx.session.execute(query)
                roles = result.scalars().all()

                # Optionally add user counts
                if include_user_counts and roles:
                    role_ids = [role.id for role in roles]
                    user_counts = await self.get_role_user_counts(role_ids, ctx.session)

                    # Attach user_count to each role entity
                    for role in roles:
                        # Add as a dynamic attribute (not persisted to DB)
                        role.user_count = user_counts.get(role.id, 0)

                return roles

        except Exception as e:
            logger.error(f"Error listing roles: {e}")
            raise

    async def get_role(self, role_id: UUID) -> Optional[Role]:
        """Get a specific role by ID"""
        try:
            async with DatabaseContext(async_session, "get_role") as ctx:
                query = select(Role).options(
                    selectinload(Role.role_permissions).selectinload(RolePermission.permission)
                ).where(Role.id == role_id)
                result = await ctx.session.execute(query)
                return result.scalar_one_or_none()
        except Exception as e:
            logger.error(f"Error getting role {role_id}: {e}")
            raise

    async def create_role(
        self,
        name: str,
        account_id: UUID,
        description: Optional[str] = None,
        permissions: List[str] = None,
        created_by: Optional[UUID] = None
    ) -> Role:
        """Create a new role with permissions"""
        try:
            async with DatabaseContext(async_session, "create_role") as ctx:
                # Check if role name already exists for this account/workspace
                existing_query = select(Role).where(
                    and_(
                        Role.name == name,
                        Role.account_id == account_id,
                        Role.deleted_at.is_(None)
                    )
                )

                # All roles are account-level (no workspace filtering needed)

                existing = await ctx.session.execute(existing_query)
                if existing.scalar_one_or_none():
                    raise DuplicateResourceException(f"Role '{name}' already exists")

                # Generate slug from name - remove special characters
                slug = name.lower().replace(' ', '_').replace('(', '').replace(')', '')

                # Check if slug already exists - if it does, throw error
                slug_check_query = select(Role).where(
                    and_(
                        Role.slug == slug,
                        Role.account_id == account_id,
                        Role.deleted_at.is_(None)
                    )
                )

                # All roles are account-level (no workspace filtering needed)

                slug_check = await ctx.session.execute(slug_check_query)
                if slug_check.scalar_one_or_none():
                    raise Exception("A role with a similar name already exists. Please choose a different name.")

                # Create the role
                role = Role(
                    name=name,
                    slug=slug,
                    description=description,
                    account_id=account_id,
                    created_by=created_by,
                    updated_by=created_by
                )

                ctx.session.add(role)

                # Add permissions if provided
                if permissions:
                    logger.info(f"Adding {len(permissions)} permissions to role: {permissions}")

                    permission_repo = PermissionRepository(ctx.session)

                    for perm_key in permissions:
                        # Validate against catalog
                        if not is_valid_permission(perm_key):
                            logger.warning(f"Invalid permission key (not in catalog): {perm_key}")
                            raise ValidationException(f"Invalid permission: {perm_key}. Permission not found in catalog.")

                        # Try to find existing permission
                        existing_perm = await permission_repo.get_by_key(perm_key, account_id)

                        if existing_perm:
                            # Permission exists, link it
                            permission_entity = existing_perm
                            logger.debug(f"Found existing permission: {perm_key}")
                        else:
                            # Permission doesn't exist, auto-create from catalog
                            perm_metadata = get_permission_metadata(perm_key)
                            logger.info(f"Auto-creating permission from catalog: {perm_key}")

                            permission_entity = await permission_repo.create(
                                key=perm_key,
                                description=perm_metadata.get('description', perm_key),
                                account_id=account_id,
                                created_by=created_by
                            )
                            logger.info(f"Created permission entity: {perm_key}")

                        # Create role-permission mapping
                        role_permission = RolePermission(
                            role_id=role.id,
                            permission_id=permission_entity.id
                        )
                        ctx.session.add(role_permission)
                        logger.debug(f"Linked permission {perm_key} to role")

                    logger.info(f"Successfully linked {len(permissions)} permissions to role")

                await ctx.commit()

                # Refresh to get the complete role with permissions
                # Need to reload with eager loading to avoid lazy load issues
                query = select(Role).options(
                    selectinload(Role.role_permissions).selectinload(RolePermission.permission)
                ).where(Role.id == role.id)
                result = await ctx.session.execute(query)
                role = result.scalar_one()

                logger.info(f"Created role: {role.name} ({role.id})")
                return role

        except DuplicateResourceException:
            raise
        except ValidationException:
            raise
        except Exception as e:
            logger.error(f"Error creating role: {e}")
            raise

    # ==================== User-Role Assignment ====================

    async def assign_role_to_user(
        self,
        user_id: UUID,
        role_id: Optional[UUID] = None,
        role_slug: Optional[str] = None,
        account_id: Optional[UUID] = None,
        assigned_by: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """Assign a role to a user (account-level only)"""
        try:
            async with DatabaseContext(async_session, "assign_role") as ctx:
                # Validate required parameters
                if not account_id:
                    return ServiceResult.error_result(
                        message="account_id is required for role assignment",
                        errors=["MISSING_ACCOUNT_ID"]
                    )

                # Get role_id from slug if provided
                if not role_id and role_slug:
                    role_repo = RoleRepository(ctx.session)
                    role = await role_repo.get_by_slug(role_slug, account_id=account_id)
                    if not role:
                        return ServiceResult.error_result(
                            message=f"Role with slug '{role_slug}' not found",
                            errors=["ROLE_NOT_FOUND"]
                        )
                    role_id = role.id
                elif not role_id:
                    return ServiceResult.error_result(
                        message="Either role_id or role_slug must be provided",
                        errors=["MISSING_ROLE_IDENTIFIER"]
                    )

                # Check if assignment already exists (account-level only)
                existing_query = select(UserRole).where(
                    and_(
                        UserRole.user_id == user_id,
                        UserRole.role_id == role_id,
                        UserRole.account_id == account_id
                        # All assignments are account-level (no scope/workspace/resource fields)
                    )
                )

                existing = await ctx.session.execute(existing_query)
                existing_role = existing.scalar_one_or_none()
                if existing_role:
                    return ServiceResult.success_result(
                        message="Role already assigned to user",
                        data={"already_assigned": True}
                    )

                # Create the assignment (account-level)
                user_role = UserRole(
                    user_id=user_id,
                    role_id=role_id,
                    account_id=account_id,
                    assigned_by=assigned_by
                    # All UserRoles are account-level (no scope/workspace/resource fields)
                )

                ctx.session.add(user_role)
                await ctx.commit()

                logger.info(f"Assigned role {role_id} to user {user_id} at account level")

                # Return ServiceResult with role assignment data
                return ServiceResult.success_result(
                    message="Role assigned successfully",
                    data={
                        "user_id": str(user_id),
                        "role_id": str(role_id),
                        "account_id": str(account_id),
                        "assigned_by": str(assigned_by) if assigned_by else None,
                        "assigned_at": user_role.assigned_at.isoformat()
                    }
                )

        except DuplicateResourceException as e:
            return ServiceResult.error_result(
                message="Role assignment already exists",
                errors=["DUPLICATE_ASSIGNMENT"],
                metadata={"error": str(e)}
            )
        except Exception as e:
            logger.error(f"Error assigning role: {e}")
            return ServiceResult.error_result(
                message="Failed to assign role",
                errors=["SYSTEM_ERROR"],
                metadata={"error": str(e)}
            )

    @audit_event(
        event_type="user_role.revoked",
        entity_type="user_role",
        extract_entity_id=lambda result: result.metadata.get("user_role_id") if result.metadata else None,
        extract_payload=lambda args, kwargs, result: {
            "user_role_id": result.metadata.get("user_role_id") if result.metadata else None,
            "user_id": str(kwargs.get("user_id")) if kwargs.get("user_id") else None,
            "role_id": str(kwargs.get("role_id")) if kwargs.get("role_id") else None,
            "role_name": result.metadata.get("role_name") if result.metadata else None
        },
        extract_account_id=lambda args, kwargs: None,  # Will be extracted from user_role
        extract_actor_id=lambda args, kwargs: kwargs.get("user_id")  # User themselves
    )
    async def remove_role_from_user(
        self,
        user_id: UUID,
        role_id: UUID
    ) -> ServiceResult[bool]:
        """Remove a role from a user"""
        try:
            async with DatabaseContext(async_session, "remove_role") as ctx:
                # Get user_role with role info for audit
                result = await ctx.session.execute(
                    select(UserRole, Role).join(
                        Role, UserRole.role_id == Role.id
                    ).where(
                        and_(
                            UserRole.user_id == user_id,
                            UserRole.role_id == role_id
                        )
                    )
                )
                row = result.one_or_none()

                if not row:
                    return ServiceResult.error_result(
                        message="Role assignment not found",
                        errors=["ROLE_ASSIGNMENT_NOT_FOUND"]
                    )

                user_role, role = row

                await ctx.session.delete(user_role)
                await ctx.commit()

                logger.info(f"Removed role {role_id} from user {user_id}")

                return ServiceResult.success_result(
                    message=f"Role {role.name} removed from user successfully",
                    data=True,
                    metadata={
                        "user_role_id": str(user_role.id),
                        "user_id": str(user_id),
                        "role_id": str(role_id),
                        "role_name": role.name,
                        "account_id": str(user_role.account_id) if user_role.account_id else None
                    }
                )

        except Exception as e:
            logger.error(f"Error removing role: {e}")
            return ServiceResult.error_result(
                message="Failed to remove role from user",
                errors=[str(e)]
            )

    async def get_user_roles(self, user_id: UUID) -> List[Role]:
        """Get all roles for a user"""
        try:
            async with DatabaseContext(async_session, "get_user_roles") as ctx:
                result = await ctx.session.execute(
                    select(Role)
                    .join(UserRole, UserRole.role_id == Role.id)
                    .where(UserRole.user_id == user_id)
                    .where(Role.deleted_at.is_(None))  # Check for soft-deleted roles
                    .options(
                        selectinload(Role.role_permissions).selectinload(RolePermission.permission)
                    )
                )
                return result.scalars().all()

        except Exception as e:
            logger.error(f"Error getting user roles: {e}")
            raise

    # ==================== Permission Checking ====================

    async def check_user_permission(
        self,
        user_id: UUID,
        permission_key: str,
        resource_type: Optional[str] = None,
        resource_id: Optional[UUID] = None
    ) -> Tuple[ List[str], str]:
        """
        Check if a user has a specific permission

        Returns:
            Tuple of (has_permission, role_names, message)
        """
        try:
            # Get user's roles
            user_roles = await self.get_user_roles(user_id)

            if not user_roles:
                return False, [], "User has no roles assigned"

            # Check if any role has the permission
            role_names = []
            for role in user_roles:
                role_names.append(role.name)

                # Check if role has the permission
                permission_keys = [rp.permission.key for rp in (role.role_permissions or []) if rp.permission]
                if permission_key in permission_keys:
                    logger.info(f"User {user_id} has permission '{permission_key}' via role '{role.name}'")
                    return True, role_names, f"Permission granted via role: {role.name}"

                # Check for system admin permission (grants all permissions)
                for rp in (role.role_permissions or []):
                    if not rp.permission:
                        continue
                    perm = rp.permission
                    if perm.key == "system.admin":
                        logger.info(f"User {user_id} has permission '{permission_key}' via system admin in role '{role.name}'")
                        return True, role_names, f"Permission granted via system admin in role: {role.name}"

                # Check for wildcard permissions (e.g., "proposal.*" matches "proposal.create")
                for rp in (role.role_permissions or []):
                    if not rp.permission:
                        continue
                    perm = rp.permission
                    if perm.key.endswith(".*"):
                        prefix = perm.key[:-2]
                        if permission_key.startswith(prefix + "."):
                            logger.info(f"User {user_id} has permission '{permission_key}' via wildcard '{perm.key}' in role '{role.name}'")
                            return True, role_names, f"Permission granted via wildcard in role: {role.name}"

            return False, role_names, f"Permission '{permission_key}' not found in user's roles"

        except Exception as e:
            logger.error(f"Error checking permission: {e}")
            return False, [], f"Error checking permission: {str(e)}"

    # ==================== Permission Management ====================

    async def list_permissions(self) -> List[Permission]:
        """List all available permissions"""
        try:
            async with DatabaseContext(async_session, "list_permissions") as ctx:
                result = await ctx.session.execute(
                    select(Permission).order_by(Permission.key)
                )
                return result.scalars().all()

        except Exception as e:
            logger.error(f"Error listing permissions: {e}")
            raise

    async def add_permission_to_role(
        self,
        role_id: UUID,
        permission_key: str
    ) -> bool:
        """Add a permission to a role"""
        try:
            async with DatabaseContext(async_session, "add_permission") as ctx:
                # Get the permission
                perm_result = await ctx.session.execute(
                    select(Permission).where(Permission.key == permission_key)
                )
                permission = perm_result.scalar_one_or_none()

                if not permission:
                    raise ResourceNotFoundException(f"Permission '{permission_key}' not found")

                # Check if already assigned
                existing = await ctx.session.execute(
                    select(RolePermission).where(
                        and_(
                            RolePermission.role_id == role_id,
                            RolePermission.permission_id == permission.id
                        )
                    )
                )

                if existing.scalar_one_or_none():
                    return False  # Already assigned

                # Get role for audit
                role_result = await ctx.session.execute(
                    select(Role).where(Role.id == role_id)
                )
                role = role_result.scalar_one_or_none()

                # Create the assignment
                role_permission = RolePermission(
                    role_id=role_id,
                    permission_id=permission.id
                )
                ctx.session.add(role_permission)
                await ctx.commit()

                # Emit audit event
                if role and role.account_id:
                    try:
                        event_service = EventStoreService(ctx.session)
                        await event_service.store_event(
                            event_type="role.permission_added",
                            entity_type="role",
                            entity_id=role_id,
                            account_id=role.account_id,
                            payload={
                                "role_id": str(role_id),
                                "role_name": role.name,
                                "permission_key": permission_key,
                                "permission_id": str(permission.id)
                            },
                            actor_id=None,  # TODO: Pass actor_id parameter
                            metadata=None
                        )
                    except Exception as e:
                        logger.warning(f"Failed to emit audit event for permission addition: {e}")

                logger.info(f"Added permission '{permission_key}' to role {role_id}")
                return True

        except ResourceNotFoundException:
            raise
        except Exception as e:
            logger.error(f"Error adding permission to role: {e}")
            raise

    async def remove_permission_from_role(
        self,
        role_id: UUID,
        permission_key: str
    ) -> bool:
        """Remove a permission from a role"""
        try:
            async with DatabaseContext(async_session, "remove_permission") as ctx:
                # Get the permission
                perm_result = await ctx.session.execute(
                    select(Permission).where(Permission.key == permission_key)
                )
                permission = perm_result.scalar_one_or_none()

                if not permission:
                    raise ResourceNotFoundException(f"Permission '{permission_key}' not found")

                # Find and remove the assignment
                result = await ctx.session.execute(
                    select(RolePermission).where(
                        and_(
                            RolePermission.role_id == role_id,
                            RolePermission.permission_id == permission.id
                        )
                    )
                )
                role_permission = result.scalar_one_or_none()

                if not role_permission:
                    return False  # Not assigned

                # Get role for audit
                role_result = await ctx.session.execute(
                    select(Role).where(Role.id == role_id)
                )
                role = role_result.scalar_one_or_none()

                await ctx.session.delete(role_permission)
                await ctx.commit()

                # Emit audit event
                if role and role.account_id:
                    try:
                        event_service = EventStoreService(ctx.session)
                        await event_service.store_event(
                            event_type="role.permission_removed",
                            entity_type="role",
                            entity_id=role_id,
                            account_id=role.account_id,
                            payload={
                                "role_id": str(role_id),
                                "role_name": role.name,
                                "permission_key": permission_key,
                                "permission_id": str(permission.id)
                            },
                            actor_id=None,  # TODO: Pass actor_id parameter
                            metadata=None
                        )
                    except Exception as e:
                        logger.warning(f"Failed to emit audit event for permission removal: {e}")

                logger.info(f"Removed permission '{permission_key}' from role {role_id}")
                return True

        except ResourceNotFoundException:
            raise
        except Exception as e:
            logger.error(f"Error removing permission from role: {e}")
            raise

    async def create_or_update_role_with_populated_permissions(
        self,
        account_id: UUID,
        role_name: str,
        permissions: List[Any],  # Can be PermissionDefinition objects or permission keys
        description: Optional[str] = None,
        created_by: Optional[UUID] = None,
        is_system: bool = True
    ) -> Role:
        """
        Create or update a role with specific permissions populated from the registry.

        Args:
            account_id: The account ID to create/update the role for
            role_name: Name of the role (e.g., "Admin", "Member")
            permissions: List of PermissionDefinition objects or permission keys to assign
            description: Optional role description
            created_by: The user ID creating/updating the role

        Returns:
            The role with specified permissions assigned
        """
        logger.info(f"Creating/updating {role_name} role for account {account_id} with {len(permissions)} permissions")

        try:
            async with DatabaseContext(async_session, f"create_or_update_{role_name}_role") as ctx:
                # Generate slug from role name
                slug = role_name.lower().replace(' ', '_').replace('(', '').replace(')', '')

                # Get or create role with existing permissions
                # All roles are account-level now (no workspace scoping)
                result = await ctx.session.execute(
                    select(Role)
                    .options(selectinload(Role.role_permissions).selectinload(RolePermission.permission))
                    .where(
                        and_(
                            Role.name == role_name,
                            Role.account_id == account_id
                            # All roles are account-level (no workspace_id field)
                        )
                    )
                )
                role = result.scalar_one_or_none()

                if not role:
                    # Create new role (account-level)
                    role = Role(
                        name=role_name,
                        slug=slug,
                        account_id=account_id,
                        # All roles are account-level (no workspace_id field)
                        description=description or f"{role_name} role for the account",
                        is_system=is_system,
                        created_by=created_by,
                        updated_by=created_by
                    )
                    ctx.session.add(role)
                    await ctx.session.flush()
                    logger.info(f"Created new {role_name} role with ID: {role.id}")
                    existing_permission_keys = set()  # New role has no permissions
                else:
                    # Update description if provided
                    if description:
                        role.description = description

                    # Get existing permission keys on this role (already loaded via selectinload)
                    existing_permission_keys = {
                        rp.permission.key
                        for rp in (role.role_permissions or [])
                        if rp.permission
                    }
                logger.info(f"{role_name} role has {len(existing_permission_keys)} existing permissions")

                # Convert permissions to keys if they are PermissionDefinition objects
                permission_keys_to_add = []
                for perm in permissions:
                    if hasattr(perm, 'key'):
                        # It's a PermissionDefinition object
                        permission_keys_to_add.append((perm.key, perm.description))
                    else:
                        # It's already a permission key string
                        permission_keys_to_add.append((perm, f"Permission: {perm}"))

                # Filter out permissions that already exist on the role
                new_permissions = [
                    perm for perm in permission_keys_to_add
                    if perm[0] not in existing_permission_keys
                ]

                logger.info(f"Found {len(new_permissions)} new permissions to add to {role_name} role")

                # Create and assign only the new permissions
                for perm_key, perm_desc in new_permissions:
                    # Check if permission exists in database
                    perm_result = await ctx.session.execute(
                        select(Permission).where(
                            and_(
                                Permission.key == perm_key,
                                Permission.account_id == account_id
                            )
                        )
                    )
                    permission = perm_result.scalar_one_or_none()

                    if not permission:
                        # Create permission in database
                        permission = Permission(
                            key=perm_key,
                            description=perm_desc,
                            account_id=account_id,
                            created_by=created_by
                        )

                        ctx.session.add(permission)
                        await ctx.session.flush()

                    # Assign to role (we know it's not already assigned because we filtered)
                    role_permission = RolePermission(
                        role_id=role.id,
                        permission_id=permission.id,
                        created_by=created_by
                    )
                    ctx.session.add(role_permission)

                await ctx.commit()

                logger.info(f"{role_name} role setup complete - total permissions: {len(existing_permission_keys) + len(new_permissions)}")
                return role

        except Exception as e:
            logger.error(f"Error creating/updating {role_name} role: {e}", exc_info=True)
            raise

    async def create_or_update_account_admin_role(
        self,
        account_id: UUID,
        created_by: Optional[UUID] = None
    ) -> Role:
        """
        Create or update the Admin role for an account with administrative permissions.
        Account Admin has access to account settings, workspace management, user management,
        role management, departments, memberships, and audit logs.

        Args:
            account_id: The account ID to create/update Admin role for
            created_by: The user ID creating/updating the role

        Returns:
            The Admin role with administrative permissions assigned
        """
        logger.info(f"Creating/updating Admin role for account {account_id}")

        try:
            # Account Admin gets ALL permissions via system-wide permissions
            # This solves the bootstrap problem - first user can do everything
            account_admin_permissions = [
                "system.admin"  # System admin permission grants all access
            ]

            # Use the new generic method to create/update Admin role with specific permissions
            return await self.create_or_update_role_with_populated_permissions(
                account_id=account_id,
                role_name="Account Admin",
                permissions=account_admin_permissions,
                description="Full administrative access - all permissions in the system",
                created_by=created_by,
                is_system=False  # Custom role
            )

        except Exception as e:
            logger.error(f"Error creating/updating Admin role: {e}", exc_info=True)
            raise

    async def create_or_update_account_viewer_role(
        self,
        account_id: UUID,
        created_by: Optional[UUID] = None
    ) -> Role:
        """
        Create or update the Account Viewer role for an account with limited permissions.
        Viewer role gets primarily read access to resources.

        Args:
            account_id: The account ID to create/update Member role for
            created_by: The user ID creating/updating the role

        Returns:
            The Member role with limited permissions assigned
        """
        logger.info(f"Creating/updating Account Viewer role for account {account_id}")

        try:
            # Define specific permissions for Account Viewer role
            # Viewers get primarily read access to resources using new playbook structure
            member_permission_keys = [
                # Platform permissions - read only access
                "account.read",
                "user.read",
                "user.update",  # Can update own profile
                "workspace.read",
                "role.read",
                "audit.read",

                # CapEx Playbook - full access for collaboration
                "capex.workflow.read",
                "capex.workflow.execute",
                "capex.knowledge.read",
                "capex.knowledge.create",
                "capex.knowledge.update",
                "capex.knowledge.publish",
                "capex.knowledge.review",
                "capex.approvals.read",
                "capex.approvals.create",
                "capex.approvals.update",
                "capex.approvals.submit",

                # Budget Playbook - full access for collaboration
                "budget.workflow.read",
                "budget.workflow.execute",
                "budget.knowledge.read",
                "budget.knowledge.create",
                "budget.knowledge.update",
                "budget.knowledge.publish",
                "budget.knowledge.review",
                "budget.approvals.read",
                "budget.approvals.create",
                "budget.approvals.update",

                # Field Playbook - full access for collaboration
                "field.workflow.read",
                "field.workflow.execute",
                "field.knowledge.read",
                "field.knowledge.create",
                "field.knowledge.update",
                "field.knowledge.publish",
                "field.knowledge.review",
                "field.item.read",
                "field.item.create",
                "field.item.update",
                "field.approvals.read",
                "field.approvals.create",
                "field.approvals.update"
            ]

            # Get permission definitions from registry
            from core_platform.services.core.permission_registry import registry
            member_permissions = []

            for perm_key in member_permission_keys:
                perm_def = registry.get(perm_key)
                if perm_def:
                    member_permissions.append(perm_def)
                else:
                    logger.warning(f"Permission '{perm_key}' not found in registry for Member role")

            # Use the new generic method to create/update Member role with limited permissions
            return await self.create_or_update_role_with_populated_permissions(
                account_id=account_id,
                role_name="Account Viewer",
                permissions=member_permissions,
                description="Read-only access to account resources",
                created_by=created_by,
                is_system=False  # Custom role
            )

        except Exception as e:
            logger.error(f"Error creating/updating Member role: {e}", exc_info=True)
            raise
