"""
Database Cleanup Script - Remove All CapEx Data

Deletes all CapEx-related data while preserving:
- Users
- Roles
- Departments
- Workspaces/Accounts
- Organizational structure

DANGER: This script will permanently delete data!
Always backup your database before running.
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from sqlalchemy import text, delete
from sqlalchemy.ext.asyncio import AsyncSession
from core_platform.db.async_session import get_async_session_context
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class CapExDataCleanup:
    """Cleanup utility to remove all CapEx and workflow data"""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.deleted_counts = {}
        self.existing_tables = set()

    async def check_table_exists(self, table_name: str) -> bool:
        """Check if a table exists in the database"""
        if table_name in self.existing_tables:
            return True

        query = """
            SELECT EXISTS (
                SELECT FROM information_schema.tables
                WHERE table_schema = 'public'
                AND table_name = :table_name
            )
        """
        result = await self.session.execute(text(query), {"table_name": table_name})
        exists = result.scalar()

        if exists:
            self.existing_tables.add(table_name)

        return exists

    async def delete_table_data(self, table_name: str, where_clause: str = None) -> int:
        """
        Delete data from a table and return count of deleted rows.

        Args:
            table_name: Name of the table to delete from
            where_clause: Optional WHERE clause (without the WHERE keyword)

        Returns:
            Number of rows deleted
        """
        # Check if table exists first
        if not await self.check_table_exists(table_name):
            logger.warning(f"⚠️  Table {table_name} does not exist, skipping...")
            self.deleted_counts[table_name] = 0
            return 0

        try:
            if where_clause:
                query = f"DELETE FROM {table_name} WHERE {where_clause}"
            else:
                query = f"DELETE FROM {table_name}"

            result = await self.session.execute(text(query))
            count = result.rowcount
            self.deleted_counts[table_name] = count

            logger.info(f"✅ Deleted {count} rows from {table_name}")
            return count

        except Exception as e:
            logger.error(f"❌ Error deleting from {table_name}: {e}")
            raise

    async def cleanup_all(self):
        """Execute cleanup in correct order (child to parent)"""

        logger.info("=" * 80)
        logger.info("🧹 STARTING CAPEX DATA CLEANUP")
        logger.info("=" * 80)

        try:
            # 1. Workflow tracking events (references workflow_run)
            logger.info("\n📊 Step 1: Deleting workflow tracking events...")
            await self.delete_table_data("workflow_tracking_events")

            # 2. Step runs (references workflow_run)
            logger.info("\n📊 Step 2: Deleting step runs...")
            await self.delete_table_data("step_runs")

            # 3. Approval requests
            logger.info("\n📊 Step 3: Deleting approval requests...")
            await self.delete_table_data("approval_requests")

            # 4. Workflow runs (references workflow_definition)
            logger.info("\n📊 Step 4: Deleting workflow runs...")
            await self.delete_table_data("workflow_runs")

            # 5. Workflow definitions (templates - optional, delete all for clean start)
            logger.info("\n📊 Step 5: Deleting workflow definitions...")
            await self.delete_table_data("workflow_definitions")

            # 6. CapEx approval history
            logger.info("\n📊 Step 6: Deleting CapEx approval history...")
            await self.delete_table_data("capex_approval_history")

            # 7. CapEx attachments
            logger.info("\n📊 Step 7: Deleting CapEx attachments...")
            await self.delete_table_data("capex_attachments")

            # 8. Cross-utilization allocations (child of cross_util requests)
            logger.info("\n📊 Step 8: Deleting cross-utilization allocations...")
            await self.delete_table_data("cross_utilization_allocations")

            # 9. Cross-utilization requests
            logger.info("\n📊 Step 9: Deleting cross-utilization requests...")
            await self.delete_table_data("cross_utilization_requests")

            # 10. Budget movements
            logger.info("\n📊 Step 10: Deleting budget movements...")
            await self.delete_table_data("budget_movements")

            # 11. Approval matrices
            logger.info("\n📊 Step 11: Deleting approval matrices...")
            await self.delete_table_data("approval_matrices")

            # 12. Approval thresholds
            logger.info("\n📊 Step 12: Deleting approval thresholds...")
            await self.delete_table_data("approval_thresholds")

            # 13. AOP upload history
            logger.info("\n📊 Step 13: Deleting AOP upload history...")
            await self.delete_table_data("aop_upload_history")

            # 14. CapEx proposals (parent of many tables)
            logger.info("\n📊 Step 14: Deleting CapEx proposals...")
            await self.delete_table_data("capex_proposals")

            # 15. Budget allocations
            logger.info("\n📊 Step 15: Deleting budget allocations...")
            await self.delete_table_data("budget_allocations")

            # 16. Fiscal year budgets
            logger.info("\n📊 Step 16: Deleting fiscal year budgets...")
            await self.delete_table_data("fiscal_year_budgets")

            # Commit all deletions
            await self.session.commit()

            # Print summary
            self._print_summary()

            logger.info("\n" + "=" * 80)
            logger.info("✅ CLEANUP COMPLETED SUCCESSFULLY")
            logger.info("=" * 80)

        except Exception as e:
            logger.error(f"\n❌ CLEANUP FAILED: {e}")
            await self.session.rollback()
            raise

    def _print_summary(self):
        """Print summary of deleted data"""
        logger.info("\n" + "=" * 80)
        logger.info("📊 CLEANUP SUMMARY")
        logger.info("=" * 80)

        total_deleted = sum(self.deleted_counts.values())

        for table_name, count in sorted(self.deleted_counts.items()):
            if count > 0:
                logger.info(f"  {table_name:40s} : {count:6d} rows")

        logger.info("-" * 80)
        logger.info(f"  {'TOTAL ROWS DELETED':40s} : {total_deleted:6d}")
        logger.info("=" * 80)


async def verify_preserved_data(session: AsyncSession):
    """Verify that important data was preserved"""

    logger.info("\n" + "=" * 80)
    logger.info("🔍 VERIFYING PRESERVED DATA")
    logger.info("=" * 80)

    tables_to_verify = [
        ("users", "Users"),
        ("roles", "Roles"),
        ("business_roles", "Business Roles"),
        ("departments", "Departments"),
        ("workspaces", "Workspaces"),
        ("accounts", "Accounts"),
    ]

    for table_name, display_name in tables_to_verify:
        try:
            result = await session.execute(text(f"SELECT COUNT(*) FROM {table_name}"))
            count = result.scalar()
            logger.info(f"✅ {display_name:20s} : {count:6d} rows (preserved)")
        except Exception as e:
            logger.warning(f"⚠️  Could not verify {display_name}: {e}")

    logger.info("=" * 80)


async def main():
    """Main cleanup function"""

    # Print warning
    print("\n" + "=" * 80)
    print("⚠️  WARNING: DATABASE CLEANUP OPERATION")
    print("=" * 80)
    print("\nThis script will PERMANENTLY DELETE:")
    print("  - All CapEx proposals and related data")
    print("  - All workflow runs and step runs")
    print("  - All approval matrices and thresholds")
    print("  - All budget allocations and movements")
    print("  - All cross-utilization requests and allocations")
    print("  - All workflow definitions")
    print("\nThis script will PRESERVE:")
    print("  - Users and authentication data")
    print("  - Roles and business roles")
    print("  - Departments and organizational structure")
    print("  - Workspaces and accounts")
    print("\n" + "=" * 80)

    # Ask for confirmation
    confirmation = input("\nType 'DELETE ALL CAPEX DATA' to proceed: ")

    if confirmation != "DELETE ALL CAPEX DATA":
        print("\n❌ Cleanup cancelled. No data was deleted.")
        return

    # Proceed with cleanup
    print("\n🚀 Starting cleanup...")

    async with get_async_session_context() as session:
        cleanup = CapExDataCleanup(session)
        await cleanup.cleanup_all()

        # Verify preserved data
        await verify_preserved_data(session)

    print("\n✅ Cleanup completed successfully!")
    print("You can now start fresh with CapEx data.\n")


if __name__ == "__main__":
    asyncio.run(main())
