"""
Global Test Fixtures and Configuration

Shared fixtures for all tests in the test suite.
"""

import pytest
import asyncio
from typing import AsyncGenerator, Generator
from uuid import uuid4
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.pool import NullPool
from httpx import AsyncClient

# Test database URL (override in CI/CD)
TEST_DATABASE_URL = "postgresql+asyncpg://postgres:postgres@localhost:5432/synteraiq_test"


# ============================================================================
# Pytest Configuration
# ============================================================================

def pytest_configure(config):
    """Configure pytest with custom settings."""
    config.addinivalue_line(
        "markers", "unit: Unit tests with no external dependencies"
    )
    config.addinivalue_line(
        "markers", "integration: Integration tests with database"
    )
    config.addinivalue_line(
        "markers", "api: API endpoint tests"
    )


# ============================================================================
# Event Loop Fixtures
# ============================================================================

@pytest.fixture(scope="session")
def event_loop() -> Generator:
    """Create event loop for async tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


# ============================================================================
# Database Fixtures
# ============================================================================

@pytest.fixture(scope="session")
async def test_engine():
    """Create test database engine."""
    engine = create_async_engine(
        TEST_DATABASE_URL,
        echo=False,
        poolclass=NullPool  # Don't pool connections in tests
    )

    yield engine

    await engine.dispose()


@pytest.fixture(scope="function")
async def async_session(test_engine) -> AsyncGenerator[AsyncSession, None]:
    """
    Create a database session for each test.
    Automatically rolls back after each test.
    """
    # Create session factory
    async_session_factory = async_sessionmaker(
        test_engine,
        class_=AsyncSession,
        expire_on_commit=False
    )

    async with async_session_factory() as session:
        # Begin transaction
        async with session.begin():
            yield session
            # Automatic rollback after test


# ============================================================================
# Test Data Fixtures
# ============================================================================

@pytest.fixture
async def test_account(async_session):
    """Create a test account."""
    from core_platform.entities.core.account import Account

    account = Account(
        id=uuid4(),
        name="Test Corporation",
        slug="test-corp",
        display_name="Test Corp",
        type="BUSINESS",
        status="ACTIVE",
        country="USA",
        currency="USD",
        timezone="America/New_York",
        language="en",
        primary_email="test@example.com"
    )

    async_session.add(account)
    await async_session.flush()

    return account


@pytest.fixture
async def test_user(async_session, test_account):
    """Create a test user."""
    from core_platform.entities.core.user import User
    import bcrypt

    password_hash = bcrypt.hashpw("Test@123".encode(), bcrypt.gensalt()).decode()

    user = User(
        id=uuid4(),
        email="testuser@example.com",
        password_hash=password_hash,
        first_name="Test",
        last_name="User",
        display_name="Test User",
        status="active",
        email_verified=True,
        account_id=test_account.id
    )

    async_session.add(user)
    await async_session.flush()

    return user


@pytest.fixture
async def test_admin_user(async_session, test_account):
    """Create a test admin user."""
    from core_platform.entities.core.user import User
    import bcrypt

    password_hash = bcrypt.hashpw("Admin@123".encode(), bcrypt.gensalt()).decode()

    user = User(
        id=uuid4(),
        email="admin@example.com",
        password_hash=password_hash,
        first_name="Admin",
        last_name="User",
        display_name="Admin User",
        status="active",
        email_verified=True,
        account_id=test_account.id
    )

    async_session.add(user)
    await async_session.flush()

    return user


@pytest.fixture
async def test_workspace(async_session, test_account):
    """Create a test workspace."""
    from core_platform.entities.core.workspace import Workspace

    workspace = Workspace(
        id=uuid4(),
        account_id=test_account.id,
        name="Test Workspace",
        slug="test-workspace",
        description="Test workspace for testing",
        type="DEPARTMENT",
        is_default=True,
        is_active=True
    )

    async_session.add(workspace)
    await async_session.flush()

    return workspace


@pytest.fixture
async def test_department(async_session, test_account):
    """Create a test department."""
    from core_platform.entities.core.department import Department

    department = Department(
        id=uuid4(),
        account_id=test_account.id,
        name="Engineering",
        code="ENG",
        description="Engineering Department"
    )

    async_session.add(department)
    await async_session.flush()

    return department


# ============================================================================
# Auth Fixtures
# ============================================================================

@pytest.fixture
def mock_current_user(test_user, test_account, test_workspace):
    """Mock CurrentUser for dependency injection."""
    from types import SimpleNamespace

    return SimpleNamespace(
        id=test_user.id,
        email=test_user.email,
        account_id=test_account.id,
        workspace_id=test_workspace.id,
        roles=['account-admin'],
        permissions=['*']  # All permissions for testing
    )


@pytest.fixture
async def auth_token(async_client, test_user):
    """Get authentication token for test user."""
    response = await async_client.post(
        "/api/v1/auth/login",
        json={
            "email": "testuser@example.com",
            "password": "Test@123"
        }
    )

    if response.status_code == 200:
        return response.json()['access_token']
    return None


@pytest.fixture
async def admin_token(async_client, test_admin_user):
    """Get authentication token for admin user."""
    response = await async_client.post(
        "/api/v1/auth/login",
        json={
            "email": "admin@example.com",
            "password": "Admin@123"
        }
    )

    if response.status_code == 200:
        return response.json()['access_token']
    return None


@pytest.fixture
def auth_headers(auth_token):
    """HTTP headers with authentication token."""
    return {"Authorization": f"Bearer {auth_token}"}


@pytest.fixture
def admin_headers(admin_token):
    """HTTP headers with admin authentication token."""
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture
def regular_user_headers(auth_token):
    """Alias for auth_headers (regular user with no special permissions)."""
    return {"Authorization": f"Bearer {auth_token}"}


# ============================================================================
# HTTP Client Fixtures
# ============================================================================

@pytest.fixture
async def async_client() -> AsyncGenerator[AsyncClient, None]:
    """Async HTTP client for API testing."""
    from api_gateway.main import app

    async with AsyncClient(app=app, base_url="http://test") as client:
        yield client


# ============================================================================
# Utility Fixtures
# ============================================================================

@pytest.fixture
def sample_uuids():
    """Generate sample UUIDs for testing."""
    return {
        'user1': uuid4(),
        'user2': uuid4(),
        'user3': uuid4(),
        'account1': uuid4(),
        'workspace1': uuid4(),
        'workspace2': uuid4(),
        'department1': uuid4(),
        'role1': uuid4()
    }


@pytest.fixture
def sample_decimals():
    """Sample decimal values for financial testing."""
    return {
        '1L': Decimal('100000'),
        '5L': Decimal('500000'),
        '10L': Decimal('1000000'),
        '15L': Decimal('1500000'),
        '25L': Decimal('2500000'),
        '50L': Decimal('5000000'),
    }


# ============================================================================
# Test Data Cleanup
# ============================================================================

@pytest.fixture(autouse=True)
async def cleanup_test_data(async_session):
    """Automatically cleanup test data after each test."""
    yield
    # Rollback is automatic due to session fixture design


# ============================================================================
# Performance Monitoring
# ============================================================================

@pytest.fixture(autouse=True)
def performance_monitor(request):
    """Monitor test performance."""
    import time
    start = time.time()

    yield

    duration = time.time() - start
    if duration > 1.0:
        print(f"\n⚠️  Slow test: {request.node.name} took {duration:.2f}s")

