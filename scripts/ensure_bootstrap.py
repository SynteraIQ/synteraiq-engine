#!/usr/bin/env python3
"""
Check if bootstrap has been run and run it if needed.
This is called automatically by 'task dev'.
"""

import asyncio
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select
from core_platform.entities.core import Account


async def check_bootstrap():
    """Check if bootstrap has been run."""
    DATABASE_URL = "postgresql+asyncpg://postgres@localhost:5432/synteraiq_engine"
    engine = create_async_engine(DATABASE_URL, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    try:
        async with async_session() as session:
            # Check if Example Corporation exists
            stmt = select(Account).where(Account.slug == "example-corp")
            result = await session.execute(stmt)
            account = result.scalar_one_or_none()
            
            if account:
                print("✅ Bootstrap already completed - Example Corporation exists")
                return True
            else:
                print("⚠️  Bootstrap not yet run - Example Corporation not found")
                return False
    except Exception as e:
        print(f"⚠️  Could not check bootstrap status: {e}")
        return False
    finally:
        await engine.dispose()


async def run_bootstrap_if_needed():
    """Run bootstrap if it hasn't been run yet."""
    is_bootstrapped = await check_bootstrap()
    
    if not is_bootstrapped:
        print("\n🚀 Running bootstrap script...")
        # Import and run the bootstrap function
        from scripts.bootstrap_mvp import bootstrap_mvp
        try:
            await bootstrap_mvp()
            print("✅ Bootstrap completed successfully!")
        except Exception as e:
            print(f"❌ Bootstrap failed: {e}")
            print("You can run it manually: ./venv/bin/python scripts/bootstrap_mvp.py")
            sys.exit(1)
    else:
        print("ℹ️  Skipping bootstrap - already completed")


if __name__ == "__main__":
    asyncio.run(run_bootstrap_if_needed())