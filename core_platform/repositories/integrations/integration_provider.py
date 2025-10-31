"""
IntegrationProvider Repository (stub - will be implemented in STEP 7)
"""

from typing import Optional, List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.integrations.integration_provider import IntegrationProvider
from core_platform.repositories.base_repository import BaseRepository


class IntegrationProviderRepository(BaseRepository[IntegrationProvider]):
    """Repository for IntegrationProvider operations"""
    
    def __init__(self, session: AsyncSession):
        super().__init__(IntegrationProvider, session)
    
    async def get_by_name(
        self,
        name: str
    ) -> Optional[IntegrationProvider]:
        """
        Get provider by name.
        
        Args:
            name: Provider name (e.g., "microsoft_365")
            
        Returns:
            IntegrationProvider or None
        """
        stmt = select(IntegrationProvider).where(
            IntegrationProvider.name == name
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_active_providers(self) -> List[IntegrationProvider]:
        """
        Get all active providers.
        
        Returns:
            List of active providers
        """
        stmt = select(IntegrationProvider).where(
            IntegrationProvider.status == "active"
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

