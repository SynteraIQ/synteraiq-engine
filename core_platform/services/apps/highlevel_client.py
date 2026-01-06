"""
HighLevel REST API Client

REST client for interacting with HighLevel API.
Uses API token authentication (Bearer token).
"""

from typing import Dict, Any, Optional, List
from uuid import UUID

from core_platform.services.connect_iq.connectors.base_api_connector import (
    BaseAPIConnector,
    APIAuthenticationError,
    APIRequestError,
)
from core_platform.services.connect_iq.core.base_connector import AuthType, ConnectorStatus
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class HighLevelRestClient(BaseAPIConnector):
    """
    HighLevel REST API Client.

    Provides methods to interact with HighLevel API:
    - Contacts management
    - Appointments management
    - Opportunities management
    """

    def __init__(
        self,
        config: Dict[str, Any],
        timeout: int = 30
    ):
        """
        Initialize HighLevel REST client.

        Args:
            config: Configuration dict with:
                - api_token: HighLevel API token (required)
                - location_id: HighLevel location ID (required)
                - base_url: API base URL (default: https://services.leadconnectorhq.com)
            timeout: Request timeout in seconds
        """
        # Set default base_url if not provided
        if "base_url" not in config:
            config["base_url"] = "https://services.leadconnectorhq.com"

        super().__init__(config, timeout)

        self.api_token = config.get("api_token")
        self.location_id = config.get("location_id")

        if self.api_token:
            self._auth_token = self.api_token
            self._status = ConnectorStatus.CONNECTED
        else:
            self._status = ConnectorStatus.DISCONNECTED

    @property
    def connector_name(self) -> str:
        return "highlevel"

    @property
    def auth_type(self) -> AuthType:
        return AuthType.API_KEY

    @property
    def required_config_keys(self) -> list:
        return ["api_token", "location_id"]

    def _build_headers(self) -> Dict[str, str]:
        """Build HTTP headers with API token authentication."""
        headers = super()._build_headers()

        if self.api_token:
            headers["Authorization"] = f"Bearer {self.api_token}"

        # HighLevel API expects version header
        headers["Version"] = "2021-07-28"

        return headers

    async def authenticate(self, credentials: Optional[Dict[str, Any]] = None) -> bool:
        """
        Authenticate with HighLevel API.

        For API token auth, we just validate the token is present.
        Actual authentication happens on first API call.

        Args:
            credentials: Optional credentials dict with api_token

        Returns:
            True if token is present
        """
        if credentials and "api_token" in credentials:
            self.api_token = credentials["api_token"]
            self._auth_token = self.api_token
            self.config["api_token"] = self.api_token

        if not self.api_token:
            raise APIAuthenticationError("API token is required for HighLevel authentication")

        # Test authentication by making a simple API call
        try:
            # Use location endpoint to verify token works
            await self.get(f"/locations/{self.location_id}")
            self._status = ConnectorStatus.CONNECTED
            return True
        except Exception as e:
            logger.error(f"HighLevel authentication failed: {e}")
            self._status = ConnectorStatus.ERROR
            raise APIAuthenticationError(f"Authentication failed: {e}")

    async def test_connection(self) -> Dict[str, Any]:
        """
        Test connection to HighLevel API.

        Returns:
            Connection test result with connected status and latency
        """
        try:
            import time
            start_time = time.time()

            # Test by getting location info
            response = await self.get(f"/locations/{self.location_id}")

            latency_ms = int((time.time() - start_time) * 1000)
            self._status = ConnectorStatus.CONNECTED

            return {
                "connected": True,
                "latency_ms": latency_ms,
                "connector": self.connector_name,
                "location_id": self.location_id,
                "location_name": response.get("name"),
            }
        except APIAuthenticationError as e:
            self._status = ConnectorStatus.ERROR
            return {
                "connected": False,
                "error": f"Authentication failed: {e}",
                "connector": self.connector_name,
            }
        except Exception as e:
            self._status = ConnectorStatus.ERROR
            return {
                "connected": False,
                "error": str(e),
                "connector": self.connector_name,
            }

    async def execute_operation(
        self,
        operation: str,
        params: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Execute a HighLevel operation.

        Args:
            operation: Operation name (e.g., "get_contact", "create_appointment")
            params: Operation parameters

        Returns:
            Operation result
        """
        # Map operation names to methods
        operation_map = {
            "get_contact": lambda: self.get_contact(params.get("contact_id")),
            "create_contact": lambda: self.create_contact(params),
            "update_contact": lambda: self.update_contact(params.get("contact_id"), params),
            "get_appointments": lambda: self.get_appointments(params),
            "create_appointment": lambda: self.create_appointment(params),
            "get_opportunities": lambda: self.get_opportunities(params),
        }

        if operation not in operation_map:
            raise ValueError(f"Unknown operation: {operation}")

        return await operation_map[operation]()

    # ========== Contacts Methods ==========

    async def get_contacts(
        self,
        filters: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Get contacts for the location.

        Args:
            filters: Optional filters (query, limit, etc.)

        Returns:
            Contacts response with contacts list
        """
        params = {}
        if filters:
            if "query" in filters:
                params["query"] = filters["query"]
            if "limit" in filters:
                params["limit"] = filters["limit"]
            if "startAfter" in filters:
                params["startAfter"] = filters["startAfter"]

        return await self.get(f"/contacts/?locationId={self.location_id}", params=params)

    async def get_contact(self, contact_id: str) -> Dict[str, Any]:
        """
        Get a specific contact by ID.

        Args:
            contact_id: Contact ID

        Returns:
            Contact data
        """
        return await self.get(f"/contacts/{contact_id}")

    async def create_contact(self, contact_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Create a new contact.

        Args:
            contact_data: Contact data (name, email, phone, etc.)

        Returns:
            Created contact data
        """
        # Ensure locationId is set
        contact_data["locationId"] = self.location_id

        return await self.post("/contacts/", json_data=contact_data)

    async def update_contact(
        self,
        contact_id: str,
        contact_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Update an existing contact.

        Args:
            contact_id: Contact ID
            contact_data: Updated contact data

        Returns:
            Updated contact data
        """
        return await self.put(f"/contacts/{contact_id}", json_data=contact_data)

    async def delete_contact(self, contact_id: str) -> Dict[str, Any]:
        """
        Delete a contact.

        Args:
            contact_id: Contact ID

        Returns:
            Deletion result
        """
        return await self.delete(f"/contacts/{contact_id}")

    # ========== Appointments Methods ==========

    async def get_appointments(
        self,
        filters: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Get appointments for the location.

        Args:
            filters: Optional filters (startDate, endDate, calendarId, etc.)

        Returns:
            Appointments response
        """
        params = {"locationId": self.location_id}
        if filters:
            if "startDate" in filters:
                params["startDate"] = filters["startDate"]
            if "endDate" in filters:
                params["endDate"] = filters["endDate"]
            if "calendarId" in filters:
                params["calendarId"] = filters["calendarId"]
            if "contactId" in filters:
                params["contactId"] = filters["contactId"]

        return await self.get("/appointments/", params=params)

    async def get_appointment(self, appointment_id: str) -> Dict[str, Any]:
        """
        Get a specific appointment by ID.

        Args:
            appointment_id: Appointment ID

        Returns:
            Appointment data
        """
        return await self.get(f"/appointments/{appointment_id}")

    async def create_appointment(self, appointment_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Create a new appointment.

        Args:
            appointment_data: Appointment data (title, startTime, calendarId, etc.)

        Returns:
            Created appointment data
        """
        # Ensure locationId is set
        appointment_data["locationId"] = self.location_id

        return await self.post("/appointments/", json_data=appointment_data)

    async def update_appointment(
        self,
        appointment_id: str,
        appointment_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Update an existing appointment.

        Args:
            appointment_id: Appointment ID
            appointment_data: Updated appointment data

        Returns:
            Updated appointment data
        """
        return await self.put(f"/appointments/{appointment_id}", json_data=appointment_data)

    async def delete_appointment(self, appointment_id: str) -> Dict[str, Any]:
        """
        Delete an appointment.

        Args:
            appointment_id: Appointment ID

        Returns:
            Deletion result
        """
        return await self.delete(f"/appointments/{appointment_id}")

    # ========== Opportunities Methods ==========

    async def get_opportunities(
        self,
        filters: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Get opportunities for the location.

        Args:
            filters: Optional filters (contactId, pipelineId, stageId, etc.)

        Returns:
            Opportunities response
        """
        params = {"locationId": self.location_id}
        if filters:
            if "contactId" in filters:
                params["contactId"] = filters["contactId"]
            if "pipelineId" in filters:
                params["pipelineId"] = filters["pipelineId"]
            if "stageId" in filters:
                params["stageId"] = filters["stageId"]

        return await self.get("/opportunities/", params=params)

    async def get_opportunity(self, opportunity_id: str) -> Dict[str, Any]:
        """
        Get a specific opportunity by ID.

        Args:
            opportunity_id: Opportunity ID

        Returns:
            Opportunity data
        """
        return await self.get(f"/opportunities/{opportunity_id}")

    async def create_opportunity(self, opportunity_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Create a new opportunity.

        Args:
            opportunity_data: Opportunity data (name, pipelineId, stageId, etc.)

        Returns:
            Created opportunity data
        """
        # Ensure locationId is set
        opportunity_data["locationId"] = self.location_id

        return await self.post("/opportunities/", json_data=opportunity_data)

    async def update_opportunity(
        self,
        opportunity_id: str,
        opportunity_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Update an existing opportunity.

        Args:
            opportunity_id: Opportunity ID
            opportunity_data: Updated opportunity data

        Returns:
            Updated opportunity data
        """
        return await self.put(f"/opportunities/{opportunity_id}", json_data=opportunity_data)

    async def delete_opportunity(self, opportunity_id: str) -> Dict[str, Any]:
        """
        Delete an opportunity.

        Args:
            opportunity_id: Opportunity ID

        Returns:
            Deletion result
        """
        return await self.delete(f"/opportunities/{opportunity_id}")

