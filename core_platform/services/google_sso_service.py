"""
Google SSO Service - Handles Google OAuth authentication

Clean architecture implementation:
- Google token validation
- User creation/update from Google user info
- Integration with existing auth system
"""

from __future__ import annotations
from typing import Optional, Dict, List, Any
from uuid import UUID
from datetime import datetime, timezone
import logging
import json

import httpx
from jose import jwt, JWTError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload

from core_platform.repositories import UserRepository, AccountRepository
from core_platform.repositories import AccountMembershipRepository
from core_platform.repositories.core.user_role import UserRoleRepository
from core_platform.entities.core.user import User
from core_platform.entities.core.rbac import UserRole

from core_platform.exceptions.business import (
    ValidationException,
    ResourceNotFoundException,
    AuthenticationException,
    UnauthorizedException
)

from core_platform.services.token_service import create_access_token
from core_platform.utils.token_utils import create_refresh_token
from core_platform.services.base_service import BaseService
from core_platform.services.core.account_service import AccountService
from core_platform.services.auth_service import AuthService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.utils.transaction import transactional
from core_platform.utils.logging import get_logger
from core_platform.config import settings

logger = get_logger(__name__)


class GoogleSSOService(BaseService):
    """
    Google SSO service for handling Google OAuth authentication.

    Provides:
    - Google token validation
    - User creation/update from Google user info
    - Integration with existing authentication system
    - Account and workspace resolution
    """

    def __init__(self, session: Optional[AsyncSession] = None):
        """
        Initialize Google SSO service.

        Args:
            session: Database session
        """
        super().__init__(session=session)

        # Initialize repositories
        if session:
            self._user_repo = UserRepository(session)
            self._account_repo = AccountRepository(session)
            self._account_membership_repo = AccountMembershipRepository(session)
            self._user_role_repo = UserRoleRepository(session)

            # Initialize services
            self._account_service = AccountService(session)
            self._auth_service = AuthService(session)

    def get_service_name(self) -> str:
        return "GoogleSSOService"

    async def verify_google_token_and_get_user(
        self,
        session: AsyncSession,
        google_token: str,
        user_info: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Verify Google token and check if user exists in the system.
        Creates user if doesn't exist (ChatGPT-style auto-signup).

        Args:
            session: Database session
            google_token: Google access token or ID token
            user_info: Optional user information (if already fetched)

        Returns:
            Dictionary with verification result, user info, and tokens (if user exists)

        Raises:
            AuthenticationException: If token validation fails
        """
        logger.info("Google SSO token verification")

        try:
            # If user_info not provided, fetch it using access token
            if not user_info:
                user_info = await self._get_google_user_info(google_token)

            # Extract user information
            email = user_info.get("email")
            if not email:
                raise AuthenticationException("No email found in Google user info")

            email = email.lower()

            # Extract user details
            user_details = {
                "email": email,
                "first_name": user_info.get("given_name", ""),
                "last_name": user_info.get("family_name", ""),
                "google_id": user_info.get("id"),
                "picture": user_info.get("picture"),
                "display_name": user_info.get("name", ""),
            }

            # Find or create user
            user = await self._find_or_create_google_user(session, user_details, user_info)

            if not user:
                raise AuthenticationException("Failed to create or find user")

            # Authenticate user and get tokens
            auth_result = await self._auth_service.authenticate_sso_user(
                session=session,
                email=email,
                account_slug=None
            )

            if not auth_result.get("success"):
                return {
                    "success": False,
                    "user_exists": True,
                    "error": auth_result.get("message", "Authentication failed"),
                    "user_details": user_details
                }

            return {
                "success": True,
                "user_exists": True,
                "user": auth_result["user"],
                "account": auth_result["account"],
                "workspace": auth_result.get("workspace"),
                "account_status": auth_result.get("account_status"),
                "access_token": auth_result["access_token"],
                "refresh_token": auth_result.get("refresh_token", ""),
            }

        except AuthenticationException:
            raise
        except Exception as e:
            logger.error(f"Google SSO verification failed: {e}", exc_info=True)
            raise AuthenticationException(f"Google SSO verification failed: {str(e)}")

    async def _get_google_user_info(self, access_token: str) -> Dict[str, Any]:
        """
        Get user information from Google using access token.

        Args:
            access_token: Google OAuth access token

        Returns:
            Dictionary with user information

        Raises:
            AuthenticationException: If API call fails
        """
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(
                    "https://www.googleapis.com/oauth2/v2/userinfo",
                    headers={"Authorization": f"Bearer {access_token}"}
                )

                if response.status_code != 200:
                    error_msg = response.text
                    logger.error(f"Failed to get Google user info: {error_msg}")
                    raise AuthenticationException(f"Failed to get Google user info: {error_msg}")

                user_info = response.json()
                logger.info(f"Retrieved Google user info for: {user_info.get('email')}")

                return user_info

        except httpx.HTTPError as e:
            logger.error(f"HTTP error getting Google user info: {e}")
            raise AuthenticationException(f"Failed to get Google user info: {e}")
        except Exception as e:
            logger.error(f"Unexpected error getting Google user info: {e}")
            raise AuthenticationException(f"Failed to get Google user info: {e}")

    async def _find_or_create_google_user(
        self,
        session: AsyncSession,
        user_details: Dict[str, Any],
        google_user_info: Dict[str, Any]
    ) -> User:
        """
        Find existing user or create new user from Google information.

        Args:
            session: Database session
            user_details: Extracted user details
            google_user_info: Google user info API response

        Returns:
            User entity
        """
        email = user_details["email"]

        # Try to find existing user via repository
        user = await self._user_repo.get_by_email(email)

        if user:
            # Update existing user with Google information
            updated = False

            if user.first_name is None and user_details.get("first_name"):
                user.first_name = user_details["first_name"]
                updated = True

            if user.last_name is None and user_details.get("last_name"):
                user.last_name = user_details["last_name"]
                updated = True

            if updated:
                await session.commit()
                logger.info(f"Updated existing user with Google information: {email}")

            # Check if existing user has roles assigned
            # Get user's account via membership (User doesn't have account_id directly)
            logger.info(f"[Google SSO] Checking if existing user {email} has roles assigned")

            # Get user's account memberships
            memberships = await self._account_membership_repo.list_accounts_for_user(user.id)
            if not memberships:
                logger.error(f"[Google SSO] User {email} has no account memberships!")
                # User exists but has no account membership - this shouldn't happen, but continue
                return user
            else:
                user_account_id = memberships[0].account_id

                user_role_count_stmt = select(func.count()).select_from(UserRole).where(
                    UserRole.user_id == user.id,
                    UserRole.account_id == user_account_id
                )
                role_count_result = await session.execute(user_role_count_stmt)
                user_role_count = role_count_result.scalar() or 0

                logger.info(f"[Google SSO] User {email} has {user_role_count} roles assigned")

                if user_role_count == 0:
                    # User has no roles - run account setup
                    logger.warning(f"[Google SSO] Existing user {email} has NO roles - running account setup")

                    try:
                        # Get account entity for slug
                        account = await self._account_repo.get_by_id(user_account_id)

                        await self._account_service.complete_account_setup(
                            account_id=user_account_id,
                            user_id=user.id,
                            company_name=account.name if account else email.split("@")[1],
                            slug=account.slug if account else email.split("@")[1].replace(".", "-")
                        )
                        logger.info(f"[Google SSO] ✅ Account setup completed for existing user {email}")
                    except Exception as setup_error:
                        logger.error(f"[Google SSO] ❌ Failed to run account setup: {setup_error}", exc_info=True)
                        # Continue anyway - user can be assigned roles manually

                # Ensure playbooks are seeded for existing users (OAuth signin)
                # Since seeding is idempotent, safe to call on every signin
                logger.info(f"[Google SSO] Attempting to seed playbooks for existing user {email}, account_id={user_account_id}")
                try:
                    await self._account_service.ensure_playbooks_seeded(
                        account_id=user_account_id,
                        user_id=user.id
                    )
                    logger.info(f"[Google SSO] ✅ Successfully seeded playbooks for existing user {email}")
                except Exception as e:
                    logger.warning(f"[Google SSO] Failed to seed playbooks for existing user {email}: {e}", exc_info=True)
                    # Continue - authentication succeeds even if seeding fails

            return user

        else:
            # Create new user via AccountService (common signup logic)
            logger.info(f"[Google SSO] Creating new account and user for: {email}")

            # Extract company info from domain
            domain = email.split("@")[1]
            company_name = domain.split(".")[0].capitalize()
            slug = domain.replace(".", "-").lower()

            # Prepare Google SSO settings to pass to AccountService
            sso_settings = {
                "google_id": user_details.get("google_id"),
                "created_via": "google_sso",
                "email_verified": True,  # Google users are pre-verified
                "google_user_info": {
                    "id": google_user_info.get("id"),
                    "picture": google_user_info.get("picture"),
                }
            }

            # Call AccountService.create_account_complete (same as regular signup!)
            try:
                signup_result = await self._account_service.create_account_complete(
                    email=email,
                    password=None,  # SSO users don't have password
                    company_name=company_name,
                    slug=slug,
                    first_name=user_details.get("first_name"),
                    last_name=user_details.get("last_name"),
                    user_settings=sso_settings,
                    is_sso=True,  # SSO flow - allow existing users
                    auto_seed_playbooks=True  # Auto-seed playbooks for OAuth signups
                )

                logger.info(f"[Google SSO] Account and user created via AccountService")

                # complete_account_setup doesn't return user, so fetch it from database
                # The account from the result should have the user via memberships
                account = signup_result.get("account")
                if account and hasattr(account, "id"):
                    # Fetch user by email (reliable since we just created it)
                    new_user = await self._user_repo.get_by_email(email)
                    if new_user:
                        return new_user

                # Fallback: user should exist since we just created it
                raise AuthenticationException(f"User was created but could not be retrieved: {email}")

            except Exception as e:
                logger.error(f"[Google SSO] Failed to create account/user: {e}", exc_info=True)
                raise

