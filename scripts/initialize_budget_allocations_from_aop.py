"""
Backfill BudgetAllocation rows from AOPProjectYear using AOPProjectService.

Uses the same path as AOP upload: `_create_budget_allocation_for_project_year`.
Requires DB migration `20260325_ba_partial_uq` (partial unique indexes on
`budget_allocations`) so each AOP project can have one row per fiscal year.

Usage:
    cd synteraiq-engine && python scripts/initialize_budget_allocations_from_aop.py
    python scripts/initialize_budget_allocations_from_aop.py --fiscal-year 2026
    python scripts/initialize_budget_allocations_from_aop.py --dry-run
    python scripts/initialize_budget_allocations_from_aop.py --include-zero-planned
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path
from typing import Optional

from sqlalchemy import select, func
from sqlalchemy.orm import selectinload

# Project root on path (for `python scripts/...` from repo)
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

from core_platform.db import AsyncSessionLocal
from core_platform.entities.finance import AOPProject, AOPProjectYear
from core_platform.services.finance.capex.aop.aop_project_service import (
    AOPProjectService,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def backfill_budget_allocations_from_aop_years(
    fiscal_year: Optional[int] = None,
    include_zero_planned: bool = False,
    dry_run: bool = False,
    limit: Optional[int] = None,
) -> dict:
    """
    Create or update BudgetAllocation for each AOPProjectYear row via the service.
    """
    async with AsyncSessionLocal() as session:
        q = (
            select(AOPProjectYear)
            .options(selectinload(AOPProjectYear.project))
            .join(AOPProject, AOPProjectYear.project_id == AOPProject.id)
        )
        if fiscal_year is not None:
            q = q.where(AOPProjectYear.fiscal_year == fiscal_year)
        if not include_zero_planned:
            q = q.where(AOPProjectYear.planned > 0)
        q = q.order_by(AOPProjectYear.project_id, AOPProjectYear.fiscal_year)
        if limit is not None:
            q = q.limit(limit)

        result = await session.execute(q)
        years = result.scalars().unique().all()

        count_stmt = select(func.count()).select_from(AOPProjectYear).join(
            AOPProject, AOPProjectYear.project_id == AOPProject.id
        )
        if fiscal_year is not None:
            count_stmt = count_stmt.where(AOPProjectYear.fiscal_year == fiscal_year)
        if not include_zero_planned:
            count_stmt = count_stmt.where(AOPProjectYear.planned > 0)
        total_matching = (await session.execute(count_stmt)).scalar_one()

        logger.info(
            "Backfill: fiscal_year=%s include_zero=%s dry_run=%s limit=%s | "
            "matching_rows=%s fetched=%s",
            fiscal_year,
            include_zero_planned,
            dry_run,
            limit,
            total_matching,
            len(years),
        )

        if dry_run:
            return {
                "dry_run": True,
                "would_process": len(years),
                "matching_total": total_matching,
            }

        service = AOPProjectService(session)
        processed = 0
        errors = 0

        for year_entity in years:
            project = year_entity.project
            if not project:
                logger.warning("Skipping year row with no project: %s", year_entity.id)
                errors += 1
                continue
            user_id = project.updated_by or project.created_by
            if not user_id:
                logger.warning(
                    "Skipping project %s (%s): no created_by/updated_by",
                    project.id,
                    project.name,
                )
                errors += 1
                continue
            try:
                await service._create_budget_allocation_for_project_year(
                    project=project,
                    year_entity=year_entity,
                    user_id=user_id,
                    selected_fiscal_year=None,
                )
                processed += 1
                if processed % 200 == 0:
                    await session.flush()
                    logger.info("  ... processed %s rows", processed)
            except Exception as e:
                logger.error(
                    "Failed project=%s FY=%s: %s",
                    project.id,
                    year_entity.fiscal_year,
                    e,
                    exc_info=True,
                )
                errors += 1

        await session.commit()
        logger.info("Committed. processed=%s errors=%s", processed, errors)
        return {
            "dry_run": False,
            "processed": processed,
            "errors": errors,
            "matching_total": total_matching,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Backfill BudgetAllocations from AOP project years"
    )
    parser.add_argument(
        "--fiscal-year",
        type=int,
        default=None,
        help="Limit to a single fiscal year (default: all years)",
    )
    parser.add_argument(
        "--include-zero-planned",
        action="store_true",
        help="Include AOPProjectYear rows where planned is 0",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Count rows only; do not write",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Max rows to process (testing)",
    )
    parser.add_argument(
        "--sync",
        action="store_true",
        help="Removed: previously broken. Do not use.",
    )

    args = parser.parse_args()
    if args.sync:
        print("--sync is no longer supported; use BudgetMutationService / API sync.")
        sys.exit(1)

    asyncio.run(
        backfill_budget_allocations_from_aop_years(
            fiscal_year=args.fiscal_year,
            include_zero_planned=args.include_zero_planned,
            dry_run=args.dry_run,
            limit=args.limit,
        )
    )
