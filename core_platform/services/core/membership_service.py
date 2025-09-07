"""
Membership management service for account and workspace memberships.

Handles user memberships across accounts and workspaces with role management.
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any, Tuple
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core_platform.entities.core.memberships import AccountMembership, WorkspaceMembership
from core_platform.entities.core.user import User
from core_platform.entities.core.account import Account
from core_platform.entities.core.workspace import Workspace
from core_platform.repositories import AccountMembershipRepository
from core_platform.repositories import WorkspaceMembershipRepository
from core_platform.repositories import UserRepository
from core_platform.repositories import AccountRepository
from core_platform.repositories import WorkspaceRepository
from core_platform.exceptions import (
    DuplicateResourceException,
    ResourceNotFoundException,
    ValidationException,
    UnauthorizedException,
    DatabaseException
)
from core_platform.utils.database import DatabaseContext, TransactionManager, with_retry
from core_platform.utils.logging import get_logger, LogContext, log_timing
from core_platform.utils.transaction import transactional, TransactionMode
from core_platform.utils.audit_decorator import audit_action, audit_security
from ..base_service import BaseService
from ..audit_service import AuditService, AuditSeverity
from ..interfaces.service_protocols import ServiceResult, ServiceResultStatus

logger = get_logger(__name__)


class MembershipService(BaseService):
    """
    Unified membership management service.
    
    Features:
    - Account membership management
    - Workspace membership management
    - Role-based access control
    - Bulk membership operations
    - Membership transfers
    - Full audit trail
    """
    
    def __init__(
        self,
        session: Optional[AsyncSession] = None,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None
    ):
        """
        Initialize membership service.
        
        Args:
            session: Async database session
            current_user_id: ID of the current user
            request_id: Request ID for tracing
        """
        super().__init__(session, current_user_id, request_id)
        self.session = session
        self.current_user_id = current_user_id
        self.request_id = request_id
        self.log_context = LogContext(
            service="MembershipService",
            request_id=request_id,
            user_id=str(current_user_id) if current_user_id else None
        )
    
    def get_service_name(self) -> str:
        """Get service name for BaseService."""
        return "MembershipService"
    
    # ============= Account Membership Methods =============
    
    # Removed log_timing decorator
    @with_retry(max_attempts=3)
    async def add_account_member(
        self,
        account_id: UUID,
        user_id: UUID,
        *,
        role: str = "member",
        permissions: Optional[List[str]] = None,
        auto_add_to_default_workspace: bool = True
    ) -> AccountMembership:
        """
        Add a user to an account.
        
        Args:
            account_id: Account ID
            user_id: User to add
            role: Member role (owner, admin, member, viewer)
            permissions: Additional permissions
            auto_add_to_default_workspace: Add to default workspace
            
        Returns:
            Created membership
            
        Raises:
            ResourceNotFoundException: Account or user not found
            DuplicateResourceException: User already a member
            ValidationException: Invalid role or permissions
        """
        with self.log_context:
            logger.info(f"Adding user {user_id} to account {account_id} as {role}")
            
            # Validate role
            valid_roles = ["owner", "admin", "member", "viewer"]
            if role not in valid_roles:
                raise ValidationException(f"Invalid role: {role}. Must be one of {valid_roles}")
            
            async with TransactionManager(self.session).transaction("add_account_member"):
                # Verify account exists
                account_repo = AccountRepository(
                    self.session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                account = await account_repo.get_by_id(account_id)
                if not account:
                    raise ResourceNotFoundException(f"Account {account_id} not found")
                
                # Verify user exists
                user_repo = UserRepository(
                    self.session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                user = await user_repo.get_by_id(user_id)
                if not user:
                    raise ResourceNotFoundException(f"User {user_id} not found")
                
                # Check if user already has an account (users can only belong to one account)
                if user.account_id and user.account_id != account_id:
                    raise ValidationException(
                        f"User {user_id} already belongs to another account"
                    )
                
                # Add membership
                membership_repo = AccountMembershipRepository(
                    self.session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                
                try:
                    membership = await membership_repo.add_member(
                        account_id=account_id,
                        user_id=user_id,
                        role=role,
                        permissions=permissions,
                        added_by=self.current_user_id
                    )
                    
                    # Update user's account_id if not set
                    if not user.account_id:
                        await user_repo.update(
                            user_id,
                            account_id=account_id,
                            updated_by=self.current_user_id
                        )
                    
                    # Add to default workspace if requested
                    if auto_add_to_default_workspace:
                        workspace_repo = WorkspaceRepository(
                            self.session,
                            current_user_id=self.current_user_id,
                            request_id=self.request_id
                        )
                        
                        # Get default workspace (usually named "default" or first workspace)
                        workspaces = await workspace_repo.list_by_account(
                            account_id=account_id,
                            limit=1
                        )
                        
                        if workspaces:
                            default_workspace = workspaces[0]
                            await self.add_workspace_member(
                                workspace_id=default_workspace.id,
                                user_id=user_id,
                                role="member"  # Default role for workspace
                            )
                            logger.info(
                                f"Added user {user_id} to default workspace {default_workspace.id}"
                            )
                    
                    await self.session.commit()
                    
                    logger.info(
                        f"User added to account successfully",
                        extra={
                            "account_id": str(account_id),
                            "user_id": str(user_id),
                            "role": role
                        }
                    )
                    
                    return membership
                    
                except IntegrityError as e:
                    await db_session.rollback()
                    if "unique" in str(e).lower():
                        raise DuplicateResourceException(
                            f"User {user_id} is already a member of account {account_id}"
                        )
                    raise DatabaseException(f"Database error adding member: {e}")
    
    # Removed log_timing decorator
    async def remove_account_member(
        self,
        account_id: UUID,
        user_id: UUID,
        *,
        reason: Optional[str] = None,
        remove_from_workspaces: bool = True
    ) -> bool:
        """
        Remove a user from an account.
        
        Args:
            account_id: Account ID
            user_id: User to remove
            reason: Reason for removal
            remove_from_workspaces: Also remove from all workspaces
            
        Returns:
            True if removed
            
        Raises:
            ResourceNotFoundException: Membership not found
            ValidationException: Cannot remove last owner
        """
        with self.log_context:
            logger.info(f"Removing user {user_id} from account {account_id}")
            
            async with DatabaseContext(self.session) as db_session:
                membership_repo = AccountMembershipRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                
                # Check if this is the last owner
                owners = await membership_repo.get_account_members(
                    account_id=account_id,
                    role="owner"
                )
                
                current_membership = None
                for owner in owners:
                    if owner.user_id == user_id:
                        current_membership = owner
                        break
                
                if current_membership and current_membership.role == "owner" and len(owners) == 1:
                    raise ValidationException(
                        "Cannot remove the last owner from the account. "
                        "Transfer ownership first."
                    )
                
                # Remove from workspaces first if requested
                if remove_from_workspaces:
                    workspace_membership_repo = WorkspaceMembershipRepository(
                        db_session,
                        current_user_id=self.current_user_id,
                        request_id=self.request_id
                    )
                    
                    # Get user's workspace memberships
                    workspace_memberships = await workspace_membership_repo.get_user_workspaces(
                        user_id=user_id,
                        account_id=account_id
                    )
                    
                    # Remove from each workspace
                    for workspace in workspace_memberships:
                        await workspace_membership_repo.remove_member(
                            workspace_id=workspace.id,
                            user_id=user_id,
                            reason=reason or "Removed from account"
                        )
                    
                    logger.info(
                        f"Removed user {user_id} from {len(workspace_memberships)} workspaces"
                    )
                
                # Remove from account
                removed = await membership_repo.remove_member(
                    account_id=account_id,
                    user_id=user_id,
                    reason=reason or "Removed by admin"
                )
                
                if not removed:
                    raise ResourceNotFoundException(
                        f"User {user_id} is not a member of account {account_id}"
                    )
                
                # Clear user's account_id
                user_repo = UserRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                await user_repo.update(
                    user_id,
                    account_id=None,
                    updated_by=self.current_user_id
                )
                
                await db_session.commit()
                
                logger.info(f"User {user_id} removed from account {account_id}")
                return True
    
    # Removed log_timing decorator
    async def update_account_member_role(
        self,
        account_id: UUID,
        user_id: UUID,
        *,
        new_role: str,
        reason: Optional[str] = None
    ) -> AccountMembership:
        """
        Update a member's role in an account.
        
        Args:
            account_id: Account ID
            user_id: User ID
            new_role: New role
            reason: Reason for change
            
        Returns:
            Updated membership
            
        Raises:
            ResourceNotFoundException: Membership not found
            ValidationException: Invalid role or cannot change last owner
        """
        with self.log_context:
            logger.info(f"Updating role for user {user_id} in account {account_id} to {new_role}")
            
            async with DatabaseContext(self.session) as db_session:
                membership_repo = AccountMembershipRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                
                membership = await membership_repo.update_member_role(
                    account_id=account_id,
                    user_id=user_id,
                    new_role=new_role
                )
                
                if not membership:
                    raise ResourceNotFoundException(
                        f"User {user_id} is not a member of account {account_id}"
                    )
                
                await db_session.commit()
                
                logger.info(
                    f"Member role updated successfully",
                    extra={
                        "account_id": str(account_id),
                        "user_id": str(user_id),
                        "new_role": new_role
                    }
                )
                
                return membership
    
    # ============= Workspace Membership Methods =============
    
    # Removed log_timing decorator
    @with_retry(max_attempts=3)
    async def add_workspace_member(
        self,
        workspace_id: UUID,
        user_id: UUID,
        *,
        role: str = "member",
        permissions: Optional[List[str]] = None
    ) -> WorkspaceMembership:
        """
        Add a user to a workspace.
        
        Args:
            workspace_id: Workspace ID
            user_id: User to add
            role: Member role (admin, member, viewer)
            permissions: Additional permissions
            
        Returns:
            Created membership
            
        Raises:
            ResourceNotFoundException: Workspace or user not found
            DuplicateResourceException: User already a member
            ValidationException: User not in workspace's account
        """
        with self.log_context:
            logger.info(f"Adding user {user_id} to workspace {workspace_id} as {role}")
            
            async with DatabaseContext(self.session) as db_session:
                # Verify workspace exists
                workspace_repo = WorkspaceRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                workspace = await workspace_repo.get_by_id(workspace_id)
                if not workspace:
                    raise ResourceNotFoundException(f"Workspace {workspace_id} not found")
                
                # Verify user exists and belongs to the same account
                user_repo = UserRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                user = await user_repo.get_by_id(user_id)
                if not user:
                    raise ResourceNotFoundException(f"User {user_id} not found")
                
                if user.account_id != workspace.account_id:
                    raise ValidationException(
                        f"User must belong to the same account as the workspace"
                    )
                
                # Add membership
                membership_repo = WorkspaceMembershipRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                
                try:
                    membership = await membership_repo.add_member(
                        workspace_id=workspace_id,
                        user_id=user_id,
                        role=role,
                        permissions=permissions,
                        added_by=self.current_user_id
                    )
                    
                    await db_session.commit()
                    
                    logger.info(
                        f"User added to workspace successfully",
                        extra={
                            "workspace_id": str(workspace_id),
                            "user_id": str(user_id),
                            "role": role
                        }
                    )
                    
                    return membership
                    
                except IntegrityError as e:
                    await db_session.rollback()
                    if "unique" in str(e).lower():
                        raise DuplicateResourceException(
                            f"User {user_id} is already a member of workspace {workspace_id}"
                        )
                    raise DatabaseException(f"Database error adding member: {e}")
    
    # Removed log_timing decorator
    async def remove_workspace_member(
        self,
        workspace_id: UUID,
        user_id: UUID,
        *,
        reason: Optional[str] = None
    ) -> bool:
        """
        Remove a user from a workspace.
        
        Args:
            workspace_id: Workspace ID
            user_id: User to remove
            reason: Reason for removal
            
        Returns:
            True if removed
            
        Raises:
            ResourceNotFoundException: Membership not found
        """
        with self.log_context:
            logger.info(f"Removing user {user_id} from workspace {workspace_id}")
            
            async with DatabaseContext(self.session) as db_session:
                membership_repo = WorkspaceMembershipRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                
                removed = await membership_repo.remove_member(
                    workspace_id=workspace_id,
                    user_id=user_id,
                    reason=reason or "Removed by admin"
                )
                
                if not removed:
                    raise ResourceNotFoundException(
                        f"User {user_id} is not a member of workspace {workspace_id}"
                    )
                
                await db_session.commit()
                
                logger.info(f"User {user_id} removed from workspace {workspace_id}")
                return True
    
    # ============= Bulk Operations =============
    
    # Removed log_timing decorator
    async def bulk_add_members(
        self,
        *,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        user_ids: List[UUID],
        role: str = "member",
        skip_errors: bool = True
    ) -> Dict[str, Any]:
        """
        Add multiple users to an account or workspace.
        
        Args:
            account_id: Account ID (if adding to account)
            workspace_id: Workspace ID (if adding to workspace)
            user_ids: List of user IDs
            role: Role to assign
            skip_errors: Continue on errors
            
        Returns:
            Summary of results
        """
        with self.log_context:
            if not account_id and not workspace_id:
                raise ValidationException("Either account_id or workspace_id must be provided")
            
            if account_id and workspace_id:
                raise ValidationException("Cannot add to both account and workspace simultaneously")
            
            logger.info(
                f"Bulk adding {len(user_ids)} users as {role} to "
                f"{'account ' + str(account_id) if account_id else 'workspace ' + str(workspace_id)}"
            )
            
            results = {
                "successful": [],
                "failed": [],
                "skipped": []
            }
            
            for user_id in user_ids:
                try:
                    if account_id:
                        membership = await self.add_account_member(
                            account_id=account_id,
                            user_id=user_id,
                            role=role
                        )
                    else:
                        membership = await self.add_workspace_member(
                            workspace_id=workspace_id,
                            user_id=user_id,
                            role=role
                        )
                    
                    results["successful"].append({
                        "user_id": str(user_id),
                        "membership_id": str(membership.id)
                    })
                    
                except DuplicateResourceException as e:
                    results["skipped"].append({
                        "user_id": str(user_id),
                        "reason": "Already a member"
                    })
                    
                except Exception as e:
                    error_info = {
                        "user_id": str(user_id),
                        "error": str(e)
                    }
                    
                    if skip_errors:
                        results["failed"].append(error_info)
                        logger.warning(f"Failed to add user {user_id}: {e}")
                    else:
                        results["failed"].append(error_info)
                        raise
            
            logger.info(
                f"Bulk add completed: {len(results['successful'])} successful, "
                f"{len(results['failed'])} failed, {len(results['skipped'])} skipped"
            )
            
            return results
    
    # Removed log_timing decorator
    async def transfer_ownership(
        self,
        *,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        from_user_id: UUID,
        to_user_id: UUID,
        keep_as_member: bool = True
    ) -> bool:
        """
        Transfer ownership of an account or workspace.
        
        Args:
            account_id: Account ID (if transferring account)
            workspace_id: Workspace ID (if transferring workspace)
            from_user_id: Current owner
            to_user_id: New owner
            keep_as_member: Keep previous owner as admin
            
        Returns:
            True if transferred
        """
        with self.log_context:
            if not account_id and not workspace_id:
                raise ValidationException("Either account_id or workspace_id must be provided")
            
            logger.info(
                f"Transferring ownership from {from_user_id} to {to_user_id}"
            )
            
            async with DatabaseContext(self.session) as db_session:
                if account_id:
                    membership_repo = AccountMembershipRepository(
                        db_session,
                        current_user_id=self.current_user_id,
                        request_id=self.request_id
                    )
                    
                    # Update current owner to admin if keeping
                    if keep_as_member:
                        await membership_repo.update_member_role(
                            account_id=account_id,
                            user_id=from_user_id,
                            new_role="admin"
                        )
                    else:
                        await membership_repo.remove_member(
                            account_id=account_id,
                            user_id=from_user_id,
                            reason="Ownership transferred"
                        )
                    
                    # Update new owner
                    await membership_repo.update_member_role(
                        account_id=account_id,
                        user_id=to_user_id,
                        new_role="owner"
                    )
                    
                else:
                    # Workspace ownership is handled through roles
                    workspace_membership_repo = WorkspaceMembershipRepository(
                        db_session,
                        current_user_id=self.current_user_id,
                        request_id=self.request_id
                    )
                    
                    # Update roles
                    if keep_as_member:
                        await workspace_membership_repo.update_member_role(
                            workspace_id=workspace_id,
                            user_id=from_user_id,
                            new_role="admin"
                        )
                    else:
                        await workspace_membership_repo.remove_member(
                            workspace_id=workspace_id,
                            user_id=from_user_id,
                            reason="Ownership transferred"
                        )
                    
                    # Make new user admin (workspaces don't have owners)
                    await workspace_membership_repo.update_member_role(
                        workspace_id=workspace_id,
                        user_id=to_user_id,
                        new_role="admin"
                    )
                
                await db_session.commit()
                
                logger.info(f"Ownership transferred successfully")
                return True
    
    # ============= Query Methods =============
    
    # Removed log_timing decorator
    async def get_user_memberships(
        self,
        user_id: Optional[UUID] = None
    ) -> Dict[str, Any]:
        """
        Get all memberships for a user.
        
        Args:
            user_id: User ID (defaults to current user)
            
        Returns:
            Dictionary with account and workspace memberships
        """
        with self.log_context:
            if not user_id:
                user_id = self.current_user_id
            
            logger.info(f"Getting all memberships for user {user_id}")
            
            async with DatabaseContext(self.session) as db_session:
                # Get account memberships
                account_membership_repo = AccountMembershipRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                account_memberships = await account_membership_repo.get_user_accounts(user_id)
                
                # Get workspace memberships
                workspace_membership_repo = WorkspaceMembershipRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                workspace_memberships = await workspace_membership_repo.get_user_workspaces(user_id)
                
                result = {
                    "user_id": str(user_id),
                    "account_memberships": [
                        {
                            "account_id": str(m.account_id),
                            "role": m.role,
                            "joined_at": m.joined_at.isoformat() if m.joined_at else None,
                            "is_active": m.is_active
                        }
                        for m in account_memberships
                    ],
                    "workspace_memberships": [
                        {
                            "workspace_id": str(w.id),
                            "workspace_name": w.name,
                            "role": None,  # Role would come from membership
                            "is_active": w.is_active
                        }
                        for w in workspace_memberships
                    ]
                }
                
                logger.info(
                    f"Found {len(account_memberships)} account memberships "
                    f"and {len(workspace_memberships)} workspace memberships"
                )
                
                return result
    
    # Removed log_timing decorator
    async def check_membership(
        self,
        user_id: UUID,
        *,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Check if a user is a member of an account or workspace.
        
        Args:
            user_id: User ID
            account_id: Account to check
            workspace_id: Workspace to check
            
        Returns:
            Membership details or None
        """
        with self.log_context:
            async with DatabaseContext(self.session) as db_session:
                if account_id:
                    repo = AccountMembershipRepository(
                        db_session,
                        current_user_id=self.current_user_id,
                        request_id=self.request_id
                    )
                    membership = await repo.get_membership(account_id, user_id)
                    
                    if membership:
                        return {
                            "type": "account",
                            "id": str(account_id),
                            "role": membership.role,
                            "is_active": membership.is_active,
                            "joined_at": membership.joined_at.isoformat() if membership.joined_at else None
                        }
                
                if workspace_id:
                    repo = WorkspaceMembershipRepository(
                        db_session,
                        current_user_id=self.current_user_id,
                        request_id=self.request_id
                    )
                    membership = await repo.get_membership(workspace_id, user_id)
                    
                    if membership:
                        return {
                            "type": "workspace",
                            "id": str(workspace_id),
                            "role": membership.role,
                            "is_active": membership.is_active,
                            "joined_at": membership.joined_at.isoformat() if membership.joined_at else None
                        }
                
                return None
    
    # ============= Clean Architecture Methods =============
    
    async def add_account_member_clean(
        self,
        data: Dict[str, Any]
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Add a user to an account (clean architecture method).
        
        Args:
            data: Request data containing account_id, user_id, role, etc.
            
        Returns:
            ServiceResult containing membership data
        """
        try:
            membership = await self.add_account_member(
                account_id=UUID(data["account_id"]),
                user_id=UUID(data["user_id"]),
                role=data.get("role", "member"),
                permissions=data.get("permissions"),
                auto_add_to_default_workspace=data.get("auto_add_to_default_workspace", True)
            )
            
            return ServiceResult(
                success=True,
                status=ServiceResultStatus.CREATED,
                message="User added to account successfully",
                data={
                    "membership_id": str(membership.id),
                    "account_id": str(membership.account_id),
                    "user_id": str(membership.user_id),
                    "role": membership.role,
                    "is_active": membership.is_active,
                    "joined_at": membership.joined_at.isoformat() if membership.joined_at else None
                }
            )
            
        except ValidationException as e:
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.VALIDATION_ERROR,
                message=str(e),
                errors=[str(e)]
            )
        except ResourceNotFoundException as e:
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.NOT_FOUND,
                message=str(e),
                errors=[str(e)]
            )
        except DuplicateResourceException as e:
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.ALREADY_EXISTS,
                message=str(e),
                errors=[str(e)]
            )
        except Exception as e:
            logger.error(f"Unexpected error in add_account_member_clean: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.SERVER_ERROR,
                message="Failed to add user to account",
                errors=["Internal server error"]
            )
    
    async def add_workspace_member_clean(
        self,
        data: Dict[str, Any]
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Add a user to a workspace (clean architecture method).
        
        Args:
            data: Request data containing workspace_id, user_id, role, etc.
            
        Returns:
            ServiceResult containing membership data
        """
        try:
            membership = await self.add_workspace_member(
                workspace_id=UUID(data["workspace_id"]),
                user_id=UUID(data["user_id"]),
                role=data.get("role", "member"),
                permissions=data.get("permissions")
            )
            
            return ServiceResult(
                success=True,
                status=ServiceResultStatus.CREATED,
                message="User added to workspace successfully",
                data={
                    "membership_id": str(membership.id),
                    "workspace_id": str(membership.workspace_id),
                    "user_id": str(membership.user_id),
                    "role": membership.role,
                    "is_active": membership.is_active,
                    "joined_at": membership.joined_at.isoformat() if membership.joined_at else None
                }
            )
            
        except ValidationException as e:
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.VALIDATION_ERROR,
                message=str(e),
                errors=[str(e)]
            )
        except ResourceNotFoundException as e:
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.NOT_FOUND,
                message=str(e),
                errors=[str(e)]
            )
        except DuplicateResourceException as e:
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.ALREADY_EXISTS,
                message=str(e),
                errors=[str(e)]
            )
        except Exception as e:
            logger.error(f"Unexpected error in add_workspace_member_clean: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.SERVER_ERROR,
                message="Failed to add user to workspace",
                errors=["Internal server error"]
            )
    
    async def remove_account_member_clean(
        self,
        data: Dict[str, Any]
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Remove a user from an account (clean architecture method).
        
        Args:
            data: Request data containing account_id, user_id, etc.
            
        Returns:
            ServiceResult with operation result
        """
        try:
            removed = await self.remove_account_member(
                account_id=UUID(data["account_id"]),
                user_id=UUID(data["user_id"]),
                reason=data.get("reason"),
                remove_from_workspaces=data.get("remove_from_workspaces", True)
            )
            
            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message="User removed from account successfully",
                data={"removed": removed}
            )
            
        except ValidationException as e:
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.VALIDATION_ERROR,
                message=str(e),
                errors=[str(e)]
            )
        except ResourceNotFoundException as e:
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.NOT_FOUND,
                message=str(e),
                errors=[str(e)]
            )
        except Exception as e:
            logger.error(f"Unexpected error in remove_account_member_clean: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.SERVER_ERROR,
                message="Failed to remove user from account",
                errors=["Internal server error"]
            )
    
    async def remove_workspace_member_clean(
        self,
        data: Dict[str, Any]
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Remove a user from a workspace (clean architecture method).
        
        Args:
            data: Request data containing workspace_id, user_id, etc.
            
        Returns:
            ServiceResult with operation result
        """
        try:
            removed = await self.remove_workspace_member(
                workspace_id=UUID(data["workspace_id"]),
                user_id=UUID(data["user_id"]),
                reason=data.get("reason")
            )
            
            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message="User removed from workspace successfully",
                data={"removed": removed}
            )
            
        except ResourceNotFoundException as e:
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.NOT_FOUND,
                message=str(e),
                errors=[str(e)]
            )
        except Exception as e:
            logger.error(f"Unexpected error in remove_workspace_member_clean: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.SERVER_ERROR,
                message="Failed to remove user from workspace",
                errors=["Internal server error"]
            )
    
    async def get_user_memberships_clean(
        self,
        data: Dict[str, Any]
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get all memberships for a user (clean architecture method).
        
        Args:
            data: Request data containing optional user_id
            
        Returns:
            ServiceResult containing membership data
        """
        try:
            user_id = UUID(data["user_id"]) if data.get("user_id") else None
            memberships = await self.get_user_memberships(user_id)
            
            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message="User memberships retrieved successfully",
                data=memberships
            )
            
        except Exception as e:
            logger.error(f"Unexpected error in get_user_memberships_clean: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.SERVER_ERROR,
                message="Failed to retrieve user memberships",
                errors=["Internal server error"]
            )
    
    async def check_membership_clean(
        self,
        data: Dict[str, Any]
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Check if a user is a member (clean architecture method).
        
        Args:
            data: Request data containing user_id and account_id/workspace_id
            
        Returns:
            ServiceResult containing membership check result
        """
        try:
            user_id = UUID(data["user_id"])
            account_id = UUID(data["account_id"]) if data.get("account_id") else None
            workspace_id = UUID(data["workspace_id"]) if data.get("workspace_id") else None
            
            membership = await self.check_membership(
                user_id=user_id,
                account_id=account_id,
                workspace_id=workspace_id
            )
            
            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message="Membership check completed",
                data={
                    "is_member": membership is not None,
                    "membership": membership
                }
            )
            
        except Exception as e:
            logger.error(f"Unexpected error in check_membership_clean: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.SERVER_ERROR,
                message="Failed to check membership",
                errors=["Internal server error"]
            )
    
    async def bulk_add_members_clean(
        self,
        data: Dict[str, Any]
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Add multiple users to an account or workspace (clean architecture method).
        
        Args:
            data: Request data for bulk operation
            
        Returns:
            ServiceResult containing bulk operation results
        """
        try:
            account_id = UUID(data["account_id"]) if data.get("account_id") else None
            workspace_id = UUID(data["workspace_id"]) if data.get("workspace_id") else None
            user_ids = [UUID(uid) for uid in data["user_ids"]]
            role = data.get("role", "member")
            skip_errors = data.get("skip_errors", True)
            
            results = await self.bulk_add_members(
                account_id=account_id,
                workspace_id=workspace_id,
                user_ids=user_ids,
                role=role,
                skip_errors=skip_errors
            )
            
            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message="Bulk add members completed",
                data=results
            )
            
        except ValidationException as e:
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.VALIDATION_ERROR,
                message=str(e),
                errors=[str(e)]
            )
        except Exception as e:
            logger.error(f"Unexpected error in bulk_add_members_clean: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.SERVER_ERROR,
                message="Failed to bulk add members",
                errors=["Internal server error"]
            )