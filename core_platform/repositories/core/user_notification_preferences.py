"""
User Notification Preferences Repository
"""
from typing import Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.base_repository import BaseRepository
from core_platform.entities.core.user_notification_preferences import UserNotificationPreferences


class UserNotificationPreferencesRepository(BaseRepository[UserNotificationPreferences]):
    """
    Repository for managing user notification preferences.

    Each user has a single preferences record. If no record exists,
    default preferences (all notifications enabled) are used.
    """

    def __init__(self, session: AsyncSession):
        super().__init__(UserNotificationPreferences, session)

    async def get_by_user_id(self, user_id: UUID) -> Optional[UserNotificationPreferences]:
        """
        Get notification preferences for a user.

        Args:
            user_id: The user's ID

        Returns:
            UserNotificationPreferences or None if not set
        """
        return await self.find_one(user_id=user_id)

    async def get_or_create_for_user(self, user_id: UUID) -> UserNotificationPreferences:
        """
        Get preferences for a user, creating default preferences if none exist.

        Args:
            user_id: The user's ID

        Returns:
            UserNotificationPreferences (existing or newly created with defaults)
        """
        prefs, created = await self.find_or_create(user_id=user_id)
        return prefs

    async def update_preferences(
        self,
        user_id: UUID,
        notifications_enabled: Optional[bool] = None,
        email_enabled: Optional[bool] = None,
        in_app_enabled: Optional[bool] = None,
        teams_enabled: Optional[bool] = None,
    ) -> UserNotificationPreferences:
        """
        Update notification preferences for a user.
        Creates preferences if they don't exist.

        Args:
            user_id: The user's ID
            notifications_enabled: Master toggle (optional)
            email_enabled: Email notifications toggle (optional)
            in_app_enabled: In-app notifications toggle (optional)
            teams_enabled: Teams notifications toggle (optional)

        Returns:
            Updated UserNotificationPreferences
        """
        prefs = await self.get_or_create_for_user(user_id)

        if notifications_enabled is not None:
            prefs.notifications_enabled = notifications_enabled
        if email_enabled is not None:
            prefs.email_enabled = email_enabled
        if in_app_enabled is not None:
            prefs.in_app_enabled = in_app_enabled
        if teams_enabled is not None:
            prefs.teams_enabled = teams_enabled

        await self.flush()
        return prefs

    async def is_channel_enabled(self, user_id: UUID, channel: str) -> bool:
        """
        Check if a specific channel is enabled for a user.

        Args:
            user_id: The user's ID
            channel: Channel name (email, in_app, teams)

        Returns:
            True if channel is enabled (defaults to True if no preferences set)
        """
        prefs = await self.get_by_user_id(user_id)
        if prefs is None:
            # No preferences set means all channels enabled by default
            return True
        return prefs.is_channel_enabled(channel)

    async def disable_all(self, user_id: UUID) -> UserNotificationPreferences:
        """
        Disable all notifications for a user.

        Args:
            user_id: The user's ID

        Returns:
            Updated preferences
        """
        return await self.update_preferences(
            user_id=user_id,
            notifications_enabled=False
        )

    async def enable_all(self, user_id: UUID) -> UserNotificationPreferences:
        """
        Enable all notifications for a user.

        Args:
            user_id: The user's ID

        Returns:
            Updated preferences
        """
        return await self.update_preferences(
            user_id=user_id,
            notifications_enabled=True,
            email_enabled=True,
            in_app_enabled=True,
            teams_enabled=True,
        )

    async def delete_for_user(self, user_id: UUID) -> bool:
        """
        Delete preferences for a user (resets to defaults).

        Args:
            user_id: The user's ID

        Returns:
            True if deleted, False if not found
        """
        prefs = await self.get_by_user_id(user_id)
        if prefs:
            return await self.delete_by_id(prefs.id, soft=False)
        return False
