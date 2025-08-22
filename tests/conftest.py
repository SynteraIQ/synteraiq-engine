"""
Global test configuration and fixtures.

This module provides shared fixtures and configuration for all tests.
Focused on testing the actual exposed endpoints:
- Health endpoints
- Account endpoints (public signup and management)

IMPORTANT: Uses a separate test database to avoid touching production data.
"""

import os
import sys
import asyncio
from typing import AsyncGenerator, Generator
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.pool import NullPool

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from sqlalchemy import text

# IMPORTANT: Set test database URL BEFORE importing ANYTHING
# This ensures the app uses the test database, not production
TEST_DATABASE_URL = "postgresql+asyncpg://postgres:postgres@localhost:5432/synteraiq_test"
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["ASYNC_DATABASE_URL"] = TEST_DATABASE_URL
os.environ["ENVIRONMENT"] = "test"
os.environ["TESTING"] = "true"

# Force reload of async_session module to pick up test database URL
import sys
if 'core_platform.db.async_session' in sys.modules:
    del sys.modules['core_platform.db.async_session']

# Now import app and database dependencies
from api_gateway.main import app
from api_gateway.dependencies import get_db_session
from core_platform.entities.base import Base
from core_platform.config import settings


# ============================================================================
# TEST DATABASE ENGINE AND SESSION
# ============================================================================

# Create test engine separate from the app's engine
test_engine = create_async_engine(
    TEST_DATABASE_URL,
    poolclass=NullPool,  # Disable pooling for tests
    echo=False,
)

