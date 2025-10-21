"""
Audit Event Entity to Response Mapper

Handles conversion between AuditEvent entity and response models with display-friendly fields.
"""

from typing import Optional, Dict, Any
from core_platform.entities.audit.audit_event import AuditEvent
from api_gateway.contracts.v1.audit.audit_event import AuditEventResponse, AuditEventListItemResponse
from api_gateway.mappers.base_display_mapper import BaseDisplayMapper


class AuditEventMapper(BaseDisplayMapper):
    """
    Mapper for AuditEvent entities to response models.

    Provides display-friendly transformations including:
    - Formatted timestamps (relative and display formats)
    - Actor display names (when user lookup provided)
    - Semantic formatting for event types
    - Action display extraction (e.g., "proposal.created" -> "Created")
    """

    @classmethod
    def format_action_display(cls, event_type: str) -> str:
        """
        Extract and format action from event_type for display.

        Examples:
            "proposal.created" -> "Created"
            "approval_step.approved" -> "Approved"
            "department.deleted" -> "Deleted"

        Args:
            event_type: Full event type (e.g., "proposal.created")

        Returns:
            Capitalized action string (e.g., "Created")
        """
        parts = event_type.split('.')
        if len(parts) > 1:
            return parts[-1].capitalize()
        return event_type.capitalize()

    @classmethod
    def to_response(
        cls,
        audit_event: AuditEvent,
        user_lookup: Optional[Dict[str, str]] = None
    ) -> AuditEventResponse:
        """
        Convert AuditEvent entity to AuditEventResponse.

        Args:
            audit_event: AuditEvent entity
            user_lookup: Optional dict mapping user IDs to display names

        Returns:
            AuditEventResponse instance with all fields and display properties
        """
        # Base fields from entity
        event_dict = {
            'id': audit_event.id,
            'event_type': audit_event.event_type,
            'entity_type': audit_event.entity_type,
            'entity_id': audit_event.entity_id,
            'account_id': audit_event.account_id,
            'actor_id': audit_event.actor_id,
            'payload': audit_event.payload or {},
            'metadata': audit_event.event_metadata,
            'timestamp': audit_event.timestamp,
            'stream_id': audit_event.stream_id,
            'entity_audit_id': audit_event.entity_audit_id,
        }

        # Add display fields
        event_dict['action_display'] = cls.format_action_display(audit_event.event_type)
        event_dict['timestamp_display'] = cls.format_display_date(
            audit_event.timestamp,
            format_style="indian"
        )
        event_dict['timestamp_relative'] = cls.format_relative_time(
            audit_event.timestamp
        )

        # Add actor display name if available
        if audit_event.actor_id and user_lookup:
            event_dict['actor_display'] = cls.get_user_display_name(
                str(audit_event.actor_id),
                user_lookup,
                fallback="System"
            )
        elif audit_event.actor_id:
            event_dict['actor_display'] = "User"
        else:
            event_dict['actor_display'] = "System"

        return AuditEventResponse(**event_dict)

    @classmethod
    def to_list_item_response(
        cls,
        audit_event: AuditEvent,
        user_lookup: Optional[Dict[str, str]] = None
    ) -> AuditEventListItemResponse:
        """
        Convert AuditEvent entity to lightweight list item response.

        Args:
            audit_event: AuditEvent entity
            user_lookup: Optional dict mapping user IDs to display names

        Returns:
            AuditEventListItemResponse instance for list views
        """
        # Get actor display
        if audit_event.actor_id and user_lookup:
            actor_display = cls.get_user_display_name(
                str(audit_event.actor_id),
                user_lookup,
                fallback="System"
            )
        elif audit_event.actor_id:
            actor_display = "User"
        else:
            actor_display = "System"

        return AuditEventListItemResponse(
            id=audit_event.id,
            event_type=audit_event.event_type,
            action_display=cls.format_action_display(audit_event.event_type),
            entity_type=audit_event.entity_type,
            entity_id=audit_event.entity_id,
            actor_display=actor_display,
            timestamp_relative=cls.format_relative_time(audit_event.timestamp),
            payload=audit_event.payload or {}
        )

    @classmethod
    def to_dict(
        cls,
        audit_event: AuditEvent,
        user_lookup: Optional[Dict[str, str]] = None
    ) -> Dict[str, Any]:
        """
        Convert AuditEvent to dictionary with display fields.

        Args:
            audit_event: AuditEvent entity
            user_lookup: Optional dict mapping user IDs to display names

        Returns:
            Dictionary representation with display fields
        """
        response = cls.to_response(audit_event, user_lookup)
        return response.model_dump()
