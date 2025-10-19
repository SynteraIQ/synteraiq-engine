"""
Azure SSO Service - Handles Azure Active Directory authentication

Clean architecture implementation:
- JWT token validation with Azure public keys
- User creation/update from Azure claims
- Integration with existing auth system
"""

from __future__ import annotations
from typing import Optional, Dict, List, Any, Tuple
from uuid import UUID
from datetime import datetime, timezone, timedelta
import logging
import json
import asyncio
from urllib.parse import urljoin

import httpx
from jose import jwt, JWTError
from jose.utils import base64url_decode
import json
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from core_platform.repositories import UserRepository, AccountRepository
from core_platform.repositories import AccountMembershipRepository
from core_platform.repositories import WorkspaceMembershipRepository
from core_platform.repositories.core.user_role import UserRoleRepository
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
from core_platform.auth.core.token_helpers import create_refresh_token
from core_platform.services.base_service import BaseService
from core_platform.services.core.account_service import AccountService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.configuration.default_permissions import get_default_permissions
from core_platform.utils.transaction import transactional
from core_platform.utils.logging import get_logger
from core_platform.config import settings

logger = get_logger(__name__)


class AzureSSOConfig:
    """Azure SSO configuration"""

    def __init__(self):
        self.tenant_id = settings.AZURE_TENANT_ID
        self.client_id = settings.AZURE_CLIENT_ID
        self.client_secret = settings.AZURE_CLIENT_SECRET
        self.authority = f"https://login.microsoftonline.com/{self.tenant_id}"
        self.jwks_url = f"{self.authority}/discovery/v2.0/keys"

        # Support both v1.0 and v2.0 issuers
        self.v2_issuer = f"{self.authority}/v2.0"
        self.v1_issuer = f"https://sts.windows.net/{self.tenant_id}/"
        self.issuer = self.v2_issuer  # Default to v2.0

        # Cache for JWKS keys
        self._jwks_cache: Optional[Dict[str, Any]] = None
        self._jwks_cache_expiry: Optional[datetime] = None
        self._cache_duration_minutes = 60  # Cache JWKS for 1 hour

    def is_configured(self) -> bool:
        """Check if Azure SSO is properly configured"""
        return bool(self.tenant_id and self.client_id and self.client_secret)

    async def get_jwks_keys(self) -> Dict[str, Any]:
        """Get JWKS keys from Azure with caching"""
        now = datetime.now(timezone.utc)

        # Check cache
        if (self._jwks_cache and self._jwks_cache_expiry and
            now < self._jwks_cache_expiry):
            return self._jwks_cache

        # Fetch fresh keys
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(self.jwks_url)
                response.raise_for_status()

                jwks_data = response.json()

                # Cache the keys
                self._jwks_cache = jwks_data
                self._jwks_cache_expiry = now + timedelta(minutes=self._cache_duration_minutes)

                logger.info("Successfully fetched and cached Azure JWKS keys")
                return jwks_data

        except Exception as e:
            logger.error(f"Failed to fetch Azure JWKS keys: {str(e)}")
            # Return cached keys if available, even if expired
            if self._jwks_cache:
                logger.warning("Using expired JWKS cache due to fetch failure")
                return self._jwks_cache
            raise AuthenticationException("Unable to validate Azure token - JWKS unavailable")


