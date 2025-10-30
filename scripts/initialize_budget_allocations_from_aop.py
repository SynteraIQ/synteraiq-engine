"""
Initialize Budget Allocations from AOP Projects

This script creates BudgetAllocation records for all AOP projects
that don't have them yet. This is the proper long-term solution.

TEMPORARY FIX is in CrossUtilizationService.allocate_from_projects()
which creates on-the-fly. This script should be run ONCE to initialize
all existing AOP projects, then removed/replaced with automatic creation
during AOP upload.

Usage:
    python scripts/initialize_budget_allocations_from_aop.py
    python scripts/initialize_budget_allocations_from_aop.py --fiscal-year 2025
    python scripts/initialize_budget_allocations_from_aop.py --dry-run
"""

import asyncio
import argparse
import logging
from uuid import uuid4
from decimal import Decimal
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.session_maker import get_async_session_maker
from core_platform.entities.finance.capex.aop_project import AOPProject
from core_platform.entities.finance.capex.aop_project_year import AOPProjectYear
from core_platform.entities.finance.budget_allocation import BudgetAllocation

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def initialize_budget_allocations(
    fiscal_year: int = 2025,
    dry_run: bool = False
):
    """
    Create BudgetAllocation for all AOP projects without one.
    
    Args:
        fiscal_year: Fiscal year to initialize
        dry_run: If True, only show what would be created
    """
    SessionLocal = get_async_session_maker()
    async with SessionLocal() as session:
        logger.info(
            f"═══════════════════════════════════════════════════════════\n"
            f"💰 INITIALIZE BUDGET ALLOCATIONS FROM AOP\n"
            f"═══════════════════════════════════════════════════════════\n"
            f"Fiscal Year: {fiscal_year}\n"
            f"Dry Run: {dry_run}\n"
            f"═══════════════════════════════════════════════════════════"
        )
        
        # Get all AOP projects with their year data
        stmt = (
            select(AOPProject)
            .join(AOPProjectYear, AOPProject.id == AOPProjectYear.aop_project_id)
            .where(AOPProjectYear.year == fiscal_year)
        )
        result = await session.execute(stmt)
        aop_projects = result.scalars().all()
        
        logger.info(f"Found {len(aop_projects)} AOP projects for {fiscal_year}")
        
        created_count = 0
        skipped_count = 0
        
        for project in aop_projects:
            # Check if budget allocation already exists
            stmt = select(BudgetAllocation).where(
                and_(
                    BudgetAllocation.entity_type == 'Project',
                    BudgetAllocation.entity_id == project.id,
                    BudgetAllocation.fiscal_year == fiscal_year
                )
            )
            result = await session.execute(stmt)
            existing = result.scalar_one_or_none()
            
            if existing:
                logger.debug(f"  ⏭️  Skipped: {project.name} (already has budget allocation)")
                skipped_count += 1
                continue
            
            # Get the year data to get planned budget
            stmt = select(AOPProjectYear).where(
                and_(
                    AOPProjectYear.aop_project_id == project.id,
                    AOPProjectYear.year == fiscal_year
                )
            )
            result = await session.execute(stmt)
            year_data = result.scalar_one_or_none()
            
            if not year_data:
                logger.warning(f"  ⚠️  No year data for project {project.name}")
                continue
            
            planned_budget = year_data.planned or Decimal(0)
            
            if dry_run:
                logger.info(
                    f"  [DRY RUN] Would create budget allocation:\n"
                    f"    Project: {project.name} ({project.project_no})\n"
                    f"    Department: {project.department_id}\n"
                    f"    Planned Budget: ₹{planned_budget:,.2f}"
                )
                created_count += 1
            else:
                # Create budget allocation
                budget_alloc = BudgetAllocation(
                    id=uuid4(),
                    account_id=project.account_id,
                    workspace_id=project.workspace_id,
                    department_id=project.department_id,
                    entity_type='Project',
                    entity_id=project.id,
                    budget_type='capex',
                    fiscal_year=fiscal_year,
                    category='project_budget',
                    total_budget=planned_budget,
                    allocated_amount=Decimal(0),
                    reserved=Decimal(0),
                    spent_amount=Decimal(0),
                    is_active=True,
                    aop_project_id=project.id,  # Link back to AOP project
                    description=f"Budget for AOP Project: {project.name}",
                    created_by=project.created_by,
                    updated_by=project.updated_by
                )
                
                session.add(budget_alloc)
                created_count += 1
                
                logger.info(
                    f"  ✓ Created budget allocation:\n"
                    f"    ID: {budget_alloc.id}\n"
                    f"    Project: {project.name} ({project.project_no})\n"
                    f"    Department: {project.department_id}\n"
                    f"    Total Budget: ₹{planned_budget:,.2f}"
                )
        
        if not dry_run:
            await session.commit()
            logger.info("\n✅ Transaction committed")
        
        logger.info(
            f"\n═══════════════════════════════════════════════════════════\n"
            f"📊 SUMMARY\n"
            f"═══════════════════════════════════════════════════════════\n"
            f"Total AOP Projects: {len(aop_projects)}\n"
            f"Created: {created_count}\n"
            f"Skipped (already exist): {skipped_count}\n"
            f"Dry Run: {dry_run}\n"
            f"═══════════════════════════════════════════════════════════"
        )
        
        return {
            "total": len(aop_projects),
            "created": created_count,
            "skipped": skipped_count,
            "dry_run": dry_run
        }


