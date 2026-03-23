"""
Append-only audit rows for notification dispatch attempts (per channel).
"""

from __future__ import annotations

import uuid
from typing import Any, Dict, Optional

from sqlalchemy import ForeignKey, String, Text, JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from core_platform.entities.base import MinimalEntity


class NotificationDeliveryLog(MinimalEntity):
    """
    One row per attempted delivery on a channel (email, in_app, teams).

    Used for debugging and audit when application logs are not enough.
    """

    __tablename__ = "notification_delivery_logs"

    recipient_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Target user; null if unknown",
    )
    notification_type: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
        index=True,
    )
    channel: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        comment="email | in_app | teams",
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        index=True,
        comment="sent | failed | skipped",
    )
    detail_message: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Error text, skip reason, or provider message",
    )
    context_snapshot: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON,
        nullable=True,
        comment="Small non-PII subset of dispatch context for debugging",
    )
