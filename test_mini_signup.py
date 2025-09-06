#!/usr/bin/env python3
"""Test script for debugging mini signup"""

import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from core_platform.services.core.account_service import AccountService
from api_gateway.mappers.core.account import AccountMapper

DATABASE_URL = "postgresql+asyncpg://postgres:postgres@localhost:5432/synteraiq_db"

async def test_mini_signup():
    # Create engine and session
    engine = create_async_engine(DATABASE_URL, echo=True)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    async with async_session() as session:
        try:
            service = AccountService(session)
            
            # Test the service method directly
            result = await service.create_account_minimal(
                email=f"test{os.getpid()}@example.com",
                password="TestPass123!",
                first_name="Test",
                last_name="User"
            )
            
            print("\n=== Service Result ===")
            print(f"Account: {result.get('account')}")
            print(f"User: {result.get('user')}")
            print(f"Token: {result.get('access_token')[:20]}..." if result.get('access_token') else "No token")
            
            # Test the mapper
            mapped = AccountMapper.to_signup_min_response(result)
            print("\n=== Mapped Result ===")
            print(mapped)
            
        except Exception as e:
            print(f"Error: {e}")
            import traceback
            traceback.print_exc()
        finally:
            await engine.dispose()

if __name__ == "__main__":
    asyncio.run(test_mini_signup())