async def sync_aop_to_budget_allocations(fiscal_year: int = 2025):
    """
    Update existing BudgetAllocations to match AOP planned budgets.
    
    Use this if AOP budgets were updated after BudgetAllocations were created.
    
    Args:
        fiscal_year: Fiscal year to sync
    """
    SessionLocal = get_async_session_maker()
    async with SessionLocal() as session:
        logger.info(
            f"═══════════════════════════════════════════════════════════\n"
            f"🔄 SYNC AOP TO BUDGET ALLOCATIONS\n"
            f"═══════════════════════════════════════════════════════════\n"
            f"Fiscal Year: {fiscal_year}\n"
            f"═══════════════════════════════════════════════════════════"
        )
        
        # Get all budget allocations for projects
        stmt = select(BudgetAllocation).where(
            and_(
                BudgetAllocation.entity_type == 'Project',
                BudgetAllocation.fiscal_year == fiscal_year,
                BudgetAllocation.is_active == True
            )
        )
        result = await session.execute(stmt)
        budget_allocs = result.scalars().all()
        
        logger.info(f"Found {len(budget_allocs)} budget allocations to check")
        
        updated_count = 0
        
        for budget_alloc in budget_allocs:
            # Get the AOP project year data
            stmt = select(AOPProjectYear).where(
                and_(
                    AOPProjectYear.aop_project_id == budget_alloc.entity_id,
                    AOPProjectYear.year == fiscal_year
                )
            )
            result = await session.execute(stmt)
            year_data = result.scalar_one_or_none()
            
            if not year_data:
                logger.warning(f"  ⚠️  No AOP year data for budget allocation {budget_alloc.id}")
                continue
            
            planned_budget = year_data.planned or Decimal(0)
            
            if budget_alloc.total_budget != planned_budget:
                old_total = budget_alloc.total_budget
                budget_alloc.total_budget = planned_budget
                updated_count += 1
                
                logger.info(
                    f"  ✓ Updated budget allocation {budget_alloc.id}:\n"
                    f"    Old Total: ₹{old_total:,.2f}\n"
                    f"    New Total: ₹{planned_budget:,.2f}"
                )
        
        await session.commit()
        
        logger.info(
            f"\n═══════════════════════════════════════════════════════════\n"
            f"📊 SYNC SUMMARY\n"
            f"═══════════════════════════════════════════════════════════\n"
            f"Total Checked: {len(budget_allocs)}\n"
            f"Updated: {updated_count}\n"
            f"═══════════════════════════════════════════════════════════"
        )
        
        return {
            "total": len(budget_allocs),
            "updated": updated_count
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Initialize BudgetAllocations from AOP projects"
    )
    parser.add_argument(
        "--fiscal-year",
        type=int,
        default=2025,
        help="Fiscal year to initialize (default: 2025)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be created without actually creating"
    )
    parser.add_argument(
        "--sync",
        action="store_true",
        help="Sync existing budget allocations with AOP budgets"
    )
    
    args = parser.parse_args()
    
    if args.sync:
        asyncio.run(sync_aop_to_budget_allocations(args.fiscal_year))
    else:
        asyncio.run(initialize_budget_allocations(args.fiscal_year, args.dry_run))

