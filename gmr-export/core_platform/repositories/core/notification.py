"""
Notification Repository - Data access layer for notifications
"""
from typing import List, Optional
from uuid import UUID
from datetime import datetime, timedelta

from sqlalchemy import select, update, delete, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.base_repository import BaseRepository
from core_platform.entities.core.notification import Notification


class NotificationRepository(BaseRepository[Notification]):
    """
    Repository for managing notification data access.

    Handles all database operations for notifications including
    CRUD, filtering, counting, and cleanup operations.
    """

    def __init__(self, session: AsyncSession):
        super().__init__(Notification, session)

    async def get_by_user(
        self,
        user_id: UUID,
        read: Optional[bool] = None,
        category: Optional[str] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[Notification]:
        """
        Get notifications for a user with optional filters.

        Args:
            user_id: User ID to get notifications for
            read: Filter by read status (None = all, True = read only, False = unread only)
            category: Optional category filter
            limit: Maximum number of notifications to return
            offset: Number of notifications to skip

        Returns:
            List of notifications
        """
        conditions = [Notification.user_id == user_id]

        if read is not None:
            conditions.append(Notification.read == read)

        if category:
            conditions.append(Notification.category == category)

        # Filter out expired notifications
        conditions.append(
            or_(
                Notification.expires_at.is_(None),
                Notification.expires_at > datetime.utcnow()
            )
        )

        query = select(Notification).where(and_(*conditions)).order_by(
            Notification.created_at.desc()
        ).limit(limit).offset(offset)

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def mark_as_read(self, notification_id: UUID, user_id: UUID) -> bool:
        """
        Mark a notification as read.

        Args:
            notification_id: Notification ID
            user_id: User ID (for security check)

        Returns:
            True if marked as read, False if not found
        """
        stmt = (
            update(Notification)
            .where(
                and_(
                    Notification.id == notification_id,
                    Notification.user_id == user_id
                )
            )
            .values(read=True, read_at=datetime.utcnow())
        )

        result = await self.session.execute(stmt)
        return result.rowcount > 0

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
            .where(
                and_(
                    Notification.user_id == user_id,
                    Notification.read == False
                )
            )
            .values(read=True, read_at=datetime.utcnow())
        )

        result = await self.session.execute(stmt)
        return result.rowcount

    async def delete_all_read(self, user_id: UUID) -> int:
        """
        Delete all read notifications for a user.

        Args:
            user_id: User ID

        Returns:
            Number of notifications deleted
        """
        stmt = delete(Notification).where(
            and_(
                Notification.user_id == user_id,
                Notification.read == True
            )
        )

        result = await self.session.execute(stmt)
        return result.rowcount

    async def get_unread_count(self, user_id: UUID) -> int:
        """
        Get count of unread notifications for a user.

        Args:
            user_id: User ID

        Returns:
            Count of unread notifications
        """
        query = select(func.count(Notification.id)).where(
            and_(
                Notification.user_id == user_id,
                Notification.read == False,
                or_(
                    Notification.expires_at.is_(None),
                    Notification.expires_at > datetime.utcnow()
                )
            )
        )

        result = await self.session.execute(query)
        return result.scalar() or 0

    async def cleanup_expired(self) -> int:
        """
        Delete all expired notifications.

        Returns:
            Number of notifications deleted
        """
        now = datetime.utcnow()

        stmt = delete(Notification).where(
            and_(
                Notification.expires_at.isnot(None),
                Notification.expires_at <= now
            )
        )

        result = await self.session.execute(stmt)
        return result.rowcount

    async def cleanup_old_read(self, days_old: int = 30) -> int:
        """
        Delete old read notifications.

        Args:
            days_old: Number of days old (default 30)

        Returns:
            Number of notifications deleted
        """
        cutoff_date = datetime.utcnow() - timedelta(days=days_old)

        stmt = delete(Notification).where(
            and_(
                Notification.read == True,
                Notification.read_at.isnot(None),
                Notification.read_at <= cutoff_date
            )
        )

        result = await self.session.execute(stmt)
        return result.rowcount

    async def get_by_id_for_user(
        self,
        notification_id: UUID,
        user_id: UUID
    ) -> Optional[Notification]:
        """
        Get a specific notification for a user.

        Args:
            notification_id: Notification ID
            user_id: User ID (for security check)

        Returns:
            Notification or None if not found
        """
        query = select(Notification).where(
            and_(
                Notification.id == notification_id,
                Notification.user_id == user_id
            )
        )

        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def delete_by_id_for_user(
        self,
        notification_id: UUID,
        user_id: UUID
    ) -> bool:
        """
        Delete a specific notification for a user.

        Args:
            notification_id: Notification ID
            user_id: User ID (for security check)

        Returns:
            True if deleted, False if not found
        """
        stmt = delete(Notification).where(
            and_(
                Notification.id == notification_id,
                Notification.user_id == user_id
            )
        )

        result = await self.session.execute(stmt)
        return result.rowcount > 0

