"""
Notifications API router.

Handles WebSocket connections and REST API endpoints for notifications.
"""
import logging
from typing import Optional, List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status

from api_gateway.contracts.v1.notification import (
    NotificationResponse,
    NotificationListResponse,
    NotificationCreate,
    NotificationBulkCreate,
    NotificationMarkReadRequest,
    NotificationMarkReadResponse,
    NotificationDeleteRequest,
    NotificationDeleteResponse,
    NotificationStatsResponse,
    NotificationPreferencesResponse,
    NotificationPreferencesUpdate,
)
from api_gateway.dependencies.auth import get_current_user
from core_platform.entities.core.user import User
from core_platform.services.notification_service import NotificationService
from core_platform.repositories.core.user_notification_preferences import UserNotificationPreferencesRepository
from core_platform.db.async_session import AsyncSessionLocal

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/notifications", tags=["Notifications"])


# ============================================================================
# REST API Endpoints (Polling-based)
# ============================================================================

@router.get("/", response_model=NotificationListResponse)
async def get_notifications(
    unread_only: bool = Query(False, description="Return only unread notifications"),
    category: Optional[str] = Query(None, description="Filter by category"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=100, description="Page size"),
    current_user: User = Depends(get_current_user)
):
    """
    Get notifications for current user.
    
    Supports pagination and filtering.
    """
    async with AsyncSessionLocal() as session:
        service = NotificationService(session=session, current_user_id=current_user.id)
        
        # Calculate offset
        offset = (page - 1) * page_size
        
        # Get notifications
        notifications = await service.get_user_notifications(
            user_id=current_user.id,
            unread_only=unread_only,
            category=category,
            limit=page_size,
            offset=offset
        )
        
        # Get unread count
        unread_count = await service.get_unread_count(current_user.id)
        
        # Convert to response models
        notification_responses = [
            NotificationResponse.model_validate(n) for n in notifications
        ]
        
        return NotificationListResponse(
            notifications=notification_responses,
            total=len(notification_responses),
            unread_count=unread_count,
            page=page,
            page_size=page_size
        )


@router.get("/{notification_id}", response_model=NotificationResponse)
async def get_notification(
    notification_id: UUID,
    current_user: User = Depends(get_current_user)
):
    """Get a specific notification by ID."""
    async with AsyncSessionLocal() as session:
        service = NotificationService(session=session, current_user_id=current_user.id)
        
        notification = await service.get_notification_by_id(
            notification_id=notification_id,
            user_id=current_user.id
        )
        
        if not notification:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Notification not found"
            )
        
        return NotificationResponse.model_validate(notification)


@router.post("/", response_model=NotificationResponse, status_code=status.HTTP_201_CREATED)
async def create_notification(
    request: NotificationCreate,
    current_user: User = Depends(get_current_user)
):
    """
    Create a notification.
    
    Note: Typically used by system/admin users. Regular users receive notifications
    from system events.
    """
    async with AsyncSessionLocal() as session:
        service = NotificationService(session=session, current_user_id=current_user.id)
        
        notification = await service.create_notification(
            user_id=request.user_id,
            notification_type=request.type,
            title=request.title,
            message=request.message,
            category=request.category,
            priority=request.priority,
            metadata=request.extra_data,
            expires_at=request.expires_at,
            send_realtime=True
        )
        
        return NotificationResponse.model_validate(notification)


@router.post("/bulk", response_model=List[NotificationResponse], status_code=status.HTTP_201_CREATED)
async def create_bulk_notifications(
    request: NotificationBulkCreate,
    current_user: User = Depends(get_current_user)
):
    """Create notifications for multiple users."""
    async with AsyncSessionLocal() as session:
        service = NotificationService(session=session, current_user_id=current_user.id)
        
        notifications = await service.create_bulk_notifications(
            user_ids=request.user_ids,
            notification_type=request.type,
            title=request.title,
            message=request.message,
            category=request.category,
            priority=request.priority,
            metadata=request.extra_data,
            send_realtime=True
        )
        
        return [NotificationResponse.model_validate(n) for n in notifications]


