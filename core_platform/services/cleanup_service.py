"""
Cleanup service for old soft-deleted records and audit logs.

Implements retention policies to automatically clean up old data.
"""

from __future__ import annotations
import asyncio
import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional, Any, Type
from uuid import UUID

from sqlalchemy import select, delete, and_, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import DeclarativeMeta

from core_platform.db.async_session import AsyncSessionLocal
from core_platform.retention_policies import RetentionPolicies, RetentionConfig
from core_platform.entities import Account, User, Workspace
from core_platform.entities.audit_log import AuditLog
from core_platform.repositories.audited_repository import AuditedRepository

logger = logging.getLogger(__name__)


class CleanupService:
    """
    Service for cleaning up old soft-deleted records and audit logs.
    
    Features:
    - Respects retention policies
    - Batched operations for performance
    - Comprehensive logging
    - Dry-run capability
    - Archive support (future)
    """
    
    def __init__(
        self,
        session: Optional[AsyncSession] = None,
        dry_run: bool = False,
        batch_size: int = 1000
    ):
        """
        Initialize cleanup service.
        
        Args:
            session: Database session (creates own if not provided)
            dry_run: If True, only logs what would be deleted
            batch_size: Number of records to process at once
        """
        self.session = session
        self.dry_run = dry_run
        self.batch_size = batch_size
        self.stats: Dict[str, int] = {}
        
        # Load configuration
        self.config = RetentionConfig.from_env()
        
        # Entity mapping for soft delete cleanup
        self.entity_classes: Dict[str, Type[DeclarativeMeta]] = {
            "Account": Account,
            "User": User,
            "Workspace": Workspace,
            # Add more entities as needed
        }
    
    async def cleanup_soft_deleted_records(self) -> Dict[str, Any]:
        """
        Clean up old soft-deleted records based on retention policies.
        
        Returns:
            Statistics about cleaned up records
        """
        logger.info("Starting soft-deleted records cleanup...")
        
        if self.dry_run:
            logger.info("DRY RUN MODE - No records will be actually deleted")
        
        stats = {
            "entities_processed": 0,
            "records_deleted": 0,
            "records_skipped": 0,
            "errors": [],
            "details": {}
        }
        
        async with AsyncSessionLocal() as session:
            for entity_name, entity_class in self.entity_classes.items():
                try:
                    deleted_count = await self._cleanup_entity(
                        session, entity_name, entity_class
                    )
                    
                    stats["entities_processed"] += 1
                    stats["records_deleted"] += deleted_count
                    stats["details"][entity_name] = deleted_count
                    
                    logger.info(f"Cleaned up {deleted_count} {entity_name} records")
                    
                except Exception as e:
                    logger.error(f"Error cleaning up {entity_name}: {str(e)}")
                    stats["errors"].append(f"{entity_name}: {str(e)}")
            
            if not self.dry_run:
                await session.commit()
                logger.info("Cleanup committed to database")
        
        logger.info(f"Cleanup completed. Stats: {stats}")
        return stats
    
    async def _cleanup_entity(
        self,
        session: AsyncSession,
        entity_name: str,
        entity_class: Type[DeclarativeMeta]
    ) -> int:
        """
        Clean up soft-deleted records for a specific entity type.
        
        Args:
            session: Database session
            entity_name: Name of the entity type
            entity_class: SQLAlchemy model class
            
        Returns:
            Number of records deleted
        """
        # Get retention policy
        policy = RetentionPolicies.get_soft_delete_retention(entity_name)
        cutoff_date = datetime.now(timezone.utc) - policy.duration
        
        logger.debug(f"Cleaning {entity_name} deleted before {cutoff_date}")
        
        # Check if entity has soft delete support
        if not hasattr(entity_class, 'deleted_at'):
            logger.debug(f"{entity_name} does not support soft delete, skipping")
            return 0
        
        # Count records to delete
        count_stmt = select(func.count(entity_class.id)).where(
            and_(
                entity_class.deleted_at.isnot(None),
                entity_class.deleted_at < cutoff_date
            )
        )
        result = await session.execute(count_stmt)
        total_count = result.scalar_one()
        
        if total_count == 0:
            logger.debug(f"No {entity_name} records to clean up")
            return 0
        
        logger.info(f"Found {total_count} {entity_name} records to clean up")
        
        if self.dry_run:
            logger.info(f"DRY RUN: Would delete {total_count} {entity_name} records")
            return total_count
        
        # Delete in batches
        deleted_total = 0
        
        while deleted_total < total_count and deleted_total < self.config.CLEANUP_MAX_RECORDS:
            # Get batch of IDs to delete
            select_stmt = select(entity_class.id).where(
                and_(
                    entity_class.deleted_at.isnot(None),
                    entity_class.deleted_at < cutoff_date
                )
            ).limit(self.batch_size)
            
            result = await session.execute(select_stmt)
            ids_to_delete = [row[0] for row in result]
            
            if not ids_to_delete:
                break
            
            # Create audit log for permanent deletion
            for entity_id in ids_to_delete:
                audit_log = AuditLog(
                    entity_type=entity_name,
                    entity_id=entity_id,
                    action="PERMANENT_DELETE",
                    user_id=None,  # System action
                    timestamp=datetime.now(timezone.utc),
                    reason=f"Automated cleanup after {policy.duration.days} days",
                    audit_metadata={
                        "cleanup_policy": policy.description,
                        "retention_days": policy.duration.days
                    }
                )
                session.add(audit_log)
            
            # Perform hard delete
            delete_stmt = delete(entity_class).where(
                entity_class.id.in_(ids_to_delete)
            )
            
            result = await session.execute(delete_stmt)
            batch_deleted = result.rowcount
            deleted_total += batch_deleted
            
            logger.debug(f"Deleted batch of {batch_deleted} {entity_name} records")
            
            # Flush periodically
            if deleted_total % (self.batch_size * 10) == 0:
                await session.flush()
        
        return deleted_total
    
    async def cleanup_audit_logs(self) -> Dict[str, Any]:
        """
        Clean up old audit logs based on retention policies.
        
        Returns:
            Statistics about cleaned up audit logs
        """
        logger.info("Starting audit log cleanup...")
        
        if self.dry_run:
            logger.info("DRY RUN MODE - No audit logs will be deleted")
        
        stats = {
            "total_deleted": 0,
            "by_action": {},
            "by_entity": {},
            "archived": 0,
            "compressed": 0,
            "errors": []
        }
        
        async with AsyncSessionLocal() as session:
            # Process by action type
            for action in ["CREATE", "UPDATE", "DELETE", "RESTORE", "APPROVE", "REJECT", "SUBMIT", "ARCHIVE"]:
                try:
                    deleted_count = await self._cleanup_audit_by_action(
                        session, action
                    )
                    
                    if deleted_count > 0:
                        stats["by_action"][action] = deleted_count
                        stats["total_deleted"] += deleted_count
                    
                except Exception as e:
                    logger.error(f"Error cleaning audit logs for action {action}: {str(e)}")
                    stats["errors"].append(f"{action}: {str(e)}")
            
            if not self.dry_run:
                await session.commit()
                logger.info("Audit log cleanup committed")
        
        logger.info(f"Audit log cleanup completed. Stats: {stats}")
        return stats
    
    async def _cleanup_audit_by_action(
        self,
        session: AsyncSession,
        action: str
    ) -> int:
        """
        Clean up audit logs for a specific action type.
        
        Args:
            session: Database session
            action: Audit action type
            
        Returns:
            Number of audit logs deleted
        """
        policy = RetentionPolicies.get_audit_retention(action)
        cutoff_date = datetime.now(timezone.utc) - policy.duration
        
        # Check if should archive first
        if self.config.ARCHIVE_ENABLED and policy.archive_after:
            archive_cutoff = datetime.now(timezone.utc) - policy.archive_after
            await self._archive_audit_logs(session, action, archive_cutoff, cutoff_date)
        
        # Count logs to delete
        count_stmt = select(func.count(AuditLog.id)).where(
            and_(
                AuditLog.action == action,
                AuditLog.timestamp < cutoff_date
            )
        )
        result = await session.execute(count_stmt)
        total_count = result.scalar_one()
        
        if total_count == 0:
            return 0
        
        logger.info(f"Found {total_count} audit logs for action {action} to clean up")
        
        if self.dry_run:
            logger.info(f"DRY RUN: Would delete {total_count} audit logs for {action}")
            return total_count
        
        # Delete in batches
        deleted_total = 0
        
        while deleted_total < total_count and deleted_total < self.config.CLEANUP_MAX_RECORDS:
            # Get batch of IDs to delete
            select_stmt = select(AuditLog.id).where(
                and_(
                    AuditLog.action == action,
                    AuditLog.timestamp < cutoff_date
                )
            ).limit(self.batch_size)
            
            result = await session.execute(select_stmt)
            ids_to_delete = [row[0] for row in result]
            
            if not ids_to_delete:
                break
            
            # Delete batch
            delete_stmt = delete(AuditLog).where(
                AuditLog.id.in_(ids_to_delete)
            )
            
            result = await session.execute(delete_stmt)
            batch_deleted = result.rowcount
            
            deleted_total += batch_deleted
            logger.debug(f"Deleted batch of {batch_deleted} audit logs for {action}")
        
        return deleted_total
    
    async def _archive_audit_logs(
        self,
        session: AsyncSession,
        action: str,
        archive_cutoff: datetime,
        delete_cutoff: datetime
    ) -> int:
        """
        Archive audit logs to external storage.
        
        Args:
            session: Database session
            action: Audit action type
            archive_cutoff: Date after which to archive
            delete_cutoff: Date before which to delete
            
        Returns:
            Number of logs archived
        """
        # TODO: Implement actual archiving to S3/Azure/GCS
        logger.info(f"Would archive audit logs for {action} between {archive_cutoff} and {delete_cutoff}")
        return 0
    
    async def get_cleanup_summary(self) -> Dict[str, Any]:
        """
        Get a summary of what would be cleaned up without actually deleting.
        
        Returns:
            Summary of records that would be deleted
        """
        summary = {
            "soft_deleted": {},
            "audit_logs": {},
            "total_records": 0,
            "total_size_mb": 0
        }
        
        async with AsyncSessionLocal() as session:
            # Check soft-deleted records
            for entity_name, entity_class in self.entity_classes.items():
                if not hasattr(entity_class, 'deleted_at'):
                    continue
                
                policy = RetentionPolicies.get_soft_delete_retention(entity_name)
                cutoff_date = datetime.now(timezone.utc) - policy.duration
                
                count_stmt = select(func.count(entity_class.id)).where(
                    and_(
                        entity_class.deleted_at.isnot(None),
                        entity_class.deleted_at < cutoff_date
                    )
                )
                result = await session.execute(count_stmt)
                count = result.scalar_one()
                
                if count > 0:
                    summary["soft_deleted"][entity_name] = {
                        "count": count,
                        "older_than_days": policy.duration.days,
                        "policy": policy.description
                    }
                    summary["total_records"] += count
            
            # Check audit logs
            for action in ["CREATE", "UPDATE", "DELETE", "RESTORE"]:
                policy = RetentionPolicies.get_audit_retention(action)
                cutoff_date = datetime.now(timezone.utc) - policy.duration
                
                count_stmt = select(func.count(AuditLog.id)).where(
                    and_(
                        AuditLog.action == action,
                        AuditLog.timestamp < cutoff_date
                    )
                )
                result = await session.execute(count_stmt)
                count = result.scalar_one()
                
                if count > 0:
                    summary["audit_logs"][action] = {
                        "count": count,
                        "older_than_days": policy.duration.days,
                        "policy": policy.description
                    }
                    summary["total_records"] += count
        
        return summary


