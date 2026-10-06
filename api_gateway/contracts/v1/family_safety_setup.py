from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator


class HouseholdMemberProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=100)
    relationship: str = Field(min_length=1, max_length=60)
    email: str | None = Field(default=None, max_length=255)


class SavedPlace(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=100)
    category: str = Field(min_length=1, max_length=60)
    address: str | None = Field(default=None, max_length=300)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    geofence_radius_m: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_coordinates(self) -> SavedPlace:
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Latitude and longitude must be provided together.")
        return self


class TrackedBelonging(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=100)
    category: str = Field(min_length=1, max_length=60)
    tracker_reference: str | None = Field(default=None, max_length=120)


class FamilySafetySetup(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    household_name: str = Field(min_length=2, max_length=100)
    family_members: list[HouseholdMemberProfile] = Field(default_factory=list, max_length=25)
    saved_places: list[SavedPlace] = Field(default_factory=list, max_length=50)
    belongings: list[TrackedBelonging] = Field(default_factory=list, max_length=100)
    setup_complete: bool = False
