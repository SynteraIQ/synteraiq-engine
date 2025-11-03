"""
Quick script to check proposals in database
"""
import asyncio
import sys
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from core_platform.entities.finance.capex.capex_proposal import CapExProposal
from core_platform.config.database import get_database_url


async def check_proposals():
    """Check proposals in database"""
    database_url = get_database_url()

    engine = create_async_engine(database_url, echo=False)
    async_session = sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )

    async with async_session() as session:
        # Count proposals
        count_stmt = select(func.count(CapExProposal.id))
        result = await session.execute(count_stmt)
        total_count = result.scalar()

        print(f"\n{'='*80}")
        print(f"📊 TOTAL PROPOSALS IN DATABASE: {total_count}")
        print(f"{'='*80}\n")

        if total_count > 0:
            # Get recent proposals
            stmt = (
                select(CapExProposal)
                .order_by(CapExProposal.created_at.desc())
                .limit(10)
            )
            result = await session.execute(stmt)
            proposals = result.scalars().all()

            print(f"📋 LAST 10 PROPOSALS:\n")
            print(f"{'Proposal No':<25} {'Status':<15} {'Amount':<15} {'Created At':<25}")
            print(f"{'-'*80}")

            for p in proposals:
                print(f"{p.proposal_no:<25} {p.status:<15} {p.total_amount:<15} {str(p.created_at)[:19]:<25}")

            # Status breakdown
            print(f"\n{'='*80}")
            print(f"📈 STATUS BREAKDOWN:\n")

            status_stmt = (
                select(
                    CapExProposal.status,
                    func.count(CapExProposal.id).label('count')
                )
                .group_by(CapExProposal.status)
            )
            result = await session.execute(status_stmt)
            statuses = result.all()

            for status, count in statuses:
                print(f"   {status:<20} : {count:>5} proposals")

            print(f"{'='*80}\n")
        else:
            print("ℹ️  No proposals found in database\n")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(check_proposals())

