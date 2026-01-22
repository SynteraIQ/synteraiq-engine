"""
User notification preferences entity.
"""
import uuid
from sqlalchemy import String, Boolean, ForeignKey, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core_platform.entities.base import MinimalEntity


class UserNotificationPreferences(MinimalEntity):
    """
    User notification preferences.

    Controls which notification channels are enabled for a user.
    Defaults to all enabled - users opt-out rather than opt-in.
    """
    __tablename__ = "user_notification_preferences"

    # Link to user
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,  # One preferences record per user
        index=True,
        comment="User these preferences belong to"
    )

    # Master toggle
    notifications_enabled: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
        comment="Master toggle - if False, no notifications are sent"
    )

    # Channel toggles
    email_enabled: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
        comment="Enable email notifications"
    )

    in_app_enabled: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
        comment="Enable in-app notifications"
    )

    teams_enabled: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
        comment="Enable Microsoft Teams notifications"
    )

    def __repr__(self) -> str:
        return (
            f"<UserNotificationPreferences("
            f"user_id={self.user_id}, "
            f"enabled={self.notifications_enabled}, "
            f"email={self.email_enabled}, "
            f"in_app={self.in_app_enabled}, "
            f"teams={self.teams_enabled})>"
        )

    def is_channel_enabled(self, channel: str) -> bool:
        """Check if a specific channel is enabled."""
        if not self.notifications_enabled:
            return False

        channel_map = {
            "email": self.email_enabled,
            "in_app": self.in_app_enabled,
            "teams": self.teams_enabled,
        }
        return channel_map.get(channel, False)
