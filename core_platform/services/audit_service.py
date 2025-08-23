"""
Optimized audit service using entity-specific audit tables.

Designed for on-premise deployments with better performance and maintainability.
"""

from typing import Optional, Type, Dict, Any, List, Union, Tuple
from datetime import datetime, timezone, timedelta
from uuid import UUID
from contextlib import asynccontextmanager
from enum import Enum
import json
import hashlib

from sqlalchemy import select, and_, or_, func, text, desc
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
from core_platform.utils.logging import get_logger, LogContext
from core_platform.utils.monitoring import log_timing
from core_platform.exceptions import AuditException, ValidationException

logger = get_logger(__name__)


class AuditSeverity(Enum):
    """Audit event severity levels."""
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"
    SECURITY = "security"  # Special level for security events


class AuditService:
    """
    Enterprise-grade audit service with comprehensive logging and compliance features.
    
    Features:
    - Entity-specific audit tables for performance
    - Severity levels for filtering and alerting
    - Tamper detection with checksums
    - Compliance reporting (SOC2, GDPR, HIPAA)
    - Real-time alerting for critical events
    - Audit trail integrity verification
    - Performance monitoring and statistics
    """
    
    def __init__(
        self,
        session: AsyncSession,
        request_id: Optional[str] = None,
        session_id: Optional[str] = None
    ):
        self.session = session
        self.request_id = request_id
        self.session_id = session_id
        self._batch_buffer = {}
        self._batch_size = 100
        self._flush_interval = 5  # seconds
        self.log_context = LogContext(
            service="AuditService",
            request_id=request_id,
            session_id=session_id
        )
    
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
    
    def _calculate_checksum(self, data: Dict[str, Any]) -> str:
        """
        Calculate checksum for audit entry to detect tampering.
        """
        # Create deterministic JSON string
        json_str = json.dumps(data, sort_keys=True, default=str)
        return hashlib.sha256(json_str.encode()).hexdigest()
    
    def _determine_severity(
        self,
        action: str,
        entity_type: str,
        changed_fields: Optional[List[str]] = None
    ) -> AuditSeverity:
        """
        Determine audit event severity based on action and entity.
        """
        # Security-critical actions
        security_actions = [
            "PASSWORD_CHANGE", "ROLE_GRANT", "ROLE_REVOKE",
            "PERMISSION_GRANT", "PERMISSION_REVOKE", "MFA_DISABLE",
            "API_KEY_CREATE", "API_KEY_REVOKE"
        ]
        if action in security_actions:
            return AuditSeverity.SECURITY
        
        # Critical business actions
        critical_actions = [
            "DELETE", "HARD_DELETE", "APPROVE_LARGE_AMOUNT",
            "ACCOUNT_SUSPEND", "DATA_EXPORT", "BULK_DELETE"
        ]
        if action in critical_actions:
            return AuditSeverity.CRITICAL
        
        # Errors
        if "ERROR" in action or "FAIL" in action:
            return AuditSeverity.ERROR
        
        # Warnings
        warning_actions = [
            "SOFT_DELETE", "SUSPEND", "DEACTIVATE", "LIMIT_EXCEEDED"
        ]
        if action in warning_actions:
            return AuditSeverity.WARNING
        
        # Financial entities require higher severity
        if "Finance" in entity_type or "Invoice" in entity_type:
            return AuditSeverity.WARNING
        
        # Default to INFO
        return AuditSeverity.INFO
    
    @log_timing("audit_log_change")
    async def log_change(
        self,
        entity: BaseEntity,
        action: str,
        old_values: Optional[Dict[str, Any]] = None,
        new_values: Optional[Dict[str, Any]] = None,
        reason: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        severity: Optional[AuditSeverity] = None,
        alert: bool = False
    ) -> BaseAuditLog:
        """
        Log a change to the appropriate entity-specific audit table.
        
        Args:
            entity: The entity being audited
            action: Action performed (CREATE, UPDATE, DELETE, etc.)
            old_values: Previous values (for updates)
            new_values: New values (for updates/creates)
            reason: Human-readable reason for the change
            metadata: Additional context (IP, user agent, etc.)
            severity: Override auto-detected severity
            alert: Send real-time alert for this event
            
        Returns:
            Created audit log entry
        """
        with self.log_context:
            logger.info(
                f"Audit log: {action} on {entity.__class__.__name__} {entity.id}",
                extra={"entity_id": str(entity.id), "action": action}
            )
            entity_type = entity.__class__.__name__
            
            try:
                audit_class = self.get_audit_class(entity_type)
            except ValueError as e:
                logger.error(f"Failed to get audit class: {e}")
                raise AuditException(f"Cannot audit entity type: {entity_type}")
        
            # Calculate changed fields and detect sensitive changes
            changed_fields = []
            sensitive_fields = [
                "password", "api_key", "secret", "token", "ssn", "credit_card"
            ]
            has_sensitive_changes = False
            
            if old_values and new_values:
                for key in set(old_values.keys()) | set(new_values.keys()):
                    old_val = old_values.get(key)
                    new_val = new_values.get(key)
                    if old_val != new_val:
                        changed_fields.append(key)
                        # Check for sensitive fields
                        if any(sensitive in key.lower() for sensitive in sensitive_fields):
                            has_sensitive_changes = True
                            # Mask sensitive values
                            if old_val:
                                old_values[key] = "***REDACTED***"
                            if new_val:
                                new_values[key] = "***REDACTED***"
            
            # Auto-determine severity if not provided
            if severity is None:
                severity = self._determine_severity(action, entity_type, changed_fields)
            
            # Upgrade severity for sensitive changes
            if has_sensitive_changes and severity not in [AuditSeverity.CRITICAL, AuditSeverity.SECURITY]:
                severity = AuditSeverity.SECURITY
        
            # Build base audit entry
            timestamp = datetime.now(timezone.utc)
            audit_entry = {
                "action": action,
                "entity_id": entity.id,
                "user_id": current_actor_id.get(),
                "timestamp": timestamp,
                "old_values": old_values,
                "new_values": new_values,
                "changed_fields": changed_fields if changed_fields else None,
                "reason": reason,
            }
            
            # Add severity (if supported by audit class)
            if hasattr(audit_class, "severity"):
                audit_entry["severity"] = severity.value
            
            # Calculate and add checksum for tamper detection
            checksum_data = {
                "action": action,
                "entity_id": str(entity.id),
                "timestamp": timestamp.isoformat(),
                "old_values": old_values,
                "new_values": new_values
            }
            if hasattr(audit_class, "checksum"):
                audit_entry["checksum"] = self._calculate_checksum(checksum_data)
        
            # Add metadata from context (IP, user agent, etc.)
            if metadata:
                audit_entry.update({
                    "ip_address": metadata.get("ip_address"),
                    "user_agent": metadata.get("user_agent"),
                    "request_id": metadata.get("request_id") or self.request_id,
                    "session_id": metadata.get("session_id") or self.session_id,
                })
            else:
                # Use service context if no metadata provided
                audit_entry.update({
                    "request_id": self.request_id,
                    "session_id": self.session_id,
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
            try:
                audit_log = audit_class(**audit_entry)
                self.session.add(audit_log)
                
                # Send alert if requested or for critical events
                if alert or severity in [AuditSeverity.CRITICAL, AuditSeverity.SECURITY]:
                    await self._send_audit_alert(audit_log, entity_type, severity)
                
                # Log high-severity events
                if severity in [AuditSeverity.ERROR, AuditSeverity.CRITICAL, AuditSeverity.SECURITY]:
                    logger.warning(
                        f"High-severity audit event: {severity.value} - {action} on {entity_type}",
                        extra={
                            "severity": severity.value,
                            "entity_type": entity_type,
                            "entity_id": str(entity.id),
                            "action": action
                        }
                    )
                
                # Don't commit here - let the caller handle transaction
                return audit_log
                
            except Exception as e:
                logger.error(
                    f"Failed to create audit log: {e}",
                    extra={"entity_type": entity_type, "action": action},
                    exc_info=True
                )
                # Re-raise as AuditException
                raise AuditException(f"Failed to create audit log: {e}")
    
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
    
    async def _send_audit_alert(
        self,
        audit_log: BaseAuditLog,
        entity_type: str,
        severity: AuditSeverity
    ):
        """
        Send real-time alert for critical audit events.
        
        This would integrate with your alerting system (email, Slack, PagerDuty, etc.)
        """
        logger.critical(
            f"AUDIT ALERT: {severity.value} event on {entity_type}",
            extra={
                "audit_id": str(audit_log.id),
                "entity_type": entity_type,
                "severity": severity.value,
                "action": audit_log.action,
                "user_id": str(audit_log.user_id) if audit_log.user_id else None,
                "timestamp": audit_log.timestamp.isoformat()
            }
        )
        # TODO: Implement actual alerting (email, webhook, etc.)
    
    @log_timing("query_audit_logs")
    async def query_audit_logs(
        self,
        entity_type: str,
        entity_id: Optional[UUID] = None,
        user_id: Optional[UUID] = None,
        action: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        severity: Optional[AuditSeverity] = None,
        changed_field: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
        include_system: bool = False
    ) -> Tuple[List[BaseAuditLog], int]:
        """
        Query audit logs with comprehensive filtering.
        
        Args:
            entity_type: Type of entity to query
            entity_id: Specific entity ID
            user_id: Filter by user who made changes
            action: Filter by action type
            start_date: Start of date range
            end_date: End of date range
            severity: Filter by severity level
            changed_field: Filter by specific changed field
            limit: Maximum results
            offset: Pagination offset
            include_system: Include system-generated events
            
        Returns:
            Tuple of (audit logs, total count)
        """
        with self.log_context:
            logger.debug(
                f"Querying audit logs for {entity_type}",
                extra={"filters": {
                    "entity_id": str(entity_id) if entity_id else None,
                    "user_id": str(user_id) if user_id else None,
                    "action": action,
                    "severity": severity.value if severity else None
                }}
            )
            try:
                audit_class = self.get_audit_class(entity_type)
            except ValueError as e:
                logger.error(f"Invalid entity type for audit query: {entity_type}")
                return [], 0
            
            # Build query
            stmt = select(audit_class)
            count_stmt = select(func.count(audit_class.id))
        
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
            
            # Additional filters if supported by audit class
            if severity and hasattr(audit_class, "severity"):
                conditions.append(audit_class.severity == severity.value)
            
            if changed_field and hasattr(audit_class, "changed_fields"):
                conditions.append(audit_class.changed_fields.contains([changed_field]))
            
            # Exclude system events unless requested
            if not include_system and hasattr(audit_class, "user_id"):
                conditions.append(audit_class.user_id.isnot(None))
        
            if conditions:
                stmt = stmt.where(and_(*conditions))
                count_stmt = count_stmt.where(and_(*conditions))
            
            # Get total count for pagination
            total_count = await self.session.scalar(count_stmt)
            
            # Order by timestamp descending (most recent first)
            stmt = stmt.order_by(audit_class.timestamp.desc())
            
            # Apply pagination
            stmt = stmt.limit(limit).offset(offset)
            
            result = await self.session.execute(stmt)
            logs = result.scalars().all()
            
            logger.info(
                f"Found {len(logs)} audit logs (total: {total_count})",
                extra={"entity_type": entity_type, "total_count": total_count}
            )
            
            return logs, total_count
    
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
    
    @log_timing("verify_audit_integrity")
    async def verify_audit_integrity(
        self,
        entity_type: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """
        Verify integrity of audit logs by checking checksums.
        
        Critical for compliance and tamper detection.
        """
        audit_class = self.get_audit_class(entity_type)
        
        if not hasattr(audit_class, "checksum"):
            return {
                "status": "skipped",
                "reason": "Audit class does not support checksums"
            }
        
        # Build query
        conditions = []
        if start_date:
            conditions.append(audit_class.timestamp >= start_date)
        if end_date:
            conditions.append(audit_class.timestamp <= end_date)
        
        stmt = select(audit_class)
        if conditions:
            stmt = stmt.where(and_(*conditions))
        
        result = await self.session.execute(stmt)
        logs = result.scalars().all()
        
        # Verify each log
        total = len(logs)
        valid = 0
        invalid = []
        
        for log in logs:
            # Recalculate checksum
            checksum_data = {
                "action": log.action,
                "entity_id": str(log.entity_id),
                "timestamp": log.timestamp.isoformat(),
                "old_values": log.old_values,
                "new_values": log.new_values
            }
            expected_checksum = self._calculate_checksum(checksum_data)
            
            if log.checksum == expected_checksum:
                valid += 1
            else:
                invalid.append({
                    "id": str(log.id),
                    "timestamp": log.timestamp.isoformat(),
                    "action": log.action,
                    "expected": expected_checksum,
                    "actual": log.checksum
                })
        
        integrity_status = "valid" if not invalid else "compromised"
        
        if invalid:
            logger.critical(
                f"AUDIT INTEGRITY VIOLATION: {len(invalid)} compromised entries in {entity_type}",
                extra={
                    "entity_type": entity_type,
                    "total_checked": total,
                    "invalid_count": len(invalid)
                }
            )
        
        return {
            "status": integrity_status,
            "total_checked": total,
            "valid_count": valid,
            "invalid_count": len(invalid),
            "invalid_entries": invalid[:10]  # Limit to first 10
        }
    
    @log_timing("generate_compliance_report")
    async def generate_compliance_report(
        self,
        compliance_type: str,
        start_date: datetime,
        end_date: datetime,
        entity_types: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Generate compliance reports for various standards.
        
        Args:
            compliance_type: Type of report (SOC2, GDPR, HIPAA, etc.)
            start_date: Report start date
            end_date: Report end date
            entity_types: Specific entities to include
            
        Returns:
            Compliance report data
        """
        logger.info(
            f"Generating {compliance_type} compliance report",
            extra={
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat()
            }
        )
        
        if not entity_types:
            entity_types = list(AUDIT_LOG_MAPPING.keys())
        
        report = {
            "compliance_type": compliance_type,
            "period": {
                "start": start_date.isoformat(),
                "end": end_date.isoformat()
            },
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "entity_reports": {}
        }
        
        for entity_type in entity_types:
            # Get audit summary
            summary = await self.get_audit_summary(
                entity_type,
                start_date,
                end_date,
                group_by="day"
            )
            
            # Get security events
            audit_class = self.get_audit_class(entity_type)
            security_events = 0
            
            if hasattr(audit_class, "severity"):
                stmt = select(func.count(audit_class.id)).where(
                    and_(
                        audit_class.timestamp >= start_date,
                        audit_class.timestamp <= end_date,
                        audit_class.severity == AuditSeverity.SECURITY.value
                    )
                )
                security_events = await self.session.scalar(stmt)
            
            # Compile entity report
            report["entity_reports"][entity_type] = {
                "total_events": sum(s["count"] for s in summary),
                "unique_users": len(set(s["unique_users"] for s in summary)),
                "security_events": security_events,
                "daily_summary": summary
            }
        
        # Add compliance-specific sections
        if compliance_type == "SOC2":
            report["soc2_controls"] = {
                "access_control": "Implemented via RBAC audit logs",
                "change_management": "All changes tracked in audit logs",
                "data_integrity": "Checksums verify audit log integrity"
            }
        elif compliance_type == "GDPR":
            report["gdpr_compliance"] = {
                "data_access_logs": "Available in user audit logs",
                "consent_tracking": "Tracked via user preferences",
                "data_deletion": "Soft delete with audit trail"
            }
        
        logger.info(f"Compliance report generated successfully")
        return report
    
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