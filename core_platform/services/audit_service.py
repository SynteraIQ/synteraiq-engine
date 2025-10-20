"""
Audit Service for entity-specific audit logging.

⚠️  DEPRECATED - DO NOT USE ⚠️

This old audit service is DEPRECATED and will be removed in a future version.

USE INSTEAD: EventStoreService from core_platform.services.audit.event_store_service
Or better: Use @audit_event decorator which automatically calls EventStoreService

See: docs/platform/audit/ for complete documentation

This service provides audit logging functionality that works with
entity-specific audit tables (e.g., account_audit_logs, user_audit_logs).
These tables have broken schemas and are no longer maintained.
"""

from typing import Any, Dict, Optional, Type
from uuid import UUID
from datetime import datetime
from decimal import Decimal
import json

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.utils.logging import get_logger
from core_platform.services.base_service import BaseService
from core_platform.db.async_session import get_async_session
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.utils.audit_enums import AuditSeverity, AuditAction

logger = get_logger(__name__)


def _json_serializer(obj):
    """JSON serializer for objects not serializable by default json code"""
    if isinstance(obj, (datetime,)):
        return obj.isoformat()
    elif isinstance(obj, UUID):
        return str(obj)
    elif isinstance(obj, Decimal):
        return str(obj)
    raise TypeError(f"Type {type(obj)} not serializable")


