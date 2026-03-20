"""
Notification service for managing in-app notifications.

Handles CRUD operations for notifications. Real-time delivery is handled
via polling on the client side.
"""
import logging
from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.core.notification import Notification
from core_platform.services.base_service import BaseService
from core_platform.repositories.core.notification import NotificationRepository

logger = logging.getLogger(__name__)


class NotificationService(BaseService):
    """
    Service for managing notifications.

    Provides methods for creating, reading, updating, and deleting notifications.
    Real-time delivery is handled via polling on the client side.
    """

    def __init__(
        self,
        session: Optional[AsyncSession] = None,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
        session_id: Optional[str] = None
    ):
        super().__init__(session, current_user_id, request_id, session_id)
        self._notification_repo = NotificationRepository(session)

    def get_service_name(self) -> str:
        """Return service name for logging."""
        return "NotificationService"

    async def create_notification(
        self,
        user_id: UUID,
        notification_type: str,
        title: str,
        message: str,
        category: Optional[str] = None,
        priority: str = "normal",
        metadata: Optional[Dict[str, Any]] = None,
        expires_at: Optional[datetime] = None,
        send_realtime: bool = True
    ) -> Notification:
        """
        Create a new notification.

        Args:
            user_id: User ID to send notification to
            notification_type: Type (info, success, warning, error, etc.)
            title: Notification title
            message: Notification message
            category: Optional category (workflow, approval, chat, etc.)
            priority: Priority level (low, normal, high, urgent)
            metadata: Additional metadata
            expires_at: Optional expiration datetime
            send_realtime: Whether to send via WebSocket immediately

        Returns:
            Created notification
        """
        notification = Notification(
            user_id=user_id,
            type=notification_type,
            title=title,
            message=message,
            category=category,
            priority=priority,
            extra_data=metadata or {},
            read=False,
            expires_at=expires_at
        )

        # Use repository to persist pre-built entity (BaseRepository.create takes **kwargs only)
        notification = await self._notification_repo.create_entity(notification)

        logger.info(f"Created notification {notification.id} for user {user_id}")

        # Note: Real-time delivery is handled by polling on the client side
        # No need for WebSocket anymore

        return notification

    async def create_bulk_notifications(
        self,
        user_ids: List[UUID],
        notification_type: str,
        title: str,
        message: str,
        category: Optional[str] = None,
        priority: str = "normal",
        metadata: Optional[Dict[str, Any]] = None,
        send_realtime: bool = True
    ) -> List[Notification]:
        """
        Create notifications for multiple users.

        Args:
            user_ids: List of user IDs
            notification_type: Type of notification
            title: Notification title
            message: Notification message
            category: Optional category
            priority: Priority level
            metadata: Additional metadata
            send_realtime: Whether to send via WebSocket

        Returns:
            List of created notifications
        """
        notifications = []

        for user_id in user_ids:
            notification = Notification(
                user_id=user_id,
                type=notification_type,
                title=title,
                message=message,
                category=category,
                priority=priority,
                extra_data=metadata or {},
                read=False
            )
            notifications.append(notification)

        # Use repository to create notifications in bulk
        for notification in notifications:
            self.session.add(notification)

        logger.info(f"Created {len(notifications)} bulk notifications")

        # Note: Real-time delivery is handled by polling on the client side
        # Notifications will be picked up within 10 seconds

        return notifications

    async def get_user_notifications(
        self,
        user_id: UUID,
        unread_only: bool = False,
        category: Optional[str] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[Notification]:
        """
        Get notifications for a user.

        Args:
            user_id: User ID
            unread_only: Whether to return only unread notifications
            category: Optional category filter
            limit: Maximum number of results
            offset: Offset for pagination

        Returns:
            List of notifications
        """
        # Use repository to get user notifications
        read_filter = False if unread_only else None
        return await self._notification_repo.get_by_user(
            user_id=user_id,
            read=read_filter,
            category=category,
            limit=limit,
            offset=offset
        )

    async def get_notification_by_id(
        self,
        notification_id: UUID,
        user_id: Optional[UUID] = None
    ) -> Optional[Notification]:
        """
        Get a notification by ID.

        Args:
            notification_id: Notification ID
            user_id: Optional user ID to verify ownership

        Returns:
            Notification or None
        """
        if user_id:
            # Use repository method with user verification
            return await self._notification_repo.get_by_id_for_user(notification_id, user_id)
        else:
            # Use base repository method
            return await self._notification_repo.get_by_id(notification_id)

    async def mark_as_read(
        self,
        notification_id: UUID,
        user_id: UUID
    ) -> Optional[Notification]:
        """
        Mark a notification as read.

        Args:
            notification_id: Notification ID
            user_id: User ID (for verification)

        Returns:
            Updated notification or None
        """
        # Use repository to mark as read
        success = await self._notification_repo.mark_as_read(notification_id, user_id)

        if not success:
            logger.warning(f"Notification {notification_id} not found for user {user_id}")
            return None

        logger.info(f"Marked notification {notification_id} as read")

        # Fetch and return the updated notification
        return await self.get_notification_by_id(notification_id, user_id)

    async def mark_all_as_read(self, user_id: UUID) -> int:
        """
        Mark all notifications as read for a user.

        Args:
            user_id: User ID

        Returns:
            Number of notifications marked as read
        """
        # Use repository to mark all as read
        count = await self._notification_repo.mark_all_as_read(user_id)
        logger.info(f"Marked {count} notifications as read for user {user_id}")
        return count

    async def delete_notification(
        self,
        notification_id: UUID,
        user_id: UUID
    ) -> bool:
        """
        Delete a notification.

        Args:
            notification_id: Notification ID
            user_id: User ID (for verification)

        Returns:
            True if deleted, False otherwise
        """
        # Use repository to delete notification
        deleted = await self._notification_repo.delete_by_id_for_user(notification_id, user_id)

        if deleted:
            logger.info(f"Deleted notification {notification_id}")
        else:
            logger.warning(f"Failed to delete notification {notification_id}")

        return deleted

    async def delete_all_read(self, user_id: UUID) -> int:
        """
        Delete all read notifications for a user.

        Args:
            user_id: User ID

        Returns:
            Number of notifications deleted
        """
        # Use repository to delete all read notifications
        count = await self._notification_repo.delete_all_read(user_id)
        logger.info(f"Deleted {count} read notifications for user {user_id}")
        return count

    async def get_unread_count(self, user_id: UUID) -> int:
        """
        Get count of unread notifications for a user.

        Args:
            user_id: User ID

        Returns:
            Count of unread notifications
        """
        # Use repository to get unread count
        return await self._notification_repo.get_unread_count(user_id)

    async def cleanup_expired_notifications(self) -> int:
        """
        Delete expired notifications.

        Returns:
            Number of notifications deleted
        """
        # Use repository to cleanup expired notifications
        count = await self._notification_repo.cleanup_expired()
        if count > 0:
            logger.info(f"Cleaned up {count} expired notifications")

        return count

    async def cleanup_old_read_notifications(
        self,
        days_old: int = 30
    ) -> int:
        """
        Delete old read notifications.

        Args:
            days_old: Delete notifications read more than this many days ago

        Returns:
            Number of notifications deleted
        """
        # Use repository to cleanup old read notifications
        count = await self._notification_repo.cleanup_old_read(days_old)
        if count > 0:
            logger.info(f"Cleaned up {count} old read notifications")

        return count

