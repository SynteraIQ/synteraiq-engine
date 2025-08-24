"""
Database Engine Configuration

Database engine setup and configuration.
"""

from sqlalchemy.ext.asyncio import create_async_engine
from core_platform.config import settings

# Create async engine
async_engine = create_async_engine(
    settings.database_url,
    echo=settings.database_echo,
    pool_pre_ping=True,
    pool_recycle=3600
)