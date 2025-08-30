"""
Authentication Service - Handles user authentication, token management, and user info.

Clean architecture implementation:
- Router → AuthService → UserRepository/TokenService → Entity
- No database access from routers
- Comprehensive authentication logic
"""

from __future__ import annotations
from typing import Optional, Dict, List, Any, Tuple
from uuid import UUID
from datetime import datetime, timezone, timedelta
import logging

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from core_platform.repositories import UserRepository
from core_platform.repositories import AccountMembershipRepository
from core_platform.repositories import WorkspaceMembershipRepository

from core_platform.entities.core.user import User
from core_platform.entities.core.account import Account
from core_platform.entities.core.workspace import Workspace
from core_platform.entities.core.memberships import AccountMembership

from core_platform.exceptions.business import (
    ValidationException,
    ResourceNotFoundException,
    AuthenticationException,
    UnauthorizedException
)

from core_platform.services.token_service import create_access_token
from core_platform.services.base_service import BaseService

logger = logging.getLogger(__name__)


class AuthService(BaseService):
    """
    Authentication service for user login, token management, and user info.
    
    Provides:
    - User authentication with password verification
    - JWT token creation and refresh
    - User information retrieval
    - Account and workspace resolution
    - Logout functionality
    """

    def __init__(self, session: Optional[AsyncSession] = None):
        """
        Initialize authentication service.
        
        Args:
            session: Database session
        """
        super().__init__(session=session)
        
        # Initialize repositories
        if session:
            self.user_repo = UserRepository(session)
            self.account_membership_repo = AccountMembershipRepository(session)
            self.workspace_membership_repo = WorkspaceMembershipRepository(session)

    def get_service_name(self) -> str:
        """Get service name for logging and identification."""
        return "AuthService"

    async def authenticate(
        self,
        email: str,
        password: str,
        account_slug: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Authenticate user and return complete authentication result.
        
        Args:
            email: User's email address
            password: User's password
            account_slug: Optional account slug for multi-tenant
            
        Returns:
            Dictionary with success status, access_token, and user/account/workspace data
            
        Raises:
            AuthenticationException: If authentication fails
        """
        logger.info(f"Authentication attempt for: {email}")
        
        try:
            # Find user by email
            stmt = select(User).where(User.email == email.lower())
            result = await self.session.execute(stmt)
            user = result.scalar_one_or_none()
            
            if not user:
                logger.warning(f"Authentication failed - user not found: {email}")
                return {
                    "success": False,
                    "message": "Invalid email or password"
                }
            
            # Check password
            if not user.check_password(password):
                logger.warning(f"Authentication failed - invalid password for: {email}")
                return {
                    "success": False,
                    "message": "Invalid email or password"
                }
            
            # Check if user is active
            if user.status != "active":
                logger.warning(f"Authentication failed - inactive user: {email}")
                return {
                    "success": False,
                    "message": "Account is not active"
                }
            
            # Get user's account memberships
            account_membership = await self._get_user_account_membership(user.id, account_slug)
            if not account_membership:
                logger.warning(f"Authentication failed - no active account for: {email}")
                return {
                    "success": False,
                    "message": "No active account memberships"
                }
            
            account = account_membership.account
            
            # Get workspace for the account
            workspace = await self._get_account_workspace(account.id)
            if not workspace:
                logger.error(f"No workspace for account: {account.slug}")
                return {
                    "success": False,
                    "message": "Account has no workspace configured"
                }
            
            # Create access token with complete user context
            token_data = {
                "sub": str(user.id),
                "email": user.email,
                "account_id": str(account.id),
                "account_slug": account.slug,
                "workspace_id": str(workspace.id),
                "workspace_slug": workspace.slug
            }
            
            access_token = create_access_token(token_data)
            
            # Update last login
            user.last_login_at = datetime.utcnow()
            await self.session.commit()
            
            logger.info(f"Authentication successful for: {email}")
            
            return {
                "success": True,
                "access_token": access_token,
                "user": {
                    "id": user.id,
                    "email": user.email,
                    "first_name": user.first_name,
                    "last_name": user.last_name
                },
                "account": {
                    "id": account.id,
                    "slug": account.slug,
                    "name": account.name
                },
                "workspace": {
                    "id": workspace.id,
                    "slug": workspace.slug,
                    "name": workspace.name
                }
            }
            
        except Exception as e:
            logger.error(f"Unexpected error during authentication for {email}: {str(e)}")
            return {
                "success": False,
                "message": "Authentication failed. Please try again."
            }

    async def refresh_token(
        self,
        user_id: UUID,
        refresh_token: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Refresh user access token.
        
        Args:
            user_id: User's UUID
            refresh_token: Optional refresh token (for future use)
            
        Returns:
            Dictionary with success status and new access token
        """
        logger.info(f"Token refresh for user: {user_id}")
        
        try:
            # Get user
            stmt = select(User).where(User.id == user_id)
            result = await self.session.execute(stmt)
            user = result.scalar_one_or_none()
            
            if not user:
                return {
                    "success": False,
                    "message": "User not found"
                }
            
            # Get user's active account membership
            account_membership = await self._get_user_account_membership(user.id)
            if not account_membership:
                return {
                    "success": False,
                    "message": "No active account membership"
                }
            
            account = account_membership.account
            
            # Get workspace
            workspace = await self._get_account_workspace(account.id)
            if not workspace:
                return {
                    "success": False,
                    "message": "No workspace found"
                }
            
            # Create new token with same data
            token_data = {
                "sub": str(user.id),
                "email": user.email,
                "account_id": str(account.id),
                "account_slug": account.slug,
                "workspace_id": str(workspace.id),
                "workspace_slug": workspace.slug
            }
            
            access_token = create_access_token(token_data)
            
            return {
                "success": True,
                "access_token": access_token,
                "expires_in": 3600  # 1 hour default
            }
            
        except Exception as e:
            logger.error(f"Error refreshing token for user {user_id}: {str(e)}")
            return {
                "success": False,
                "message": "Failed to refresh token"
            }

    async def get_user_info(self, user_id: UUID) -> Dict[str, Any]:
        """
        Get comprehensive user information including accounts.
        
        Args:
            user_id: User's UUID
            
        Returns:
            Dictionary with user information and account memberships
        """
        logger.info(f"Getting user info for: {user_id}")
        
        try:
            # Get account memberships with accounts
            stmt = select(AccountMembership).where(
                AccountMembership.user_id == user_id,
                AccountMembership.status == "active"
            ).options(selectinload(AccountMembership.account))
            
            result = await self.session.execute(stmt)
            memberships = result.scalars().all()
            
            accounts = []
            for membership in memberships:
                accounts.append({
                    "id": str(membership.account.id),
                    "name": membership.account.name,
                    "slug": membership.account.slug
                })
            
            return {
                "accounts": accounts
            }
            
        except Exception as e:
            logger.error(f"Error getting user info for {user_id}: {str(e)}")
            return {"accounts": []}

    async def logout(
        self,
        user_id: UUID,
        refresh_token: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Logout user (for future token invalidation).
        
        Args:
            user_id: User's UUID
            refresh_token: Optional refresh token to invalidate
            
        Returns:
            Dictionary with success status
        """
        logger.info(f"Logout for user: {user_id}")
        
        # For now, logout is client-side token removal
        # In the future, we could implement server-side token blacklisting
        
        return {
            "success": True,
            "message": "Logged out successfully"
        }

    # Private helper methods
    
    async def _get_user_account_membership(
        self,
        user_id: UUID,
        account_slug: Optional[str] = None
    ) -> Optional[AccountMembership]:
        """
        Get user's account membership, optionally filtered by account slug.
        
        Args:
            user_id: User's UUID
            account_slug: Optional account slug filter
            
        Returns:
            AccountMembership or None
        """
        stmt = select(AccountMembership).where(
            AccountMembership.user_id == user_id,
            AccountMembership.status == "active"
        ).options(selectinload(AccountMembership.account))
        
        # Filter by account slug if provided
        if account_slug:
            stmt = stmt.join(Account).where(Account.slug == account_slug)
        
        result = await self.session.execute(stmt)
        membership = result.scalars().first()
        
        return membership
    
    async def _get_account_workspace(self, account_id: UUID) -> Optional[Workspace]:
        """
        Get default or any workspace for an account.
        
        Args:
            account_id: Account UUID
            
        Returns:
            Workspace or None
        """
        # Try to get default workspace first
        stmt = select(Workspace).where(
            Workspace.account_id == account_id,
            Workspace.is_default == True
        )
        result = await self.session.execute(stmt)
        workspace = result.scalar_one_or_none()
        
        # If no default workspace, get any workspace for the account
        if not workspace:
            stmt = select(Workspace).where(
                Workspace.account_id == account_id
            ).limit(1)
            result = await self.session.execute(stmt)
            workspace = result.scalar_one_or_none()
        
        return workspace