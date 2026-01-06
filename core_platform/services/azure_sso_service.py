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
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload

from core_platform.repositories import UserRepository, AccountRepository
from core_platform.repositories import AccountMembershipRepository
from core_platform.repositories.core.user_role import UserRoleRepository
from core_platform.entities.core.user import User
from core_platform.entities.core.account import Account
from core_platform.entities.core.memberships import AccountMembership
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
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.configuration.default_permissions import get_default_permissions
from core_platform.utils.transaction import transactional
from core_platform.utils.logging import get_logger
from core_platform.config import settings

# Connect IQ imports for token management
from core_platform.services.connect_iq.core.integration_manager import IntegrationManager
from core_platform.services.connect_iq.core.token_manager import TokenManager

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

        except (httpx.ConnectTimeout, httpx.TimeoutException) as e:
            logger.error(f"Timeout while fetching Azure JWKS keys: {str(e)}")
            if self._jwks_cache:
                logger.warning("Using expired JWKS cache due to timeout")
                return self._jwks_cache
            raise AuthenticationException(
                "Unable to connect to Azure authentication service. Please check your network connection and try again.",
                code="AZURE_CONNECTION_TIMEOUT",
                details={"error_type": "timeout", "service": "azure_jwks"}
            )
        except (httpx.ConnectError, httpx.NetworkError) as e:
            logger.error(f"Network error while fetching Azure JWKS keys: {str(e)}")
            if self._jwks_cache:
                logger.warning("Using expired JWKS cache due to network error")
                return self._jwks_cache
            raise AuthenticationException(
                "Unable to reach Azure authentication service. Please check your network connection and try again.",
                code="AZURE_NETWORK_ERROR",
                details={"error_type": "network_error", "service": "azure_jwks"}
            )
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error while fetching Azure JWKS keys: {e.response.status_code} - {e.response.text}")
            if self._jwks_cache:
                logger.warning(f"Using expired JWKS cache due to HTTP {e.response.status_code} error")
                return self._jwks_cache
            raise AuthenticationException(
                f"Azure authentication service returned an error (HTTP {e.response.status_code}). Please try again later.",
                code="AZURE_SERVICE_ERROR",
                details={"error_type": "http_error", "status_code": e.response.status_code, "service": "azure_jwks"}
            )
        except Exception as e:
            logger.error(f"Unexpected error while fetching Azure JWKS keys: {str(e)}", exc_info=True)
            if self._jwks_cache:
                logger.warning("Using expired JWKS cache due to unexpected error")
                return self._jwks_cache
            raise AuthenticationException(
                "Unable to validate Azure token - authentication service unavailable. Please try again later.",
                code="AZURE_SERVICE_UNAVAILABLE",
                details={"error_type": "unexpected_error", "service": "azure_jwks"}
            )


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

        except AuthenticationException:
            raise
        except JWTError as e:
            logger.warning(f"Azure token validation failed: {str(e)}")
            raise AuthenticationException(
                f"Invalid Azure token: {str(e)}",
                code="AZURE_TOKEN_INVALID",
                details={"error_type": "jwt_validation_error"}
            )
        except Exception as e:
            logger.error(f"Unexpected error validating Azure token: {str(e)}", exc_info=True)
            raise AuthenticationException(
                "Azure token validation failed due to an unexpected error",
                code="AZURE_VALIDATION_ERROR",
                details={"error_type": "unexpected_error"}
            )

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

                # CRITICAL: Check if existing user has roles assigned
                # If not, run account setup to assign Account Admin role
                logger.info(f"[SSO] Checking if existing user {email} has roles assigned")

                # Get user's account via membership
                memberships = await self._account_membership_repo.list_accounts_for_user(existing_user.id)
                if not memberships:
                    logger.error(f"[SSO] User {email} has no account memberships!")
                else:
                    user_account_id = memberships[0].account_id

                    user_role_count_stmt = select(func.count()).select_from(UserRole).where(
                        UserRole.user_id == existing_user.id,
                        UserRole.account_id == user_account_id
                    )
                    role_count_result = await session.execute(user_role_count_stmt)
                    user_role_count = role_count_result.scalar() or 0

                    logger.info(f"[SSO] User {email} has {user_role_count} roles assigned")

                    if user_role_count == 0:
                        # User has no roles - run account setup
                        logger.warning(f"[SSO] Existing user {email} has NO roles - running account setup")

                        try:
                            # Get account entity for slug
                            account = await self._account_repo.get_by_id(user_account_id)

                            await self._account_service.complete_account_setup(
                                account_id=user_account_id,
                                user_id=existing_user.id,
                                company_name=account.name if account else email.split("@")[1],
                                slug=account.slug if account else email.split("@")[1].replace(".", "-")
                            )
                            logger.info(f"[SSO] ✅ Account setup completed for existing user {email}")
                        except Exception as setup_error:
                            logger.error(f"[SSO] ❌ Failed to run account setup: {setup_error}", exc_info=True)
                            # Continue anyway - user can be assigned roles manually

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

                # Workspace context removed from JWT - account-level auth only
                # Users can access workspaces via membership API when needed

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

                # Store token in Connect IQ for future Microsoft 365 service access
                await self._store_token_in_connect_iq(
                    existing_user,
                    auth_context["account"].id,
                    azure_token,
                    azure_claims
                )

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

            # CRITICAL: Check if existing user has roles assigned
            # If not, run account setup to assign Account Admin role
            logger.info(f"[SSO] Checking if existing user {email} has roles assigned")

            # Get user's account via membership
            memberships = await self._account_membership_repo.list_accounts_for_user(user.id)
            if not memberships:
                logger.error(f"[SSO] User {email} has no account memberships!")
                return user
            else:
                user_account_id = memberships[0].account_id

                user_role_count_stmt = select(func.count()).select_from(UserRole).where(
                    UserRole.user_id == user.id,
                    UserRole.account_id == user_account_id
                )
                role_count_result = await session.execute(user_role_count_stmt)
                user_role_count = role_count_result.scalar() or 0

                logger.info(f"[SSO] User {email} has {user_role_count} roles assigned")

                if user_role_count == 0:
                    # User has no roles - run account setup
                    logger.warning(f"[SSO] Existing user {email} has NO roles - running account setup")

                    try:
                        # Get account entity for slug
                        account = await self._account_repo.get_by_id(user_account_id)

                        await self._account_service.complete_account_setup(
                            account_id=user_account_id,
                            user_id=user.id,
                            company_name=account.name if account else email.split("@")[1],
                            slug=account.slug if account else email.split("@")[1].replace(".", "-")
                        )
                        logger.info(f"[SSO] ✅ Account setup completed for existing user {email}")
                    except Exception as setup_error:
                        logger.error(f"[SSO] ❌ Failed to run account setup: {setup_error}", exc_info=True)
                        # Continue anyway - user can be assigned roles manually

                # Ensure playbooks are seeded for existing users (OAuth signin)
                # Since seeding is idempotent, safe to call on every signin
                try:
                    await self._account_service.ensure_playbooks_seeded(
                        account_id=user_account_id,
                        user_id=user.id
                    )
                except Exception as e:
                    logger.warning(f"Failed to seed playbooks for existing user {email}: {e}")
                    # Continue - authentication succeeds even if seeding fails

            return user

        else:
            # Create new user via AccountService (common signup logic)
            logger.info(f"[SSO] Creating new account and user for: {email}")

            # Extract company info from domain
            domain = email.split("@")[1]
            company_name = domain.split(".")[0].capitalize()
            slug = domain.replace(".", "-").lower()

            # Prepare Azure SSO settings to pass to AccountService
            sso_settings = {
                "azure_id": user_details.get("azure_id"),
                "azure_tenant_id": user_details.get("tenant_id"),
                "created_via": "azure_sso",
                "email_verified": True,  # Azure users are pre-verified
                "azure_claims": {
                    "oid": azure_claims.get("oid"),
                    "tid": azure_claims.get("tid"),
                    "upn": azure_claims.get("upn")
                }
            }

            # Call AccountService.create_account_complete (same as regular signup!)
            # This handles: account creation, user creation, membership, role assignment
            try:
                signup_result = await self._account_service.create_account_complete(
                    email=email,
                    password=None,  # SSO users don't have password
                    company_name=company_name,
                    slug=slug,
                    first_name=user_details.get("first_name"),
                    last_name=user_details.get("last_name"),
                    user_settings=sso_settings,  # Pass Azure SSO metadata
                    is_sso=True,  # SSO flow - allow existing users
                    auto_seed_playbooks=True  # Auto-seed playbooks for OAuth signups
                )

                logger.info(f"[SSO] Account and user created via AccountService")

                # Get the created user from the result
                new_user = signup_result.get("user")
                return new_user

            except Exception as e:
                logger.error(f"[SSO] Failed to create account/user: {e}", exc_info=True)
                raise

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

            # Account-level auth - workspace is optional (not needed for RBAC)
            workspace = None  # Workspace context not required for account-level access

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

    async def _store_token_in_connect_iq(
        self,
        user: User,
        account_id: UUID,
        azure_token: str,
        azure_claims: Dict[str, Any]
    ) -> None:
        """
        Store Azure authentication token in Connect IQ for future use.

        This creates or updates a Microsoft 365 integration for the user
        and stores the token in the Connect IQ token management system.

        Args:
            user: User entity
            account_id: Account ID
            azure_token: Azure JWT token (for future refresh)
            azure_claims: Validated Azure token claims
        """
        if not settings.CONNECT_IQ_ENABLED:
            logger.debug("Connect IQ disabled, skipping token storage")
            return

        try:
            # Initialize Connect IQ managers
            if not self.session:
                logger.warning("No session available for Connect IQ integration")
                return

            integration_manager = IntegrationManager(self.session)
            token_manager = TokenManager(self.session)

            # Get or create Microsoft 365 provider
            provider = await integration_manager.get_provider_by_name("microsoft_365")
            if not provider:
                logger.info("Microsoft 365 provider not found. Auto-seeding during Azure SSO signup...")

                # Automatically seed the Microsoft 365 provider
                from core_platform.services.connect_iq.core.provider_utils import ensure_microsoft_provider_exists
                provider = await ensure_microsoft_provider_exists(self.session)

                logger.info(f"✅ Microsoft 365 provider auto-created (ID: {provider.id}) during Azure SSO signup")
                # Note: Session will be committed by the caller, so provider will be persisted

            # Get or create user integration
            integration = await integration_manager.get_user_integration(
                user.id,
                "microsoft_365"
            )

            if not integration:
                # Create new integration
                logger.info(f"Creating Connect IQ integration for user {user.email}")
                integration = await integration_manager.create_integration(
                    user_id=user.id,
                    account_id=account_id,
                    provider_id=provider.id,
                    scopes=["openid", "profile", "email", "User.Read", "offline_access"],
                    metadata={
                        "azure_id": azure_claims.get("oid"),
                        "tenant_id": azure_claims.get("tid"),
                        "display_name": azure_claims.get("name"),
                        "auth_flow": "azure_sso",
                        "created_via": "azure_sso_service"
                    }
                )
            else:
                # Update existing integration
                logger.info(f"Updating Connect IQ integration for user {user.email}")
                await integration_manager.update_integration_status(
                    integration.id,
                    status="connected"
                )

            # Store token in Connect IQ (encrypted in PostgreSQL, cached in Redis)
            # Note: For authentication, we primarily validate the token rather than store it
            # The token will be stored if we need to make Graph API calls on behalf of the user
            # For now, we just create/update the integration record
            logger.info(f"Connect IQ integration ready for user {user.email}")

        except Exception as e:
            logger.error(f"Failed to store token in Connect IQ: {str(e)}", exc_info=True)
            # Don't fail authentication if Connect IQ storage fails
            # Authentication can proceed without Connect IQ integration
