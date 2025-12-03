#!/usr/bin/env python3
"""
Verification script for AOP Import

This script verifies that the AOP import correctly:
1. Only creates years from FY2026 onwards (current fiscal year)
2. Skips FY2025 and earlier years
3. Skips "Previously Approved" columns
4. Sets allocated_amount = 0 for all years
5. Calculates total_budget correctly as SUM(planned) for FY2026+

Usage:
    python3 verify_aop_import.py
"""

import asyncio
from decimal import Decimal
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload

from core_platform.database import get_async_session
from core_platform.entities.finance.capex.aop_project import AOPProject, AOPProjectYear


# Expected budgets from Excel (FY2026+ only)
EXPECTED_PROJECTS = {
    "Night Parking Stand": {
        "total_budget": Decimal("10000.00"),  # Lacs
        "years": {
            2026: Decimal("5000.00"),
            2027: Decimal("5000.00"),
        }
    },
    "Shell & core for expansion": {
        "total_budget": Decimal("4977.78"),
        "years": {
            2026: Decimal("4977.78"),
        }
    },
    "Body Scanners for PESC Area": {
        "total_budget": Decimal("28740.00"),
        "years": {
            2026: Decimal("2590.00"),
            2027: Decimal("9230.00"),
            2028: Decimal("6640.00"),
            2029: Decimal("6640.00"),
            2030: Decimal("3640.00"),
        }
    },
    "2nd Cargo Terminal": {
        "total_budget": Decimal("2426.00"),
        "years": {
            2026: Decimal("2426.00"),
        }
    },
    "Aircraft Crash Fire Tender(ACFT)": {
        "total_budget": Decimal("3400.00"),
        "years": {
            2026: Decimal("2000.00"),
            2029: Decimal("1400.00"),
        }
    }
}


