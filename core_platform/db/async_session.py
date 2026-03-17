"""
Async database session management.

This module provides async database connectivity for the platform layer.
The legacy api layer still uses sync connections from api/db/database.py.
"""

from typing import Any, AsyncGenerator, Dict, Optional
from contextlib import asynccontextmanager
import logging
import os
import ssl as ssl_lib

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.engine.url import make_url, URL
from sqlalchemy.pool import NullPool

logger = logging.getLogger(__name__)

"""
Build the async database URL robustly using SQLAlchemy's URL utilities.
- Accepts standard postgres schemes (postgresql:// or postgres://)
- Converts to async driver postgresql+asyncpg
"""
SYNC_DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@localhost:5432/synteraiq_engine",
)

# Normalize scheme and convert to async driver
normalized_sync_url: URL = make_url(SYNC_DATABASE_URL.replace("postgres://", "postgresql://"))
ASYNC_DATABASE_URL: URL = normalized_sync_url.set(drivername="postgresql+asyncpg")

# Create async engine with same configuration as sync engine
# Only set connect_args for local connections or when explicitly configured
host: str = ASYNC_DATABASE_URL.host or ""
is_local_connection = host in {"localhost", "127.0.0.1"}

engine_kwargs: Dict[str, object] = {
    "pool_size": int(os.getenv("DB_POOL_SIZE", "10")),
    "max_overflow": int(os.getenv("DB_MAX_OVERFLOW", "20")),
    "pool_timeout": int(os.getenv("DB_POOL_TIMEOUT", "30")),
    "pool_recycle": int(os.getenv("DB_POOL_RECYCLE", "1800")),
    "pool_pre_ping": True,
    "echo": os.getenv("DB_ECHO", "False").lower() == "true",
}

# Pool class override for environments like PgBouncer
if os.getenv("DB_USE_NULLPOOL", "false").lower() == "true":
    engine_kwargs["poolclass"] = NullPool

# SSL configuration
# - Default: disable SSL for localhost
# - Override via DB_SSL_MODE: disable | require
connect_args: Dict[str, object] = {}
ssl_mode = os.getenv("DB_SSL_MODE", "").lower()
if is_local_connection and not ssl_mode:
    connect_args["ssl"] = False
elif ssl_mode == "disable":
    connect_args["ssl"] = False
elif ssl_mode == "require":
    # Let asyncpg create a default SSL context when True
    connect_args["ssl"] = True

# Optional server settings
server_settings: Dict[str, str] = {}
application_name = os.getenv("DB_APPLICATION_NAME", "synteraiq-engine")
if application_name:
    server_settings["application_name"] = application_name
statement_timeout_ms = os.getenv("DB_STATEMENT_TIMEOUT_MS", "")
if statement_timeout_ms.isdigit() and int(statement_timeout_ms) > 0:
    server_settings["statement_timeout"] = str(int(statement_timeout_ms))

if server_settings:
    connect_args["server_settings"] = server_settings

if connect_args:
    engine_kwargs["connect_args"] = connect_args

async_engine = create_async_engine(
    ASYNC_DATABASE_URL,
    **engine_kwargs,
)

logger.info(
    "Async engine created for: %s",
    ASYNC_DATABASE_URL.render_as_string(hide_password=True),
)

# Create async session factory
AsyncSessionLocal = sessionmaker(
    async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_async_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependency to get async database session.

    Yields:
        Async database session
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            logger.debug("get_async_db: committing session")
            await session.commit()
            logger.debug("get_async_db: commit completed")
        except Exception as e:
            logger.debug("get_async_db: rollback after %s", type(e).__name__)
            await session.rollback()
            raise
        finally:
            await session.close()


# Alias for consistency with auth router
get_async_session = get_async_db


@asynccontextmanager
async def get_async_session_context() -> AsyncGenerator[AsyncSession, None]:
    """
    Context manager for async database session.

    Use this in Temporal activities and other non-FastAPI contexts.
    Automatically commits on success and rolls back on errors.

    Example:
        async with get_async_session_context() as session:
            # Use session here
            await session.execute(...)

    Yields:
        AsyncSession: Database session with auto-commit/rollback
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
