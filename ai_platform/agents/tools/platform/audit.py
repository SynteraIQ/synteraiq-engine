"""
Audit Tools

Tools for querying audit logs and user activity.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import Field

from core_platform.services.audit.event_store_service import EventStoreService
from core_platform.dynamic_components.component_builder import build_dynamic_component
from ..base import BaseTool, ToolContext, ToolExecutionError, ToolInput, ToolOutput

logger = logging.getLogger(__name__)


class QueryAuditLogsInput(ToolInput):
    """Input for querying audit logs."""
    account_id: Optional[UUID] = None
    user_id: Optional[UUID] = None
    entity_type: Optional[str] = None  # user, role, proposal, etc.
    action: Optional[str] = None  # created, updated, deleted
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    limit: int = Field(default=50, ge=1, le=1000)


class QueryAuditLogsOutput(ToolOutput):
    """Output for query audit logs."""
    events: List[Dict[str, Any]] = Field(default_factory=list)
    total_count: int = 0
    dynamic_components: List[Dict[str, Any]] = Field(default_factory=list)


class QueryAuditLogsTool(BaseTool):
    """Search audit logs for security and compliance."""
    name = "query_audit_logs"
    description = "Search audit logs for security and compliance tracking"
    required_permissions = ("audit.read",)
    input_model = QueryAuditLogsInput
    output_model = QueryAuditLogsOutput
    
    def __init__(self, audit_service: EventStoreService):
        self._service = audit_service
    
    async def run(self, payload: QueryAuditLogsInput, context: ToolContext) -> QueryAuditLogsOutput:
        account_id = payload.account_id or context.account_id
        
        result = await self._service.query_audit_logs_with_result(
            account_id=account_id,
            user_id=payload.user_id,
            entity_type=payload.entity_type,
            action=payload.action,
            start_date=payload.start_date,
            end_date=payload.end_date,
            limit=payload.limit
        )
        
        if not result.success or not result.data:
            raise ToolExecutionError(
                result.message or "Failed to query audit logs",
                code="AUDIT_QUERY_ERROR",
                details={"errors": result.errors}
            )
        
        events_data = result.data.get("events", [])
        total_count = result.data.get("total_count", 0)
        
        # Build dynamic component for audit timeline
        dynamic_components: List[Dict[str, Any]] = []
        if events_data:
            dynamic_components.append(
                build_dynamic_component(
                    component_type="audit-timeline",
                    data=events_data,
                )
            )
        
        return QueryAuditLogsOutput(
            events=events_data,
            total_count=total_count,
            dynamic_components=dynamic_components
        )
    
    def match_intent(self, message: str) -> Optional[Dict[str, Any]]:
        lower = message.lower()
        if "audit" not in lower and "log" not in lower and "history" not in lower:
            return None
        
        payload: Dict[str, Any] = {}
        
        # Extract time range
        if "today" in lower:
            payload["start_date"] = "today"
        elif "week" in lower:
            payload["start_date"] = "7_days_ago"
        elif "month" in lower:
            payload["start_date"] = "30_days_ago"
        
        return payload
    
    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        if not isinstance(result, dict):
            return None
        
        total = result.get("total_count", 0)
        events = result.get("events", [])
        
        if total == 0:
            return "No audit events found for the specified criteria."
        
        lines = [f"Found {total} audit event(s):"]
        for i, event in enumerate(events[:10], 1):
            event_type = event.get("event_type", "unknown")
            entity_type = event.get("entity_type", "unknown")
            timestamp = event.get("timestamp", "")
            lines.append(f"{i}. {event_type} on {entity_type} at {timestamp}")
        
        if total > 10:
            lines.append(f"... and {total - 10} more events")
        
        return "\n".join(lines)


class GetUserActivityInput(ToolInput):
    """Input for getting user activity."""
    user_id: Optional[UUID] = None
    email: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None


class GetUserActivityOutput(ToolOutput):
    """Output for get user activity."""
    activities: List[Dict[str, Any]] = Field(default_factory=list)
    summary: Dict[str, Any] = Field(default_factory=dict)  # login_count, actions_count, etc.
    dynamic_components: List[Dict[str, Any]] = Field(default_factory=list)


class GetUserActivityTool(BaseTool):
    """Get activity history for a specific user."""
    name = "get_user_activity"
    description = "Get activity history for a specific user"
    required_permissions = ("audit.read", "users.read")
    input_model = GetUserActivityInput
    output_model = GetUserActivityOutput
    
    def __init__(self, audit_service: EventStoreService):
        self._service = audit_service
    
    async def run(self, payload: GetUserActivityInput, context: ToolContext) -> GetUserActivityOutput:
        if not payload.user_id and not payload.email:
            raise ToolExecutionError("user_id or email required", code="MISSING_IDENTIFIER")
        
        result = await self._service.get_user_activity_with_result(
            user_id=payload.user_id,
            email=payload.email,
            account_id=context.account_id,
            start_date=payload.start_date,
            end_date=payload.end_date,
            limit=50
        )
        
        if not result.success or not result.data:
            raise ToolExecutionError(
                result.message or "Failed to get user activity",
                code="USER_ACTIVITY_ERROR",
                details={"errors": result.errors}
            )
        
        activities_data = result.data.get("activities", [])
        summary_data = result.data.get("summary", {})
        
        # Build dynamic component for user activity
        dynamic_components: List[Dict[str, Any]] = []
        if activities_data:
            dynamic_components.append(
                build_dynamic_component(
                    component_type="user-activity-timeline",
                    data={
                        "activities": activities_data,
                        "summary": summary_data,
                    },
                )
            )
        
        return GetUserActivityOutput(
            activities=activities_data,
            summary=summary_data,
            dynamic_components=dynamic_components
        )
    
    def match_intent(self, message: str) -> Optional[Dict[str, Any]]:
        lower = message.lower()
        if "activity" not in lower and "history" not in lower:
            return None
        if "user" not in lower:
            return None
        return {}
    
    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        if not isinstance(result, dict):
            return None
        
        summary = result.get("summary", {})
        activities = result.get("activities", [])
        
        if not activities:
            return "No activity found for this user in the specified time range."
        
        total = summary.get("total_actions", len(activities))
        action_counts = summary.get("action_counts", {})
        
        lines = [f"User performed {total} action(s):"]
        
        # Show action summary
        if action_counts:
            lines.append("\nActions breakdown:")
            for action, count in sorted(action_counts.items(), key=lambda x: x[1], reverse=True):
                lines.append(f"  • {action}: {count}")
        
        # Show recent activities
        if activities:
            lines.append(f"\nRecent activities:")
            for i, activity in enumerate(activities[:5], 1):
                event_type = activity.get("event_type", "unknown")
                timestamp = activity.get("timestamp", "")
                lines.append(f"{i}. {event_type} at {timestamp}")
        
        return "\n".join(lines)
