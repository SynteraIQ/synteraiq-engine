"""
End-to-End Test Configuration

Provides fixtures and utilities for comprehensive testing of the CapEx system.
"""

import pytest
import asyncio
from typing import AsyncGenerator, Dict, Any
from uuid import UUID, uuid4
import os
from datetime import datetime

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import text

from core_platform.entities.core.base import Base
from core_platform.entities.core import User, Account, Workspace
from core_platform.services.core.auth_service import AuthService
from core_platform.services.core.department_service import DepartmentService


# Test database URL
TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost/synteraiq_test"
)


@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests"""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session")
async def engine():
    """Create test database engine"""
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)
    
    # Create tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    yield engine
    
    # Clean up
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.fixture
async def session(engine) -> AsyncGenerator[AsyncSession, None]:
    """Create database session for tests"""
    async_session = sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    
    async with async_session() as session:
        yield session
        await session.rollback()


@pytest.fixture
async def test_account(session: AsyncSession) -> Account:
    """Create test account"""
    account = Account(
        id=uuid4(),
        name="Test Corporation",
        slug="test-corp",
        is_active=True,
        settings={}
    )
    session.add(account)
    await session.commit()
    return account


@pytest.fixture
async def test_workspace(session: AsyncSession, test_account: Account) -> Workspace:
    """Create test workspace"""
    workspace = Workspace(
        id=uuid4(),
        account_id=test_account.id,
        name="Default Workspace",
        slug="default",
        type="default",
        is_active=True
    )
    session.add(workspace)
    await session.commit()
    return workspace


@pytest.fixture
async def test_user(session: AsyncSession, test_account: Account, test_workspace: Workspace) -> User:
    """Create test user"""
    auth_service = AuthService(session)
    
    user_data = {
        "email": "test@example.com",
        "username": "testuser",
        "full_name": "Test User",
        "password": "Test@123"
    }
    
    user = await auth_service.create_user(
        account_id=test_account.id,
        workspace_id=test_workspace.id,
        **user_data
    )
    
    return user


@pytest.fixture
async def auth_token(session: AsyncSession, test_user: User) -> str:
    """Generate auth token for test user"""
    auth_service = AuthService(session)
    token = auth_service.create_access_token(
        data={"sub": str(test_user.id)}
    )
    return token


@pytest.fixture
async def test_departments(session: AsyncSession, test_account: Account):
    """Create test departments"""
    dept_service = DepartmentService(session)
    
    departments = await dept_service.create_default_departments(test_account.id)
    await session.commit()
    
    return departments


@pytest.fixture
def sample_aop_data() -> Dict[str, Any]:
    """Sample AOP project data for testing"""
    return {
        "project_no": "AOP-2025-001",
        "name": "Infrastructure Upgrade",
        "department": "Information Technology",
        "type": "GROWTH",
        "nature": "INFRASTRUCTURE",
        "priority": "high",
        "description": "Upgrade data center infrastructure",
        "years": [
            {
                "fiscal_year": 2025,
                "currency": "USD",
                "planned": 2000000,
                "approved": 2000000,
                "actuals_till_date": 0,
                "estimate": 2000000
            }
        ]
    }


@pytest.fixture
def sample_proposal_data() -> Dict[str, Any]:
    """Sample proposal data for testing"""
    return {
        "name": "Server Room Expansion",
        "description": "Expand server room capacity by 50%",
        "justification": "Current capacity at 85%, need expansion for growth",
        "instructions": "Priority implementation Q2 2025",
        "category": "budgeted",
        "currency": "USD",
        "budget_requested": 750000,
        "priority": "high",
        "expected_completion_date": "2025-06-30T00:00:00Z"
    }


@pytest.fixture
def sample_excel_content() -> bytes:
    """Generate sample Excel content for AOP upload"""
    import pandas as pd
    import io
    
    data = {
        "Department": ["IT", "Finance", "Operations"],
        "Project Name": ["Server Upgrade", "ERP System", "Warehouse Expansion"],
        "Type": ["GROWTH", "STRATEGIC", "EXPANSION"],
        "Budget": [500000, 300000, 800000],
        "FY2025": [300000, 200000, 500000],
        "FY2026": [200000, 100000, 300000]
    }
    
    df = pd.DataFrame(data)
    buffer = io.BytesIO()
    df.to_excel(buffer, index=False)
    return buffer.getvalue()


@pytest.fixture
def sample_pdf_content() -> bytes:
    """Generate sample PDF content for testing attachments"""
    # Simple PDF structure (minimal valid PDF)
    pdf_content = b"""%PDF-1.4
1 0 obj
<< /Type /Catalog /Pages 2 0 R >>
endobj
2 0 obj
<< /Type /Pages /Kids [3 0 R] /Count 1 >>
endobj
3 0 obj
<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> /MediaBox [0 0 612 792] /Contents 4 0 R >>
endobj
4 0 obj
<< /Length 44 >>
stream
BT
/F1 12 Tf
100 700 Td
(Vendor Quote) Tj
ET
endstream
endobj
xref
0 5
0000000000 65535 f 
0000000009 00000 n 
0000000058 00000 n 
0000000115 00000 n 
0000000274 00000 n 
trailer
<< /Size 5 /Root 1 0 R >>
startxref
365
%%EOF"""
    return pdf_content


@pytest.fixture
async def cleanup_database(session: AsyncSession):
    """Clean up database after tests"""
    yield
    # Clean up test data
    await session.execute(text("DELETE FROM capex_attachments"))
    await session.execute(text("DELETE FROM capex_proposals"))
    await session.execute(text("DELETE FROM aop_project_years"))
    await session.execute(text("DELETE FROM aop_projects"))
    await session.execute(text("DELETE FROM departments"))
    await session.execute(text("DELETE FROM users"))
    await session.execute(text("DELETE FROM workspaces"))
    await session.execute(text("DELETE FROM accounts"))
    await session.commit()