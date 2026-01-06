"""
HighLevel Provisioning Service - Agency-based provisioning for workspace apps
"""

from typing import Optional, Dict, Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
import httpx

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.services.apps.workspace_app_service import WorkspaceAppService
from core_platform.services.connect_iq.core.integration_manager import IntegrationManager
from core_platform.services.connect_iq.core.token_manager import TokenManager
from core_platform.repositories.integrations.user_integration import UserIntegrationRepository
from core_platform.entities.integrations.user_integration import UserIntegration
from core_platform.utils.logging import get_logger
from core_platform.config import settings

logger = get_logger(__name__)


class HighLevelProvisioningService(BaseService):
    """Service for provisioning HighLevel sub-accounts/locations via Agency API"""

    # GHL Agency API base URL and token (from settings)
    @property
    def GHL_AGENCY_API_BASE(self) -> str:
        """Get HighLevel Agency API base URL from settings"""
        return settings.GHL_AGENCY_API_BASE

    @property
    def GHL_AGENCY_TOKEN(self) -> Optional[str]:
        """Get HighLevel Agency token from settings"""
        return settings.GHL_AGENCY_TOKEN

    def __init__(self, session: AsyncSession):
        super().__init__(session)
        self._workspace_app_service = None
        self._integration_manager = None
        self._token_manager = None
        self._user_integration_repo = None

    def get_service_name(self) -> str:
        return "HighLevelProvisioningService"

    async def _get_workspace_app_service(self) -> WorkspaceAppService:
        if not self._workspace_app_service:
            self._workspace_app_service = WorkspaceAppService(self.session)
        return self._workspace_app_service

    async def _get_integration_manager(self) -> IntegrationManager:
        if not self._integration_manager:
            self._integration_manager = IntegrationManager(self.session)
        return self._integration_manager

    async def _get_token_manager(self) -> TokenManager:
        if not self._token_manager:
            self._token_manager = TokenManager(self.session)
        return self._token_manager

    async def _get_user_integration_repo(self) -> UserIntegrationRepository:
        if not self._user_integration_repo:
            self._user_integration_repo = UserIntegrationRepository(self.session)
        return self._user_integration_repo

    async def provision_and_enable(
        self,
        account_id: UUID,
        workspace_id: UUID,
        user_id: UUID,  # Admin user enabling the app
        api_token: Optional[str] = None  # Optional: if provided, use manual token mode
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Provision HighLevel sub-account/location and enable the app.

        For Agency provisioning:
        1. Call GHL Agency API to create sub-account/location
        2. Store location_id, api_base in WorkspaceApp.config
        3. Store API token in IntegrationToken (encrypted)
        4. Create/update UserIntegration (workspace-scoped)
        5. Enable WorkspaceApp

        Args:
            account_id: Account ID
            workspace_id: Workspace ID
            user_id: User ID (admin enabling the app)
            api_token: Optional API token (if manual mode)

        Returns:
            ServiceResult with provisioning details
        """
        try:
            workspace_app_service = await self._get_workspace_app_service()
            integration_manager = await self._get_integration_manager()
            token_manager = await self._get_token_manager()
            user_integration_repo = await self._get_user_integration_repo()

            # Get HighLevel provider
            provider = await integration_manager.get_provider_by_name("highlevel")
            if not provider:
                # Automatically seed the provider instead of raising error
                logger.info("HighLevel provider not found. Auto-seeding during app enablement...")

                from core_platform.services.connect_iq.core.provider_utils import ensure_highlevel_provider_exists
                provider = await ensure_highlevel_provider_exists(self.session)

                logger.info(f"✅ HighLevel provider auto-created (ID: {provider.id}) during app enablement")

            # Check if workspace app already exists (enforce one per workspace)
            existing_app = await workspace_app_service.get_by_workspace_and_app(
                workspace_id, "highlevel"
            )

            if existing_app and existing_app.status == "enabled":
                return ServiceResult.error_result(
                    message="HighLevel app is already enabled for this workspace",
                    errors=["ALREADY_ENABLED"]
                )

            # Check if workspace integration already exists (enforce one per workspace)
            existing_integration = await user_integration_repo.get_by_workspace_and_provider(
                workspace_id, provider.id
            )

            if existing_integration and existing_integration.status == "connected":
                # Reactivate existing integration
                integration = existing_integration
            else:
                # Provision via Agency API (or use manual token)
                if api_token:
                    # Manual token mode - validate token first
                    validation_result = await self._validate_api_token(
                        api_token, None, self.GHL_AGENCY_API_BASE
                    )
                    if not validation_result["valid"]:
                        return ServiceResult.error_result(
                            message=f"Invalid API token: {validation_result.get('error', 'Token validation failed')}",
                            errors=["INVALID_TOKEN"]
                        )

                    # Use location_id from validation if available
                    location_id = validation_result.get("location_id")
                    api_base = self.GHL_AGENCY_API_BASE
                    mode = "manual_token"
                else:
                    # Agency provisioning mode
                    provisioning_result = await self._provision_via_agency(
                        account_id=account_id,
                        workspace_id=workspace_id
                    )
                    if not provisioning_result["success"]:
                        error_msg = provisioning_result.get('error', 'Unknown provisioning error')
                        # Provide helpful message for missing agency token
                        if "GHL_AGENCY_TOKEN not configured" in error_msg:
                            return ServiceResult.error_result(
                                message="Agency provisioning is not configured. Please provide an API token in the request body to use manual token mode. Example: {\"api_token\": \"your-highlevel-api-token\"}",
                                errors=["PROVISIONING_FAILED", "AGENCY_TOKEN_REQUIRED"]
                            )
                        return ServiceResult.error_result(
                            message=f"Failed to provision HighLevel location: {error_msg}",
                            errors=["PROVISIONING_FAILED"]
                        )

                    location_id = provisioning_result["location_id"]
                    api_base = provisioning_result.get("api_base", self.GHL_AGENCY_API_BASE)
                    api_token = provisioning_result["api_token"]
                    mode = "agency_provisioned"

                # Create/update UserIntegration (workspace-scoped, one per workspace)
                integration = await integration_manager.create_integration(
                    user_id=user_id,  # Admin user
                    account_id=account_id,
                    provider_id=provider.id,
                    scopes=[],  # HighLevel doesn't use OAuth scopes
                    metadata={
                        "mode": mode,
                        "location_id": location_id,
                        "api_base": api_base,
                        "workspace_id": str(workspace_id),
                    },
                    workspace_id=workspace_id
                )

                # Store API token (encrypted)
                if api_token:
                    # Token already validated above for manual mode, or from agency provisioning
                    await token_manager.store_tokens(
                        user_integration_id=integration.id,
                        account_id=account_id,
                        access_token=api_token,  # HighLevel uses API tokens, not OAuth
                        refresh_token=None,
                        scopes=[],
                        token_metadata={
                            "token_type": "api_token",
                            "location_id": location_id,
                            "api_base": api_base,
                        }
                    )

            # Enable WorkspaceApp
            config = {
                "location_id": location_id or integration.provider_metadata.get("location_id"),
                "api_base": api_base or integration.provider_metadata.get("api_base", self.GHL_AGENCY_API_BASE),
                "mode": mode or integration.provider_metadata.get("mode", "manual_token"),
                "user_integration_id": str(integration.id),
            }

            enable_result = await workspace_app_service.enable_app(
                account_id=account_id,
                workspace_id=workspace_id,
                app_slug="highlevel",
                config=config,
                created_by=user_id
            )

            if not enable_result.success:
                return enable_result

            workspace_app = enable_result.data

            logger.info(f"HighLevel app enabled for workspace {workspace_id}")

            return ServiceResult.success_result(
                message="HighLevel app provisioned and enabled successfully",
                data={
                    "workspace_app": {
                        "id": str(workspace_app.id),
                        "app_slug": workspace_app.app_slug,
                        "status": workspace_app.status,
                        "config": workspace_app.config,
                    },
                    "integration": {
                        "id": str(integration.id),
                        "status": integration.status,
                    },
                }
            )

        except Exception as e:
            logger.error(f"Error provisioning HighLevel: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to provision HighLevel: {str(e)}",
                errors=["PROVISIONING_ERROR"]
            )

    async def _validate_api_token(
        self,
        api_token: str,
        location_id: Optional[str],
        api_base: str
    ) -> Dict[str, Any]:
        """
        Validate HighLevel API token by testing connection.

        Args:
            api_token: API token to validate
            location_id: Location ID (optional, will try to fetch if not provided)
            api_base: API base URL

        Returns:
            Dict with validation result: {"valid": bool, "error": str (optional), "location_id": str (optional)}
        """
        try:
            # Import here to avoid circular dependency
            import httpx

            # Test token by making a simple API call
            # Try to get locations to validate token works
            test_url = f"{api_base}/locations/"
            headers = {
                "Authorization": f"Bearer {api_token}",
                "Version": "2021-07-28",
                "Content-Type": "application/json",
                "Accept": "application/json",
            }

            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(test_url, headers=headers)

                if response.status_code == 401:
                    return {
                        "valid": False,
                        "error": "Invalid API token (authentication failed)"
                    }

                if response.status_code == 200:
                    locations_data = response.json()
                    locations = locations_data.get("locations", []) if isinstance(locations_data, dict) else locations_data

                    # If location_id provided, verify it exists in the list
                    if location_id:
                        location_exists = any(loc.get("id") == location_id for loc in locations)
                        if not location_exists:
                            return {
                                "valid": False,
                                "error": f"Location ID {location_id} not found for this token"
                            }

                        # Get location name
                        location_name = next(
                            (loc.get("name") for loc in locations if loc.get("id") == location_id),
                            None
                        )

                        return {
                            "valid": True,
                            "location_id": location_id,
                            "location_name": location_name,
                        }
                    else:
                        # No location_id provided, but token is valid
                        # Return first location if available (user can specify later)
                        if locations and len(locations) > 0:
                            first_location = locations[0]
                            return {
                                "valid": True,
                                "location_id": first_location.get("id"),
                                "location_name": first_location.get("name"),
                                "note": "Using first available location"
                            }
                        else:
                            return {
                                "valid": True,
                                "note": "Token is valid but no locations found"
                            }

                # Other status codes
                return {
                    "valid": False,
                    "error": f"Token validation failed: HTTP {response.status_code}"
                }

        except httpx.TimeoutException:
            logger.error("Token validation timeout")
            return {
                "valid": False,
                "error": "Connection timeout while validating token"
            }
        except Exception as e:
            logger.error(f"Error validating API token: {e}")
            return {
                "valid": False,
                "error": str(e)
            }

    async def _provision_via_agency(
        self,
        account_id: UUID,
        workspace_id: UUID
    ) -> Dict[str, Any]:
        """
        Provision HighLevel location via Agency API.

        TODO: Implement actual GHL Agency API call to create sub-account/location.
        This is a stub that returns mock data for now.

        Expected API flow:
        1. POST /locations (or similar endpoint) with agency token
        2. Receive location_id and API token
        3. Return provisioning details

        Args:
            account_id: Account ID
            workspace_id: Workspace ID

        Returns:
            Dict with success, location_id, api_token, api_base, or error
        """
        if not self.GHL_AGENCY_TOKEN:
            return {
                "success": False,
                "error": (
                    "GHL_AGENCY_TOKEN not configured in environment variables. "
                    "Please set GHL_AGENCY_TOKEN in .env with your SynteraIQ HighLevel Agency account token. "
                    "Alternatively, provide an 'api_token' in the request body to use manual token mode."
                )
            }

        # Implement Agency API call to create location/sub-account
        # HighLevel Agency API: POST /locations (creates new location and returns location_id + API token)
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                # Create location via Agency API
                # Reference: HighLevel Agency API documentation
                response = await client.post(
                    f"{self.GHL_AGENCY_API_BASE}/locations",
                    headers={
                        "Authorization": f"Bearer {self.GHL_AGENCY_TOKEN}",
                        "Version": "2021-07-28",
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                    },
                    json={
                        "name": f"SynteraIQ Workspace {workspace_id}",
                        # Add other required/optional params based on HighLevel Agency API spec
                        # Example: "timezone": "America/New_York", "currency": "USD", etc.
                    }
                )

                if response.status_code in [200, 201]:
                    data = response.json()
                    # HighLevel Agency API typically returns locationId and apiToken
                    location_id = data.get("locationId") or data.get("id")
                    api_token = data.get("apiToken") or data.get("access_token")

                    if not location_id or not api_token:
                        logger.error(f"HighLevel Agency API response missing required fields: {data}")
                        return {
                            "success": False,
                            "error": "Invalid response from HighLevel Agency API - missing location_id or api_token"
                        }

                    logger.info(f"✅ Successfully provisioned HighLevel location {location_id} for workspace {workspace_id}")
                    return {
                        "success": True,
                        "location_id": location_id,
                        "api_token": api_token,
                        "api_base": self.GHL_AGENCY_API_BASE,
                    }
                else:
                    error_detail = response.text
                    try:
                        error_data = response.json()
                        error_detail = error_data.get("message") or error_data.get("error") or error_detail
                    except:
                        pass

                    logger.error(f"HighLevel Agency API error ({response.status_code}): {error_detail}")
                    return {
                        "success": False,
                        "error": f"HighLevel Agency API error ({response.status_code}): {error_detail}"
                    }

        except httpx.TimeoutException:
            logger.error("HighLevel Agency API request timed out")
            return {
                "success": False,
                "error": "HighLevel Agency API request timed out. Please try again."
            }
        except httpx.RequestError as e:
            logger.error(f"HighLevel Agency API request failed: {e}")
            return {
                "success": False,
                "error": f"Failed to connect to HighLevel Agency API: {str(e)}"
            }
        except Exception as e:
            logger.error(f"Unexpected error during HighLevel Agency API provisioning: {e}", exc_info=True)
            return {
                "success": False,
                "error": f"Unexpected error during provisioning: {str(e)}"
            }

    async def disable(
        self,
        workspace_id: UUID,
        user_id: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Disable HighLevel app for workspace.

        Args:
            workspace_id: Workspace ID
            user_id: User ID (admin disabling the app)

        Returns:
            ServiceResult
        """
        try:
            workspace_app_service = await self._get_workspace_app_service()
            user_integration_repo = await self._get_user_integration_repo()
            integration_manager = await self._get_integration_manager()

            # Get provider
            provider = await integration_manager.get_provider_by_name("highlevel")
            if not provider:
                # Automatically seed the provider instead of raising error
                logger.info("HighLevel provider not found. Auto-seeding...")

                from core_platform.services.connect_iq.core.provider_utils import ensure_highlevel_provider_exists
                provider = await ensure_highlevel_provider_exists(self.session)

                logger.info(f"✅ HighLevel provider auto-created (ID: {provider.id})")

            # Disable workspace app
            disable_result = await workspace_app_service.disable_app(
                workspace_id=workspace_id,
                app_slug="highlevel",
                updated_by=user_id
            )

            if not disable_result.success:
                return disable_result

            # Disconnect integration (soft disconnect - keep data)
            integration = await user_integration_repo.get_by_workspace_and_provider(
                workspace_id, provider.id
            )

            if integration:
                await integration_manager.disconnect_integration(
                    integration_id=integration.id,
                    revoke_tokens=True
                )

            logger.info(f"HighLevel app disabled for workspace {workspace_id}")

            return ServiceResult.success_result(
                message="HighLevel app disabled successfully",
                data={}
            )

        except Exception as e:
            logger.error(f"Error disabling HighLevel: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to disable HighLevel: {str(e)}",
                errors=["DISABLE_ERROR"]
            )

