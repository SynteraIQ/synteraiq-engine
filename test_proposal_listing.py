#!/usr/bin/env python3
"""
Test script to check proposal listing
"""
import asyncio
import os
import sys
from uuid import UUID

# Add the project root to the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core_platform.db.async_session import AsyncSessionLocal
from core_platform.entities.finance.capex import CapExProposal
from core_platform.services.finance.capex.proposal_service import CapExProposalService
from sqlalchemy import select, func

async def test_proposal_listing():
    """Test proposal listing with different filters"""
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
            
            print("\nAll proposals:")
            for i, proposal in enumerate(proposals[:5]):  # Show first 5
                print(f"{i+1}. ID: {proposal.id}")
                print(f"   Name: {proposal.name}")
                print(f"   Workspace: {proposal.workspace_id}")
                print(f"   Status: {proposal.status}")
                print(f"   Category: {proposal.category}")
                print(f"   Created: {proposal.created_at}")
                print()
            
            # Test service listing
            if proposals:
                workspace_id = proposals[0].workspace_id
                print(f"\nTesting service listing for workspace: {workspace_id}")
                
                service = CapExProposalService(session)
                result = await service.list_proposals(
                    workspace_id=workspace_id,
                    status=None,  # No status filter
                    category=None,  # No category filter
                    limit=10,
                    offset=0
                )
                
                print(f"Service result success: {result.success}")
                if result.success:
                    proposals_data = result.data.get('proposals', [])
                    print(f"Service returned {len(proposals_data)} proposals")
                    for i, proposal_data in enumerate(proposals_data[:3]):
                        print(f"  {i+1}. {proposal_data.get('name', 'Unknown')} - {proposal_data.get('status', 'Unknown')}")
                else:
                    print(f"Service error: {result.message}")
        else:
            print("No proposals found in database")

if __name__ == "__main__":
    asyncio.run(test_proposal_listing())
