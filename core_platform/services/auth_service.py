"""
Authentication Service - Handles user authentication, token management, and user info.

Clean architecture implementation:
- Router → AuthService → UserRepository/TokenService → Entity
- No database access from routers
- Comprehensive authentication logic
"""

from __future__ import annotations
import asyncio
import logging
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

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
from core_platform.utils.token_utils import create_refresh_token, verify_refresh_token
from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.utils.transaction import transactional
from core_platform.utils.logging import get_logger
from core_platform.services.audit.event_store_service import EventStoreService
from core_platform.config import settings
from core_platform.services import ldap_service

logger = get_logger(__name__)

def _utcnow():
    """Get current UTC datetime"""
    return datetime.now(timezone.utc)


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

        # Initialize repositories (private for proper encapsulation)
        if session:
            self._user_repo = UserRepository(session)
            self._account_membership_repo = AccountMembershipRepository(session)
            self._workspace_membership_repo = WorkspaceMembershipRepository(session)

    def get_service_name(self) -> str:
        """Get service name for logging and identification."""
        return "AuthService"

    @transactional()
    async def authenticate(
        self,
        session: AsyncSession,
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
        ldap_enabled = getattr(settings, "LDAP_AUTH_ENABLED", False)
        fallback_enabled = getattr(settings, "LDAP_FALLBACK_TO_LOCAL", True)

        logger.info(
            f"[AUTH] Login attempt | identifier={email} | ldap_enabled={ldap_enabled} | fallback_to_local={fallback_enabled}"
        )

        try:
            user = None
            auth_method = "password"

            if ldap_enabled:
                logger.info(f"[AUTH] Step 1 → Trying LDAP/directory for: {email}")
                ldap_result = await asyncio.to_thread(ldap_service.verify_credentials, email, password)

                if ldap_result is not None:
                    email_from_ldap = (ldap_result.get("email") or email).strip().lower()
                    logger.info(
                        f"[AUTH] LDAP success | identifier={email} → directory_email={email_from_ldap} | looking up user in DB"
                    )
                    stmt = select(User).where(User.email == email_from_ldap)
                    result = await session.execute(stmt)
                    user = result.scalar_one_or_none()
                    if not user:
                        # User may have been created with employee ID (no LDAP resolution) — try lookup by original identifier
                        identifier_lower = email.strip().lower()
                        if identifier_lower != email_from_ldap:
                            stmt = select(User).where(User.email == identifier_lower)
                            result = await session.execute(stmt)
                            user = result.scalar_one_or_none()
                    if not user:
                        logger.warning(
                            f"[AUTH] LDAP verified but user not provisioned | directory_email={email_from_ldap}"
                        )
                        return {
                            "success": False,
                            "message": "User not provisioned. Contact your administrator."
                        }
                    logger.info(f"[AUTH] LDAP auth complete | user={user.email} | auth_method=ldap")
                    auth_method = "ldap"

                elif fallback_enabled:
                    logger.info(
                        f"[AUTH] LDAP returned no match for '{email}' → Step 2: trying local password fallback"
                    )
                    identifier_lower = email.strip().lower()
                    stmt = select(User).where(User.email == identifier_lower)
                    result = await session.execute(stmt)
                    user = result.scalar_one_or_none()

                    if not user:
                        logger.warning(f"[AUTH] Local fallback: user not found | identifier={email}")
                        return {"success": False, "message": "Invalid email or password"}

                    if not user.check_password(password):
                        logger.warning(f"[AUTH] Local fallback: wrong password | identifier={email}")
                        return {"success": False, "message": "Invalid email or password"}

                    logger.info(f"[AUTH] Local fallback success | user={user.email} | auth_method=local_password")
                    auth_method = "password"

                else:
                    logger.warning(
                        f"[AUTH] LDAP failed, local fallback disabled (LDAP_FALLBACK_TO_LOCAL=false) | identifier={email}"
                    )
                    return {"success": False, "message": "Invalid email or password"}

            else:
                logger.info(f"[AUTH] LDAP disabled → using local password auth | identifier={email}")
                stmt = select(User).where(User.email == email.lower())
                result = await session.execute(stmt)
                user = result.scalar_one_or_none()

                if not user:
                    logger.warning(f"[AUTH] Local auth: user not found | identifier={email}")
                    return {"success": False, "message": "Invalid email or password"}

                if not user.check_password(password):
                    logger.warning(f"[AUTH] Local auth: wrong password | identifier={email}")
                    return {"success": False, "message": "Invalid email or password"}

                logger.info(f"[AUTH] Local auth success | user={user.email} | auth_method=local_password")

            # Get user's authentication context (validates status, account, workspace)
            logger.debug(f"[AUTH] Resolving auth context | user={user.email} | account_slug={account_slug}")
            auth_context = await self._get_user_auth_context(session, user, account_slug)
            if not auth_context:
                logger.warning(f"[AUTH] Auth context failed (inactive account or no membership) | user={user.email}")
                return {
                    "success": False,
                    "message": "Account is not active or no valid account membership"
                }

            logger.info(
                f"[AUTH] Context OK | user={auth_context['user']['email']} | account={auth_context['account']['slug']} | auth_method={auth_method}"
            )

            # Get user roles and permissions for token
            logger.info(f"[AUTH] Fetching roles/permissions | user={auth_context['user']['email']} | account={auth_context['account']['slug']}")
            roles_and_perms = await self._get_user_roles_and_permissions(
                session=session,
                user_id=auth_context["user"]["id"],
                account_id=auth_context["account"]["id"]
            )

            # Create access token with complete user context including roles/permissions
            token_data = {
                "sub": str(auth_context["user"]["id"]),
                "email": auth_context["user"]["email"],
                "first_name": auth_context["user"]["first_name"],
                "last_name": auth_context["user"]["last_name"],
                "account_id": str(auth_context["account"]["id"]),
                "account_slug": auth_context["account"]["slug"],
                "roles": roles_and_perms["roles"],
                "permissions": roles_and_perms["permissions"]
            }

            logger.info(f"Token for {auth_context['user']['email']} includes roles: {roles_and_perms['roles'][:3]}..." if roles_and_perms['roles'] else f"Token for {auth_context['user']['email']} has NO roles")


            access_token = create_access_token(token_data)

            # Create refresh token with longer expiration (7 days)
            refresh_token = create_refresh_token(
                user_id=str(auth_context["user"]["id"]),
                email=auth_context["user"]["email"],
                username=auth_context["user"]["email"],  # Using email as username
                roles=[]  # Can be populated with actual roles if needed
            )

            # Update last login using update statement
            from sqlalchemy import update
            await session.execute(
                update(User)
                .where(User.id == user.id)
                .values(last_login_at=_utcnow())
            )
            await session.commit()

            logger.info(f"Authentication successful for: {email}")

            # Derive account_status for frontend UX
            try:
                # Get account membership to access account status
                account_membership = await self._get_user_account_membership(session, user.id, account_slug)
                raw_status = str(getattr(account_membership.account, "status", "")).lower() if account_membership else ""
            except Exception:
                raw_status = ""

            suspended_like_statuses = {"suspended", "inactive", "cancelled"}
            if raw_status in suspended_like_statuses:
                derived_account_status = "suspended"
            elif not roles_and_perms.get("roles"):
                # No roles assigned → treat as setup incomplete (minimal signup flow)
                derived_account_status = "setup_incomplete"
            else:
                derived_account_status = "active"

            # Emit audit event for successful login
            try:
                event_service = EventStoreService(session)
                await event_service.store_event(
                    event_type="auth.login_success",
                    entity_type="user",
                    entity_id=user.id,
                    account_id=auth_context["account"]["id"],
                    payload={
                        "user_id": str(user.id),
                        "email": email,
                        "account_slug": auth_context["account"]["slug"],
                        "account_id": str(auth_context["account"]["id"]),
                        "authentication_method": auth_method,
                        "roles_count": len(roles_and_perms.get("roles", [])),
                        "permissions_count": len(roles_and_perms.get("permissions", []))
                    },
                    actor_id=user.id,
                    metadata=None
                )
            except Exception as e:
                logger.warning(f"Failed to emit audit event for successful login: {e}")

            return {
                "success": True,
                "access_token": access_token,
                "refresh_token": refresh_token,
                "account_status": derived_account_status,
                **auth_context  # Include user, account, workspace dicts
            }

        except Exception as e:
            logger.error(f"Unexpected error during authentication for {email}: {str(e)}")
            return {
                "success": False,
                "message": "Authentication failed. Please try again."
            }

    @transactional()
    async def authenticate_sso_user(
        self,
        session: AsyncSession,
        email: str,
        account_slug: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Authenticate SSO user without password verification.
        Used for Azure SSO users who don't have passwords in our system.

        Args:
            email: User's email address
            account_slug: Optional account slug for multi-tenant

        Returns:
            Dictionary with success status, access_token, and user/account/workspace data
            Same structure as authenticate() method

        Raises:
            AuthenticationException: If authentication fails
        """
        logger.info(f"SSO authentication attempt for: {email}")

        try:
            # Find user by email
            stmt = select(User).where(User.email == email.lower())
            logger.debug(f"[SSO AUTH DEBUG] Finding user with email: {email.lower()}")
            result = await session.execute(stmt)
            user = result.scalar_one_or_none()

            if not user:
                logger.warning(f"SSO authentication failed - user not found: {email}")
                return {
                    "success": False,
                    "message": "User not found"
                }

            # Get user's authentication context (validates status, account, workspace)
            logger.debug(f"[SSO AUTH DEBUG] Getting auth context for user: {user.email}, account_slug: {account_slug}")
            auth_context = await self._get_user_auth_context(session, user, account_slug)
            if not auth_context:
                logger.warning(f"SSO authentication failed - invalid context for: {email}")
                return {
                    "success": False,
                    "message": "Account is not active or no valid account membership"
                }

            # Get user roles and permissions for token
            logger.info(f"Fetching roles/permissions for SSO user {auth_context['user']['email']} in account {auth_context['account']['slug']}")
            roles_and_perms = await self._get_user_roles_and_permissions(
                session=session,
                user_id=auth_context["user"]["id"],
                account_id=auth_context["account"]["id"]
            )

            # Create access token with complete user context including roles/permissions
            token_data = {
                "sub": str(auth_context["user"]["id"]),
                "email": auth_context["user"]["email"],
                "first_name": auth_context["user"]["first_name"],
                "last_name": auth_context["user"]["last_name"],
                "account_id": str(auth_context["account"]["id"]),
                "account_slug": auth_context["account"]["slug"],
                "roles": roles_and_perms["roles"],
                "permissions": roles_and_perms["permissions"]
            }

            logger.info(f"Token for SSO user {auth_context['user']['email']} includes roles: {roles_and_perms['roles'][:3]}..." if roles_and_perms['roles'] else f"Token for SSO user {auth_context['user']['email']} has NO roles")


            access_token = create_access_token(token_data)

            # Create refresh token with longer expiration (7 days)
            refresh_token = create_refresh_token(
                user_id=str(auth_context["user"]["id"]),
                email=auth_context["user"]["email"],
                username=auth_context["user"]["email"],  # Using email as username
                roles=[]  # Can be populated with actual roles if needed
            )

            # Update last login using update statement
            from sqlalchemy import update
            await session.execute(
                update(User)
                .where(User.id == user.id)
                .values(last_login_at=_utcnow())
            )
            await session.commit()

            logger.info(f"SSO authentication successful for: {email}")

            # Derive account_status for frontend UX (same logic as regular authenticate)
            try:
                # Get account membership to access account status
                account_membership = await self._get_user_account_membership(session, user.id, account_slug)
                raw_status = str(getattr(account_membership.account, "status", "")).lower() if account_membership else ""
            except Exception:
                raw_status = ""

            suspended_like_statuses = {"suspended", "inactive", "cancelled"}
            if raw_status in suspended_like_statuses:
                derived_account_status = "suspended"
            elif not roles_and_perms.get("roles"):
                # No roles assigned → treat as setup incomplete (minimal signup flow)
                derived_account_status = "setup_incomplete"
            else:
                derived_account_status = "active"

            # Emit audit event for successful SSO login
            try:
                event_service = EventStoreService(session)
                await event_service.store_event(
                    event_type="auth.login_success",
                    entity_type="user",
                    entity_id=user.id,
                    account_id=auth_context["account"]["id"],
                    payload={
                        "user_id": str(user.id),
                        "email": email,
                        "account_slug": auth_context["account"]["slug"],
                        "account_id": str(auth_context["account"]["id"]),
                        "authentication_method": "sso",
                        "roles_count": len(roles_and_perms.get("roles", [])),
                        "permissions_count": len(roles_and_perms.get("permissions", []))
                    },
                    actor_id=user.id,
                    metadata=None
                )
            except Exception as e:
                logger.warning(f"Failed to emit audit event for successful SSO login: {e}")

            return {
                "success": True,
                "access_token": access_token,
                "refresh_token": refresh_token,
                "account_status": derived_account_status,
                **auth_context  # Include user, account, workspace dicts
            }

        except Exception as e:
            logger.error(f"Unexpected error during SSO authentication for {email}: {str(e)}")
            return {
                "success": False,
                "message": "SSO authentication failed. Please try again."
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

        if not self.session:
            return {
                "success": False,
                "message": "Database session not available"
            }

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
            account_membership = await self._get_user_account_membership(self.session, user.id)
            if not account_membership:
                return {
                    "success": False,
                    "message": "No active account membership"
                }

            account = account_membership.account

            # Get workspace (optional)
            workspace = await self._get_account_workspace(self.session, account.id)
            if not workspace:
                logger.info(f"No workspace found for account: {account.slug} - refreshing token without workspace")

            # Get user roles and permissions for refreshed token
            logger.info(f"Fetching roles/permissions for user {user.email} during token refresh")
            roles_and_perms = await self._get_user_roles_and_permissions(
                session=self.session,
                user_id=user.id,
                account_id=account.id
            )

            # Create new token with same data including roles/permissions
            token_data = {
                "sub": str(user.id),
                "email": user.email,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "account_id": str(account.id),
                "account_slug": account.slug,
                "roles": roles_and_perms["roles"],
                "permissions": roles_and_perms["permissions"]
            }

            logger.info(f"Refreshed token for {user.email} includes roles: {roles_and_perms['roles'][:3]}..." if roles_and_perms['roles'] else f"Refreshed token for {user.email} has NO roles")

            # Workspace context removed from JWT - account-level auth only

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

    async def refresh_token_with_validation(self, refresh_token: str) -> Dict[str, Any]:
        """
        Refresh access token using refresh token validation.

        This method validates the refresh token and extracts user info from it,
        then generates a new access token.

        Args:
            refresh_token: JWT refresh token to validate

        Returns:
            Dictionary with success status and new access token
        """
        logger.info("Validating refresh token")

        if not self.session:
            return {
                "success": False,
                "message": "Database session not available"
            }

        try:
            # Verify and decode the refresh token
            payload = verify_refresh_token(refresh_token)
            if not payload:
                logger.warning("Invalid or expired refresh token")
                return {
                    "success": False,
                    "message": "Invalid or expired refresh token"
                }

            # Extract user_id from the refresh token
            user_id_str = payload.get("sub")
            if not user_id_str:
                logger.error("Refresh token missing user_id")
                return {
                    "success": False,
                    "message": "Invalid refresh token format"
                }

            try:
                user_id = UUID(user_id_str)
            except (ValueError, TypeError):
                logger.error(f"Invalid user_id in refresh token: {user_id_str}")
                return {
                    "success": False,
                    "message": "Invalid refresh token format"
                }

            # Get user from database
            stmt = select(User).where(User.id == user_id)
            result = await self.session.execute(stmt)
            user = result.scalar_one_or_none()

            if not user:
                logger.warning(f"User not found for refresh token: {user_id}")
                return {
                    "success": False,
                    "message": "User not found"
                }

            # Get user's authentication context (validates status, account, workspace)
            auth_context = await self._get_user_auth_context(self.session, user)
            if not auth_context:
                logger.warning(f"Invalid auth context for refresh: {user.email}")
                return {
                    "success": False,
                    "message": "User account is not active or no valid account membership"
                }

            # Create new access token with user context
            token_data = {
                "sub": str(auth_context["user"]["id"]),
                "email": auth_context["user"]["email"],
                "first_name": auth_context["user"]["first_name"],
                "last_name": auth_context["user"]["last_name"],
                "account_id": str(auth_context["account"]["id"]),
                "account_slug": auth_context["account"]["slug"]
            }


            access_token = create_access_token(token_data)

            logger.info(f"Token refreshed successfully for user: {user.email}")

            return {
                "success": True,
                "access_token": access_token,
                "expires_in": 3600  # 1 hour default
            }

        except Exception as e:
            logger.error(f"Error validating refresh token: {str(e)}", exc_info=True)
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

        if not self.session:
            return {"accounts": []}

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

        # Emit audit event for logout
        if self.session:
            try:
                # Get user to find account_id
                user_repo = UserRepository(self.session)
                user = await user_repo.get_by_id(user_id)

                if user and user.account_id:
                    event_service = EventStoreService(self.session)
                    await event_service.store_event(
                        event_type="auth.logout",
                        entity_type="user",
                        entity_id=user_id,
                        account_id=user.account_id,
                        payload={
                            "user_id": str(user_id),
                            "email": user.email
                        },
                        actor_id=user_id,
                        metadata=None
                    )
            except Exception as e:
                logger.warning(f"Failed to emit audit event for logout: {e}")

        # For now, logout is client-side token removal
        # In the future, we could implement server-side token blacklisting

        return {
            "success": True,
            "message": "Logged out successfully"
        }

    async def _get_user_roles_and_permissions(
        self,
        session: AsyncSession,
        user_id: UUID,
        account_id: UUID
    ) -> Dict[str, List[str]]:
        """
        Get user's roles and permissions for token inclusion.

        Includes:
        - Default permissions (granted to all authenticated users)
        - Role-based permissions (from user's assigned roles)

        Args:
            session: Database session
            user_id: User's UUID
            account_id: Account's UUID

        Returns:
            Dictionary with roles and permissions lists
        """
        try:
            from core_platform.repositories.core.user_role import UserRoleRepository
            from core_platform.configuration.default_permissions import get_default_permissions

            # Get user roles and permissions
            user_role_repo = UserRoleRepository(session)

            # Get roles
            roles = await user_role_repo.get_user_roles(
                user_id=user_id,
                account_id=account_id,
                include_inherited=True
            )

            # Get role-based permissions
            permissions = await user_role_repo.get_user_permissions(
                user_id=user_id,
                account_id=account_id
            )

            role_names: List[str] = [str(role.slug) for role in roles]
            permission_keys: List[str] = [str(perm.key) for perm in permissions]

            # Add default permissions that all authenticated users get
            default_permissions = get_default_permissions()

            # Combine role-based + default permissions (remove duplicates)
            all_permissions = list(set(permission_keys + default_permissions))

            # Log at INFO level for better visibility
            if role_names:
                logger.info(f"User {user_id} has roles: {role_names}")
            else:
                logger.warning(f"User {user_id} has NO roles assigned for account {account_id}")

            logger.info(
                f"User {user_id} permissions: {len(all_permissions)} total "
                f"({len(default_permissions)} default + {len(permission_keys)} role-based)"
            )
            logger.debug(f"Default permissions: {default_permissions}")
            logger.debug(f"Role-based permissions: {permission_keys}")

            return {
                "roles": role_names,
                "permissions": all_permissions
            }

        except Exception as e:
            logger.error(f"Error fetching user roles/permissions for {user_id}: {e}")
            # Even on error, return default permissions so user can navigate
            from core_platform.configuration.default_permissions import get_default_permissions
            return {
                "roles": [],
                "permissions": get_default_permissions()
            }

    # Private helper methods

    async def _get_user_auth_context(
        self,
        session: AsyncSession,
        user: User,
        account_slug: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Get complete authentication context for a user including account and workspace.

        Args:
            session: Database session
            user: User entity
            account_slug: Optional account slug to filter by

        Returns:
            Dictionary with user, account, and workspace data or None if invalid
        """
        # Check if user is active
        if user.status != "active":
            logger.warning(f"Inactive user: {user.email}")
            return None

        # Get user's account membership
        account_membership = await self._get_user_account_membership(session, user.id, account_slug)
        if not account_membership:
            logger.warning(f"No active account membership for user: {user.email}")
            return None

        account = account_membership.account

        # Get workspace for the account (optional - user can login without workspace)
        workspace = await self._get_account_workspace(session, account.id)
        if not workspace:
            logger.info(f"No workspace found for account: {account.slug} - user can create one after login")

        response = {
            "user": {
                "id": user.id,
                "email": user.email,
                "first_name": user.first_name,
                "last_name": user.last_name
            },
            "account": {
                "id": account.id,
                "slug": account.slug,
                "name": account.name,
                "status": account.status  # Include account status for setup detection
            }
        }

        # Add workspace info if available
        if workspace:
            response["workspace"] = {
                "id": workspace.id,
                "slug": workspace.slug,
                "name": workspace.name
            }
        else:
            response["workspace"] = None

        return response

    async def _get_user_account_membership(
        self,
        session: AsyncSession,
        user_id: UUID,
        account_slug: Optional[str] = None
    ) -> Optional[AccountMembership]:
        """
        Get user's account membership, optionally filtered by account slug.

        Args:
            session: Database session
            user_id: User's UUID
            account_slug: Optional account slug filter

        Returns:
            AccountMembership or None
        """
        logger.debug(f"[AUTH DEBUG] Getting account membership for user_id: {user_id}, account_slug: {account_slug}")

        # Build base query
        stmt = select(AccountMembership).where(
            AccountMembership.user_id == user_id,
            AccountMembership.status == "active"
        )

        # If filtering by account slug, join with Account table
        if account_slug:
            # Use join and filter, but need to be careful with selectinload
            stmt = stmt.join(Account).where(Account.slug == account_slug)
            stmt = stmt.options(selectinload(AccountMembership.account))
        else:
            # Only use selectinload when not joining
            stmt = stmt.options(selectinload(AccountMembership.account))

        logger.debug(f"[AUTH DEBUG] Executing membership query")
        result = await session.execute(stmt)
        membership = result.scalars().first()

        if membership:
            logger.debug(f"[AUTH DEBUG] Found membership for account: {membership.account.slug if membership.account else 'N/A'}")
        else:
            logger.debug(f"[AUTH DEBUG] No active membership found")

        return membership

    async def _get_account_workspace(self, session: AsyncSession, account_id: UUID) -> Optional[Workspace]:
        """
        Get default or any workspace for an account.

        Args:
            session: Database session
            account_id: Account UUID

        Returns:
            Workspace or None
        """
        logger.debug(f"[AUTH DEBUG] Getting workspace for account_id: {account_id}")

        # Try to get default workspace first
        # Use .first() instead of scalar_one_or_none() to handle multiple defaults gracefully
        stmt = select(Workspace).where(
            Workspace.account_id == account_id,
            Workspace.is_default == True
        ).order_by(Workspace.created_at)  # Ensure deterministic result
        logger.debug(f"[AUTH DEBUG] Looking for default workspace")
        result = await session.execute(stmt)
        workspace = result.scalars().first()

        # If no default workspace, get any workspace for the account
        if not workspace:
            logger.debug(f"[AUTH DEBUG] No default workspace found, looking for any workspace")
            stmt = select(Workspace).where(
                Workspace.account_id == account_id
            ).order_by(Workspace.created_at).limit(1)
            result = await session.execute(stmt)
            workspace = result.scalars().first()

        if workspace:
            logger.debug(f"[AUTH DEBUG] Found workspace: {workspace.name} (id: {workspace.id})")
        else:
            logger.debug(f"[AUTH DEBUG] No workspace found for account")

        return workspace

    # ============= Clean Architecture Methods =============

    async def authenticate_clean(
        self,
        data: Dict[str, Any]
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Authenticate user and return access token (clean architecture method).

        Args:
            data: Request data containing email, password, optional account_slug

        Returns:
            ServiceResult containing authentication result with token and user data
        """
        try:
            email = data.get("email", "").strip()
            password = data.get("password", "")
            account_slug = data.get("account_slug")

            if not email or not password:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="Email and password are required",
                    errors=["Missing required fields"]
                )

            auth_result = await self.authenticate(email, password, account_slug)

            if auth_result["success"]:
                return ServiceResult(
                    success=True,
                    status=ServiceResultStatus.SUCCESS,
                    message="Authentication successful",
                    data=auth_result
                )
            else:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.UNAUTHORIZED,
                    message=auth_result.get("message", "Authentication failed"),
                    errors=[auth_result.get("message", "Invalid credentials")]
                )

        except AuthenticationException as e:
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.UNAUTHORIZED,
                message=str(e),
                errors=[str(e)]
            )
        except ValidationException as e:
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.VALIDATION_ERROR,
                message=str(e),
                errors=[str(e)]
            )
        except Exception as e:
            logger.error(f"Unexpected error in authenticate_clean: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.SERVER_ERROR,
                message="Authentication failed. Please try again.",
                errors=["Internal server error"]
            )

    async def refresh_token_clean(
        self,
        data: Dict[str, Any]
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Refresh user access token (clean architecture method).

        Args:
            data: Request data containing user_id and optional refresh_token

        Returns:
            ServiceResult containing new access token
        """
        try:
            user_id_str = data.get("user_id")
            refresh_token = data.get("refresh_token")

            if not user_id_str:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="User ID is required",
                    errors=["Missing user_id"]
                )

            try:
                user_id = UUID(user_id_str)
            except ValueError:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="Invalid user ID format",
                    errors=["Invalid UUID format"]
                )

            token_result = await self.refresh_token(user_id, refresh_token)

            if token_result["success"]:
                return ServiceResult(
                    success=True,
                    status=ServiceResultStatus.SUCCESS,
                    message="Token refreshed successfully",
                    data=token_result
                )
            else:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.UNAUTHORIZED,
                    message=token_result.get("message", "Failed to refresh token"),
                    errors=[token_result.get("message", "Token refresh failed")]
                )

        except Exception as e:
            logger.error(f"Unexpected error in refresh_token_clean: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.SERVER_ERROR,
                message="Failed to refresh token",
                errors=["Internal server error"]
            )

    async def get_user_info_clean(
        self,
        data: Dict[str, Any]
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get comprehensive user information (clean architecture method).

        Args:
            data: Request data containing user_id

        Returns:
            ServiceResult containing user information and account memberships
        """
        try:
            user_id_str = data.get("user_id")

            if not user_id_str:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="User ID is required",
                    errors=["Missing user_id"]
                )

            try:
                user_id = UUID(user_id_str)
            except ValueError:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="Invalid user ID format",
                    errors=["Invalid UUID format"]
                )

            user_info = await self.get_user_info(user_id)

            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message="User information retrieved successfully",
                data=user_info
            )

        except ResourceNotFoundException as e:
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.NOT_FOUND,
                message=str(e),
                errors=[str(e)]
            )
        except Exception as e:
            logger.error(f"Unexpected error in get_user_info_clean: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.SERVER_ERROR,
                message="Failed to retrieve user information",
                errors=["Internal server error"]
            )

    async def logout_clean(
        self,
        data: Dict[str, Any]
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Logout user (clean architecture method).

        Args:
            data: Request data containing user_id and optional refresh_token

        Returns:
            ServiceResult containing logout status
        """
        try:
            user_id_str = data.get("user_id")
            refresh_token = data.get("refresh_token")

            if not user_id_str:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="User ID is required",
                    errors=["Missing user_id"]
                )

            try:
                user_id = UUID(user_id_str)
            except ValueError:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="Invalid user ID format",
                    errors=["Invalid UUID format"]
                )

            logout_result = await self.logout(user_id, refresh_token)

            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message=logout_result.get("message", "Logged out successfully"),
                data=logout_result
            )

        except Exception as e:
            logger.error(f"Unexpected error in logout_clean: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.SERVER_ERROR,
                message="Logout failed",
                errors=["Internal server error"]
            )
