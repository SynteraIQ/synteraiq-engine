"""
HighLevel MCP Client - AI/LLM-Oriented Wrapper

Provides context-rich methods for AI/LLM interactions with HighLevel API.
Uses HighLevelRestClient internally but formats responses for LLM consumption.
"""

from typing import Dict, Any, Optional, List
from uuid import UUID
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.apps.highlevel_client import HighLevelRestClient
from core_platform.services.connect_iq.core.token_manager import TokenManager
from core_platform.repositories.integrations.user_integration import UserIntegrationRepository
from core_platform.repositories.integrations.integration_token import IntegrationTokenRepository
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class HighLevelMCPClient:
    """
    HighLevel MCP Client - AI/LLM-Oriented Wrapper.

    Provides high-level methods optimized for AI/LLM interactions:
    - Context-rich responses formatted for LLM consumption
    - Natural language search and queries
    - Summarized data views
    - Relationship-aware data retrieval

    Uses HighLevelRestClient internally for actual API calls.
    """

    def __init__(
        self,
        session: AsyncSession,
        user_integration_id: UUID,
        location_id: str,
        api_base: str = "https://services.leadconnectorhq.com"
    ):
        """
        Initialize HighLevel MCP Client.

        Args:
            session: Database session
            user_integration_id: User integration ID for token retrieval
            location_id: HighLevel location ID
            api_base: API base URL
        """
        self.session = session
        self.user_integration_id = user_integration_id
        self.location_id = location_id
        self.api_base = api_base

        # Initialize components
        self.token_manager = TokenManager(session)
        self.user_integration_repo = UserIntegrationRepository(session)
        self.integration_token_repo = IntegrationTokenRepository(session)

        # REST client will be initialized lazily with token
        self._rest_client: Optional[HighLevelRestClient] = None

    async def _get_rest_client(self) -> HighLevelRestClient:
        """
        Get or create REST client with current token.

        Returns:
            HighLevelRestClient instance
        """
        if self._rest_client is None:
            # Get API token from storage
            api_token = await self._get_api_token()

            if not api_token:
                raise ValueError("API token not found for HighLevel integration")

            # Create REST client
            config = {
                "api_token": api_token,
                "location_id": self.location_id,
                "base_url": self.api_base,
            }
            self._rest_client = HighLevelRestClient(config)

            # Authenticate
            await self._rest_client.authenticate()

        return self._rest_client

    async def _get_api_token(self) -> Optional[str]:
        """
        Get API token from storage.

        HighLevel API tokens are stored as access tokens via TokenManager.
        They should be available via get_access_token from Redis.

        Returns:
            API token or None
        """
        try:
            # Get access token from Redis (API tokens are stored as access tokens)
            token = await self.token_manager.get_access_token(self.user_integration_id)
            return token
        except Exception as e:
            logger.error(f"Error retrieving API token: {e}")
            return None

    # ========== Contact Context Methods ==========

    async def search_contacts(
        self,
        query: str,
        limit: int = 20
    ) -> Dict[str, Any]:
        """
        Search contacts with natural language query.

        Formats results for LLM consumption with context.

        Args:
            query: Search query (name, email, phone, etc.)
            limit: Maximum number of results

        Returns:
            Context-rich contact search results
        """
        try:
            client = await self._get_rest_client()

            # Search contacts
            response = await client.get_contacts(filters={"query": query, "limit": limit})

            contacts = response.get("contacts", [])

            # Format for LLM consumption
            formatted_contacts = []
            for contact in contacts:
                formatted_contacts.append({
                    "id": contact.get("id"),
                    "name": contact.get("name"),
                    "email": contact.get("email"),
                    "phone": contact.get("phone"),
                    "company": contact.get("companyName"),
                    "tags": contact.get("tags", []),
                    "created_at": contact.get("dateAdded"),
                    "last_contacted": contact.get("dateLastActivity"),
                    "summary": self._format_contact_summary(contact),
                })

            return {
                "query": query,
                "count": len(formatted_contacts),
                "contacts": formatted_contacts,
                "context": f"Found {len(formatted_contacts)} contacts matching '{query}'",
            }
        except Exception as e:
            logger.error(f"Error searching contacts: {e}")
            return {
                "query": query,
                "count": 0,
                "contacts": [],
                "error": str(e),
            }

    async def get_contact_context(
        self,
        contact_id: str
    ) -> Dict[str, Any]:
        """
        Get comprehensive context about a contact.

        Includes contact details, recent interactions, appointments, opportunities.

        Args:
            contact_id: Contact ID

        Returns:
            Comprehensive contact context
        """
        try:
            client = await self._get_rest_client()

            # Get contact details
            contact = await client.get_contact(contact_id)

            # Get related appointments
            appointments_response = await client.get_appointments(
                filters={"contactId": contact_id, "limit": 10}
            )
            appointments = appointments_response.get("appointments", [])

            # Get related opportunities
            opportunities_response = await client.get_opportunities(
                filters={"contactId": contact_id}
            )
            opportunities = opportunities_response.get("opportunities", [])

            # Format comprehensive context
            return {
                "contact": {
                    "id": contact.get("id"),
                    "name": contact.get("name"),
                    "email": contact.get("email"),
                    "phone": contact.get("phone"),
                    "company": contact.get("companyName"),
                    "address": contact.get("address"),
                    "tags": contact.get("tags", []),
                    "custom_fields": contact.get("customFields", {}),
                    "created_at": contact.get("dateAdded"),
                    "last_contacted": contact.get("dateLastActivity"),
                },
                "recent_appointments": [
                    {
                        "id": apt.get("id"),
                        "title": apt.get("title"),
                        "start_time": apt.get("startTime"),
                        "calendar": apt.get("calendarName"),
                        "status": apt.get("status"),
                    }
                    for apt in appointments[:5]  # Last 5 appointments
                ],
                "opportunities": [
                    {
                        "id": opp.get("id"),
                        "name": opp.get("title"),
                        "value": opp.get("monetaryValue"),
                        "stage": opp.get("stage"),
                        "pipeline": opp.get("pipelineName"),
                        "status": opp.get("status"),
                    }
                    for opp in opportunities
                ],
                "summary": self._format_contact_context_summary(contact, appointments, opportunities),
            }
        except Exception as e:
            logger.error(f"Error getting contact context: {e}")
            return {
                "contact_id": contact_id,
                "error": str(e),
            }

    # ========== Appointments Context Methods ==========

    async def get_upcoming_appointments(
        self,
        days_ahead: int = 7
    ) -> Dict[str, Any]:
        """
        Get upcoming appointments with context.

        Args:
            days_ahead: Number of days to look ahead (default: 7)

        Returns:
            Upcoming appointments with context
        """
        try:
            client = await self._get_rest_client()

            # Calculate date range
            from datetime import datetime, timedelta
            start_date = datetime.now().isoformat()
            end_date = (datetime.now() + timedelta(days=days_ahead)).isoformat()

            # Get appointments
            response = await client.get_appointments(
                filters={"startDate": start_date, "endDate": end_date}
            )

            appointments = response.get("appointments", [])

            # Sort by start time
            appointments.sort(key=lambda x: x.get("startTime", ""))

            # Format for LLM
            formatted_appointments = []
            for apt in appointments:
                formatted_appointments.append({
                    "id": apt.get("id"),
                    "title": apt.get("title"),
                    "start_time": apt.get("startTime"),
                    "end_time": apt.get("endTime"),
                    "contact": apt.get("contactName"),
                    "contact_id": apt.get("assignedTo"),
                    "calendar": apt.get("calendarName"),
                    "status": apt.get("status"),
                    "location": apt.get("address"),
                    "notes": apt.get("notes"),
                })

            return {
                "count": len(formatted_appointments),
                "days_ahead": days_ahead,
                "appointments": formatted_appointments,
                "summary": f"Found {len(formatted_appointments)} upcoming appointments in the next {days_ahead} days",
            }
        except Exception as e:
            logger.error(f"Error getting upcoming appointments: {e}")
            return {
                "count": 0,
                "appointments": [],
                "error": str(e),
            }

    # ========== Opportunities Context Methods ==========

    async def get_opportunities_summary(
        self,
        filters: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Get opportunities with summary and context.

        Args:
            filters: Optional filters (pipelineId, stageId, contactId)

        Returns:
            Opportunities summary with context
        """
        try:
            client = await self._get_rest_client()

            # Get opportunities
            response = await client.get_opportunities(filters=filters or {})
            opportunities = response.get("opportunities", [])

            # Calculate summary stats
            total_value = sum(
                float(opp.get("monetaryValue", 0) or 0)
                for opp in opportunities
            )

            # Group by stage
            by_stage = {}
            for opp in opportunities:
                stage = opp.get("stage") or "Unknown"
                if stage not in by_stage:
                    by_stage[stage] = []
                by_stage[stage].append(opp)

            # Format for LLM
            formatted_opportunities = []
            for opp in opportunities:
                formatted_opportunities.append({
                    "id": opp.get("id"),
                    "name": opp.get("title"),
                    "value": opp.get("monetaryValue"),
                    "stage": opp.get("stage"),
                    "pipeline": opp.get("pipelineName"),
                    "contact": opp.get("contactName"),
                    "contact_id": opp.get("contactId"),
                    "status": opp.get("status"),
                    "created_at": opp.get("dateAdded"),
                })

            return {
                "count": len(formatted_opportunities),
                "total_value": total_value,
                "by_stage": {
                    stage: len(opps)
                    for stage, opps in by_stage.items()
                },
                "opportunities": formatted_opportunities,
                "summary": f"Found {len(formatted_opportunities)} opportunities with total value of ${total_value:,.2f}",
            }
        except Exception as e:
            logger.error(f"Error getting opportunities summary: {e}")
            return {
                "count": 0,
                "opportunities": [],
                "error": str(e),
            }

    # ========== Helper Methods ==========

    def _format_contact_summary(self, contact: Dict[str, Any]) -> str:
        """Format contact data into a natural language summary."""
        parts = []

        if contact.get("name"):
            parts.append(f"Name: {contact['name']}")
        if contact.get("email"):
            parts.append(f"Email: {contact['email']}")
        if contact.get("phone"):
            parts.append(f"Phone: {contact['phone']}")
        if contact.get("companyName"):
            parts.append(f"Company: {contact['companyName']}")

        return " | ".join(parts) if parts else "Contact information available"

    def _format_contact_context_summary(
        self,
        contact: Dict[str, Any],
        appointments: List[Dict[str, Any]],
        opportunities: List[Dict[str, Any]]
    ) -> str:
        """Format comprehensive contact context summary."""
        summary_parts = [f"Contact: {contact.get('name', 'Unknown')}"]

        if appointments:
            summary_parts.append(f"{len(appointments)} recent appointments")
        if opportunities:
            opp_value = sum(float(opp.get("monetaryValue", 0) or 0) for opp in opportunities)
            summary_parts.append(f"{len(opportunities)} opportunities (${opp_value:,.2f} total)")

        return ". ".join(summary_parts)

