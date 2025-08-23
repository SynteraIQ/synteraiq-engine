"""
Optimized audit service using entity-specific audit tables.

Designed for on-premise deployments with better performance and maintainability.
"""

from typing import Optional, Type, Dict, Any, List, Union
from datetime import datetime, timezone, timedelta
from uuid import UUID
from contextlib import asynccontextmanager

from sqlalchemy import select, and_, or_, func, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert

from core_platform.entities.base import BaseEntity
from core_platform.entities.audit import (
    BaseAuditLog,
    AccountAuditLog,
    UserAuditLog,
    WorkspaceAuditLog,
    RoleAuditLog,
    FinanceAuditLog,
    WorkflowAuditLog,
    AUDIT_LOG_MAPPING
)
from core_platform.entities.audit.context import current_actor_id


class AuditService:
    """
    High-performance audit service using entity-specific tables.
    
    Benefits for on-premise:
    - No table contention between entity types
    - Smaller tables = faster queries
    - Can vacuum/reindex per entity type
    - Different retention policies per entity
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self._batch_buffer = {}
        self._batch_size = 100
        self._flush_interval = 5  # seconds
    
    def get_audit_class(self, entity_type: str) -> Type[BaseAuditLog]:
        """Get the appropriate audit log class for an entity type."""
        audit_class = AUDIT_LOG_MAPPING.get(entity_type)
        if not audit_class:
            # Fallback to determine by category
            if "Role" in entity_type or "Permission" in entity_type:
                return RoleAuditLog
            elif "Workflow" in entity_type or "Step" in entity_type:
                return WorkflowAuditLog
            elif any(fin in entity_type for fin in ["Invoice", "Purchase", "Budget"]):
                return FinanceAuditLog
            else:
                raise ValueError(f"No audit log class for entity type: {entity_type}")
        return audit_class
    
    async def log_change(
        self,
        entity: BaseEntity,
        action: str,
        old_values: Optional[Dict[str, Any]] = None,
        new_values: Optional[Dict[str, Any]] = None,
        reason: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> BaseAuditLog:
        """
        Log a change to the appropriate entity-specific audit table.
        
        This is the main method for creating audit logs.
        """
        entity_type = entity.__class__.__name__
        audit_class = self.get_audit_class(entity_type)
        
        # Calculate changed fields
        changed_fields = []
        if old_values and new_values:
            for key in set(old_values.keys()) | set(new_values.keys()):
                if old_values.get(key) != new_values.get(key):
                    changed_fields.append(key)
        
        # Build base audit entry
        audit_entry = {
            "action": action,
            "entity_id": entity.id,
            "user_id": current_actor_id.get(),
            "timestamp": datetime.now(timezone.utc),
            "old_values": old_values,
            "new_values": new_values,
            "changed_fields": changed_fields if changed_fields else None,
            "reason": reason,
        }
        
        # Add metadata from context (IP, user agent, etc.)
        if metadata:
            audit_entry.update({
                "ip_address": metadata.get("ip_address"),
                "user_agent": metadata.get("user_agent"),
                "request_id": metadata.get("request_id"),
                "session_id": metadata.get("session_id"),
            })
        
        # Add entity-specific fields
        if audit_class == AccountAuditLog and hasattr(entity, "slug"):
            audit_entry["account_slug"] = entity.slug
            audit_entry["account_name"] = entity.name
            if hasattr(entity, "subscription_tier"):
                audit_entry["subscription_tier"] = entity.subscription_tier
        
        elif audit_class == UserAuditLog:
            audit_entry["affected_user_id"] = entity.id
            if hasattr(entity, "email"):
                audit_entry["affected_email"] = entity.email
            # Check if this is a security action
            if action in ["PASSWORD_CHANGE", "ROLE_CHANGE", "PERMISSION_CHANGE"]:
                audit_entry["security_action"] = True
        
        elif audit_class == WorkspaceAuditLog:
            if hasattr(entity, "account_id"):
                audit_entry["account_id"] = entity.account_id
            if hasattr(entity, "slug"):
                audit_entry["workspace_slug"] = entity.slug
                audit_entry["workspace_name"] = entity.name
        
        elif audit_class == RoleAuditLog:
            # Handle role/permission changes
            if hasattr(entity, "role_id"):
                audit_entry["role_id"] = entity.role_id
            if hasattr(entity, "user_id"):
                audit_entry["affected_user_id"] = entity.user_id
            if "grant" in action.lower():
                audit_entry["permission_grant"] = True
            elif "revoke" in action.lower():
                audit_entry["permission_grant"] = False
        
        elif audit_class == FinanceAuditLog:
            audit_entry["entity_type"] = entity_type
            if hasattr(entity, "account_id"):
                audit_entry["account_id"] = entity.account_id
            if hasattr(entity, "workflow_id"):
                audit_entry["workflow_id"] = entity.workflow_id
            if hasattr(entity, "amount"):
                if old_values and "amount" in old_values:
                    audit_entry["amount_before"] = old_values["amount"]
                if new_values and "amount" in new_values:
                    audit_entry["amount_after"] = new_values["amount"]
            if hasattr(entity, "status"):
                audit_entry["approval_status"] = entity.status
        
        elif audit_class == WorkflowAuditLog:
            if hasattr(entity, "workflow_id"):
                audit_entry["workflow_id"] = entity.workflow_id
            if hasattr(entity, "workflow_type"):
                audit_entry["workflow_type"] = entity.workflow_type
            if old_values and "status" in old_values:
                audit_entry["from_status"] = old_values["status"]
            if new_values and "status" in new_values:
                audit_entry["to_status"] = new_values["status"]
        
        # Create and save audit log
        audit_log = audit_class(**audit_entry)
        self.session.add(audit_log)
        
        # Don't commit here - let the caller handle transaction
        return audit_log
    
    async def batch_log(
        self,
        entity_type: str,
        entries: List[Dict[str, Any]],
        flush: bool = False
    ):
        """
        Batch insert audit logs for better performance.
        
        Useful for bulk operations or high-frequency logging.
        """
        audit_class = self.get_audit_class(entity_type)
        table_name = audit_class.__tablename__
        
        # Add to buffer
        if table_name not in self._batch_buffer:
            self._batch_buffer[table_name] = []
        
        self._batch_buffer[table_name].extend(entries)
        
        # Flush if buffer is full or explicitly requested
        if len(self._batch_buffer[table_name]) >= self._batch_size or flush:
            await self._flush_batch(table_name, audit_class)
    
    async def _flush_batch(self, table_name: str, audit_class: Type[BaseAuditLog]):
        """Flush batched audit logs to database."""
        if table_name not in self._batch_buffer or not self._batch_buffer[table_name]:
            return
        
        entries = self._batch_buffer[table_name]
        self._batch_buffer[table_name] = []
        
        # Use PostgreSQL's INSERT ... ON CONFLICT for efficiency
        stmt = insert(audit_class.__table__).values(entries)
        await self.session.execute(stmt)
        await self.session.commit()
    
    async def query_audit_logs(
        self,
        entity_type: str,
        entity_id: Optional[UUID] = None,
        user_id: Optional[UUID] = None,
        action: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[BaseAuditLog]:
        """
        Query audit logs from the appropriate entity-specific table.
        
        Much faster than querying a monolithic table.
        """
        audit_class = self.get_audit_class(entity_type)
        
        # Build query
        stmt = select(audit_class)
        
        # Apply filters
        conditions = []
        if entity_id:
            conditions.append(audit_class.entity_id == entity_id)
        if user_id:
            conditions.append(audit_class.user_id == user_id)
        if action:
            conditions.append(audit_class.action == action)
        if start_date:
            conditions.append(audit_class.timestamp >= start_date)
        if end_date:
            conditions.append(audit_class.timestamp <= end_date)
        
        if conditions:
            stmt = stmt.where(and_(*conditions))
        
        # Order by timestamp descending (most recent first)
        stmt = stmt.order_by(audit_class.timestamp.desc())
        
        # Apply pagination
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return result.scalars().all()
    
    async def get_audit_summary(
        self,
        entity_type: str,
        start_date: datetime,
        end_date: datetime,
        group_by: str = "day"
    ) -> List[Dict[str, Any]]:
        """
        Get aggregated audit statistics for an entity type.
        
        Useful for dashboards and compliance reports.
        """
        audit_class = self.get_audit_class(entity_type)
        
        # Determine grouping
        if group_by == "hour":
            date_trunc = func.date_trunc("hour", audit_class.timestamp)
        elif group_by == "day":
            date_trunc = func.date_trunc("day", audit_class.timestamp)
        elif group_by == "month":
            date_trunc = func.date_trunc("month", audit_class.timestamp)
        else:
            date_trunc = func.date_trunc("day", audit_class.timestamp)
        
        # Build aggregation query
        stmt = select(
            date_trunc.label("period"),
            audit_class.action,
            func.count(audit_class.id).label("count"),
            func.count(func.distinct(audit_class.user_id)).label("unique_users"),
            func.count(func.distinct(audit_class.entity_id)).label("unique_entities")
        ).where(
            and_(
                audit_class.timestamp >= start_date,
                audit_class.timestamp <= end_date
            )
        ).group_by(
            date_trunc,
            audit_class.action
        ).order_by(
            date_trunc
        )
        
        result = await self.session.execute(stmt)
        
        return [
            {
                "period": row.period.isoformat(),
                "action": row.action,
                "count": row.count,
                "unique_users": row.unique_users,
                "unique_entities": row.unique_entities
            }
            for row in result
        ]
    
    async def archive_old_audit_logs(
        self,
        entity_type: str,
        older_than_days: int = 365,
        archive_table_suffix: str = "_archive"
    ) -> int:
        """
        Archive old audit logs to a separate table.
        
        On-premise deployments need efficient archival strategies.
        """
        audit_class = self.get_audit_class(entity_type)
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=older_than_days)
        
        # Count records to archive
        count_stmt = select(func.count(audit_class.id)).where(
            audit_class.timestamp < cutoff_date
        )
        count = await self.session.scalar(count_stmt)
        
        if count == 0:
            return 0
        
        # Create archive table name
        archive_table = f"{audit_class.__tablename__}{archive_table_suffix}"
        
        # Move records using raw SQL for efficiency
        await self.session.execute(text(f"""
            INSERT INTO {archive_table}
            SELECT * FROM {audit_class.__tablename__}
            WHERE timestamp < :cutoff_date
        """), {"cutoff_date": cutoff_date})
        
        # Delete archived records
        await self.session.execute(text(f"""
            DELETE FROM {audit_class.__tablename__}
            WHERE timestamp < :cutoff_date
        """), {"cutoff_date": cutoff_date})
        
        await self.session.commit()
        return count
    
    async def vacuum_audit_table(self, entity_type: str):
        """
        Vacuum and analyze audit table for better performance.
        
        Critical for on-premise deployments to maintain performance.
        """
        audit_class = self.get_audit_class(entity_type)
        
        # Must be run outside transaction
        await self.session.execute(text("COMMIT"))
        await self.session.execute(
            text(f"VACUUM ANALYZE {audit_class.__tablename__}")
        )
    
    async def get_table_statistics(self, entity_type: str) -> Dict[str, Any]:
        """
        Get statistics about an audit table.
        
        Useful for monitoring and capacity planning.
        """
        audit_class = self.get_audit_class(entity_type)
        
        # Get table size
        size_result = await self.session.execute(text(f"""
            SELECT 
                pg_size_pretty(pg_total_relation_size('{audit_class.__tablename__}')) as total_size,
                pg_size_pretty(pg_relation_size('{audit_class.__tablename__}')) as table_size,
                pg_size_pretty(pg_indexes_size('{audit_class.__tablename__}')) as indexes_size
        """))
        size_info = size_result.first()
        
        # Get row count and date range
        stats_result = await self.session.execute(text(f"""
            SELECT 
                COUNT(*) as row_count,
                MIN(timestamp) as oldest_record,
                MAX(timestamp) as newest_record,
                COUNT(DISTINCT user_id) as unique_users,
                COUNT(DISTINCT entity_id) as unique_entities
            FROM {audit_class.__tablename__}
        """))
        stats = stats_result.first()
        
        return {
            "table_name": audit_class.__tablename__,
            "total_size": size_info.total_size,
            "table_size": size_info.table_size,
            "indexes_size": size_info.indexes_size,
            "row_count": stats.row_count,
            "oldest_record": stats.oldest_record.isoformat() if stats.oldest_record else None,
            "newest_record": stats.newest_record.isoformat() if stats.newest_record else None,
            "unique_users": stats.unique_users,
            "unique_entities": stats.unique_entities,
        }


class AuditMaintenanceService:
    """
    Maintenance operations for audit tables.
    
    Designed for on-premise deployments where maintenance windows are critical.
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.audit_service = AuditService(session)
    
    async def run_maintenance(
        self,
        entity_types: Optional[List[str]] = None,
        archive_older_than_days: int = 365,
        vacuum: bool = True,
        analyze: bool = True
    ) -> Dict[str, Any]:
        """
        Run maintenance on audit tables.
        
        Should be scheduled during off-peak hours.
        """
        if not entity_types:
            entity_types = list(AUDIT_LOG_MAPPING.keys())
        
        results = {}
        
        for entity_type in entity_types:
            result = {
                "archived_count": 0,
                "vacuum_done": False,
                "analyze_done": False,
                "errors": []
            }
            
            try:
                # Archive old records
                result["archived_count"] = await self.audit_service.archive_old_audit_logs(
                    entity_type,
                    archive_older_than_days
                )
                
                # Vacuum table
                if vacuum:
                    await self.audit_service.vacuum_audit_table(entity_type)
                    result["vacuum_done"] = True
                
                # Analyze table (update statistics)
                if analyze:
                    audit_class = self.audit_service.get_audit_class(entity_type)
                    await self.session.execute(
                        text(f"ANALYZE {audit_class.__tablename__}")
                    )
                    result["analyze_done"] = True
                
            except Exception as e:
                result["errors"].append(str(e))
            
            results[entity_type] = result
        
        return results
    
    async def create_archive_tables(self):
        """
        Create archive tables for all audit tables.
        
        Archive tables have same structure but fewer indexes.
        """
        for entity_type, audit_class in AUDIT_LOG_MAPPING.items():
            archive_table = f"{audit_class.__tablename__}_archive"
            
            # Create archive table with same structure
            await self.session.execute(text(f"""
                CREATE TABLE IF NOT EXISTS {archive_table} (
                    LIKE {audit_class.__tablename__} INCLUDING ALL
                );
                
                -- Drop unnecessary indexes from archive table
                DROP INDEX IF EXISTS ix_{archive_table}_recent;
                
                -- Add partition by year for archive table
                -- This allows dropping old years easily
            """))
        
        await self.session.commit()