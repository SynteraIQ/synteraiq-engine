"""
User Role Service - Manages user-role assignments

Handles the assignment of roles to users across different scopes
(account, workspace, resource). Part of the RBAC system.
"""

from typing import Optional, List, Dict, Any
from uuid import UUID
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, func

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.repositories import UserRoleRepository, RoleRepository, UserRepository
from core_platform.entities.core.rbac import UserRole, Role
from core_platform.entities.core.user import User
from core_platform.utils.logging import get_logger
from core_platform.exceptions.business import (
    ValidationException,
    DuplicateResourceException,
    ResourceNotFoundException
)

logger = get_logger(__name__)


class UserRoleService(BaseService):
    """
    Service for managing user-role assignments.
    
    Responsibilities:
    - Assign roles to users
    - Remove role assignments
    - List user's roles
    - Manage role scopes (account/workspace/resource)
    - Handle role inheritance
    """
    
    def __init__(self, session: AsyncSession):
        """Initialize user role service."""
        super().__init__(session)
    
    def get_service_name(self) -> str:
        """Get service name for logging."""
        return "UserRoleService"
    
    # ---------- Role Assignment ----------
    
    async def assign_role(
        self,
        user_id: UUID,
        role_id: UUID,
        scope: str = "account",
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        resource_type: Optional[str] = None,
        resource_id: Optional[UUID] = None,
        assigned_by: Optional[UUID] = None,
        expires_at: Optional[datetime] = None
    ) -> ServiceResult[UserRole]:
        """
        Assign a role to a user.
        
        Args:
            user_id: User to assign role to
            role_id: Role to assign
            scope: Assignment scope (account/workspace/resource)
            account_id: Account context
            workspace_id: Workspace context (for workspace scope)
            resource_type: Resource type (for resource scope)
            resource_id: Resource ID (for resource scope)
            assigned_by: User making the assignment
            expires_at: Optional expiration date
            
        Returns:
            ServiceResult with created assignment
        """
        try:
            # Validate user exists
            user_repo = UserRepository(self.session)
            user = await user_repo.get_by_id(user_id)
            if not user:
                raise ResourceNotFoundException(f"User {user_id} not found")
            
            # Validate role exists
            role_repo = RoleRepository(self.session)
            role = await role_repo.get_by_id(role_id)
            if not role:
                raise ResourceNotFoundException(f"Role {role_id} not found")
            
            # Validate scope requirements
            if scope == "workspace" and not workspace_id:
                raise ValidationException("Workspace ID required for workspace scope")
            
            if scope == "resource":
                if not resource_type or not resource_id:
                    raise ValidationException(
                        "Resource type and ID required for resource scope"
                    )
            
            # Check for existing assignment
            user_role_repo = UserRoleRepository(self.session)
            existing = await self._find_existing_assignment(
                user_id, role_id, account_id, workspace_id,
                resource_type, resource_id
            )
            
            if existing:
                raise DuplicateResourceException(
                    f"User already has role {role.name} in this context"
                )
            
            # Create assignment with proper scope fields
            user_role = UserRole(
                user_id=user_id,
                role_id=role_id,
                scope_type=scope,  # Use scope_type field
                scope_id=account_id if scope == "account" else workspace_id if scope == "workspace" else resource_id,
                account_id=account_id,
                workspace_id=workspace_id,
                resource_type=resource_type,
                resource_id=resource_id,
                assigned_by=assigned_by,
                assigned_at=datetime.utcnow(),
                expires_at=expires_at,
                created_by=assigned_by,  # Also set created_by for audit trail
                updated_by=assigned_by  # Set updated_by for audit trail
            )
            
            self.session.add(user_role)
            await self.session.commit()
            await self.session.refresh(user_role)
            
            logger.info(
                f"Assigned role {role.name} to user {user.email}",
                extra={
                    "user_id": str(user_id),
                    "role_id": str(role_id),
                    "scope": scope
                }
            )
            
            return ServiceResult.success_result(
                message=f"Role {role.name} assigned successfully",
                data=user_role,
                metadata={
                    "assignment_id": str(user_role.id),
                    "user_id": str(user_id),
                    "role_id": str(role_id)
                }
            )
            
        except (ResourceNotFoundException, ValidationException, DuplicateResourceException) as e:
            return ServiceResult.error_result(
                message=str(e),
                errors=["ASSIGNMENT_ERROR"],
                metadata={"user_id": str(user_id), "role_id": str(role_id)}
            )
        except Exception as e:
            logger.error(f"Error assigning role: {e}", exc_info=True)
            await self.session.rollback()
            return ServiceResult.error_result(
                message="Failed to assign role",
                errors=[str(e)]
            )
    
    async def remove_assignment(
        self,
        assignment_id: UUID
    ) -> ServiceResult[bool]:
        """
        Remove a role assignment.
        
        Args:
            assignment_id: Assignment ID to remove
            
        Returns:
            ServiceResult with success status
        """
        try:
            user_role_repo = UserRoleRepository(self.session)
            
            # Get assignment
            stmt = select(UserRole).where(
                UserRole.id == assignment_id,
                UserRole.deleted_at.is_(None)
            )
            result = await self.session.execute(stmt)
            assignment = result.scalar_one_or_none()
            
            if not assignment:
                raise ResourceNotFoundException(f"Assignment {assignment_id} not found")
            
            # Soft delete
            assignment.deleted_at = datetime.utcnow()
            await self.session.commit()
            
            logger.info(f"Removed role assignment {assignment_id}")
            
            return ServiceResult.success_result(
                message="Role assignment removed successfully",
                data=True,
                metadata={"assignment_id": str(assignment_id)}
            )
            
        except ResourceNotFoundException as e:
            return ServiceResult.error_result(
                message=str(e),
                errors=["ASSIGNMENT_NOT_FOUND"],
                metadata={"assignment_id": str(assignment_id)}
            )
        except Exception as e:
            logger.error(f"Error removing assignment: {e}", exc_info=True)
            await self.session.rollback()
            return ServiceResult.error_result(
                message="Failed to remove assignment",
                errors=[str(e)]
            )
    
    async def remove_role_from_user(
        self,
        user_id: UUID,
        role_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> ServiceResult[bool]:
        """
        Remove a specific role from a user.
        
        Args:
            user_id: User ID
            role_id: Role ID to remove
            account_id: Account context
            workspace_id: Workspace context
            
        Returns:
            ServiceResult with success status
        """
        try:
            # Find assignment
            assignment = await self._find_existing_assignment(
                user_id, role_id, account_id, workspace_id
            )
            
            if not assignment:
                raise ResourceNotFoundException(
                    f"No assignment found for user {user_id} and role {role_id}"
                )
            
            # Soft delete
            assignment.deleted_at = datetime.utcnow()
            await self.session.commit()
            
            logger.info(
                f"Removed role {role_id} from user {user_id}",
                extra={
                    "user_id": str(user_id),
                    "role_id": str(role_id)
                }
            )
            
            return ServiceResult.success_result(
                message="Role removed from user successfully",
                data=True,
                metadata={
                    "user_id": str(user_id),
                    "role_id": str(role_id)
                }
            )
            
        except ResourceNotFoundException as e:
            return ServiceResult.error_result(
                message=str(e),
                errors=["ASSIGNMENT_NOT_FOUND"],
                metadata={"user_id": str(user_id), "role_id": str(role_id)}
            )
        except Exception as e:
            logger.error(f"Error removing role from user: {e}", exc_info=True)
            await self.session.rollback()
            return ServiceResult.error_result(
                message="Failed to remove role from user",
                errors=[str(e)]
            )
    
    # ---------- Role Queries ----------
    
    async def get_user_roles(
        self,
        user_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        include_inherited: bool = True
    ) -> ServiceResult[List[Dict[str, Any]]]:
        """
        Get all roles assigned to a user.
        
        Args:
            user_id: User ID
            account_id: Filter by account
            workspace_id: Filter by workspace
            include_inherited: Include inherited roles
            
        Returns:
            ServiceResult with user's roles
        """
        try:
            user_role_repo = UserRoleRepository(self.session)
            
            # Build query
            stmt = select(UserRole, Role).join(
                Role, UserRole.role_id == Role.id
            ).where(
                UserRole.user_id == user_id,
                UserRole.deleted_at.is_(None),
                Role.deleted_at.is_(None)
            )
            
            # Apply filters
            if account_id:
                stmt = stmt.where(UserRole.account_id == account_id)
            
            if workspace_id:
                if include_inherited:
                    # Include both workspace and account level roles
                    stmt = stmt.where(
                        or_(
                            UserRole.workspace_id == workspace_id,
                            and_(
                                UserRole.workspace_id.is_(None),
                                UserRole.scope == "account"
                            )
                        )
                    )
                else:
                    # Only workspace-specific roles
                    stmt = stmt.where(UserRole.workspace_id == workspace_id)
            
            result = await self.session.execute(stmt)
            assignments = result.all()
            
            # Format response
            roles_data = []
            for user_role, role in assignments:
                roles_data.append({
                    "assignment_id": str(user_role.id),
                    "role_id": str(role.id),
                    "role_name": role.name,
                    "role_slug": role.slug,
                    "description": role.description,
                    "scope_type": user_role.scope_type,
                    "scope_id": str(user_role.scope_id) if user_role.scope_id else None,
                    "account_id": str(user_role.account_id) if user_role.account_id else None,
                    "workspace_id": str(user_role.workspace_id) if user_role.workspace_id else None,
                    "resource_type": user_role.resource_type,
                    "resource_id": str(user_role.resource_id) if user_role.resource_id else None,
                    "assigned_at": user_role.assigned_at.isoformat() if user_role.assigned_at else None,
                    "expires_at": user_role.expires_at.isoformat() if user_role.expires_at else None,
                    "is_system_role": role.is_system
                })
            
            return ServiceResult.success_result(
                message=f"Retrieved {len(roles_data)} roles for user",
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
                errors=[str(e)]
            )
    
    async def get_role_users(
        self,
        role_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        page: int = 1,
        page_size: int = 50
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get all users assigned to a role.
        
        Args:
            role_id: Role ID
            account_id: Filter by account
            workspace_id: Filter by workspace
            page: Page number
            page_size: Items per page
            
        Returns:
            ServiceResult with users having the role
        """
        try:
            # Build query
            stmt = select(UserRole, User).join(
                User, UserRole.user_id == User.id
            ).where(
                UserRole.role_id == role_id,
                UserRole.deleted_at.is_(None),
                User.deleted_at.is_(None)
            )
            
            # Apply filters
            if account_id:
                stmt = stmt.where(UserRole.account_id == account_id)
            
            if workspace_id:
                stmt = stmt.where(UserRole.workspace_id == workspace_id)
            
            # Count total
            count_result = await self.session.execute(
                select(func.count()).select_from(stmt.subquery())
            )
            total = count_result.scalar()
            
            # Apply pagination
            offset = (page - 1) * page_size
            stmt = stmt.offset(offset).limit(page_size)
            
            result = await self.session.execute(stmt)
            assignments = result.all()
            
            # Format response
            users_data = []
            for user_role, user in assignments:
                users_data.append({
                    "assignment_id": str(user_role.id),
                    "user_id": str(user.id),
                    "email": user.email,
                    "full_name": user.full_name,
                    "scope": user_role.scope,
                    "account_id": str(user_role.account_id) if user_role.account_id else None,
                    "workspace_id": str(user_role.workspace_id) if user_role.workspace_id else None,
                    "assigned_at": user_role.assigned_at.isoformat() if user_role.assigned_at else None,
                    "assigned_by": str(user_role.assigned_by) if user_role.assigned_by else None
                })
            
            return ServiceResult.success_result(
                message=f"Retrieved {len(users_data)} users with role",
                data={
                    "users": users_data,
                    "total": total,
                    "page": page,
                    "page_size": page_size,
                    "total_pages": (total + page_size - 1) // page_size
                },
                metadata={"role_id": str(role_id)}
            )
            
        except Exception as e:
            logger.error(f"Error getting role users: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get role users",
                errors=[str(e)]
            )
    
    # ---------- Helper Methods ----------
    
    async def _find_existing_assignment(
        self,
        user_id: UUID,
        role_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        resource_type: Optional[str] = None,
        resource_id: Optional[UUID] = None
    ) -> Optional[UserRole]:
        """
        Find an existing role assignment.
        
        Returns None if no assignment exists.
        """
        stmt = select(UserRole).where(
            UserRole.user_id == user_id,
            UserRole.role_id == role_id,
            UserRole.deleted_at.is_(None)
        )
        
        # Match exact context
        if account_id:
            stmt = stmt.where(UserRole.account_id == account_id)
        else:
            stmt = stmt.where(UserRole.account_id.is_(None))
        
        if workspace_id:
            stmt = stmt.where(UserRole.workspace_id == workspace_id)
        else:
            stmt = stmt.where(UserRole.workspace_id.is_(None))
        
        if resource_type:
            stmt = stmt.where(UserRole.resource_type == resource_type)
        else:
            stmt = stmt.where(UserRole.resource_type.is_(None))
        
        if resource_id:
            stmt = stmt.where(UserRole.resource_id == resource_id)
        else:
            stmt = stmt.where(UserRole.resource_id.is_(None))
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def bulk_assign_role(
        self,
        user_ids: List[UUID],
        role_id: UUID,
        scope: str = "account",
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        assigned_by: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Assign a role to multiple users.
        
        Args:
            user_ids: List of user IDs
            role_id: Role to assign
            scope: Assignment scope
            account_id: Account context
            workspace_id: Workspace context
            assigned_by: User making the assignment
            
        Returns:
            ServiceResult with assignment results
        """
        try:
            successful = []
            failed = []
            
            for user_id in user_ids:
                result = await self.assign_role(
                    user_id=user_id,
                    role_id=role_id,
                    scope=scope,
                    account_id=account_id,
                    workspace_id=workspace_id,
                    assigned_by=assigned_by
                )
                
                if result.success:
                    successful.append(str(user_id))
                else:
                    failed.append({
                        "user_id": str(user_id),
                        "error": result.message
                    })
            
            return ServiceResult.success_result(
                message=f"Assigned role to {len(successful)} users",
                data={
                    "successful": successful,
                    "failed": failed,
                    "total_processed": len(user_ids),
                    "success_count": len(successful),
                    "failure_count": len(failed)
                },
                metadata={"role_id": str(role_id)}
            )
            
        except Exception as e:
            logger.error(f"Error in bulk role assignment: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to bulk assign role",
                errors=[str(e)]
            )