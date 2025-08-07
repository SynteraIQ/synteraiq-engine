#!/usr/bin/env python3
"""
Quick reset script for CapEx tables during MVP development.
Drops and recreates tables without migrations.
"""

import asyncio
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import text
from core_platform.db.async_session import async_engine, AsyncSessionLocal
from core_platform.entities.finance import (
    CapExProposal, 
    CapExProposalAttachment,
    AOPProject,
    AOPProjectYear,
    AOPCategory
)
from scripts.db.init_gateway_db import create_test_data


async def reset_capex_tables():
    """Drop and recreate CapEx related tables."""
    
    print("🔄 Resetting CapEx tables...")
    
    async with async_engine.begin() as conn:
        # Drop tables if they exist (in reverse dependency order)
        print("📦 Dropping existing tables...")
        await conn.execute(text("DROP TABLE IF EXISTS capex_proposal_attachments CASCADE"))
        await conn.execute(text("DROP TABLE IF EXISTS capex_proposals CASCADE"))
        await conn.execute(text("DROP TABLE IF EXISTS aop_project_years CASCADE"))
        await conn.execute(text("DROP TABLE IF EXISTS aop_projects CASCADE"))
        await conn.execute(text("DROP TABLE IF EXISTS aop_categories CASCADE"))
        
        print("✨ Creating fresh tables...")
        # Create tables (SQLAlchemy will create them in correct order)
        await conn.run_sync(AOPCategory.metadata.create_all)
        await conn.run_sync(AOPProject.metadata.create_all)
        await conn.run_sync(AOPProjectYear.metadata.create_all)
        await conn.run_sync(CapExProposal.metadata.create_all)
        await conn.run_sync(CapExProposalAttachment.metadata.create_all)
    
    print("✅ Tables recreated successfully!")
    
    # Optionally seed test data
    print("🌱 Creating test data...")
    async with AsyncSessionLocal() as session:
        # You can call your existing seed functions here
        # await create_test_capex_data(session)
        pass
    
    print("🎉 CapEx tables reset complete!")


if __name__ == "__main__":
    asyncio.run(reset_capex_tables())