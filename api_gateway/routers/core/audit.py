"""
Audit API Router

Provides endpoints for querying audit events and building audit dashboards.
"""

from typing import List, Dict, Any, Optional
from uuid import UUID, uuid4
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends, Query, HTTPException, status
from fastapi.responses import Response, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.audit.event_store_repository import EventStoreRepository
from core_platform.repositories.core.user import UserRepository
from core_platform.entities.audit.audit_event import AuditEvent
from core_platform.services.audit.audit_export_service import AuditExportService
from core_platform.serializers.audit import AuditEventCSVSerializer, AuditEventJSONSerializer
from core_platform.utils.logging import get_logger
from core_platform.db.async_session import get_async_session
from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.middleware.authorization import PermissionChecker
from api_gateway.mappers.audit.audit_event import AuditEventMapper
from core_platform.services.audit.version_service import VersionService

logger = get_logger(__name__)

router = APIRouter(prefix="/audit", tags=["audit"])


# ============================================================================
# Helper Functions for Consistent Data Transformation
# ============================================================================
def transform_audit_event_to_response(entity: AuditEvent, user_lookup: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """Transform a single audit event entity to response format using mapper."""
    if entity is None:
        return None

    response = AuditEventMapper.to_response(entity, user_lookup)
    if hasattr(response, 'model_dump'):
        return response.model_dump()
    return response


def transform_audit_events_to_response(entities: List[AuditEvent], user_lookup: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
    """Transform multiple audit event entities to response format using mapper."""
    return [transform_audit_event_to_response(entity, user_lookup) for entity in entities if entity]


async def build_user_lookup(events: List[AuditEvent], session: AsyncSession) -> Dict[str, str]:
    """
    Build a lookup dictionary mapping user IDs to display names.

    Args:
        events: List of audit events
        session: Database session

    Returns:
        Dictionary mapping user_id (as string) to full name
    """
    # Extract unique actor IDs from events
    actor_ids = {event.actor_id for event in events if event.actor_id}

    if not actor_ids:
        return {}

    # Fetch users
    user_repo = UserRepository(session)
    user_lookup = {}

    for actor_id in actor_ids:
        user = await user_repo.get_by_id(actor_id)
        if user:
            user_lookup[str(actor_id)] = user.full_name or user.email

    return user_lookup


# ============================================================================
# Version History (entity audit tables; requires audit.read)
# ============================================================================

@router.get("/entity/{entity_type}/entities-with-versions")
async def list_entities_with_versions(
    entity_type: str,
    limit: int = Query(50, ge=1, le=200, description="Page size"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    _: bool = Depends(PermissionChecker("audit.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """List entities that have version history, with latest version per entity (for list-by-type UX). Requires audit.read."""
    handler = ServiceHandler(session, current_user)
    service_result = await handler.execute_service(
        service_class=VersionService,
        method_name="list_entities_with_versions",
        entity_type=entity_type,
        account_id=current_user.account_id,
        limit=limit,
        offset=offset
    )
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "QUERY_ERROR"
        )
    return handler.success_response(
        data=service_result.data,
        message=service_result.message,
        meta={
            "pagination": {
                "limit": limit,
                "offset": offset,
                "total": service_result.data.get("total", 0)
            }
        }
    )


@router.get("/entity/{entity_type}/{entity_id}/versions/compare")
async def compare_entity_versions(
    entity_type: str,
    entity_id: UUID,
    version_a: int = Query(..., ge=1, description="First version number (1-based)"),
    version_b: int = Query(..., ge=1, description="Second version number (1-based)"),
    _: bool = Depends(PermissionChecker("audit.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Compare two versions of an entity (field-level diff). Requires audit.read."""
    handler = ServiceHandler(session, current_user)
    service_result = await handler.execute_service(
        service_class=VersionService,
        method_name="compare_versions",
        entity_type=entity_type,
        entity_id=entity_id,
        version_a=version_a,
        version_b=version_b,
        account_id=current_user.account_id
    )
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "QUERY_ERROR"
        )
    return handler.success_response(
        data=service_result.data,
        message=service_result.message
    )


@router.get("/entity/{entity_type}/{entity_id}/versions/by-number/{version_number}")
async def get_entity_version_by_number(
    entity_type: str,
    entity_id: UUID,
    version_number: int,
    _: bool = Depends(PermissionChecker("audit.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Get snapshot of an entity at a specific version (by 1-based version number). Requires audit.read."""
    handler = ServiceHandler(session, current_user)
    service_result = await handler.execute_service(
        service_class=VersionService,
        method_name="get_version_snapshot",
        entity_type=entity_type,
        entity_id=entity_id,
        version_number=version_number,
        account_id=current_user.account_id
    )
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "QUERY_ERROR"
        )
    return handler.success_response(
        data=service_result.data,
        message=service_result.message
    )


@router.get("/entity/{entity_type}/{entity_id}/versions/{version_id}")
async def get_entity_version_by_id(
    entity_type: str,
    entity_id: UUID,
    version_id: UUID,
    _: bool = Depends(PermissionChecker("audit.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Get snapshot of an entity at a specific version (by version_id = audit row id). Requires audit.read."""
    handler = ServiceHandler(session, current_user)
    service_result = await handler.execute_service(
        service_class=VersionService,
        method_name="get_version_snapshot",
        entity_type=entity_type,
        entity_id=entity_id,
        version_id=version_id,
        account_id=current_user.account_id
    )
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "QUERY_ERROR"
        )
    return handler.success_response(
        data=service_result.data,
        message=service_result.message
    )


@router.get("/entity/{entity_type}/{entity_id}/versions")
async def list_entity_versions(
    entity_type: str,
    entity_id: UUID,
    limit: int = Query(100, ge=1, le=1000, description="Maximum versions to return"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    _: bool = Depends(PermissionChecker("audit.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """List versions for an entity (oldest first), with version_number 1-based. Requires audit.read."""
    handler = ServiceHandler(session, current_user)
    service_result = await handler.execute_service(
        service_class=VersionService,
        method_name="list_versions",
        entity_type=entity_type,
        entity_id=entity_id,
        account_id=current_user.account_id,
        limit=limit,
        offset=offset
    )
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "QUERY_ERROR"
        )
    return handler.success_response(
        data=service_result.data,
        message=service_result.message,
        meta={
            "pagination": {
                "limit": limit,
                "offset": offset,
                "total": service_result.data.get("total", 0)
            }
        }
    )


@router.get("/entity/{entity_type}/{entity_id}/history")
async def get_entity_history(
    entity_type: str,
    entity_id: UUID,
    limit: int = Query(default=100, le=1000),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Get complete audit history for a specific entity.

    Returns all events for an entity ordered by timestamp DESC (newest first).
    """
    try:
        event_repo = EventStoreRepository(session)

        events = await event_repo.get_entity_events(
            entity_type=entity_type,
            entity_id=entity_id,
            limit=limit,
            offset=offset
        )

        total_count = await event_repo.count_entity_events(
            entity_type=entity_type,
            entity_id=entity_id
        )

        # Build user lookup for actor display names
        user_lookup = await build_user_lookup(events, session)

        return {
            "events": transform_audit_events_to_response(events, user_lookup),
            "total": total_count,
            "limit": limit,
            "offset": offset,
            "entity_type": entity_type,
            "entity_id": str(entity_id)
        }

    except Exception as e:
        logger.error(f"Error retrieving entity history: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve entity history: {str(e)}"
        )


@router.get("/account/activity")
async def get_account_activity(
    start_time: Optional[datetime] = Query(default=None),
    end_time: Optional[datetime] = Query(default=None),
    event_types: Optional[List[str]] = Query(default=None),
    entity_types: Optional[List[str]] = Query(default=None),
    actions: Optional[List[str]] = Query(default=None, description="Filter by action: created, updated, deleted, approved, rejected"),
    actor_id: Optional[UUID] = Query(default=None, description="Filter by user who performed the action"),
    system_only: bool = Query(default=False, description="Filter for system events (no actor)"),
    # Pagination
    page: int = Query(default=1, ge=1, description="Page number"),
    page_size: int = Query(default=10, ge=1, le=100, description="Items per page"),
    # Legacy params for backward compatibility
    limit: Optional[int] = Query(default=None, le=1000),
    offset: Optional[int] = Query(default=None, ge=0),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Get recent activity for the current account.

    Supports filtering by time range, event types, entity types, actions, and actor.
    Supports pagination with page/page_size or legacy limit/offset.
    """
    try:
        account_id = current_user.account_id
        event_repo = EventStoreRepository(session)

        # Default to last 30 days if no time range specified
        if not start_time:
            start_time = datetime.now(timezone.utc) - timedelta(days=30)

        # Handle legacy limit/offset vs new page/page_size
        if limit is not None:
            actual_limit = limit
            actual_offset = offset or 0
        else:
            actual_limit = page_size
            actual_offset = (page - 1) * page_size

        # Fetch more than needed for client-side filtering, then apply filters
        # We need to fetch all matching events to get accurate total count
        fetch_limit = 10000  # Max fetch for filtering

        events = await event_repo.get_events_by_account(
            account_id=account_id,
            start_time=start_time,
            end_time=end_time,
            event_types=event_types,
            limit=fetch_limit,
            offset=0
        )

        # Apply additional filters
        filtered_events = events

        # Filter by entity_types if specified
        if entity_types:
            filtered_events = [e for e in filtered_events if e.entity_type in entity_types]

        # Filter by actions (maps to event_type patterns like 'created', 'updated', etc.)
        if actions:
            action_patterns = []
            for action in actions:
                action_lower = action.lower()
                if action_lower == 'created':
                    action_patterns.extend(['created', 'create', 'CREATE'])
                elif action_lower == 'updated':
                    action_patterns.extend(['updated', 'update', 'UPDATE', 'modified', 'MODIFIED'])
                elif action_lower == 'deleted':
                    action_patterns.extend(['deleted', 'delete', 'DELETE', 'removed', 'REMOVED'])
                elif action_lower == 'approved':
                    action_patterns.extend(['approved', 'approve', 'APPROVED', 'APPROVE'])
                elif action_lower == 'rejected':
                    action_patterns.extend(['rejected', 'reject', 'REJECTED', 'REJECT'])

            if action_patterns:
                filtered_events = [
                    e for e in filtered_events
                    if any(pattern in (e.event_type or '').lower() for pattern in [p.lower() for p in action_patterns])
                ]

        # Filter by actor_id if specified
        if actor_id:
            filtered_events = [e for e in filtered_events if e.actor_id == actor_id]

        # Filter for system events (no actor)
        if system_only:
            filtered_events = [e for e in filtered_events if e.actor_id is None]

        # Calculate total count after all filters
        total_count = len(filtered_events)
        total_pages = (total_count + actual_limit - 1) // actual_limit if actual_limit > 0 else 1

        # Apply pagination
        paginated_events = filtered_events[actual_offset:actual_offset + actual_limit]

        # Build user lookup for actor display names
        user_lookup = await build_user_lookup(paginated_events, session)

        return {
            "events": transform_audit_events_to_response(paginated_events, user_lookup),
            "count": len(paginated_events),
            "total_count": total_count,
            "page": page,
            "page_size": actual_limit,
            "total_pages": total_pages,
            "has_next": page < total_pages,
            "has_prev": page > 1,
            # Legacy fields for backward compatibility
            "limit": actual_limit,
            "offset": actual_offset,
            "filters": {
                "start_time": start_time.isoformat() if start_time else None,
                "end_time": end_time.isoformat() if end_time else None,
                "event_types": event_types,
                "entity_types": entity_types,
                "actions": actions,
                "actor_id": str(actor_id) if actor_id else None
            }
        }

    except Exception as e:
        logger.error(f"Error retrieving account activity: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve account activity: {str(e)}"
        )


@router.get("/user/{user_id}/activity")
async def get_user_activity(
    user_id: UUID,
    days: int = Query(default=30, le=365, ge=1),
    limit: int = Query(default=100, le=1000),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Get all actions performed by a specific user.

    Returns events where the user was the actor.
    """
    try:
        account_id = current_user.account_id
        event_repo = EventStoreRepository(session)

        start_time = datetime.now(timezone.utc) - timedelta(days=days)

        # Get all events for account
        all_events = await event_repo.get_events_by_account(
            account_id=account_id,
            start_time=start_time,
            limit=limit * 10  # Get more to filter by actor
        )

        # Filter by actor
        user_events = [e for e in all_events if e.actor_id == user_id][:limit]

        # Group by entity type for summary
        by_entity_type = {}
        for event in user_events:
            if event.entity_type not in by_entity_type:
                by_entity_type[event.entity_type] = []
            by_entity_type[event.entity_type].append(event)

        # Build user lookup for actor display names
        user_lookup = await build_user_lookup(user_events, session)

        return {
            "events": transform_audit_events_to_response(user_events, user_lookup),
            "count": len(user_events),
            "user_id": str(user_id),
            "period_days": days,
            "summary": {
                entity_type: len(events)
                for entity_type, events in by_entity_type.items()
            }
        }

    except Exception as e:
        logger.error(f"Error retrieving user activity: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve user activity: {str(e)}"
        )


@router.get("/stats")
async def get_audit_stats(
    days: int = Query(default=7, le=90, ge=1),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Get audit statistics for dashboard.

    Returns event counts by type, entity type, and time period.
    """
    try:
        account_id = current_user.account_id
        event_repo = EventStoreRepository(session)

        start_time = datetime.now(timezone.utc) - timedelta(days=days)

        events = await event_repo.get_events_by_account(
            account_id=account_id,
            start_time=start_time,
            limit=10000  # Get all events for stats
        )

        # Calculate stats
        stats = {
            "total_events": len(events),
            "period_days": days,
            "by_event_type": {},
            "by_entity_type": {},
            "active_users": set(),
            "recent_events": []
        }

        for event in events:
            # Count by event type
            if event.event_type not in stats["by_event_type"]:
                stats["by_event_type"][event.event_type] = 0
            stats["by_event_type"][event.event_type] += 1

            # Count by entity type
            if event.entity_type not in stats["by_entity_type"]:
                stats["by_entity_type"][event.entity_type] = 0
            stats["by_entity_type"][event.entity_type] += 1

            # Track active users
            if event.actor_id:
                stats["active_users"].add(str(event.actor_id))

        # Build user lookup for actor display names
        user_lookup = await build_user_lookup(events[:10], session)

        # Get recent events (last 10)
        stats["recent_events"] = transform_audit_events_to_response(events[:10], user_lookup)
        stats["active_users_count"] = len(stats["active_users"])
        stats["active_users"] = list(stats["active_users"])

        return stats

    except Exception as e:
        logger.error(f"Error retrieving audit stats: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve audit stats: {str(e)}"
        )


@router.get("/event/{event_id}")
async def get_event_details(
    event_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Get details of a specific audit event.
    """
    try:
        event_repo = EventStoreRepository(session)

        event = await event_repo.get_event_by_id(event_id)

        if not event:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Event {event_id} not found"
            )

        # Verify user has access to this event (same account)
        account_id = current_user.account_id
        if event.account_id != account_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this event"
            )

        # Build user lookup for actor display name
        user_lookup = await build_user_lookup([event], session)

        return transform_audit_event_to_response(event, user_lookup)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving event details: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve event details: {str(e)}"
        )


# ============================================================================
# Export Endpoints
# ============================================================================

@router.get("/entity/{entity_type}/{entity_id}/history/export")
async def export_entity_history(
    entity_type: str,
    entity_id: UUID,
    format: str = Query(default="csv", regex="^(csv|json)$"),
    limit: int = Query(default=1000, le=10000),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Stream export of complete audit history for a specific entity.

    Memory-efficient streaming export supports millions of records.
    Use format=csv for spreadsheet analysis or format=json for API integration.

    Supports up to 10,000 records per export.
    """
    # Prepare export (get stream and metadata)
    export_service = AuditExportService(session)
    service_result = await export_service.prepare_entity_history_export(
        entity_type=entity_type,
        entity_id=entity_id,
        limit=limit
    )

    if not service_result.success:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=service_result.message
        )

    # Extract stream and metadata
    export_data = service_result.data
    event_stream = export_data["event_stream"]
    user_lookup = export_data["user_lookup"]
    filename_prefix = export_data["filename_prefix"]

    # Generate unique export ID for tracking and correlation
    export_id = str(uuid4())

    # Choose serializer based on format
    if format == "csv":
        serializer = AuditEventCSVSerializer(
            user_lookup=user_lookup,
            export_id=export_id
        )
        media_type = "text/csv"
        file_extension = "csv"
    else:
        serializer = AuditEventJSONSerializer(
            user_lookup=user_lookup,
            export_id=export_id
        )
        media_type = "application/json"
        file_extension = "json"

    # Create filename
    filename = f"{filename_prefix}.{file_extension}"

    # Stream the response with export metadata headers
    return StreamingResponse(
        serializer.serialize_stream(event_stream),
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Export-ID": export_id,
            "X-Export-Format": format,
            "X-Max-Records": str(limit),
            "X-Entity-Type": entity_type,
            "X-Entity-ID": str(entity_id)
        }
    )


@router.get("/account/activity/export")
async def export_account_activity(
    start_time: Optional[datetime] = Query(default=None),
    end_time: Optional[datetime] = Query(default=None),
    event_types: Optional[List[str]] = Query(default=None),
    entity_types: Optional[List[str]] = Query(default=None),
    format: str = Query(default="csv", regex="^(csv|json)$"),
    limit: int = Query(default=1000, le=10000),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Stream export of account activity audit trail.

    Memory-efficient streaming export for SOX compliance and security audits.
    Can filter by time range, event types, and entity types.
    """
    # Prepare export (get stream and metadata)
    export_service = AuditExportService(session)
    service_result = await export_service.prepare_account_activity_export(
        account_id=current_user.account_id,
        start_time=start_time,
        end_time=end_time,
        event_types=event_types,
        entity_types=entity_types,
        limit=limit
    )

    if not service_result.success:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=service_result.message
        )

    # Extract stream and metadata
    export_data = service_result.data
    event_stream = export_data["event_stream"]
    user_lookup = export_data["user_lookup"]
    filename_prefix = export_data["filename_prefix"]
    entity_types_filter = export_data.get("entity_types_filter")

    # Generate unique export ID for tracking and correlation
    export_id = str(uuid4())

    # Apply entity_types filter if needed (stream filtering)
    async def filtered_stream():
        async for batch in event_stream:
            if entity_types_filter:
                filtered_batch = [e for e in batch if e.entity_type in entity_types_filter]
                if filtered_batch:
                    yield filtered_batch
            else:
                yield batch

    # Choose serializer based on format
    if format == "csv":
        serializer = AuditEventCSVSerializer(
            user_lookup=user_lookup,
            export_id=export_id
        )
        media_type = "text/csv"
        file_extension = "csv"
    else:
        serializer = AuditEventJSONSerializer(
            user_lookup=user_lookup,
            export_id=export_id
        )
        media_type = "application/json"
        file_extension = "json"

    # Create filename
    filename = f"{filename_prefix}.{file_extension}"

    # Build filter info for headers
    filter_info = []
    if start_time:
        filter_info.append(f"start={start_time.isoformat()}")
    if end_time:
        filter_info.append(f"end={end_time.isoformat()}")
    if event_types:
        filter_info.append(f"event_types={len(event_types)}")
    if entity_types:
        filter_info.append(f"entity_types={len(entity_types)}")

    # Stream the response with export metadata headers
    return StreamingResponse(
        serializer.serialize_stream(filtered_stream()),
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Export-ID": export_id,
            "X-Export-Format": format,
            "X-Max-Records": str(limit),
            "X-Export-Type": "account_activity",
            "X-Filters-Applied": "; ".join(filter_info) if filter_info else "none"
        }
    )


@router.get("/user/{user_id}/activity/export")
async def export_user_activity(
    user_id: UUID,
    days: int = Query(default=30, le=365, ge=1),
    format: str = Query(default="csv", regex="^(csv|json)$"),
    limit: int = Query(default=1000, le=10000),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Stream export of all actions performed by a specific user.

    Memory-efficient streaming export for user activity reports and compliance audits.
    """
    # Prepare export (get stream and metadata)
    export_service = AuditExportService(session)
    service_result = await export_service.prepare_user_activity_export(
        account_id=current_user.account_id,
        user_id=user_id,
        days=days,
        limit=limit
    )

    if not service_result.success:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=service_result.message
        )

    # Extract stream and metadata
    export_data = service_result.data
    event_stream = export_data["event_stream"]
    user_lookup = export_data["user_lookup"]
    filename_prefix = export_data["filename_prefix"]
    actor_filter = export_data.get("actor_filter")

    # Generate unique export ID for tracking and correlation
    export_id = str(uuid4())

    # Apply actor filter (stream filtering for specific user)
    async def filtered_stream():
        total_yielded = 0
        async for batch in event_stream:
            # Filter by actor_id
            filtered_batch = [e for e in batch if e.actor_id == actor_filter]
            if filtered_batch:
                yield filtered_batch
                total_yielded += len(filtered_batch)
                # Stop if we've reached the limit
                if total_yielded >= limit:
                    break

    # Choose serializer based on format
    if format == "csv":
        serializer = AuditEventCSVSerializer(
            user_lookup=user_lookup,
            export_id=export_id
        )
        media_type = "text/csv"
        file_extension = "csv"
    else:
        serializer = AuditEventJSONSerializer(
            user_lookup=user_lookup,
            export_id=export_id
        )
        media_type = "application/json"
        file_extension = "json"

    # Create filename
    filename = f"{filename_prefix}.{file_extension}"

    # Stream the response with export metadata headers
    return StreamingResponse(
        serializer.serialize_stream(filtered_stream()),
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Export-ID": export_id,
            "X-Export-Format": format,
            "X-Max-Records": str(limit),
            "X-Export-Type": "user_activity",
            "X-User-ID": str(user_id),
            "X-Days-Lookback": str(days)
        }
    )
