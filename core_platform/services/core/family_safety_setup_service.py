from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.core.account import Account
from core_platform.entities.core.family_saved_place import FamilySavedPlace
from core_platform.entities.core.memberships import AccountMembership
from core_platform.repositories.core.account import AccountRepository


class FamilySafetySetupError(Exception):
    def __init__(self, message: str, status_code: int) -> None:
        super().__init__(message)
        self.status_code = status_code


class FamilySafetySetupService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_setup(self, account_id: UUID, user_id: UUID) -> dict[str, Any]:
        account = await self._get_authorized_account(account_id, user_id)
        existing_setup = (account.settings or {}).get("family_safety_setup")
        setup = dict(existing_setup) if isinstance(existing_setup, dict) else {
            "household_name": account.display_name or account.name,
            "family_members": [],
            "belongings": [],
            "setup_complete": False,
        }
        setup["saved_places"] = await self._list_saved_places(account_id, setup.get("saved_places", []))
        return setup

    async def save_setup(
        self,
        account_id: UUID,
        user_id: UUID,
        setup_data: dict[str, Any],
    ) -> dict[str, Any]:
        account = await self._get_authorized_account(account_id, user_id)
        setup_data = dict(setup_data)
        saved_places = setup_data.pop("saved_places", [])
        await self._save_places(account_id, saved_places)
        account_settings = dict(account.settings or {})
        account_settings["family_safety_setup"] = setup_data

        await AccountRepository(self._session).update_by_id(
            account_id,
            settings=account_settings,
            display_name=setup_data["household_name"],
            current_user_id=user_id,
        )
        setup_data["saved_places"] = await self._list_saved_places(account_id, [])
        return setup_data

    async def _list_saved_places(self, account_id: UUID, legacy_places: list[dict[str, Any]]) -> list[dict[str, Any]]:
        result = await self._session.execute(
            select(FamilySavedPlace)
            .where(FamilySavedPlace.account_id == account_id, FamilySavedPlace.is_active.is_(True))
            .order_by(FamilySavedPlace.created_at.asc())
        )
        rows = result.scalars().all()
        if rows:
            return [self._place_dict(row) for row in rows]
        return legacy_places

    async def _save_places(self, account_id: UUID, places: list[dict[str, Any]]) -> None:
        result = await self._session.execute(
            select(FamilySavedPlace).where(FamilySavedPlace.account_id == account_id)
        )
        existing = {str(row.id): row for row in result.scalars().all()}
        retained: set[UUID] = set()
        for place in places:
            try:
                place_id = UUID(str(place.get("id", "")))
            except (TypeError, ValueError):
                place_id = UUID(int=0)
            row = existing.get(str(place_id))
            if row is None:
                row = FamilySavedPlace(account_id=account_id)
                self._session.add(row)
            row.name = place["name"]
            row.category = place["category"]
            row.address = place.get("address")
            row.latitude = place.get("latitude")
            row.longitude = place.get("longitude")
            row.geofence_radius_m = place.get("geofence_radius_m")
            row.is_active = True
            retained.add(row.id)
        for row in existing.values():
            if row.id not in retained:
                await self._session.delete(row)
        await self._session.flush()

    @staticmethod
    def _place_dict(row: FamilySavedPlace) -> dict[str, Any]:
        return {
            "id": str(row.id),
            "name": row.name,
            "category": row.category,
            "address": row.address,
            "latitude": row.latitude,
            "longitude": row.longitude,
            "geofence_radius_m": row.geofence_radius_m,
        }

    async def _get_authorized_account(self, account_id: UUID, user_id: UUID) -> Account:
        account = await AccountRepository(self._session).get_by_id(account_id)
        if account is None:
            raise FamilySafetySetupError("Family Safety household not found.", 404)

        settings = account.settings or {}
        if account.type != "individual" or settings.get("product_experience") != "family-safety":
            raise FamilySafetySetupError("This account is not a Family Safety household.", 403)

        membership_statement = select(AccountMembership.id).where(
            AccountMembership.account_id == account_id,
            AccountMembership.user_id == user_id,
            AccountMembership.status == "active",
        )
        membership_result = await self._session.execute(membership_statement)
        if membership_result.scalar_one_or_none() is None:
            raise FamilySafetySetupError("You do not have access to this household.", 403)
        return account