async def verify_aop_import():
    """Verify AOP import results"""

    print("=" * 80)
    print("AOP IMPORT VERIFICATION")
    print("=" * 80)
    print()

    async with get_async_session() as session:
        # Get all projects with their years
        stmt = select(AOPProject).options(
            selectinload(AOPProject.years)
        )
        result = await session.execute(stmt)
        all_projects = result.scalars().all()

        print(f"Total projects in database: {len(all_projects)}")
        print()

        # Verify sample projects
        verification_results = {
            "passed": [],
            "failed": [],
            "warnings": []
        }

        for project_name, expected in EXPECTED_PROJECTS.items():
            print(f"\n{'─' * 80}")
            print(f"Verifying: {project_name}")
            print(f"{'─' * 80}")

            # Find project (case-insensitive, partial match)
            project = None
            for p in all_projects:
                if project_name.lower() in p.name.lower() or p.name.lower() in project_name.lower():
                    project = p
                    break

            if not project:
                print(f"❌ FAILED: Project not found in database")
                verification_results["failed"].append((project_name, "Project not found"))
                continue

            print(f"✓ Project found: {project.name}")

            # Verify total_budget
            expected_total = expected["total_budget"]
            actual_total = Decimal(str(project.total_budget))

            # Allow small rounding differences (0.01 Lacs)
            if abs(actual_total - expected_total) <= Decimal("0.01"):
                print(f"✓ Total Budget: {actual_total:,.2f} Lacs (expected: {expected_total:,.2f} Lacs)")
            else:
                print(f"❌ Total Budget MISMATCH: {actual_total:,.2f} Lacs (expected: {expected_total:,.2f} Lacs)")
                verification_results["failed"].append((project_name, f"Total budget mismatch: {actual_total} vs {expected_total}"))

            # Verify years
            print(f"\nYear allocations:")

            # Check no FY2025 or earlier
            historical_years = [y for y in project.years if y.fiscal_year < 2026]
            if historical_years:
                print(f"❌ FAILED: Found {len(historical_years)} historical years (FY < 2026):")
                for year in historical_years:
                    print(f"   - FY{year.fiscal_year}: planned={year.planned:,.2f}, allocated={year.allocated_amount:,.2f}")
                verification_results["failed"].append((project_name, f"Historical years found: {[y.fiscal_year for y in historical_years]}"))
            else:
                print(f"✓ No historical years (FY < 2026)")

            # Verify expected years
            for fiscal_year, expected_planned in expected["years"].items():
                year_record = next((y for y in project.years if y.fiscal_year == fiscal_year), None)

                if not year_record:
                    print(f"❌ FY{fiscal_year}: NOT FOUND (expected planned={expected_planned:,.2f} Lacs)")
                    verification_results["failed"].append((project_name, f"FY{fiscal_year} not found"))
                    continue

                actual_planned = Decimal(str(year_record.planned))
                actual_allocated = Decimal(str(year_record.allocated_amount))
                actual_reserved = Decimal(str(year_record.reserved_amount))

                # Check planned amount
                if abs(actual_planned - expected_planned) <= Decimal("0.01"):
                    planned_status = "✓"
                else:
                    planned_status = "❌"
                    verification_results["failed"].append(
                        (project_name, f"FY{fiscal_year} planned mismatch: {actual_planned} vs {expected_planned}")
                    )

                # Check allocated_amount = 0
                if actual_allocated == Decimal("0"):
                    allocated_status = "✓"
                else:
                    allocated_status = "⚠️"
                    verification_results["warnings"].append(
                        (project_name, f"FY{fiscal_year} has allocated_amount={actual_allocated} (expected 0)")
                    )

                # Check reserved_amount = 0
                if actual_reserved == Decimal("0"):
                    reserved_status = "✓"
                else:
                    reserved_status = "⚠️"
                    verification_results["warnings"].append(
                        (project_name, f"FY{fiscal_year} has reserved_amount={actual_reserved} (expected 0)")
                    )

                print(f"  {planned_status} FY{fiscal_year}: planned={actual_planned:>10,.2f} Lacs (expected: {expected_planned:,.2f})")
                print(f"     {allocated_status} allocated_amount={actual_allocated:>10,.2f} Lacs (should be 0)")
                print(f"     {reserved_status} reserved_amount={actual_reserved:>10,.2f} Lacs (should be 0)")

            # Check for unexpected years (FY2026-2030 range)
            actual_years = {y.fiscal_year for y in project.years if y.fiscal_year >= 2026}
            expected_years = set(expected["years"].keys())
            unexpected_years = actual_years - expected_years

            if unexpected_years:
                print(f"\n⚠️  Unexpected years found: {sorted(unexpected_years)}")
                for fy in sorted(unexpected_years):
                    year_record = next(y for y in project.years if y.fiscal_year == fy)
                    if year_record.planned > 0:
                        verification_results["warnings"].append(
                            (project_name, f"Unexpected FY{fy} with planned={year_record.planned}")
                        )
                    print(f"     FY{fy}: planned={year_record.planned:,.2f}, allocated={year_record.allocated_amount:,.2f}")

            # Calculate total from years
            calculated_total = sum(
                Decimal(str(y.planned)) for y in project.years if y.fiscal_year >= 2026
            )
            if abs(calculated_total - actual_total) <= Decimal("0.01"):
                print(f"\n✓ Total budget matches SUM(year.planned): {calculated_total:,.2f} Lacs")
            else:
                print(f"\n❌ Total budget does NOT match SUM(year.planned): {actual_total:,.2f} vs {calculated_total:,.2f}")
                verification_results["failed"].append(
                    (project_name, f"Total budget != SUM(planned): {actual_total} vs {calculated_total}")
                )

            # Mark as passed if no failures for this project
            project_failures = [f for f in verification_results["failed"] if f[0] == project_name]
            if not project_failures:
                verification_results["passed"].append(project_name)

        # Summary
        print(f"\n\n{'=' * 80}")
        print("VERIFICATION SUMMARY")
        print(f"{'=' * 80}")

        print(f"\n✅ PASSED: {len(verification_results['passed'])} projects")
        for project_name in verification_results["passed"]:
            print(f"   - {project_name}")

        if verification_results["warnings"]:
            print(f"\n⚠️  WARNINGS: {len(verification_results['warnings'])} issues")
            for project_name, warning in verification_results["warnings"]:
                print(f"   - {project_name}: {warning}")

        if verification_results["failed"]:
            print(f"\n❌ FAILED: {len(verification_results['failed'])} issues")
            for project_name, failure in verification_results["failed"]:
                print(f"   - {project_name}: {failure}")
        else:
            print(f"\n🎉 All verifications PASSED!")

        print()

        # Additional global checks
        print(f"\n{'=' * 80}")
        print("GLOBAL CHECKS")
        print(f"{'=' * 80}")

        # Check for any FY2025 records across ALL projects
        stmt = select(func.count(AOPProjectYear.id)).where(AOPProjectYear.fiscal_year < 2026)
        result = await session.execute(stmt)
        fy2025_count = result.scalar()

        if fy2025_count > 0:
            print(f"❌ Found {fy2025_count} year records for FY < 2026 (should be 0)")

            # Show which projects have FY2025 records
            stmt = select(AOPProject).options(
                selectinload(AOPProject.years)
            ).where(AOPProject.years.any(AOPProjectYear.fiscal_year < 2026))
            result = await session.execute(stmt)
            projects_with_fy2025 = result.scalars().all()

            print(f"   Projects with historical years:")
            for p in projects_with_fy2025:
                hist_years = [y.fiscal_year for y in p.years if y.fiscal_year < 2026]
                print(f"   - {p.name}: FY{hist_years}")
        else:
            print(f"✓ No FY2025 or earlier year records found (correct)")

        # Check for any non-zero allocated_amount
        stmt = select(func.count(AOPProjectYear.id)).where(AOPProjectYear.allocated_amount > 0)
        result = await session.execute(stmt)
        allocated_count = result.scalar()

        if allocated_count > 0:
            print(f"\n⚠️  Found {allocated_count} year records with allocated_amount > 0")
            print(f"   (This is a WARNING - these should be set by workflow, not Excel upload)")
        else:
            print(f"\n✓ All year records have allocated_amount = 0 (correct)")

        # Check for any non-zero reserved_amount
        stmt = select(func.count(AOPProjectYear.id)).where(AOPProjectYear.reserved_amount > 0)
        result = await session.execute(stmt)
        reserved_count = result.scalar()

        if reserved_count > 0:
            print(f"\n⚠️  Found {reserved_count} year records with reserved_amount > 0")
            print(f"   (This is a WARNING - these should be set by workflow, not Excel upload)")
        else:
            print(f"\n✓ All year records have reserved_amount = 0 (correct)")

        print(f"\n{'=' * 80}\n")


if __name__ == "__main__":
    asyncio.run(verify_aop_import())
