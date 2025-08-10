"""
Authentication Service - Core authentication logic with async support

This service handles authentication and authorization using repositories.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, List
from uuid import UUID

import bcrypt
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.core import User, UserStatus
from core_platform.repositories import UserRepository, UserRoleRepository
from core_platform.auth.exceptions import AuthenticationError, AuthorizationError
from api_gateway.services.core.token_service import TokenService


class AuthService:
    """Core authentication and authorization service with async support"""

    def __init__(self, session: AsyncSession):
        """
        Initialize auth service with async session.
        
        Args:
            session: Async database session
        """
        self.session = session
        self.user_repo = UserRepository(session)
        self.user_role_repo = UserRoleRepository(session)
        self.token_service = TokenService()

    async def authenticate_by_email(
        self, 
        email: str, 
        password: str
    ) -> Dict[str, Any]:
        """
        Authenticate user with email/password.
        
        Args:
            email: User email
            password: Plain text password
            
        Returns:
            Dictionary with token and user info
            
        Raises:
            AuthenticationError: If authentication fails
        """
        # Find user by email
        user = await self.user_repo.get_by_email(email.lower())
        if not user:
            raise AuthenticationError("Invalid credentials")

        # Verify password
        if not user.password_hash or not self._verify_password(password, user.password_hash):
            raise AuthenticationError("Invalid credentials")

        # Check if user is active
        if user.status != UserStatus.ACTIVE:
            raise AuthenticationError("User account is not active")

        # Check if account is locked
        if user.locked_until and user.locked_until > datetime.now(timezone.utc):
            raise AuthenticationError("Account is temporarily locked")

        # Get user roles
        user_roles = await self.user_role_repo.get_user_roles(user.id)
        
        # Create token with claims
        claims = {
            "email": user.email,
            "username": user.username,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "roles": await self._get_user_role_names(user.id),
            "permissions": await self._get_user_permissions(user.id),
        }
        
        # Add account information if user has roles
        if user_roles:
            # Get primary account (first account with roles)
            for role in user_roles:
                if role.account_id:
                    claims["account_id"] = str(role.account_id)
                    break

        # Create token
        token = self.token_service.create_token(str(user.id), claims)
        
        # Update login info
        await self.user_repo.update_login_info(
            user.id, 
            login_ip="0.0.0.0"  # Should be passed from request
        )

        return {
            "access_token": token,
            "token_type": "bearer",
            "user": {
                "id": str(user.id),
                "email": user.email,
                "username": user.username,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "roles": claims.get("roles", []),
                "account_id": claims.get("account_id"),
            },
        }

    async def authenticate_by_username(
        self, 
        username: str, 
        password: str
    ) -> Dict[str, Any]:
        """
        Authenticate user with username/password.
        
        Args:
            username: Username
            password: Plain text password
            
        Returns:
            Dictionary with token and user info
            
        Raises:
            AuthenticationError: If authentication fails
        """
        # Find user by username
        user = await self.user_repo.get_by_username(username)
        if not user:
            raise AuthenticationError("Invalid credentials")

        # Verify password
        if not user.password_hash or not self._verify_password(password, user.password_hash):
            # Increment failed login attempts
            await self.user_repo.increment_failed_login(user.id)
            raise AuthenticationError("Invalid credentials")

        # Check if user is active
        if user.status != UserStatus.ACTIVE:
            raise AuthenticationError("User account is not active")

        # Check if account is locked
        if user.locked_until and user.locked_until > datetime.now(timezone.utc):
            raise AuthenticationError("Account is temporarily locked")

        # Get user roles
        user_roles = await self.user_role_repo.get_user_roles(user.id)
        
        # Create token with claims
        claims = {
            "email": user.email,
            "username": user.username,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "roles": await self._get_user_role_names(user.id),
            "permissions": await self._get_user_permissions(user.id),
        }
        
        # Add account information if user has roles
        if user_roles:
            # Get primary account (first account with roles)
            for role in user_roles:
                if role.account_id:
                    claims["account_id"] = str(role.account_id)
                    break

        # Create token
        token = self.token_service.create_token(str(user.id), claims)
        
        # Update login info
        await self.user_repo.update_login_info(
            user.id, 
            login_ip="0.0.0.0"  # Should be passed from request
        )

        return {
            "access_token": token,
            "token_type": "bearer",
            "user": {
                "id": str(user.id),
                "email": user.email,
                "username": user.username,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "roles": claims.get("roles", []),
                "account_id": claims.get("account_id"),
            },
        }

    async def authorize(
        self, 
        token: str, 
        resource: str, 
        action: str,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> bool:
        """
        Check if token has permission for resource/action.
        
        Args:
            token: JWT token
            resource: Resource to check
            action: Action to check
            account_id: Optional account context
            workspace_id: Optional workspace context
            
        Returns:
            True if authorized, False otherwise
        """
        try:
            payload = self.token_service.verify_token(token)
            permissions = payload.get("permissions", [])

            # Check for exact permission match
            permission_string = f"{resource}:{action}"
            if permission_string in permissions:
                return True

            # Check for wildcard permissions
            if f"{resource}:*" in permissions:
                return True

            if "*:*" in permissions:  # Super admin
                return True
                
            # Check context-specific permissions if provided
            if account_id or workspace_id:
                user_id = UUID(payload.get("sub"))
                return await self.user_role_repo.check_user_permission(
                    user_id=user_id,
                    permission_slug=permission_string,
                    account_id=account_id,
                    workspace_id=workspace_id
                )

            return False

        except Exception:
            return False

    async def get_current_user(self, token: str) -> Optional[User]:
        """
        Get current user from token.
        
        Args:
            token: JWT token
            
        Returns:
            User if valid, None otherwise
        """
        try:
            payload = self.token_service.verify_token(token)
            user_id = payload.get("sub")

            if not user_id:
                return None

            return await self.user_repo.get_by_id(UUID(user_id))

        except Exception:
            return None

    async def refresh_token(self, token: str) -> Dict[str, Any]:
        """
        Refresh an existing token.
        
        Args:
            token: Current JWT token
            
        Returns:
            New token and user info
            
        Raises:
            AuthenticationError: If token is invalid
        """
        try:
            payload = self.token_service.verify_token(token)
            user_id = UUID(payload.get("sub"))
            
            # Get fresh user data
            user = await self.user_repo.get_by_id(user_id)
            if not user:
                raise AuthenticationError("User not found")
                
            if user.status != UserStatus.ACTIVE:
                raise AuthenticationError("User account is not active")
            
            # Get updated roles and permissions
            claims = {
                "email": user.email,
                "username": user.username,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "roles": await self._get_user_role_names(user.id),
                "permissions": await self._get_user_permissions(user.id),
            }
            
            # Get account information
            user_roles = await self.user_role_repo.get_user_roles(user.id)
            if user_roles:
                for role in user_roles:
                    if role.account_id:
                        claims["account_id"] = str(role.account_id)
                        break
            
            # Create new token
            new_token = self.token_service.create_token(str(user.id), claims)
            
            return {
                "access_token": new_token,
                "token_type": "bearer",
                "user": {
                    "id": str(user.id),
                    "email": user.email,
                    "username": user.username,
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "roles": claims.get("roles", []),
                    "account_id": claims.get("account_id"),
                },
            }
            
        except Exception as e:
            raise AuthenticationError(f"Failed to refresh token: {str(e)}")

    def _verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """
        Verify password against hash.
        
        Args:
            plain_password: Plain text password
            hashed_password: Bcrypt hash
            
        Returns:
            True if password matches
        """
        return bcrypt.checkpw(
            plain_password.encode("utf-8"), 
            hashed_password.encode("utf-8")
        )

    async def _get_user_permissions(self, user_id: UUID) -> List[str]:
        """
        Get all permissions for user through roles.
        
        Args:
            user_id: User ID
            
        Returns:
            List of permission strings
        """
        # Get user roles
        user_roles = await self.user_role_repo.get_user_roles(user_id)
        
        permissions = set()
        for user_role in user_roles:
            if user_role.role:
                # This would need to check role.permissions relationship
                # For now, return basic permissions based on role name
                role_name = user_role.role.name.lower()
                if "admin" in role_name:
                    permissions.add("*:*")
                elif "manager" in role_name:
                    permissions.update([
                        "capex:read",
                        "capex:write",
                        "capex:approve",
                        "aop:read",
                        "aop:write",
                    ])
                elif "viewer" in role_name:
                    permissions.update([
                        "capex:read",
                        "aop:read",
                    ])
                else:
                    permissions.update([
                        "capex:read",
                        "capex:write",
                        "aop:read",
                    ])

        return list(permissions)
    
    async def _get_user_role_names(self, user_id: UUID) -> List[str]:
        """
        Get role names for a user.
        
        Args:
            user_id: User ID
            
        Returns:
            List of role names
        """
        user_roles = await self.user_role_repo.get_user_roles(user_id)
        return [ur.role.name for ur in user_roles if ur.role]

    async def change_password(
        self,
        user_id: UUID,
        old_password: str,
        new_password: str
    ) -> bool:
        """
        Change user password.
        
        Args:
            user_id: User ID
            old_password: Current password
            new_password: New password
            
        Returns:
            True if successful
            
        Raises:
            AuthenticationError: If old password is incorrect
        """
        user = await self.user_repo.get_by_id(user_id)
        if not user:
            raise AuthenticationError("User not found")
        
        # Verify old password
        if not self._verify_password(old_password, user.password_hash):
            raise AuthenticationError("Current password is incorrect")
        
        # Hash new password
        new_hash = bcrypt.hashpw(
            new_password.encode("utf-8"),
            bcrypt.gensalt()
        ).decode("utf-8")
        
        # Update password
        await self.user_repo.update_user(
            user_id,
            password_hash=new_hash
        )
        
        return True