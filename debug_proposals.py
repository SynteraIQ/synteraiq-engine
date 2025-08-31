#!/usr/bin/env python3
"""
Debug script to check proposals in the database
"""
import asyncio
import os
import sys
from uuid import UUID

# Add the project root to the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core_platform.db.async_session import AsyncSessionLocal
from core_platform.entities.finance.capex import CapExProposal
from sqlalchemy import select, func

async def check_proposals():
    """Check all proposals in the database"""
    async with AsyncSessionLocal() as session:
        # Count all proposals
        count_stmt = select(func.count(CapExProposal.id))
        count_result = await session.execute(count_stmt)
        total_count = count_result.scalar()
        
        print(f"Total proposals in database: {total_count}")
        
        if total_count > 0:
            # Get all proposals with basic info
            stmt = select(CapExProposal).order_by(CapExProposal.created_at.desc())
            result = await session.execute(stmt)
            proposals = result.scalars().all()
            
            print("\nProposals found:")
            for i, proposal in enumerate(proposals[:10]):  # Show first 10
                print(f"{i+1}. ID: {proposal.id}")
                print(f"   Name: {proposal.name}")
                print(f"   Workspace: {proposal.workspace_id}")
                print(f"   Status: {proposal.status}")
                print(f"   Category: {proposal.category}")
                print(f"   Created: {proposal.created_at}")
                print(f"   Created by: {proposal.created_by}")
                print()
        else:
            print("No proposals found in database")

if __name__ == "__main__":
    asyncio.run(check_proposals())