# Create test session factory
TestSessionLocal = async_sessionmaker(
    test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def override_get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Override the database session dependency to use test database.
    This ensures tests never touch the production database.
    """
    async with TestSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


# ============================================================================
# FIXTURES - Database
# ============================================================================

@pytest_asyncio.fixture(scope="session", autouse=True)
async def setup_test_database():
    """
    Create test database tables once for the entire test session.
    This runs automatically before any tests.
    """
    # Create all tables if they don't exist
    async with test_engine.begin() as conn:
        # Check if tables exist
        result = await conn.execute(text(
            "SELECT EXISTS (SELECT FROM information_schema.tables WHERE table_name = 'users')"
        ))
        tables_exist = result.scalar()
        
        if not tables_exist:
            # Create all tables if they don't exist
            await conn.run_sync(Base.metadata.create_all)
    
    yield
    
    # Don't drop tables after tests - keep for inspection
    await test_engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Create a database session for integration tests only.
    
    NOTE: API tests should NOT use this fixture. API tests should only
    interact with the API through HTTP requests, following the pattern:
    Test → Router → Service → Repository → Test Database
    
    This fixture is only for integration tests that need to set up
    test data or verify internal state.
    """
    # Create a fresh session for reading data
    async with TestSessionLocal() as session:
        yield session
        await session.close()


# ============================================================================
# FIXTURES - API Client
# ============================================================================

@pytest_asyncio.fixture
async def client() -> AsyncGenerator[AsyncClient, None]:
    """
    Create async HTTP client for API testing.
    IMPORTANT: Overrides database dependency to use test database.
    """
    # Override the database dependency to use test database
    app.dependency_overrides[get_db_session] = override_get_db_session
    
    # Use localhost as base URL to pass host validation
    async with AsyncClient(app=app, base_url="http://localhost") as test_client:
        yield test_client
    
    # Clear overrides after test
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def authenticated_client(client: AsyncClient) -> AsyncClient:
    """
    Create authenticated client with test user token.
    Note: This requires auth endpoints to be implemented.
    """
    # For now, just return the regular client
    # When auth is implemented, add login logic here
    return client


# ============================================================================
# FIXTURES - Test Data
# ============================================================================

@pytest.fixture
def test_account_data():
    """Sample account data for testing - generates unique data each time."""
    unique_id = uuid4().hex[:8]
    return {
        "name": f"Test Company {unique_id}",
        "slug": f"test-company-{unique_id}",
        "type": "BUSINESS",
        "status": "ACTIVE",
        "primary_email": f"company-{unique_id}@test.com",
        "country": "IND",
        "currency": "INR",
        "timezone": "Asia/Kolkata",
        "language": "en-IN",
        "subscription_tier": "trial",
        "max_workspaces": 10,
        "max_users": 50
    }


@pytest.fixture
def test_user_data():
    """Sample user data for testing - generates unique data each time."""
    unique_id = uuid4().hex[:8]
    return {
        "email": f"john.doe.{unique_id}@test.com",
        "first_name": "John",
        "last_name": "Doe",
        "password": "Test@123456",
        "status": "ACTIVE"
    }


@pytest.fixture
def test_workspace_data():
    """Sample workspace data for testing - generates unique data each time."""
    unique_id = uuid4().hex[:8]
    return {
        "name": f"Engineering Team {unique_id}",
        "slug": f"engineering-{unique_id}",
        "description": "Engineering workspace",
        "is_default": False
    }


@pytest.fixture
def test_capex_proposal_data():
    """Sample CapEx proposal data for testing - generates unique data each time."""
    unique_id = uuid4().hex[:8]
    return {
        "proposal_no": f"CAPEX-2024-{unique_id}",
        "title": "Server Infrastructure Upgrade",
        "description": "Upgrade data center servers",
        "justification": "Improve performance and reliability",
        "department": "IT",
        "category": "INFRASTRUCTURE",
        "priority": "HIGH",
        "budget_amount": 500000.00,
        "currency": "INR",
        "estimated_roi": 25.5,
        "payback_period_months": 18
    }


@pytest.fixture
def test_signup_data():
    """Sample signup data for testing - generates unique data each time."""
    unique_id = uuid4().hex[:8]
    return {
        "name": f"Test Company {unique_id}",
        "admin_email": f"admin.{unique_id}@test.com",
        "admin_password": "SecurePass123!",
        "admin_first_name": "Admin",
        "admin_last_name": "User",
        "country": "IND",
        "currency": "INR",
        "timezone": "Asia/Kolkata",
        "language": "en-IN"
    }


# ============================================================================
# FIXTURES - Utilities
# ============================================================================

@pytest.fixture
def freeze_time():
    """Fixture to freeze time for testing."""
    import freezegun
    
    def _freeze(dt: datetime):
        return freezegun.freeze_time(dt)
    
    return _freeze


@pytest.fixture(autouse=True)
async def cleanup_test_data():
    """
    Clean up test data after each test.
    This runs automatically for every test.
    """
    yield
    # Clean up tables after each test to ensure isolation
    try:
        async with test_engine.begin() as conn:
            # Check if tables exist before truncating
            result = await conn.execute(text(
                "SELECT EXISTS (SELECT FROM information_schema.tables WHERE table_name = 'users')"
            ))
            if result.scalar():
                # Clear all data but keep schema
                await conn.execute(text(
                    "TRUNCATE TABLE users, accounts, workspaces, account_memberships, workspace_memberships CASCADE"
                ))
    except Exception as e:
        # Ignore errors during cleanup
        pass


@pytest.fixture
def mock_email_service(monkeypatch):
    """Mock email service to prevent actual emails."""
    sent_emails = []
    
    async def mock_send_email(to: str, subject: str, body: str):
        sent_emails.append({
            "to": to,
            "subject": subject,
            "body": body,
            "sent_at": datetime.now()
        })
        return True
    
    monkeypatch.setattr(
        "core_platform.utils.email_service.send_email",
        mock_send_email
    )
    
    return sent_emails


# ============================================================================
# HOOKS
# ============================================================================

def pytest_configure(config):
    """
    Configure pytest with custom settings.
    This runs before any tests are collected.
    """
    # Ensure we're in test mode
    os.environ["TESTING"] = "true"
    os.environ["LOG_LEVEL"] = "WARNING"  # Reduce log noise during tests
    
    # Add custom markers
    config.addinivalue_line("markers", "api: API endpoint tests")
    config.addinivalue_line("markers", "contract: Contract validation tests")
    config.addinivalue_line("markers", "slow: Slow running tests")
    config.addinivalue_line("markers", "skip: Tests to skip")


def pytest_collection_modifyitems(config, items):
    """Modify test collection to add markers."""
    for item in items:
        # Add markers based on test location
        if "api" in str(item.fspath):
            item.add_marker(pytest.mark.api)
        elif "contract" in str(item.fspath):
            item.add_marker(pytest.mark.contract)
        
        # Mark async tests
        if asyncio.iscoroutinefunction(item.function):
            item.add_marker(pytest.mark.asyncio)


@pytest.fixture(scope="function")
def event_loop():
    """Create event loop for async tests."""
    policy = asyncio.get_event_loop_policy()
    loop = policy.new_event_loop()
    yield loop
    loop.close()


# ============================================================================
# SAFETY CHECK
# ============================================================================

def test_using_test_database():
    """
    Safety check to ensure tests are using test database.
    This isn't a real test, just a safety check that runs during import.
    """
    db_url = os.environ.get("DATABASE_URL", "")
    if "synteraiq_test" not in db_url:
        raise RuntimeError(
            f"CRITICAL: Tests are not using test database!\n"
            f"Current DATABASE_URL: {db_url}\n"
            f"Expected: Should contain 'synteraiq_test'"
        )
    print(f"✓ Using test database: {db_url.split('@')[-1]}")


# Run safety check immediately when this module is imported
test_using_test_database()