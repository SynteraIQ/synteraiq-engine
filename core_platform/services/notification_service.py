"""
Notification service for managing in-app notifications.

Handles CRUD operations for notifications and integrates with WebSocket manager
for real-time delivery.
"""
import logging
from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime, timedelta

from sqlalchemy import select, update, delete, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.core.notification import Notification
from core_platform.services.base_service import BaseService

logger = logging.getLogger(__name__)


class NotificationService(BaseService):
    """
    Service for managing notifications.
    
    Provides methods for creating, reading, updating, and deleting notifications.
    Integrates with WebSocket manager for real-time delivery.
    """
    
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
        
        self.session.add(notification)
        await self.session.commit()
        await self.session.refresh(notification)
        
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
            self.session.add(notification)
        
        await self.session.commit()
        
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
        query = select(Notification).where(Notification.user_id == user_id)
        
        if unread_only:
            query = query.where(Notification.read == False)
        
        if category:
            query = query.where(Notification.category == category)
        
        # Order by priority and creation time
        query = query.order_by(
            Notification.read.asc(),  # Unread first
            Notification.created_at.desc()
        )
        
        query = query.limit(limit).offset(offset)
        
        result = await self.session.execute(query)
        notifications = result.scalars().all()
        
        return list(notifications)
    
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
        query = select(Notification).where(Notification.id == notification_id)
        
        if user_id:
            query = query.where(Notification.user_id == user_id)
        
        result = await self.session.execute(query)
        return result.scalar_one_or_none()
    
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
        notification = await self.get_notification_by_id(notification_id, user_id)
        
        if not notification:
            logger.warning(f"Notification {notification_id} not found for user {user_id}")
            return None
        
        notification.read = True
        notification.read_at = datetime.utcnow()
        
        await self.session.commit()
        await self.session.refresh(notification)
        
        logger.info(f"Marked notification {notification_id} as read")
        return notification
    
    async def mark_all_as_read(self, user_id: UUID) -> int:
        """
        Mark all notifications as read for a user.
        
        Args:
            user_id: User ID
            
        Returns:
            Number of notifications marked as read
        """
        stmt = (
            update(Notification)
            .where(and_(
                Notification.user_id == user_id,
                Notification.read == False
            ))
            .values(read=True, read_at=datetime.utcnow())
        )
        
        result = await self.session.execute(stmt)
        await self.session.commit()
        
        count = result.rowcount or 0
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
        stmt = delete(Notification).where(and_(
            Notification.id == notification_id,
            Notification.user_id == user_id
        ))
        
        result = await self.session.execute(stmt)
        await self.session.commit()
        
        deleted = (result.rowcount or 0) > 0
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
        stmt = delete(Notification).where(and_(
            Notification.user_id == user_id,
            Notification.read == True
        ))
        
        result = await self.session.execute(stmt)
        await self.session.commit()
        
        count = result.rowcount or 0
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
        query = select(func.count()).select_from(Notification).where(
            and_(
                Notification.user_id == user_id,
                Notification.read == False
            )
        )
        
        result = await self.session.execute(query)
        count = result.scalar() or 0
        return count
    
    async def cleanup_expired_notifications(self) -> int:
        """
        Delete expired notifications.
        
        Returns:
            Number of notifications deleted
        """
        now = datetime.utcnow()
        
        stmt = delete(Notification).where(
            and_(
                Notification.expires_at.isnot(None),
                Notification.expires_at < now
            )
        )
        
        result = await self.session.execute(stmt)
        await self.session.commit()
        
        count = result.rowcount or 0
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
        cutoff_date = datetime.utcnow() - timedelta(days=days_old)
        
        stmt = delete(Notification).where(
            and_(
                Notification.read == True,
                Notification.read_at < cutoff_date
            )
        )
        
        result = await self.session.execute(stmt)
        await self.session.commit()
        
        count = result.rowcount or 0
        if count > 0:
            logger.info(f"Cleaned up {count} old read notifications")
        
        return count

