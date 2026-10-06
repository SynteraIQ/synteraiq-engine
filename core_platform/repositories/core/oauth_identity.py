"""Repository for linked OAuth identities."""

from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from core_platform.entities.core.oauth_identity import OAuthIdentity
from core_platform.repositories.base_repository import BaseRepository


class OAuthIdentityRepository(BaseRepository[OAuthIdentity]):
    def __init__(self, session: AsyncSession):
        super().__init__(OAuthIdentity, session)

    async def get_google_identity(self, subject: str) -> Optional[OAuthIdentity]:
        statement = (
            select(OAuthIdentity)
            .where(
                OAuthIdentity.provider == "google",
                OAuthIdentity.provider_subject == subject,
            )
            .options(joinedload(OAuthIdentity.user))
        )
        result = await self.session.execute(statement)
        return result.unique().scalar_one_or_none()