class CleanupScheduler:
    """
    Scheduler for running cleanup jobs periodically.
    
    Can be run as a standalone service or integrated with existing schedulers.
    """
    
    def __init__(self, interval_hours: int = 24):
        """
        Initialize scheduler.
        
        Args:
            interval_hours: Hours between cleanup runs
        """
        self.interval_hours = interval_hours
        self.running = False
        self.cleanup_service = CleanupService()
    
    async def start(self):
        """Start the scheduler."""
        self.running = True
        logger.info(f"Starting cleanup scheduler (interval: {self.interval_hours} hours)")
        
        while self.running:
            try:
                # Run cleanup
                await self.run_cleanup()
                
                # Wait for next interval
                await asyncio.sleep(self.interval_hours * 3600)
                
            except Exception as e:
                logger.error(f"Error in cleanup scheduler: {str(e)}")
                # Wait a bit before retrying
                await asyncio.sleep(300)  # 5 minutes
    
    async def stop(self):
        """Stop the scheduler."""
        logger.info("Stopping cleanup scheduler")
        self.running = False
    
    async def run_cleanup(self):
        """Run a single cleanup cycle."""
        logger.info("Starting scheduled cleanup")
        
        try:
            # Get summary first
            summary = await self.cleanup_service.get_cleanup_summary()
            logger.info(f"Cleanup summary: {summary}")
            
            # Run soft delete cleanup
            soft_delete_stats = await self.cleanup_service.cleanup_soft_deleted_records()
            logger.info(f"Soft delete cleanup stats: {soft_delete_stats}")
            
            # Run audit log cleanup
            audit_stats = await self.cleanup_service.cleanup_audit_logs()
            logger.info(f"Audit log cleanup stats: {audit_stats}")
            
            # Log overall results
            total_deleted = (
                soft_delete_stats.get("records_deleted", 0) +
                audit_stats.get("total_deleted", 0)
            )
            logger.info(f"Cleanup completed. Total records deleted: {total_deleted}")
            
        except Exception as e:
            logger.error(f"Error during cleanup: {str(e)}", exc_info=True)
            raise


