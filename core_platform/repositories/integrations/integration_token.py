"""
IntegrationToken Repository
"""

from typing import Optional, List
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy import select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.integrations.integration_token import IntegrationToken
from core_platform.repositories.base_repository import BaseRepository


class IntegrationTokenRepository(BaseRepository[IntegrationToken]):
    """Repository for IntegrationToken operations"""
    
    def __init__(self, session: AsyncSession):
        super().__init__(IntegrationToken, session)
    
    async def get_by_user_integration(
        self, 
        user_integration_id: UUID,
        token_type: str = "refresh"
    ) -> Optional[IntegrationToken]:
        """
        Get token by user integration ID and type.
        
        Args:
            user_integration_id: User integration ID
            token_type: Type of token (refresh, long_lived)
            
        Returns:
            IntegrationToken or None
        """
        stmt = select(IntegrationToken).where(
            and_(
                IntegrationToken.user_integration_id == user_integration_id,
                IntegrationToken.token_type == token_type
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_active_tokens(
        self,
        user_integration_id: UUID
    ) -> List[IntegrationToken]:
        """
        Get all active (non-expired) tokens for a user integration.
        
        Args:
            user_integration_id: User integration ID
            
        Returns:
            List of active tokens
        """
        now = datetime.now(timezone.utc)
        stmt = select(IntegrationToken).where(
            and_(
                IntegrationToken.user_integration_id == user_integration_id,
                or_(
                    IntegrationToken.expires_at.is_(None),  # Never expires
                    IntegrationToken.expires_at > now  # Not expired
                )
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def delete_by_user_integration(
        self,
        user_integration_id: UUID
    ) -> int:
        """
        Delete all tokens for a user integration.
        
        Args:
            user_integration_id: User integration ID
            
        Returns:
            Number of tokens deleted
        """
        # Get all tokens for this integration
        stmt = select(IntegrationToken).where(
            IntegrationToken.user_integration_id == user_integration_id
        )
        result = await self.session.execute(stmt)
        tokens = list(result.scalars().all())
        
        # Delete all tokens
        for token in tokens:
            await self.session.delete(token)
        
        await self.session.flush()
        
        return len(tokens)
    
    async def cleanup_expired_tokens(
        self,
        account_id: Optional[UUID] = None
    ) -> int:
        """
        Delete expired tokens.
        
        Args:
            account_id: Optional account ID to limit cleanup
            
        Returns:
            Number of tokens deleted
        """
        now = datetime.now(timezone.utc)
        
        conditions = [
            IntegrationToken.expires_at.isnot(None),
            IntegrationToken.expires_at <= now
        ]
        
        if account_id:
            conditions.append(IntegrationToken.account_id == account_id)
        
        stmt = select(IntegrationToken).where(and_(*conditions))
        result = await self.session.execute(stmt)
        expired_tokens = list(result.scalars().all())
        
        for token in expired_tokens:
            await self.session.delete(token)
        
        await self.session.flush()
        return len(expired_tokens)

