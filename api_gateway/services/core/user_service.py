"""
User Service - Business logic for user management
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.core import User, UserStatus, UserRole, RoleScope
from core_platform.data_layer.core_repository.user_repository import UserRepository
from core_platform.data_layer.core_repository.user_role_repository import UserRoleRepository
from core_platform.auth import hash_password, verify_password


class UserService:
    """Service for user management operations"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.user_repo = UserRepository(session)
        self.user_role_repo = UserRoleRepository(session)
    
    async def create_user(
        self,
        email: str,
        first_name: str,
        last_name: str,
        password: Optional[str] = None,
        username: Optional[str] = None,
        display_name: Optional[str] = None,
        avatar_url: Optional[str] = None,
        sso_provider: Optional[str] = None,
        sso_id: Optional[str] = None,
        auto_verify_email: bool = False,
        initial_role_id: Optional[UUID] = None,
        initial_account_id: Optional[UUID] = None
    ) -> User:
        """
        Create a new user with optional initial role assignment.
        
        Args:
            email: User email
            first_name: First name
            last_name: Last name
            password: Optional password (will be hashed)
            username: Optional username
            display_name: Optional display name
            avatar_url: Optional avatar URL
            sso_provider: Optional SSO provider
            sso_id: Optional SSO ID
            auto_verify_email: Whether to auto-verify email
            initial_role_id: Optional initial role to assign
            initial_account_id: Optional account for initial role
            
        Returns:
            Created user
            
        Raises:
            ValueError: If email or username already exists
        """
        # Hash password if provided
        password_hash = None
        if password:
            password_hash = hash_password(password)
        
        # Determine initial status
        status = UserStatus.ACTIVE if auto_verify_email else UserStatus.PENDING
        
        # Create user
        user = await self.user_repo.create_user(
            email=email,
            first_name=first_name,
            last_name=last_name,
            password_hash=password_hash,
            username=username,
            display_name=display_name,
            avatar_url=avatar_url,
            status=status,
            sso_provider=sso_provider,
            sso_id=sso_id
        )
        
        # Auto-verify email if requested
        if auto_verify_email:
            user = await self.user_repo.verify_email(user.id)
        
        # Assign initial role if provided
        if initial_role_id and initial_account_id:
            try:
                await self.user_role_repo.assign_role(
                    user_id=user.id,
                    role_id=initial_role_id,
                    scope=RoleScope.ACCOUNT,
                    account_id=initial_account_id
                )
            except Exception:
                # Log error but don't fail user creation
                pass
        
        return user
    
    async def get_user(
        self,
        user_id: Optional[UUID] = None,
        email: Optional[str] = None,
        username: Optional[str] = None
    ) -> Optional[User]:
        """
        Get a user by ID, email, or username.
        
        Args:
            user_id: Optional user ID
            email: Optional email
            username: Optional username
            
        Returns:
            User if found, None otherwise
        """
        if user_id:
            return await self.user_repo.get_by_id(user_id)
        elif email:
            return await self.user_repo.get_by_email(email)
        elif username:
            return await self.user_repo.get_by_username(username)
        
        return None
    
    async def update_user(
        self,
        user_id: UUID,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        display_name: Optional[str] = None,
        avatar_url: Optional[str] = None,
        username: Optional[str] = None,
        preferences: Optional[Dict[str, Any]] = None,
        notification_settings: Optional[Dict[str, Any]] = None
    ) -> Optional[User]:
        """
        Update user profile information.
        
        Args:
            user_id: User ID
            first_name: Optional new first name
            last_name: Optional new last name
            display_name: Optional new display name
            avatar_url: Optional new avatar URL
            username: Optional new username
            preferences: Optional new preferences
            notification_settings: Optional new notification settings
            
        Returns:
            Updated user if found
        """
        return await self.user_repo.update_user(
            user_id=user_id,
            first_name=first_name,
            last_name=last_name,
            display_name=display_name,
            avatar_url=avatar_url,
            username=username,
            preferences=preferences,
            notification_settings=notification_settings
        )
    
    async def change_password(
        self,
        user_id: UUID,
        current_password: str,
        new_password: str
    ) -> bool:
        """
        Change user password.
        
        Args:
            user_id: User ID
            current_password: Current password
            new_password: New password
            
        Returns:
            True if password changed, False if current password incorrect
        """
        user = await self.user_repo.get_by_id(user_id)
        if not user or not user.password_hash:
            return False
        
        # Verify current password
        if not verify_password(current_password, user.password_hash):
            return False
        
        # Update password
        user.password_hash = hash_password(new_password)
        user.updated_at = datetime.now(timezone.utc)
        
        await self.session.commit()
        
        return True
    
    async def reset_password(
        self,
        user_id: UUID,
        new_password: str
    ) -> bool:
        """
        Reset user password (admin action or password recovery).
        
        Args:
            user_id: User ID
            new_password: New password
            
        Returns:
            True if password reset, False if user not found
        """
        user = await self.user_repo.get_by_id(user_id)
        if not user:
            return False
        
        user.password_hash = hash_password(new_password)
        user.failed_login_attempts = 0
        user.locked_until = None
        user.updated_at = datetime.now(timezone.utc)
        
        await self.session.commit()
        
        return True
    
    async def update_user_status(
        self,
        user_id: UUID,
        status: UserStatus,
        reason: Optional[str] = None
    ) -> Optional[User]:
        """
        Update user account status.
        
        Args:
            user_id: User ID
            status: New status
            reason: Optional reason for status change
            
        Returns:
            Updated user if found
        """
        user = await self.user_repo.update_user_status(user_id, status)
        
        if user and reason:
            # Could log the reason or store in audit log
            pass
        
        return user
    
    async def verify_email(
        self,
        user_id: UUID,
        verification_token: Optional[str] = None
    ) -> bool:
        """
        Verify user email address.
        
        Args:
            user_id: User ID
            verification_token: Optional verification token
            
        Returns:
            True if verified, False otherwise
        """
        # In a real implementation, would verify the token
        user = await self.user_repo.verify_email(user_id)
        
        if user and user.status == UserStatus.PENDING:
            # Activate user after email verification
            await self.user_repo.update_user_status(user_id, UserStatus.ACTIVE)
        
        return user is not None
    
    async def authenticate_user(
        self,
        email: str,
        password: str,
        login_ip: Optional[str] = None
    ) -> Optional[User]:
        """
        Authenticate user with email and password.
        
        Args:
            email: User email
            password: Password
            login_ip: Optional login IP address
            
        Returns:
            Authenticated user if successful, None otherwise
        """
        user = await self.user_repo.get_by_email(email)
        if not user or not user.password_hash:
            return None
        
        # Check if account is locked
        if user.locked_until and user.locked_until > datetime.now(timezone.utc):
            return None
        
        # Check if account is active
        if user.status not in [UserStatus.ACTIVE, UserStatus.PENDING]:
            return None
        
        # Verify password
        if not verify_password(password, user.password_hash):
            # Increment failed login attempts
            await self.user_repo.increment_failed_login(user.id)
            return None
        
        # Update login info
        if login_ip:
            await self.user_repo.update_login_info(user.id, login_ip)
        
        return user
    
    async def authenticate_sso(
        self,
        provider: str,
        sso_id: str,
        email: str,
        first_name: str,
        last_name: str,
        avatar_url: Optional[str] = None,
        login_ip: Optional[str] = None
    ) -> User:
        """
        Authenticate or create user via SSO.
        
        Args:
            provider: SSO provider name
            sso_id: SSO user ID
            email: User email
            first_name: First name
            last_name: Last name
            avatar_url: Optional avatar URL
            login_ip: Optional login IP address
            
        Returns:
            Authenticated user
        """
        # Try to find existing user by SSO
        user = await self.user_repo.get_by_sso(provider, sso_id)
        
        if not user:
            # Try to find by email
            user = await self.user_repo.get_by_email(email)
            
            if user:
                # Link SSO to existing user
                user.sso_provider = provider
                user.sso_id = sso_id
                await self.session.commit()
            else:
                # Create new user
                user = await self.user_repo.create_user(
                    email=email,
                    first_name=first_name,
                    last_name=last_name,
                    avatar_url=avatar_url,
                    status=UserStatus.ACTIVE,
                    sso_provider=provider,
                    sso_id=sso_id
                )
                # Auto-verify email for SSO users
                await self.user_repo.verify_email(user.id)
        
        # Update login info
        if login_ip:
            await self.user_repo.update_login_info(user.id, login_ip)
        
        return user
    
    async def list_users(
        self,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        status: Optional[UserStatus] = None,
        search_term: Optional[str] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[User]:
        """
        List users with optional filters.
        
        Args:
            account_id: Optional account filter
            workspace_id: Optional workspace filter
            status: Optional status filter
            search_term: Optional search term
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of users
        """
        if workspace_id:
            return await self.user_repo.get_users_by_workspace(
                workspace_id=workspace_id,
                status=status,
                limit=limit,
                offset=offset
            )
        elif account_id:
            return await self.user_repo.get_users_by_account(
                account_id=account_id,
                status=status,
                limit=limit,
                offset=offset
            )
        else:
            return await self.user_repo.search_users(
                search_term=search_term,
                status=status,
                limit=limit,
                offset=offset
            )
    
    async def delete_user(
        self,
        user_id: UUID,
        soft_delete: bool = True
    ) -> bool:
        """
        Delete a user.
        
        Args:
            user_id: User ID
            soft_delete: Whether to soft delete (default) or hard delete
            
        Returns:
            True if deleted, False if not found
        """
        if soft_delete:
            # Also revoke all roles when soft deleting
            await self.user_role_repo.revoke_all_roles(user_id)
            return await self.user_repo.soft_delete_user(user_id)
        else:
            return await self.user_repo.delete(user_id)
    
    async def get_user_stats(self, user_id: UUID) -> Dict[str, Any]:
        """
        Get comprehensive statistics for a user.
        
        Args:
            user_id: User ID
            
        Returns:
            Dictionary with user statistics
        """
        return await self.user_repo.get_user_stats(user_id)
    
    async def assign_role_to_user(
        self,
        user_id: UUID,
        role_id: UUID,
        scope: RoleScope,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        assigned_by: Optional[UUID] = None,
        expires_at: Optional[datetime] = None
    ) -> UserRole:
        """
        Assign a role to a user.
        
        Args:
            user_id: User ID
            role_id: Role ID
            scope: Role scope
            account_id: Account ID (required for account/workspace scopes)
            workspace_id: Workspace ID (required for workspace scope)
            assigned_by: ID of user who assigned the role
            expires_at: Optional expiration time
            
        Returns:
            Created user-role assignment
        """
        return await self.user_role_repo.assign_role(
            user_id=user_id,
            role_id=role_id,
            scope=scope,
            account_id=account_id,
            workspace_id=workspace_id,
            assigned_by=assigned_by,
            expires_at=expires_at
        )
    
    async def revoke_role_from_user(
        self,
        user_id: UUID,
        role_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> bool:
        """
        Revoke a role from a user.
        
        Args:
            user_id: User ID
            role_id: Role ID
            account_id: Optional account ID
            workspace_id: Optional workspace ID
            
        Returns:
            True if revoked, False if not found
        """
        return await self.user_role_repo.revoke_role(
            user_id=user_id,
            role_id=role_id,
            account_id=account_id,
            workspace_id=workspace_id
        )
    
    async def get_user_roles(
        self,
        user_id: UUID,
        scope: Optional[RoleScope] = None,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> List[UserRole]:
        """
        Get all roles for a user.
        
        Args:
            user_id: User ID
            scope: Optional scope filter
            account_id: Optional account filter
            workspace_id: Optional workspace filter
            
        Returns:
            List of user roles
        """
        return await self.user_role_repo.get_user_roles(
            user_id=user_id,
            scope=scope,
            account_id=account_id,
            workspace_id=workspace_id
        )
    
    async def transfer_user_roles(
        self,
        from_user_id: UUID,
        to_user_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> int:
        """
        Transfer all roles from one user to another.
        
        Args:
            from_user_id: Source user ID
            to_user_id: Target user ID
            account_id: Optional account to limit transfer to
            workspace_id: Optional workspace to limit transfer to
            
        Returns:
            Number of roles transferred
        """
        return await self.user_role_repo.transfer_roles(
            from_user_id=from_user_id,
            to_user_id=to_user_id,
            account_id=account_id,
            workspace_id=workspace_id
        )
    
    async def cleanup_expired_roles(self) -> int:
        """
        Remove all expired role assignments.
        
        Returns:
            Number of roles removed
        """
        return await self.user_role_repo.remove_expired_roles()