# Standalone script support
async def main():
    """Run cleanup as a standalone script."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Clean up old soft-deleted records and audit logs")
    parser.add_argument("--dry-run", action="store_true", help="Show what would be deleted without actually deleting")
    parser.add_argument("--summary", action="store_true", help="Show summary only")
    parser.add_argument("--daemon", action="store_true", help="Run as daemon with scheduler")
    parser.add_argument("--interval", type=int, default=24, help="Hours between cleanup runs (for daemon mode)")
    
    args = parser.parse_args()
    
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    if args.daemon:
        # Run as daemon
        scheduler = CleanupScheduler(interval_hours=args.interval)
        try:
            await scheduler.start()
        except KeyboardInterrupt:
            await scheduler.stop()
    
    elif args.summary:
        # Show summary only
        service = CleanupService(dry_run=True)
        summary = await service.get_cleanup_summary()
        
        print("\n" + "="*60)
        print("CLEANUP SUMMARY")
        print("="*60)
        
        print("\nSoft-deleted records to clean:")
        for entity, info in summary["soft_deleted"].items():
            print(f"  {entity}: {info['count']} records (>{info['older_than_days']} days old)")
        
        print("\nAudit logs to clean:")
        for action, info in summary["audit_logs"].items():
            print(f"  {action}: {info['count']} logs (>{info['older_than_days']} days old)")
        
        print(f"\nTotal records to clean: {summary['total_records']}")
    
    else:
        # Run single cleanup
        service = CleanupService(dry_run=args.dry_run)
        
        print("\n" + "="*60)
        print("RUNNING CLEANUP" + (" (DRY RUN)" if args.dry_run else ""))
        print("="*60)
        
        # Run cleanup
        soft_delete_stats = await service.cleanup_soft_deleted_records()
        audit_stats = await service.cleanup_audit_logs()
        
        # Print results
        print("\nSoft delete cleanup:")
        print(f"  Entities processed: {soft_delete_stats['entities_processed']}")
        print(f"  Records deleted: {soft_delete_stats['records_deleted']}")
        
        print("\nAudit log cleanup:")
        print(f"  Total deleted: {audit_stats['total_deleted']}")
        if audit_stats["by_action"]:
            print("  By action:")
            for action, count in audit_stats["by_action"].items():
                print(f"    {action}: {count}")
        
        if soft_delete_stats["errors"] or audit_stats["errors"]:
            print("\nErrors:")
            for error in soft_delete_stats["errors"] + audit_stats["errors"]:
                print(f"  - {error}")


if __name__ == "__main__":
    asyncio.run(main())