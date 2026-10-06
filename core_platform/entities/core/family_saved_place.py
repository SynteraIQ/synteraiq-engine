from __future__ import annotations

from sqlalchemy import Boolean, CheckConstraint, Float, ForeignKey, Index, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from core_platform.entities.base import BaseEntity


class FamilySavedPlace(BaseEntity):
    """A family-visible place used for future geofence and safety workflows."""

    __tablename__ = "family_saved_places"

    account_id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(60), nullable=False)
    address: Mapped[str | None] = mapped_column(String(300), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    geofence_radius_m: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        CheckConstraint(
            "(latitude IS NULL AND longitude IS NULL) OR "
            "(latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180)",
            name="family_saved_places_valid_coordinates",
        ),
        CheckConstraint(
            "geofence_radius_m IS NULL OR geofence_radius_m > 0",
            name="family_saved_places_positive_radius",
        ),
        Index("ix_family_saved_places_account_id", "account_id"),
        Index("ix_family_saved_places_account_active", "account_id", "is_active"),
    )
