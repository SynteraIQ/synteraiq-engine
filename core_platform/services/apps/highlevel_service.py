"""
HighLevel Service - MCP-Only Interface for HighLevel Integration

Provides AI/LLM-oriented methods for HighLevel operations.
Uses MCP client which wraps REST client internally for context-rich responses.
"""

from typing import Dict, Any, Optional, List
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.services.apps.highlevel_mcp_client import HighLevelMCPClient
from core_platform.services.apps.workspace_app_service import WorkspaceAppService
from core_platform.services.connect_iq.core.token_manager import TokenManager
from core_platform.repositories.integrations.user_integration import UserIntegrationRepository
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class HighLevelService(BaseService):
    """
    HighLevel Service - MCP-Only Interface for AI/LLM Interactions.

    Provides context-rich methods optimized for AI/LLM interactions:
    - Natural language search and queries
    - Context-rich responses formatted for LLM consumption
    - Relationship-aware data retrieval
    - Summarized data views

    Note: MCP client uses REST client internally, but REST is not exposed.
    """

    def __init__(self, session: AsyncSession):
        super().__init__(session)
        self._workspace_app_service = None
        self._token_manager = None
        self._user_integration_repo = None

    def get_service_name(self) -> str:
        return "HighLevelService"

    async def _get_workspace_app_service(self) -> WorkspaceAppService:
        if not self._workspace_app_service:
            self._workspace_app_service = WorkspaceAppService(self.session)
        return self._workspace_app_service

    async def _get_token_manager(self) -> TokenManager:
        if not self._token_manager:
            self._token_manager = TokenManager(self.session)
        return self._token_manager

    async def _get_user_integration_repo(self) -> UserIntegrationRepository:
        if not self._user_integration_repo:
            self._user_integration_repo = UserIntegrationRepository(self.session)
        return self._user_integration_repo

    async def _get_workspace_app_config(
        self,
        workspace_id: UUID
    ) -> Optional[Dict[str, Any]]:
        """
        Get HighLevel workspace app configuration.

        Args:
            workspace_id: Workspace ID

        Returns:
            Workspace app config or None if not enabled
        """
        workspace_app_service = await self._get_workspace_app_service()
        workspace_app = await workspace_app_service.get_by_workspace_and_app(
            workspace_id, "highlevel"
        )

        if not workspace_app or workspace_app.status != "enabled":
            return None

        return workspace_app.config or {}

    async def get_mcp_client(
        self,
        workspace_id: UUID
    ) -> Optional[HighLevelMCPClient]:
        """
        Get HighLevel MCP client (AI/LLM-oriented interface).

        MCP client is the primary interface for HighLevel integration.
        It uses REST client internally but provides context-rich responses for AI/LLM.

        Args:
            workspace_id: Workspace ID

        Returns:
            HighLevelMCPClient, or None if app not enabled
        """
        config = await self._get_workspace_app_config(workspace_id)
        if not config:
            return None

        location_id = config.get("location_id")
        api_base = config.get("api_base", "https://services.leadconnectorhq.com")
        user_integration_id_str = config.get("user_integration_id")

        if not location_id:
            logger.error(f"HighLevel location_id not found in config for workspace {workspace_id}")
            return None

        if not user_integration_id_str:
            logger.error(f"HighLevel user_integration_id not found in config for workspace {workspace_id}")
            return None

        user_integration_id = UUID(user_integration_id_str)
        return HighLevelMCPClient(
            session=self.session,
            user_integration_id=user_integration_id,
            location_id=location_id,
            api_base=api_base
        )

    # ========== MCP-Only Methods (AI/LLM-Oriented Interface) ==========

    async def search_contacts(
        self,
        workspace_id: UUID,
        query: str,
        limit: int = 20
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Search contacts with natural language query (MCP interface).

        Provides context-rich responses optimized for AI/LLM interactions.

        Args:
            workspace_id: Workspace ID
            query: Search query (name, email, phone, etc.)
            limit: Maximum results

        Returns:
            ServiceResult with context-rich contact search results
        """
        try:
            client = await self.get_mcp_client(workspace_id)
            if not client:
                return ServiceResult.error_result(
                    message="HighLevel app is not enabled for this workspace",
                    errors=["APP_NOT_ENABLED"]
                )

            response = await client.search_contacts(query, limit=limit)
            return ServiceResult.success_result(
                message="Contacts searched successfully",
                data=response
            )
        except Exception as e:
            logger.error(f"Error searching contacts: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to search contacts: {str(e)}",
                errors=["API_ERROR"]
            )

    async def get_contact_context(
        self,
        workspace_id: UUID,
        contact_id: str
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get comprehensive contact context (MCP interface).

        Includes contact details, recent interactions, appointments, opportunities.

        Args:
            workspace_id: Workspace ID
            contact_id: Contact ID

        Returns:
            ServiceResult with comprehensive contact context
        """
        try:
            client = await self.get_mcp_client(workspace_id)
            if not client:
                return ServiceResult.error_result(
                    message="HighLevel app is not enabled for this workspace",
                    errors=["APP_NOT_ENABLED"]
                )

            response = await client.get_contact_context(contact_id)
            return ServiceResult.success_result(
                message="Contact context retrieved successfully",
                data=response
            )
        except Exception as e:
            logger.error(f"Error getting contact context: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to get contact context: {str(e)}",
                errors=["API_ERROR"]
            )

    async def get_upcoming_appointments(
        self,
        workspace_id: UUID,
        days_ahead: int = 7
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get upcoming appointments with context (MCP interface).

        Args:
            workspace_id: Workspace ID
            days_ahead: Number of days to look ahead (default: 7)

        Returns:
            ServiceResult with upcoming appointments context
        """
        try:
            client = await self.get_mcp_client(workspace_id)
            if not client:
                return ServiceResult.error_result(
                    message="HighLevel app is not enabled for this workspace",
                    errors=["APP_NOT_ENABLED"]
                )

            response = await client.get_upcoming_appointments(days_ahead=days_ahead)
            return ServiceResult.success_result(
                message="Upcoming appointments retrieved successfully",
                data=response
            )
        except Exception as e:
            logger.error(f"Error getting upcoming appointments: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to get upcoming appointments: {str(e)}",
                errors=["API_ERROR"]
            )

    async def get_opportunities_summary(
        self,
        workspace_id: UUID,
        filters: Optional[Dict[str, Any]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get opportunities summary with context (MCP interface).

        Args:
            workspace_id: Workspace ID
            filters: Optional filters (pipelineId, stageId, contactId)

        Returns:
            ServiceResult with opportunities summary context
        """
        try:
            client = await self.get_mcp_client(workspace_id)
            if not client:
                return ServiceResult.error_result(
                    message="HighLevel app is not enabled for this workspace",
                    errors=["APP_NOT_ENABLED"]
                )

            response = await client.get_opportunities_summary(filters=filters)
            return ServiceResult.success_result(
                message="Opportunities summary retrieved successfully",
                data=response
            )
        except Exception as e:
            logger.error(f"Error getting opportunities summary: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to get opportunities summary: {str(e)}",
                errors=["API_ERROR"]
            )