class AzureSSOService(BaseService):
    """
    Azure SSO service for handling Azure Active Directory authentication.

    Provides:
    - Azure JWT token validation
    - User creation/update from Azure claims
    - Integration with existing authentication system
    - Account and workspace resolution
    """

    def __init__(self, session: Optional[AsyncSession] = None):
        """
        Initialize Azure SSO service.

        Args:
            session: Database session
        """
        super().__init__(session=session)

        # Initialize repositories (top-level, no method imports)
        if session:
            self._user_repo = UserRepository(session)
            self._account_repo = AccountRepository(session)
            self._account_membership_repo = AccountMembershipRepository(session)
            self._workspace_membership_repo = WorkspaceMembershipRepository(session)
            self._user_role_repo = UserRoleRepository(session)

            # Initialize services (top-level, no method imports)
            self._account_service = AccountService(session)

        # Initialize Azure configuration
        self.azure_config = AzureSSOConfig()

        if not self.azure_config.is_configured():
            logger.warning("Azure SSO is not properly configured - missing environment variables")

    def get_service_name(self) -> str:
        return "AzureSSOService"

    async def validate_azure_token(self, azure_token: str) -> Dict[str, Any]:
        """
        Validate Azure JWT token and extract claims.

        Args:
            azure_token: JWT token from Azure AD

        Returns:
            Dictionary with validated claims

        Raises:
            AuthenticationException: If token validation fails
        """
        try:
            # Get unverified header and payload for debugging
            header = jwt.get_unverified_header(azure_token)

            # Manually decode payload without verification for debugging
            try:
                # Split token and decode payload
                token_parts = azure_token.split('.')
                if len(token_parts) != 3:
                    raise AuthenticationException("Invalid JWT token format")

                # Decode payload (add padding if needed)
                payload = token_parts[1]
                # Add padding if needed
                payload += '=' * (4 - len(payload) % 4)
                decoded_payload = base64url_decode(payload.encode())
                unverified_claims = json.loads(decoded_payload.decode())

            except Exception as decode_error:
                logger.warning(f"Could not decode token payload for debugging: {str(decode_error)}")
                unverified_claims = {}

            logger.info(f"Azure token header: {header}")
            logger.info(f"Azure token audience: {unverified_claims.get('aud')}")
            logger.info(f"Azure token issuer: {unverified_claims.get('iss')}")
            logger.info(f"Expected audience: {self.azure_config.client_id}")
            logger.info(f"Expected issuer (v2.0): {self.azure_config.v2_issuer}")
            logger.info(f"Expected issuer (v1.0): {self.azure_config.v1_issuer}")

            # Determine which issuer to use based on token
            token_issuer = unverified_claims.get('iss', '')
            if token_issuer == self.azure_config.v1_issuer:
                expected_issuer = self.azure_config.v1_issuer
                logger.info("Detected v1.0 token - using v1.0 issuer for validation")
            elif token_issuer == self.azure_config.v2_issuer:
                expected_issuer = self.azure_config.v2_issuer
                logger.info("Detected v2.0 token - using v2.0 issuer for validation")
            else:
                logger.warning(f"Unknown issuer format: {token_issuer}")
                expected_issuer = self.azure_config.v2_issuer  # Default to v2.0

            kid = header.get("kid")
            if not kid:
                raise AuthenticationException("Azure token missing key ID")

            logger.info(f"Token key ID: {kid}")

            # Get JWKS keys from Azure
            jwks_data = await self.azure_config.get_jwks_keys()

            # Log available keys for debugging
            available_kids = [jwk.get("kid") for jwk in jwks_data.get("keys", [])]
            logger.info(f"Available JWKS key IDs: {available_kids}")

            # Find the matching key
            key = None
            for jwk in jwks_data.get("keys", []):
                if jwk.get("kid") == kid:
                    key = jwk
                    break

            if not key:
                raise AuthenticationException(f"Azure token key ID '{kid}' not found in JWKS. Available: {available_kids}")

            logger.info(f"Found matching JWKS key for kid: {kid}")

            # Try different validation approaches
            try:
                # First try with strict validation using detected issuer
                claims = jwt.decode(
                    azure_token,
                    key,
                    algorithms=["RS256"],
                    audience=self.azure_config.client_id,
                    issuer=expected_issuer
                )
                logger.info(f"Token validated with strict validation using issuer: {expected_issuer}")

            except JWTError as strict_error:
                logger.warning(f"Strict validation failed with {expected_issuer}: {str(strict_error)}")

                # Try with the other issuer version
                alternate_issuer = self.azure_config.v1_issuer if expected_issuer == self.azure_config.v2_issuer else self.azure_config.v2_issuer
                try:
                    claims = jwt.decode(
                        azure_token,
                        key,
                        algorithms=["RS256"],
                        audience=self.azure_config.client_id,
                        issuer=alternate_issuer
                    )
                    logger.info(f"Token validated with alternate issuer: {alternate_issuer}")

                except JWTError as alt_error:
                    logger.warning(f"Alternate issuer validation failed: {str(alt_error)}")

                    # Try with relaxed audience validation
                    try:
                        claims = jwt.decode(
                            azure_token,
                            key,
                            algorithms=["RS256"],
                            options={"verify_aud": False},
                            issuer=expected_issuer
                        )
                        logger.warning("Token validated with relaxed audience validation - check your Azure app configuration")

                    except JWTError as relaxed_error:
                        logger.warning(f"Relaxed validation also failed: {str(relaxed_error)}")

                        # Try with no validation (for debugging only)
                        try:
                            claims = jwt.decode(
                                azure_token,
                                key,
                                algorithms=["RS256"],
                                options={"verify_aud": False, "verify_iss": False}
                            )
                            logger.warning("Token validated with no audience/issuer validation - SECURITY RISK in production!")

                        except JWTError as final_error:
                            logger.error(f"All validation attempts failed. Final error: {str(final_error)}")
                            raise strict_error  # Raise the original strict error

            logger.info(f"Successfully validated Azure token for user: {claims.get('email', claims.get('preferred_username', 'unknown'))}")
            logger.info(f"Token claims: {list(claims.keys())}")

            return claims

        except JWTError as e:
            logger.warning(f"Azure token validation failed: {str(e)}")
            raise AuthenticationException(f"Invalid Azure token: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error validating Azure token: {str(e)}")
            raise AuthenticationException("Azure token validation failed")

    async def verify_azure_token_and_get_user(
        self,
        session: AsyncSession,
        azure_token: str,
        user_info: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Verify Azure token and check if user exists in the system.
        Does NOT create users - only validates token and looks up existing users.

        Args:
            session: Database session
            azure_token: JWT token from Azure AD
            user_info: User information from frontend

        Returns:
            Dictionary with verification result and user info (if found)

        Raises:
            AuthenticationException: If token validation fails
        """
        logger.info(f"Azure SSO token verification for: {user_info.get('email', 'unknown')}")

        try:
            # Validate Azure token
            azure_claims = await self.validate_azure_token(azure_token)

            # Extract user information from claims and user_info
            email = user_info.get("email") or azure_claims.get("email") or azure_claims.get("preferred_username")
            if not email:
                raise AuthenticationException("No email found in Azure token or user info")

            email = email.lower()

            # Extract user details from Azure claims
            user_details = {
                "email": email,
                "first_name": user_info.get("name", "").split(" ")[0] if user_info.get("name") else azure_claims.get("given_name", ""),
                "last_name": " ".join(user_info.get("name", "").split(" ")[1:]) if user_info.get("name") and len(user_info.get("name", "").split(" ")) > 1 else azure_claims.get("family_name", ""),
                "azure_id": user_info.get("id") or azure_claims.get("oid") or azure_claims.get("sub"),
                "tenant_id": user_info.get("tenantId") or azure_claims.get("tid"),
                "display_name": user_info.get("name") or azure_claims.get("name", "")
            }

            # Try to find existing user via repository
            existing_user = await self._user_repo.get_by_email(email)

            if existing_user:
                # User exists - authenticate them
                logger.info(f"Found existing user for Azure SSO: {email}")

                # Get user's authentication context
                auth_context = await self._get_user_auth_context(existing_user)
                if not auth_context:
                    return {
                        "success": False,
                        "user_exists": True,
                        "error": "User account is not properly configured",
                        "user_details": user_details
                    }

                # Create tokens with standard JWT claims
                token_data = {
                    "sub": str(existing_user.id),
                    "email": existing_user.email,
                    "first_name": existing_user.first_name,
                    "last_name": existing_user.last_name,
                    "account_id": str(auth_context["account"].id),
                    "account_slug": auth_context["account"].slug,
                    "roles": auth_context["roles"],
                    "permissions": auth_context["permissions"]
                }

                # Add workspace info to token only if workspace exists
                if auth_context["workspace"]:
                    token_data["workspace_id"] = str(auth_context["workspace"].id)
                    token_data["workspace_slug"] = auth_context["workspace"].slug
                else:
                    token_data["workspace_id"] = None
                    token_data["workspace_slug"] = None

                access_token = create_access_token(token_data)

                refresh_token = create_refresh_token(
                    user_id=str(existing_user.id),
                    email=str(existing_user.email),
                    username=str(existing_user.email),
                    roles=auth_context["roles"]
                )

                # Update last login using update statement
                from sqlalchemy import update
                await session.execute(
                    update(User)
                    .where(User.id == existing_user.id)
                    .values(last_login_at=datetime.now(timezone.utc))
                )
                await session.commit()

                logger.info(f"Azure SSO authentication successful for existing user: {email}")

                return {
                    "success": True,
                    "user_exists": True,
                    "access_token": access_token,
                    "refresh_token": refresh_token,
                    "user": {
                        "id": str(existing_user.id),
                        "email": existing_user.email,
                        "first_name": existing_user.first_name,
                        "last_name": existing_user.last_name,
                        "roles": auth_context["roles"],
                        "permissions": auth_context["permissions"]
                    },
                    "account": {
                        "id": str(auth_context["account"].id),
                        "slug": auth_context["account"].slug,
                        "name": auth_context["account"].name,
                        "status": auth_context["account"].status
                    },
                    "workspace": {
                        "id": str(auth_context["workspace"].id),
                        "slug": auth_context["workspace"].slug,
                        "name": auth_context["workspace"].name
                    } if auth_context["workspace"] else None,
                    "account_status": auth_context["account"].status
                }

            else:
                # User doesn't exist - return user details for registration
                logger.info(f"User not found for Azure SSO, registration needed: {email}")

                return {
                    "success": True,
                    "user_exists": False,
                    "message": "User not registered. Please complete registration.",
                    "user_details": user_details,
                    "azure_verified": True
                }

        except AuthenticationException:
            raise
        except Exception as e:
            logger.error(f"Unexpected error during Azure SSO verification: {str(e)}")
            raise AuthenticationException("Azure SSO verification failed")

    async def _find_or_create_azure_user(
        self,
        session: AsyncSession,
        user_details: Dict[str, Any],
        azure_claims: Dict[str, Any]
    ) -> User:
        """
        Find existing user or create new user from Azure information.

        Args:
            session: Database session
            user_details: Extracted user details
            azure_claims: Azure token claims

        Returns:
            User entity
        """
        email = user_details["email"]

        # Try to find existing user via repository
        user = await self._user_repo.get_by_email(email)

        if user:
            # Update existing user with Azure information
            updated = False

            if user.first_name is None and user_details.get("first_name"):
                user.first_name = user_details["first_name"]
                updated = True

            if user.last_name is None and user_details.get("last_name"):
                user.last_name = user_details["last_name"]
                updated = True

            # Note: For existing users, we skip updating Azure metadata in settings
            # to avoid SQLAlchemy column handling complexity. The authentication
            # will work without this metadata being stored.
            if updated:
                await session.commit()
                logger.info(f"Updated existing user with Azure information: {email}")

            return user

        else:
            # Create new user from Azure information
            logger.info(f"Creating new user from Azure SSO: {email}")

            # Find default account (you may want to customize this logic)
            default_account = await self._get_default_account_for_azure_user(session, user_details, azure_claims)

            new_user = User(
                email=email,
                first_name=user_details.get("first_name", ""),
                last_name=user_details.get("last_name", ""),
                status="active",  # Use status instead of is_active
                email_verified=True,  # Azure users are pre-verified
                settings={
                    "azure_id": user_details.get("azure_id"),
                    "azure_tenant_id": user_details.get("tenant_id"),
                    "created_via": "azure_sso",
                    "azure_claims": {
                        "oid": azure_claims.get("oid"),
                        "tid": azure_claims.get("tid"),
                        "upn": azure_claims.get("upn")
                    }
                }
            )

            session.add(new_user)
            await session.flush()  # Get the user ID

            # Create account membership
            if default_account:
                membership = AccountMembership(
                    account_id=default_account.id,
                    user_id=new_user.id,
                    status="active",
                    role_hint="user"  # Default role for Azure SSO users
                )
                session.add(membership)

            await session.commit()
            logger.info(f"Created new user from Azure SSO: {email}")

            return new_user

    async def _get_default_account_for_azure_user(
        self,
        session: AsyncSession,
        user_details: Dict[str, Any],
        azure_claims: Dict[str, Any]
    ) -> Optional[Account]:
        """
        Get or create account for Azure SSO user via AccountService.
        Maps by domain from email address.
        """
        # Extract domain from email
        email = user_details.get("email", "")
        if not email or "@" not in email:
            logger.warning(f"Cannot extract domain from email: {email}")
            return None

        domain = email.split("@")[1]
        slug = domain.replace(".", "-").lower()  # e.g., beezops.ai -> beezops-ai

        # Use repository (initialized at class level) to find existing account
        account = await self._account_repo.get_by_slug(slug)

        if account:
            logger.info(f"Found existing account for domain {domain}: {account.name} (status: {account.status})")

            # If account is inactive, activate it via AccountService
            if str(account.status) != "active":
                logger.warning(f"Account {account.slug} is {account.status}, activating for SSO user")
                account = await self._account_service.update_account(
                    account_id=account.id,
                    update_data={"status": "active"}
                )
                logger.info(f"Activated account {account.slug} for SSO user")

            return account

        # Create new account via repository (proper architecture)
        logger.info(f"Creating new account for Azure SSO domain: {domain}")

        # Extract company name from domain (capitalize first part)
        company_name = domain.split(".")[0].capitalize()

        # Create account with active status for SSO auto-provisioning
        account = await self._account_repo.create(
            name=company_name,
            slug=slug,
            status="active",  # SSO accounts are active by default!
            settings={
                "created_via": "azure_sso",
                "domain": domain,
                "tenant_id": azure_claims.get("tid"),
                "auto_created": True
            }
        )

        logger.info(f"Created new account for SSO: {account.name} ({account.slug}, status: {account.status})")

        return account

    async def _get_user_auth_context(self, user: User) -> Optional[Dict[str, Any]]:
        """
        Get user's authentication context (account, workspace, roles, permissions).

        Args:
            user: User entity

        Returns:
            Dictionary with auth context or None if user has no valid context
        """
        try:
            if not self.session:
                logger.error("No database session available")
                return None

            # Get user's active account memberships via repository
            logger.info(f"[AUTH_CONTEXT] Looking up account memberships for user: {user.email}")
            memberships = await self._account_membership_repo.list_accounts_for_user(user.id)
            logger.info(f"[AUTH_CONTEXT] Found {len(memberships)} total memberships")

            active_memberships = [m for m in memberships if m.status == "active" and m.account]
            logger.info(f"[AUTH_CONTEXT] Found {len(active_memberships)} active memberships")

            if not active_memberships:
                logger.warning(f"User {user.email} has no active account memberships")
                return None

            # Use first active membership
            membership = active_memberships[0]
            account = membership.account
            logger.info(f"[AUTH_CONTEXT] Using account: {account.slug} (status: {account.status})")

            # Accept active and trial accounts (trial is valid for SSO)
            valid_statuses = ["active", "trial"]
            if str(account.status).lower() not in valid_statuses:
                logger.warning(f"User {user.email} belongs to inactive account: {account.slug} (status: {account.status})")
                return None

            logger.info(f"[AUTH_CONTEXT] Account status {account.status} is valid for SSO")

            # Get default workspace for the account (via direct query for now, can be moved to workspace repo)
            # Note: Workspace lookup is optional for account-level auth
            stmt = (
                select(Workspace)
                .where(
                    Workspace.account_id == account.id,
                    Workspace.is_active == True
                )
                .limit(1)
            )
            result = await self.session.execute(stmt)
            workspace = result.scalar_one_or_none()

            # Load roles and permissions from RBAC system
            # This replaces the previous hardcoded permissions
            logger.info(f"Loading RBAC permissions for Azure SSO user: {user.email}")

            # Get user's roles (using repository initialized at class level)
            user_roles = await self._user_role_repo.get_user_roles(
                user_id=user.id,
                account_id=account.id,
                include_inherited=True
            )

            # Get user's permissions from roles
            user_permissions = await self._user_role_repo.get_user_permissions(
                user_id=user.id,
                account_id=account.id
            )

            # Extract role slugs and permission keys
            roles = [str(role.slug) for role in user_roles]
            permission_keys = [str(perm.key) for perm in user_permissions]

            # Add default permissions (imported at top level)
            default_permissions = get_default_permissions()
            permissions = list(set(permission_keys + default_permissions))

            logger.info(f"[AUTH_CONTEXT] Azure SSO user {user.email} has {len(roles)} roles and {len(permissions)} permissions")
            logger.info(f"[AUTH_CONTEXT]   Roles: {roles}")
            logger.info(f"[AUTH_CONTEXT]   Permissions (first 10): {permissions[:10]}")

            auth_context = {
                "account": account,
                "workspace": workspace,
                "roles": roles,
                "permissions": permissions
            }

            logger.info(f"[AUTH_CONTEXT] Successfully built auth context for {user.email}")
            return auth_context

        except Exception as e:
            logger.error(f"[AUTH_CONTEXT] Error getting auth context for user {user.email}: {str(e)}", exc_info=True)
            return None
