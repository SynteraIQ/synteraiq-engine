"""
Database session management for API Gateway.
"""

from sqlalchemy.ext.asyncio import AsyncSession
from core_platform.db.async_session import get_async_session


async def get_db_session() -> AsyncSession:
    """
    Get database session.
    
    Returns:
        AsyncSession: Async database session
    """
    async for session in get_async_session():
        yield session