class AuditService(BaseService):
    """
    Service for logging audit events to entity-specific audit tables.

    Each entity (account, user, workspace, etc.) has its own audit table
    following the pattern: {entity_name}_audit_logs
    """

    def __init__(self, session: AsyncSession, current_user_id: Optional[UUID] = None, request_id: Optional[str] = None):
        super().__init__(session, current_user_id, request_id)
        self.session = session
        self.current_user_id = current_user_id
        self.request_id = request_id

    def get_service_name(self) -> str:
        """Get service name for BaseService."""
        return "AuditService"

    async def log_audit(
        self,
        entity_type: str,
        entity_id: UUID,
        action: str,
        performed_by: Optional[UUID] = None,
        details: Optional[Dict[str, Any]] = None,
        severity: AuditSeverity = AuditSeverity.LOW,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None
    ) -> None:
        """
        Log an audit event to the appropriate entity-specific audit table.

        Args:
            entity_type: Type[Any]of entity (e.g., 'account', 'user', 'workspace')
            entity_id: ID of the entity being audited
            action: Action performed (e.g., 'create', 'update', 'delete')
            performed_by: ID of the user performing the action
            details: Additional details about the action
            severity: Severity level of the audit event
            ip_address: IP address of the request
            user_agent: User agent string of the request
        """
        try:
            # Build the table name based on entity type
            table_name = f"{entity_type}_audit_logs"

            # Prepare the details JSON (with custom serializer for datetime, UUID, Decimal)
            details_json = json.dumps(details, default=_json_serializer) if details else None

            # Different audit tables use different column names
            # Some use 'performed_by' and others use 'changed_by'
            if entity_type in ['role', 'permission', 'user_role']:
                user_column = 'changed_by'
                time_column = 'changed_at'
            else:
                user_column = 'performed_by'
                time_column = 'performed_at'

            # Build and execute the insert query
            import uuid
            query = text(f"""
                INSERT INTO {table_name} (
                    id,
                    entity_id,
                    action,
                    {user_column},
                    {time_column},
                    new_values,
                    ip_address,
                    user_agent
                ) VALUES (
                    :id,
                    :entity_id,
                    :action,
                    :performed_by,
                    :performed_at,
                    :new_values,
                    :ip_address,
                    :user_agent
                )
            """)

            # Use independent session for audit logging to avoid transaction conflicts
            async for audit_session in get_async_session():
                try:
                    # First, validate that the entity exists to avoid foreign key violations
                    entity_table_name = entity_type + "s"  # e.g., "user" -> "users"
                    if entity_type == "capex_proposal":
                        entity_table_name = "capex_proposals"

                    check_query = text(f"SELECT 1 FROM {entity_table_name} WHERE id = :entity_id LIMIT 1")
                    result = await audit_session.execute(check_query, {"entity_id": entity_id})

                    if result.first() is None:
                        logger.warning(
                            f"Skipping audit log for non-existent {entity_type} {entity_id}",
                            extra={
                                "entity_type": entity_type,
                                "entity_id": str(entity_id),
                                "action": action
                            }
                        )
                        return

                    await audit_session.execute(
                        query,
                        {
                            "id": uuid.uuid4(),
                            "entity_id": entity_id,
                            "action": action,
                            "performed_by": performed_by,
                            "performed_at": datetime.utcnow(),
                            "new_values": json.dumps(details, default=_json_serializer) if details else None,
                            "ip_address": ip_address,
                            "user_agent": user_agent
                        }
                    )
                    await audit_session.commit()
                except Exception as e:
                    await audit_session.rollback()
                    logger.error(
                        f"Failed to commit audit log for {entity_type} {entity_id}: {e}",
                        extra={
                            "entity_type": entity_type,
                            "entity_id": str(entity_id),
                            "action": action,
                            "error": str(e)
                        }
                    )
                    # Don't raise - audit logs should never block main operations
                    return

            logger.debug(
                f"Audit logged for {entity_type} {entity_id}: {action}",
                extra={
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "action": action,
                    "performed_by": str(performed_by) if performed_by else None
                }
            )

        except Exception as e:
            # Log the error but don't fail the main operation
            logger.error(
                f"Failed to log audit for {entity_type} {entity_id}: {e}",
                extra={
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "action": action,
                    "error": str(e)
                }
            )

    async def log_action(
        self,
        user_id: UUID,
        action: str,
        entity_type: str,
        entity_id: Optional[UUID] = None,
        details: Optional[Dict[str, Any]] = None,
        status: str = "success",
        duration_ms: Optional[int] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None
    ) -> None:
        """
        Log an action (alias for compatibility with audit dependency).

        Args:
            user_id: ID of user performing the action
            action: Action performed
            entity_type: Type of entity
            entity_id: ID of entity (optional)
            details: Additional details
            status: Status of the action
            duration_ms: Duration in milliseconds
            ip_address: Client IP address
            user_agent: Client user agent
        """
        # Map status to severity
        severity = AuditSeverity.LOW
        if status == "error":
            severity = AuditSeverity.HIGH
        elif status == "warning":
            severity = AuditSeverity.MEDIUM

        # Add status and duration to details
        if details is None:
            details = {}
        details["status"] = status
        if duration_ms is not None:
            details["duration_ms"] = duration_ms

        # If no entity_id provided, use the user_id as entity_id for user actions
        if entity_id is None and entity_type == "user":
            entity_id = user_id
        elif entity_id is None:
            # Generate a placeholder UUID for actions without specific entity
            import uuid
            entity_id = uuid.UUID('00000000-0000-0000-0000-000000000000')

        await self.log_audit(
            entity_type=entity_type,
            entity_id=entity_id,
            action=action,
            performed_by=user_id,
            details=details,
            severity=severity,
            ip_address=ip_address,
            user_agent=user_agent
        )

    async def log_change(
        self,
        entity,
        action: str,
        old_values: Optional[Dict[str, Any]] = None,
        new_values: Optional[Dict[str, Any]] = None,
        reason: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        severity: Optional[AuditSeverity] = None,
        alert: bool = False
    ) -> None:
        """
        Log an entity change for audit trail.

        This method uses an independent session to avoid transaction conflicts.
        """
        try:
            # Extract entity information
            entity_type = entity.__class__.__name__.lower()
            entity_id = getattr(entity, 'id', None)

            if not entity_id:
                logger.warning(f"Cannot audit entity without ID: {entity}")
                return

            # Prepare audit details
            details = {}
            if old_values:
                details["old_values"] = old_values
            if new_values:
                details["new_values"] = new_values
            if reason:
                details["reason"] = reason
            if metadata:
                details.update(metadata)

            # Default severity
            if not severity:
                severity = AuditSeverity.LOW

            # Use log_audit with independent session
            await self.log_audit(
                entity_type=entity_type,
                entity_id=entity_id,
                action=action,
                performed_by=self.current_user_id,
                details=details,
                severity=severity
            )

        except Exception as e:
            logger.error(f"Failed to log change audit for {entity}: {e}")
            # Don't raise - audit failures shouldn't break main operations

    async def log_account_audit(
        self,
        account_id: UUID,
        action: str,
        performed_by: Optional[UUID] = None,
        details: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> None:
        """Log an audit event for an account."""
        await self.log_audit(
            entity_type="account",
            entity_id=account_id,
            action=action,
            performed_by=performed_by,
            details=details,
            **kwargs
        )

    async def log_user_audit(
        self,
        user_id: UUID,
        action: str,
        performed_by: Optional[UUID] = None,
        details: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> None:
        """Log an audit event for a user."""
        await self.log_audit(
            entity_type="user",
            entity_id=user_id,
            action=action,
            performed_by=performed_by,
            details=details,
            **kwargs
        )

    async def log_workspace_audit(
        self,
        workspace_id: UUID,
        action: str,
        performed_by: Optional[UUID] = None,
        details: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> None:
        """Log an audit event for a workspace."""
        await self.log_audit(
            entity_type="workspace",
            entity_id=workspace_id,
            action=action,
            performed_by=performed_by,
            details=details,
            **kwargs
        )

    async def log_role_audit(
        self,
        role_id: UUID,
        action: str,
        performed_by: Optional[UUID] = None,
        details: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> None:
        """Log an audit event for a role."""
        await self.log_audit(
            entity_type="role",
            entity_id=role_id,
            action=action,
            performed_by=performed_by,
            details=details,
            **kwargs
        )

    # ============= Clean Architecture Methods =============

    async def log_audit_clean(
        self,
        data: Dict[str, Any]
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Log an audit event (clean architecture method).

        Args:
            data: Request data containing entity_type, entity_id, action, etc.

        Returns:
            ServiceResult indicating success or failure
        """
        try:
            # Extract required fields
            entity_type = data.get("entity_type")
            entity_id_str = data.get("entity_id")
            action = data.get("action")

            # Validate required fields
            if not entity_type or not entity_id_str or not action:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="Missing required fields: entity_type, entity_id, and action are required",
                    errors=["Missing required fields"]
                )

            # Parse UUID
            try:
                entity_id = UUID(entity_id_str)
            except ValueError:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="Invalid entity_id format",
                    errors=["Invalid UUID format for entity_id"]
                )

            # Parse optional performed_by UUID
            performed_by = None
            if data.get("performed_by"):
                try:
                    performed_by = UUID(data["performed_by"])
                except ValueError:
                    return ServiceResult(
                        success=False,
                        status=ServiceResultStatus.VALIDATION_ERROR,
                        message="Invalid performed_by format",
                        errors=["Invalid UUID format for performed_by"]
                    )

            # Get severity
            severity_str = data.get("severity", "low")
            try:
                severity = AuditSeverity(severity_str)
            except ValueError:
                severity = AuditSeverity.LOW

            # Log the audit
            await self.log_audit(
                entity_type=entity_type,
                entity_id=entity_id,
                action=action,
                performed_by=performed_by,
                details=data.get("details"),
                severity=severity,
                ip_address=data.get("ip_address"),
                user_agent=data.get("user_agent")
            )

            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message=f"Audit logged successfully for {entity_type} {entity_id}",
                data={
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "action": action,
                    "logged": True
                }
            )

        except Exception as e:
            logger.error(f"Unexpected error in log_audit_clean: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.SERVER_ERROR,
                message="Failed to log audit event",
                errors=["Internal server error"]
            )

    async def log_entity_audit_clean(
        self,
        data: Dict[str, Any]
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Log an audit event for a specific entity type (clean architecture method).
        Handles account, user, workspace, role audit logging.

        Args:
            data: Request data with entity_type as a key and entity-specific data

        Returns:
            ServiceResult indicating success or failure
        """
        try:
            entity_type = data.get("entity_type")

            if not entity_type:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="Entity type is required",
                    errors=["Missing entity_type"]
                )

            # Route to specific entity audit method
            if entity_type == "account":
                await self.log_account_audit(
                    account_id=UUID(data["entity_id"]),
                    action=data["action"],
                    performed_by=UUID(data["performed_by"]) if data.get("performed_by") else None,
                    details=data.get("details")
                )
            elif entity_type == "user":
                await self.log_user_audit(
                    user_id=UUID(data["entity_id"]),
                    action=data["action"],
                    performed_by=UUID(data["performed_by"]) if data.get("performed_by") else None,
                    details=data.get("details")
                )
            elif entity_type == "workspace":
                await self.log_workspace_audit(
                    workspace_id=UUID(data["entity_id"]),
                    action=data["action"],
                    performed_by=UUID(data["performed_by"]) if data.get("performed_by") else None,
                    details=data.get("details")
                )
            elif entity_type == "role":
                await self.log_role_audit(
                    role_id=UUID(data["entity_id"]),
                    action=data["action"],
                    performed_by=UUID(data["performed_by"]) if data.get("performed_by") else None,
                    details=data.get("details")
                )
            else:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message=f"Unsupported entity type: {entity_type}",
                    errors=[f"Entity type '{entity_type}' is not supported"]
                )

            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message=f"Audit logged successfully for {entity_type}",
                data={
                    "entity_type": entity_type,
                    "entity_id": data["entity_id"],
                    "action": data["action"],
                    "logged": True
                }
            )

        except ValueError as e:
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.VALIDATION_ERROR,
                message="Invalid UUID format",
                errors=[str(e)]
            )
        except Exception as e:
            logger.error(f"Unexpected error in log_entity_audit_clean: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.SERVER_ERROR,
                message="Failed to log entity audit",
                errors=["Internal server error"]
            )


class AuditMaintenanceService(BaseService):
    """
    Service for maintaining audit tables (cleanup, archival, etc.).
    """

    def __init__(self, session: AsyncSession, current_user_id: Optional[UUID] = None, request_id: Optional[str] = None):
        super().__init__(session, current_user_id, request_id)
        self.session = session
        self.current_user_id = current_user_id
        self.request_id = request_id

    def get_service_name(self) -> str:
        """Get service name for BaseService."""
        return "AuditMaintenanceService"

    async def cleanup_old_audits(
        self,
        entity_type: str,
        days_to_keep: int = 90
    ) -> int:
        """
        Clean up old audit records.

        Args:
            entity_type: Type[Any]of entity audit table to clean
            days_to_keep: Number of days of audit history to keep

        Returns:
            Number of records deleted
        """
        try:
            table_name = f"{entity_type}_audit_logs"

            query = text(f"""
                DELETE FROM {table_name}
                WHERE timestamp < NOW() - INTERVAL :days DAY
            """)

            result = await self.session.execute(
                query,
                {"days": days_to_keep}
            )

            deleted_count = result.rowcount

            logger.info(
                f"Cleaned up {deleted_count} old audit records from {table_name}",
                extra={
                    "entity_type": entity_type,
                    "days_to_keep": days_to_keep,
                    "deleted_count": deleted_count
                }
            )

            return deleted_count

        except Exception as e:
            logger.error(
                f"Failed to cleanup audit records for {entity_type}: {e}",
                extra={
                    "entity_type": entity_type,
                    "error": str(e)
                }
            )
            return 0

    async def get_audit_stats(
        self,
        entity_type: str
    ) -> Dict[str, Any]:
        """
        Get statistics about audit records.

        Args:
            entity_type: Type[Any]of entity audit table

        Returns:
            Dictionary with audit statistics
        """
        try:
            table_name = f"{entity_type}_audit_logs"

            query = text(f"""
                SELECT
                    COUNT(*) as total_records,
                    MIN(timestamp) as oldest_record,
                    MAX(timestamp) as newest_record,
                    COUNT(DISTINCT entity_id) as unique_entities,
                    COUNT(DISTINCT performed_by) as unique_users
                FROM {table_name}
            """)

            result = await self.session.execute(query)
            row = result.fetchone()

            if row:
                return {
                    "entity_type": entity_type,
                    "total_records": row.total_records,
                    "oldest_record": row.oldest_record.isoformat() if row.oldest_record else None,
                    "newest_record": row.newest_record.isoformat() if row.newest_record else None,
                    "unique_entities": row.unique_entities,
                    "unique_users": row.unique_users
                }

            return {
                "entity_type": entity_type,
                "total_records": 0,
                "oldest_record": None,
                "newest_record": None,
                "unique_entities": 0,
                "unique_users": 0
            }

        except Exception as e:
            logger.error(
                f"Failed to get audit stats for {entity_type}: {e}",
                extra={
                    "entity_type": entity_type,
                    "error": str(e)
                }
            )
            return {
                "entity_type": entity_type,
                "error": str(e)
            }

    # ============= Clean Architecture Methods =============

    async def cleanup_old_audits_clean(
        self,
        data: Dict[str, Any]
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Clean up old audit records (clean architecture method).

        Args:
            data: Request data containing entity_type and days_to_keep

        Returns:
            ServiceResult with number of records deleted
        """
        try:
            entity_type = data.get("entity_type")
            days_to_keep = data.get("days_to_keep", 90)

            if not entity_type:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="Entity type is required",
                    errors=["Missing entity_type"]
                )

            # Validate days_to_keep
            try:
                days_to_keep = int(days_to_keep)
                if days_to_keep < 1:
                    raise ValueError("Days to keep must be positive")
            except (ValueError, TypeError) as e:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="Invalid days_to_keep value",
                    errors=[str(e)]
                )

            deleted_count = await self.cleanup_old_audits(
                entity_type=entity_type,
                days_to_keep=days_to_keep
            )

            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message=f"Successfully cleaned up {deleted_count} old audit records",
                data={
                    "entity_type": entity_type,
                    "days_to_keep": days_to_keep,
                    "deleted_count": deleted_count
                }
            )

        except Exception as e:
            logger.error(f"Unexpected error in cleanup_old_audits_clean: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.SERVER_ERROR,
                message="Failed to cleanup audit records",
                errors=["Internal server error"]
            )

    async def get_audit_stats_clean(
        self,
        data: Dict[str, Any]
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get statistics about audit records (clean architecture method).

        Args:
            data: Request data containing entity_type

        Returns:
            ServiceResult with audit statistics
        """
        try:
            entity_type = data.get("entity_type")

            if not entity_type:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="Entity type is required",
                    errors=["Missing entity_type"]
                )

            stats = await self.get_audit_stats(entity_type)

            # Check if there was an error in the stats
            if "error" in stats:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.SERVER_ERROR,
                    message=f"Failed to get audit stats: {stats['error']}",
                    errors=[stats['error']]
                )

            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message="Audit statistics retrieved successfully",
                data=stats
            )

        except Exception as e:
            logger.error(f"Unexpected error in get_audit_stats_clean: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.SERVER_ERROR,
                message="Failed to retrieve audit statistics",
                errors=["Internal server error"]
            )