@router.patch("/mark-read", response_model=NotificationMarkReadResponse)
async def mark_notifications_as_read(
    request: NotificationMarkReadRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Mark notifications as read.
    
    Can mark specific notifications or all notifications.
    """
    async with AsyncSessionLocal() as session:
        service = NotificationService(session=session, current_user_id=current_user.id)
        
        if request.mark_all:
            # Mark all as read
            count = await service.mark_all_as_read(current_user.id)
        elif request.notification_ids:
            # Mark specific notifications as read
            count = 0
            for notification_id in request.notification_ids:
                result = await service.mark_as_read(notification_id, current_user.id)
                if result:
                    count += 1
        else:
            return NotificationMarkReadResponse(success=False, count=0)
        
        return NotificationMarkReadResponse(success=True, count=count)


@router.delete("/", response_model=NotificationDeleteResponse)
async def delete_notifications(
    request: NotificationDeleteRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Delete notifications.
    
    Can delete specific notifications or all read notifications.
    """
    async with AsyncSessionLocal() as session:
        service = NotificationService(session=session, current_user_id=current_user.id)
        
        if request.delete_all_read:
            # Delete all read notifications
            count = await service.delete_all_read(current_user.id)
        elif request.notification_ids:
            # Delete specific notifications
            count = 0
            for notification_id in request.notification_ids:
                result = await service.delete_notification(notification_id, current_user.id)
                if result:
                    count += 1
        else:
            return NotificationDeleteResponse(success=False, count=0)
        
        return NotificationDeleteResponse(success=True, count=count)


@router.get("/stats/summary", response_model=NotificationStatsResponse)
async def get_notification_stats(
    current_user: User = Depends(get_current_user)
):
    """Get notification statistics for current user."""
    async with AsyncSessionLocal() as session:
        service = NotificationService(session=session, current_user_id=current_user.id)
        
        # Get all notifications for stats
        notifications = await service.get_user_notifications(
            user_id=current_user.id,
            limit=1000  # Get enough for stats
        )
        
        # Calculate statistics
        total = len(notifications)
        unread = sum(1 for n in notifications if not n.read)
        
        by_type = {}
        by_category = {}
        by_priority = {}
        
        for n in notifications:
            by_type[n.type] = by_type.get(n.type, 0) + 1
            if n.category:
                by_category[n.category] = by_category.get(n.category, 0) + 1
            by_priority[n.priority] = by_priority.get(n.priority, 0) + 1
        
        return NotificationStatsResponse(
            total=total,
            unread=unread,
            by_type=by_type,
            by_category=by_category,
            by_priority=by_priority
        )


# ============================================================================
# User Notification Preferences Endpoints
# ============================================================================

@router.get("/preferences", response_model=NotificationPreferencesResponse)
async def get_notification_preferences(
    current_user: User = Depends(get_current_user)
):
    """
    Get notification preferences for current user.

    Returns default preferences (all enabled) if not explicitly set.
    """
    async with AsyncSessionLocal() as session:
        repo = UserNotificationPreferencesRepository(session)

        # Get or create preferences
        prefs = await repo.get_or_create_for_user(current_user.id)
        await session.commit()

        return NotificationPreferencesResponse.model_validate(prefs)


@router.put("/preferences", response_model=NotificationPreferencesResponse)
async def update_notification_preferences(
    request: NotificationPreferencesUpdate,
    current_user: User = Depends(get_current_user)
):
    """
    Update notification preferences for current user.

    Only provided fields will be updated.
    """
    async with AsyncSessionLocal() as session:
        repo = UserNotificationPreferencesRepository(session)

        # Update preferences
        prefs = await repo.update_preferences(
            user_id=current_user.id,
            notifications_enabled=request.notifications_enabled,
            email_enabled=request.email_enabled,
            in_app_enabled=request.in_app_enabled,
            teams_enabled=request.teams_enabled,
        )
        await session.commit()

        return NotificationPreferencesResponse.model_validate(prefs)


@router.post("/preferences/disable-all", response_model=NotificationPreferencesResponse)
async def disable_all_notifications(
    current_user: User = Depends(get_current_user)
):
    """Disable all notifications for current user."""
    async with AsyncSessionLocal() as session:
        repo = UserNotificationPreferencesRepository(session)

        prefs = await repo.disable_all(current_user.id)
        await session.commit()

        return NotificationPreferencesResponse.model_validate(prefs)


@router.post("/preferences/enable-all", response_model=NotificationPreferencesResponse)
async def enable_all_notifications(
    current_user: User = Depends(get_current_user)
):
    """Enable all notifications for current user."""
    async with AsyncSessionLocal() as session:
        repo = UserNotificationPreferencesRepository(session)

        prefs = await repo.enable_all(current_user.id)
        await session.commit()

        return NotificationPreferencesResponse.model_validate(prefs)

