"""
User Role Service - Manages user-role assignments

Handles assigning roles to users, checking user roles, and managing
user permissions through their role assignments.
Part of the distributed authorization framework.
"""

from typing import Optional, List, Dict, Any, Set
from uuid import UUID
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.repositories import (
    UserRoleRepository,
    RoleRepository,
    UserRepository
)
from core_platform.entities.core.rbac import UserRole, Role
from core_platform.exceptions.business import (
    ValidationException,
    DuplicateResourceException,
    ResourceNotFoundException
)
from core_platform.utils.logging import get_logger, log_timing
from core_platform.utils.transaction import transactional
from core_platform.services.audit_service import AuditService, AuditSeverity

logger = get_logger(__name__)


class UserRoleService(BaseService):
    """
    Service for managing user-role assignments.
    
    Responsibilities:
    - Assign/remove roles to/from users
    - Check user roles and permissions
    - Manage role scoping (global/account/workspace)
    - Handle role inheritance
    """
    
    # Critical roles that need extra audit
    CRITICAL_ROLES = ["super_admin", "admin", "account_admin"]
    
    def __init__(self, session: AsyncSession):
        """Initialize user role service."""
        super().__init__(session)
        self._user_role_repo = UserRoleRepository(self.session)
        self._role_repo = RoleRepository(self.session)
        self._user_repo = UserRepository(self.session)
        self.audit_service = AuditService(self.session)
    
    def get_service_name(self) -> str:
        """Get service name for logging."""
        return "UserRoleService"
    
    # ---------- Role Assignment ----------
    
    @transactional()
    @log_timing("assign_role")
    async def assign_role_to_user(
        self,
        user_id: UUID,
        role_id: Optional[UUID] = None,
        role_slug: Optional[str] = None,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        reason: Optional[str] = None,
        assigned_by: Optional[UUID] = None
    ) -> ServiceResult[UserRole]:
        """
        Assign a role to a user with proper scoping.
        
        Args:
            user_id: User to assign role to
            role_id: Role ID (provide this or role_slug)
            role_slug: Role slug (provide this or role_id)
            account_id: Account scope
            workspace_id: Workspace scope
            reason: Reason for assignment
            assigned_by: User performing assignment
            
        Returns:
            ServiceResult with UserRole assignment
        """
        try:
            # Validate user exists
            user = await self._user_repo.get_by_id(user_id)
            if not user:
                return ServiceResult.error_result(
                    message="User not found",
                    errors=["User does not exist"],
                    metadata={"user_id": str(user_id)}
                )
            
            # Get role
            if role_id:
                role = await self._role_repo.get_by_id(role_id)
            elif role_slug and account_id:
                role = await self._role_repo.get_by_slug(role_slug, account_id)
            else:
                return ServiceResult.error_result(
                    message="Invalid parameters",
                    errors=["Provide role_id or (role_slug and account_id)"]
                )
            
            if not role:
                return ServiceResult.error_result(
                    message="Role not found",
                    errors=["Role does not exist"],
                    metadata={"role_id": str(role_id) if role_id else role_slug}
                )
            
            # Validate scope
            if account_id and workspace_id:
                return ServiceResult.error_result(
                    message="Invalid scope",
                    errors=["Cannot assign role with both account and workspace scope"]
                )
            
            # Check if already assigned
            existing = await self._user_role_repo.get_user_role(
                user_id=user_id,
                role_id=role.id,
                account_id=account_id,
                workspace_id=workspace_id
            )
            
            if existing:
                return ServiceResult.warning_result(
                    message="Role already assigned",
                    data=existing,
                    warnings=["User already has this role in the specified scope"],
                    metadata={"user_role_id": str(existing.id)}
                )
            
            # Check for conflicting assignments
            conflicts = await self._check_role_conflicts(
                user_id, role.id, account_id, workspace_id
            )
            
            if conflicts:
                return ServiceResult.error_result(
                    message="Role assignment conflicts",
                    errors=conflicts,
                    metadata={"role_id": str(role.id)}
                )
            
            # Create assignment
            user_role = await self._user_role_repo.assign_role(
                user_id=user_id,
                role_id=role.id,
                account_id=account_id,
                workspace_id=workspace_id,
                reason=reason or f"Role {role.name} assigned"
            )
            
            # Audit if critical role
            if role.slug in self.CRITICAL_ROLES:
                await self.audit_service.log_change(
                    entity=user_role,
                    action="CRITICAL_ROLE_ASSIGNED",
                    new_values={
                        "user_id": str(user_id),
                        "role": role.slug,
                        "scope": self._get_scope_string(account_id, workspace_id)
                    },
                    reason=reason,
                    metadata={"assigned_by": str(assigned_by) if assigned_by else None},
                    severity=AuditSeverity.CRITICAL
                )
                
                logger.warning(
                    f"Critical role assigned: {role.slug}",
                    extra={
                        "user_id": str(user_id),
                        "role": role.slug,
                        "assigned_by": str(assigned_by) if assigned_by else None
                    }
                )
            
            logger.info(
                f"Role assigned: {role.slug} to user {user_id}",
                extra={
                    "user_id": str(user_id),
                    "role_id": str(role.id),
                    "scope": self._get_scope_string(account_id, workspace_id)
                }
            )
            
            return ServiceResult.success_result(
                message=f"Role '{role.name}' assigned to user",
                data=user_role,
                metadata={
                    "user_role_id": str(user_role.id),
                    "role": role.slug,
                    "scope": self._get_scope_string(account_id, workspace_id)
                }
            )
            
        except IntegrityError as e:
            logger.error(f"Database error assigning role: {e}")
            return ServiceResult.error_result(
                message="Failed to assign role due to database constraint",
                errors=[str(e)]
            )
        except Exception as e:
            logger.error(f"Error assigning role: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to assign role",
                errors=[str(e)]
            )
    
    @transactional()
    async def remove_role_from_user(
        self,
        user_id: UUID,
        role_id: Optional[UUID] = None,
        role_slug: Optional[str] = None,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        reason: Optional[str] = None,
        removed_by: Optional[UUID] = None,
        hard_delete: bool = False
    ) -> ServiceResult[bool]:
        """
        Remove a role from a user.
        
        Args:
            user_id: User to remove role from
            role_id: Role ID
            role_slug: Role slug
            account_id: Account scope
            workspace_id: Workspace scope
            reason: Reason for removal
            removed_by: User performing removal
            hard_delete: Hard delete vs soft delete
            
        Returns:
            ServiceResult with success status
        """
        try:
            # Get role
            if role_id:
                role = await self._role_repo.get_by_id(role_id)
            elif role_slug and account_id:
                role = await self._role_repo.get_by_slug(role_slug, account_id)
            else:
                return ServiceResult.error_result(
                    message="Invalid parameters",
                    errors=["Provide role_id or (role_slug and account_id)"]
                )
            
            if not role:
                return ServiceResult.error_result(
                    message="Role not found",
                    errors=["Role does not exist"]
                )
            
            # Remove role
            removed = await self._user_role_repo.remove_role(
                user_id=user_id,
                role_id=role.id,
                account_id=account_id,
                workspace_id=workspace_id,
                reason=reason,
                hard_delete=hard_delete
            )
            
            if not removed:
                return ServiceResult.warning_result(
                    message="Role assignment not found",
                    data=False,
                    warnings=["User does not have this role in the specified scope"]
                )
            
            # Audit if critical role
            if role.slug in self.CRITICAL_ROLES:
                await self.audit_service.log_role_audit(
                    role_id=role.id,
                    action="CRITICAL_ROLE_REMOVED",
                    performed_by=removed_by,
                    details={
                        "user_id": str(user_id),
                        "role": role.slug,
                        "reason": reason
                    }
                )
                
                logger.warning(
                    f"Critical role removed: {role.slug}",
                    extra={
                        "user_id": str(user_id),
                        "role": role.slug,
                        "removed_by": str(removed_by) if removed_by else None
                    }
                )
            
            return ServiceResult.success_result(
                message=f"Role '{role.name}' removed from user",
                data=True,
                metadata={
                    "user_id": str(user_id),
                    "role": role.slug,
                    "hard_delete": hard_delete
                }
            )
            
        except Exception as e:
            logger.error(f"Error removing role: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to remove role",
                errors=[str(e)]
            )
    
    # ---------- User Role Queries ----------
    
    async def get_user_roles(
        self,
        user_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        include_inherited: bool = True
    ) -> ServiceResult[List[Dict[str, Any]]]:
        """
        Get all roles for a user.
        
        Args:
            user_id: User ID
            account_id: Account context
            workspace_id: Workspace context
            include_inherited: Include higher-scope roles
            
        Returns:
            ServiceResult with list of role details
        """
        try:
            roles = await self._user_role_repo.get_user_roles(
                user_id=user_id,
                account_id=account_id,
                workspace_id=workspace_id,
                include_inherited=include_inherited
            )
            
            role_data = []
            for role in roles:
                # Get the UserRole assignment details
                user_role = await self._user_role_repo.get_user_role(
                    user_id=user_id,
                    role_id=role.id,
                    account_id=account_id,
                    workspace_id=workspace_id
                )
                
                role_info = {
                    "id": str(role.id),
                    "name": role.name,
                    "slug": role.slug,
                    "description": role.description,
                    "scope": self._get_scope_string(
                        user_role.account_id if user_role else account_id,
                        user_role.workspace_id if user_role else workspace_id
                    ),
                    "assigned_at": user_role.created_at.isoformat() if user_role else None
                }
                role_data.append(role_info)
            
            return ServiceResult.success_result(
                message=f"Found {len(role_data)} roles for user",
                data=role_data,
                metadata={
                    "user_id": str(user_id),
                    "role_count": len(role_data),
                    "include_inherited": include_inherited
                }
            )
            
        except Exception as e:
            logger.error(f"Error getting user roles: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get user roles",
                errors=[str(e)]
            )
    
    async def check_user_has_role(
        self,
        user_id: UUID,
        role_slug: str,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> ServiceResult[bool]:
        """
        Check if user has a specific role.
        
        Args:
            user_id: User ID
            role_slug: Role slug to check
            account_id: Account context
            workspace_id: Workspace context
            
        Returns:
            ServiceResult with boolean result
        """
        try:
            roles = await self._user_role_repo.get_user_roles(
                user_id=user_id,
                account_id=account_id,
                workspace_id=workspace_id,
                include_inherited=True
            )
            
            has_role = any(r.slug == role_slug for r in roles)
            
            return ServiceResult.success_result(
                message=f"User {'has' if has_role else 'does not have'} role '{role_slug}'",
                data=has_role,
                metadata={
                    "user_id": str(user_id),
                    "role_slug": role_slug,
                    "has_role": has_role
                }
            )
            
        except Exception as e:
            logger.error(f"Error checking user role: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to check user role",
                errors=[str(e)]
            )
    
    async def get_users_with_role(
        self,
        role_id: Optional[UUID] = None,
        role_slug: Optional[str] = None,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> ServiceResult[List[Dict[str, Any]]]:
        """
        Get all users with a specific role.
        
        Args:
            role_id: Role ID
            role_slug: Role slug
            account_id: Account context
            workspace_id: Workspace context
            
        Returns:
            ServiceResult with list of users
        """
        try:
            # Get role
            if role_id:
                role = await self._role_repo.get_by_id(role_id)
            elif role_slug and account_id:
                role = await self._role_repo.get_by_slug(role_slug, account_id)
            else:
                return ServiceResult.error_result(
                    message="Invalid parameters",
                    errors=["Provide role_id or (role_slug and account_id)"]
                )
            
            if not role:
                return ServiceResult.error_result(
                    message="Role not found",
                    errors=["Role does not exist"]
                )
            
            # Get users with this role
            user_roles = await self._user_role_repo.find_by_role(
                role_id=role.id,
                account_id=account_id,
                workspace_id=workspace_id
            )
            
            users_data = []
            for ur in user_roles:
                user = await self._user_repo.get_by_id(ur.user_id)
                if user:
                    users_data.append({
                        "user_id": str(user.id),
                        "email": user.email,
                        "name": f"{user.first_name} {user.last_name}".strip(),
                        "assigned_at": ur.created_at.isoformat(),
                        "scope": self._get_scope_string(ur.account_id, ur.workspace_id)
                    })
            
            return ServiceResult.success_result(
                message=f"Found {len(users_data)} users with role '{role.name}'",
                data=users_data,
                metadata={
                    "role_id": str(role.id),
                    "role_slug": role.slug,
                    "user_count": len(users_data)
                }
            )
            
        except Exception as e:
            logger.error(f"Error getting users with role: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get users with role",
                errors=[str(e)]
            )
    
    # ---------- Helper Methods ----------
    
    async def _check_role_conflicts(
        self,
        user_id: UUID,
        role_id: UUID,
        account_id: Optional[UUID],
        workspace_id: Optional[UUID]
    ) -> List[str]:
        """Check for conflicting role assignments."""
        conflicts = []
        
        # Get existing roles
        existing_roles = await self._user_role_repo.get_user_roles(
            user_id=user_id,
            account_id=account_id,
            workspace_id=workspace_id
        )
        
        # Check for mutually exclusive roles
        # This would be configured based on business rules
        exclusive_pairs = [
            ("admin", "viewer"),
            ("approver", "submitter")
        ]
        
        new_role = await self._role_repo.get_by_id(role_id)
        if new_role:
            for existing in existing_roles:
                for pair in exclusive_pairs:
                    if (new_role.slug in pair and existing.slug in pair and
                        new_role.slug != existing.slug):
                        conflicts.append(
                            f"Role '{new_role.slug}' conflicts with existing role '{existing.slug}'"
                        )
        
        return conflicts
    
    def _get_scope_string(
        self,
        account_id: Optional[UUID],
        workspace_id: Optional[UUID]
    ) -> str:
        """Get human-readable scope string."""
        if workspace_id:
            return f"workspace:{workspace_id}"
        elif account_id:
            return f"account:{account_id}"
        else:
            return "global"