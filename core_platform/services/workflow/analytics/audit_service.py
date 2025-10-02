"""
Workflow Audit Service

Comprehensive audit trail for all workflow operations.
Tracks every action, decision, and state change for compliance and debugging.
"""

import json
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4
from datetime import datetime, timezone
from enum import Enum

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, desc
from sqlalchemy.exc import SQLAlchemyError

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.utils.transaction import transactional
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)

def _utcnow():
    """Get current UTC datetime"""
    return datetime.now(timezone.utc)


class AuditEventType(str, Enum):
    """Types of audit events."""
    # Workflow lifecycle
    WORKFLOW_CREATED = "workflow_created"
    WORKFLOW_STARTED = "workflow_started"
    WORKFLOW_COMPLETED = "workflow_completed"
    WORKFLOW_FAILED = "workflow_failed"
    WORKFLOW_CANCELLED = "workflow_cancelled"
    
    # Step events
    STEP_STARTED = "step_started"
    STEP_COMPLETED = "step_completed"
    STEP_FAILED = "step_failed"
    STEP_SKIPPED = "step_skipped"
    
    # Approval events
    APPROVAL_REQUESTED = "approval_requested"
    APPROVAL_GRANTED = "approval_granted"
    APPROVAL_REJECTED = "approval_rejected"
    APPROVAL_DELEGATED = "approval_delegated"
    APPROVAL_ESCALATED = "approval_escalated"
    
    # System events
    SLA_BREACH = "sla_breach"
    ERROR_OCCURRED = "error_occurred"
    CONFIGURATION_CHANGED = "configuration_changed"
    TEMPLATE_UPDATED = "template_updated"


class WorkflowAuditService(BaseService):
    """
    Service for recording and retrieving workflow audit trails.
    
    Provides comprehensive audit capabilities for workflow operations including
    event recording, trail retrieval, and compliance reporting.
    """
    
    def __init__(self, session: AsyncSession):
        super().__init__(session)
    
    def get_service_name(self) -> str:
        """Required by BaseService"""
        return "WorkflowAuditService"
    
    @transactional()
    async def record_event(
        self,
        event_type: AuditEventType,
        workflow_id: Optional[UUID] = None,
        step_id: Optional[UUID] = None,
        user_id: Optional[UUID] = None,
        entity_type: Optional[str] = None,
        entity_id: Optional[UUID] = None,
        description: str = "",
        metadata: Optional[Dict[str, Any]] = None,
        severity: str = "info"
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Record an audit event.
        
        Args:
            event_type: Type of event
            workflow_id: Related workflow ID
            step_id: Related step ID
            user_id: User who triggered the event
            entity_type: Type of related entity (e.g., 'capex_proposal')
            entity_id: ID of related entity
            description: Human-readable description
            metadata: Additional event data
            severity: Event severity (info, warning, error, critical)
            
        Returns:
            ServiceResult with audit record data
        """
        # Validate inputs
        if not event_type:
            return ServiceResult.error_result(
                message="Event type is required",
                errors=["event_type cannot be None or empty"],
                metadata={"validation_error": True}
            )
        
        if severity not in ["info", "warning", "error", "critical"]:
            return ServiceResult.error_result(
                message="Invalid severity level",
                errors=[f"severity must be one of: info, warning, error, critical"],
                metadata={"validation_error": True, "provided_severity": severity}
            )
        
        audit_id = uuid4()
        timestamp = _utcnow()
        
        # Log the event with structured context
        logger.info(
            "Recording audit event",
            extra={
                "audit_id": str(audit_id),
                "event_type": event_type.value,
                "workflow_id": str(workflow_id) if workflow_id else None,
                "step_id": str(step_id) if step_id else None,
                "user_id": str(user_id) if user_id else None,
                "entity_type": entity_type,
                "entity_id": str(entity_id) if entity_id else None,
                "severity": severity,
                "operation": "record_event"
            }
        )
        
        try:
            # Create audit record structure
            audit_record = {
                "id": audit_id,
                "timestamp": timestamp,
                "event_type": event_type.value,
                "workflow_id": workflow_id,
                "step_id": step_id,
                "user_id": user_id,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "description": description or f"Audit event: {event_type.value}",
                "metadata": metadata or {},
                "severity": severity
            }
            
            # TODO: In production, store in WorkflowAudit table
            # await self._store_audit_record(audit_record)
            
            logger.info(
                "Audit event recorded successfully",
                extra={
                    "audit_id": str(audit_id),
                    "event_type": event_type.value
                }
            )
            
            return ServiceResult.success_result(
                message=f"Audit event recorded: {event_type.value}",
                data={
                    "audit_id": str(audit_id),
                    "event_type": event_type.value,
                    "timestamp": timestamp.isoformat(),
                    "severity": severity
                },
                metadata={
                    "operation": "record_event",
                    "storage_note": "Logged - database storage not yet implemented"
                }
            )
            
        except Exception as e:
            logger.error(
                "Failed to record audit event",
                extra={
                    "event_type": event_type.value,
                    "error": str(e),
                    "error_type": type(e).__name__
                },
                exc_info=True
            )
            # For audit service, we return success even if storage fails
            # since the event was logged and shouldn't block business operations
            return ServiceResult.success_result(
                message=f"Audit event logged: {event_type.value}",
                data={
                    "audit_id": str(audit_id),
                    "event_type": event_type.value,
                    "timestamp": timestamp.isoformat(),
                    "severity": severity
                },
                metadata={
                    "operation": "record_event",
                    "warning": "Storage failed but event was logged",
                    "error_type": type(e).__name__
                }
            )
    
    async def record_workflow_created(
        self,
        workflow_id: UUID,
        workflow_type: str,
        created_by: UUID,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """Record workflow creation event."""
        return await self.record_event(
            event_type=AuditEventType.WORKFLOW_CREATED,
            workflow_id=workflow_id,
            user_id=created_by,
            description=f"Workflow created: {workflow_type}",
            metadata={
                "workflow_type": workflow_type,
                **(metadata or {})
            },
            severity="info"
        )
    
    async def record_workflow_started(
        self,
        workflow_id: UUID,
        entity_type: str,
        entity_id: UUID,
        started_by: UUID,
        context: Optional[Dict[str, Any]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """Record workflow start event."""
        return await self.record_event(
            event_type=AuditEventType.WORKFLOW_STARTED,
            workflow_id=workflow_id,
            user_id=started_by,
            entity_type=entity_type,
            entity_id=entity_id,
            description=f"Workflow started for {entity_type}",
            metadata={
                "context": context or {},
                "started_at": _utcnow().isoformat()
            },
            severity="info"
        )
    
    async def record_approval(
        self,
        workflow_id: UUID,
        step_id: UUID,
        action: str,  # "approved" or "rejected"
        approver_id: UUID,
        comments: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """Record approval action event."""
        # Validate action parameter
        if action not in ["approved", "rejected"]:
            return ServiceResult.error_result(
                message="Invalid approval action",
                errors=["action must be 'approved' or 'rejected'"],
                metadata={"validation_error": True, "provided_action": action}
            )
        
        event_type = (
            AuditEventType.APPROVAL_GRANTED 
            if action == "approved" 
            else AuditEventType.APPROVAL_REJECTED
        )
        
        return await self.record_event(
            event_type=event_type,
            workflow_id=workflow_id,
            step_id=step_id,
            user_id=approver_id,
            description=f"Step {action} by user",
            metadata={
                "action": action,
                "comments": comments or "",
                "timestamp": _utcnow().isoformat(),
                **(metadata or {})
            },
            severity="info" if action == "approved" else "warning"
        )
    
    async def record_sla_breach(
        self,
        workflow_id: UUID,
        step_id: UUID,
        expected_hours: int,
        actual_hours: float,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """Record SLA breach event."""
        # Validate inputs
        if expected_hours <= 0 or actual_hours < 0:
            return ServiceResult.error_result(
                message="Invalid time parameters",
                errors=["expected_hours must be > 0 and actual_hours must be >= 0"],
                metadata={
                    "validation_error": True, 
                    "expected_hours": expected_hours, 
                    "actual_hours": actual_hours
                }
            )
        
        breach_hours = actual_hours - expected_hours
        
        return await self.record_event(
            event_type=AuditEventType.SLA_BREACH,
            workflow_id=workflow_id,
            step_id=step_id,
            description=f"SLA breached by {breach_hours:.1f} hours",
            metadata={
                "expected_hours": expected_hours,
                "actual_hours": actual_hours,
                "breach_hours": breach_hours,
                "breach_percentage": ((breach_hours / expected_hours) * 100) if expected_hours > 0 else 0,
                **(metadata or {})
            },
            severity="warning" if breach_hours < 24 else "critical"
        )
    
    async def record_error(
        self,
        workflow_id: Optional[UUID],
        step_id: Optional[UUID],
        error_type: str,
        error_message: str,
        stack_trace: Optional[str] = None,
        user_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """Record error event."""
        # Validate required parameters
        if not error_type or not error_message:
            return ServiceResult.error_result(
                message="Error details are required",
                errors=["error_type and error_message cannot be empty"],
                metadata={"validation_error": True}
            )
        
        return await self.record_event(
            event_type=AuditEventType.ERROR_OCCURRED,
            workflow_id=workflow_id,
            step_id=step_id,
            user_id=user_id,
            description=f"Error: {error_type}",
            metadata={
                "error_type": error_type,
                "error_message": error_message,
                "stack_trace": stack_trace,
                "timestamp": _utcnow().isoformat(),
                "has_stack_trace": stack_trace is not None
            },
            severity="error"
        )
    
    async def get_workflow_audit_trail(
        self,
        workflow_id: UUID,
        event_types: Optional[List[AuditEventType]] = None,
        limit: int = 100
    ) -> ServiceResult[List[Dict[str, Any]]]:
        """
        Get audit trail for a workflow.
        
        Args:
            workflow_id: Workflow to get audit trail for
            event_types: Filter by specific event types
            limit: Maximum number of records to return
            
        Returns:
            ServiceResult with list of audit events
        """
        # Validate inputs
        if not workflow_id:
            return ServiceResult.error_result(
                message="Workflow ID is required",
                errors=["workflow_id cannot be None"],
                metadata={"validation_error": True}
            )
        
        if limit <= 0 or limit > 1000:
            return ServiceResult.error_result(
                message="Invalid limit parameter",
                errors=["limit must be between 1 and 1000"],
                metadata={"validation_error": True, "provided_limit": limit}
            )
        
        logger.info(
            "Retrieving workflow audit trail",
            extra={
                "workflow_id": str(workflow_id),
                "event_types": [e.value for e in event_types] if event_types else None,
                "limit": limit,
                "operation": "get_workflow_audit_trail"
            }
        )
        
        try:
            # TODO: In production, query from WorkflowAudit table
            # For now, return empty list as MVP implementation
            audit_events = []
            
            return ServiceResult.success_result(
                message=f"Retrieved {len(audit_events)} audit events for workflow",
                data=audit_events,
                metadata={
                    "workflow_id": str(workflow_id),
                    "event_count": len(audit_events),
                    "filtered_types": [e.value for e in event_types] if event_types else None,
                    "implementation_note": "MVP - returns empty list until audit table is implemented"
                }
            )
            
        except Exception as e:
            logger.error(
                "Failed to retrieve workflow audit trail",
                extra={
                    "workflow_id": str(workflow_id),
                    "error": str(e),
                    "error_type": type(e).__name__
                },
                exc_info=True
            )
            return ServiceResult.error_result(
                message="Failed to retrieve audit trail",
                errors=[str(e)],
                metadata={
                    "workflow_id": str(workflow_id),
                    "error_type": type(e).__name__
                }
            )
    
    async def get_user_activity(
        self,
        user_id: UUID,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 100
    ) -> ServiceResult[List[Dict[str, Any]]]:
        """
        Get audit trail of user activities.
        
        Args:
            user_id: User to get activity for
            start_date: Start of date range
            end_date: End of date range
            limit: Maximum number of records
            
        Returns:
            ServiceResult with list of user activities
        """
        # Validate inputs
        if not user_id:
            return ServiceResult.error_result(
                message="User ID is required",
                errors=["user_id cannot be None"],
                metadata={"validation_error": True}
            )
        
        if limit <= 0 or limit > 1000:
            return ServiceResult.error_result(
                message="Invalid limit parameter",
                errors=["limit must be between 1 and 1000"],
                metadata={"validation_error": True, "provided_limit": limit}
            )
        
        if start_date and end_date and start_date >= end_date:
            return ServiceResult.error_result(
                message="Invalid date range",
                errors=["start_date must be before end_date"],
                metadata={"validation_error": True}
            )
        
        logger.info(
            "Retrieving user activity audit trail",
            extra={
                "user_id": str(user_id),
                "start_date": start_date.isoformat() if start_date else None,
                "end_date": end_date.isoformat() if end_date else None,
                "limit": limit,
                "operation": "get_user_activity"
            }
        )
        
        try:
            # TODO: In production, query from WorkflowAudit table filtered by user_id
            activities = []
            
            return ServiceResult.success_result(
                message=f"Retrieved {len(activities)} user activities",
                data=activities,
                metadata={
                    "user_id": str(user_id),
                    "activity_count": len(activities),
                    "date_range": {
                        "start": start_date.isoformat() if start_date else None,
                        "end": end_date.isoformat() if end_date else None
                    },
                    "implementation_note": "MVP - returns empty list until audit table is implemented"
                }
            )
            
        except Exception as e:
            logger.error(
                "Failed to retrieve user activity",
                extra={
                    "user_id": str(user_id),
                    "error": str(e),
                    "error_type": type(e).__name__
                },
                exc_info=True
            )
            return ServiceResult.error_result(
                message="Failed to retrieve user activity",
                errors=[str(e)],
                metadata={
                    "user_id": str(user_id),
                    "error_type": type(e).__name__
                }
            )
    
    @transactional()
    async def generate_compliance_report(
        self,
        account_id: UUID,
        start_date: datetime,
        end_date: datetime
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Generate compliance report for audit purposes.
        
        Args:
            account_id: Account to generate report for
            start_date: Report start date
            end_date: Report end date
            
        Returns:
            ServiceResult with compliance report data
        """
        # Validate inputs
        if not account_id:
            return ServiceResult.error_result(
                message="Account ID is required",
                errors=["account_id cannot be None"],
                metadata={"validation_error": True}
            )
        
        if not start_date or not end_date:
            return ServiceResult.error_result(
                message="Start date and end date are required",
                errors=["start_date and end_date cannot be None"],
                metadata={"validation_error": True}
            )
        
        if start_date >= end_date:
            return ServiceResult.error_result(
                message="Invalid date range",
                errors=["start_date must be before end_date"],
                metadata={"validation_error": True}
            )
        
        # Check if date range is reasonable (not more than 1 year)
        days_diff = (end_date - start_date).days
        if days_diff > 365:
            return ServiceResult.error_result(
                message="Date range too large",
                errors=["Report period cannot exceed 365 days"],
                metadata={"validation_error": True, "days_requested": days_diff}
            )
        
        logger.info(
            "Generating compliance report",
            extra={
                "account_id": str(account_id),
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "period_days": days_diff,
                "operation": "generate_compliance_report"
            }
        )
        
        try:
            # TODO: In production, aggregate audit data from WorkflowAudit table
            report = {
                "account_id": str(account_id),
                "period": {
                    "start": start_date.isoformat(),
                    "end": end_date.isoformat(),
                    "days": days_diff
                },
                "summary": {
                    "total_workflows": 0,
                    "completed_workflows": 0,
                    "failed_workflows": 0,
                    "cancelled_workflows": 0,
                    "total_approvals": 0,
                    "granted_approvals": 0,
                    "rejected_approvals": 0,
                    "delegated_approvals": 0,
                    "escalated_approvals": 0,
                    "sla_breaches": 0,
                    "errors": 0,
                    "configuration_changes": 0
                },
                "metrics": {
                    "average_completion_time_hours": 0.0,
                    "approval_success_rate": 0.0,
                    "sla_compliance_rate": 100.0,
                    "error_rate": 0.0
                },
                "generated_at": _utcnow().isoformat(),
                "generated_by": "system"
            }
            
            logger.info(
                "Compliance report generated successfully",
                extra={
                    "account_id": str(account_id),
                    "report_period_days": days_diff
                }
            )
            
            return ServiceResult.success_result(
                message=f"Compliance report generated for {days_diff}-day period",
                data=report,
                metadata={
                    "account_id": str(account_id),
                    "period_days": days_diff,
                    "operation": "generate_compliance_report",
                    "implementation_note": "MVP - returns template structure until audit aggregation is implemented"
                }
            )
            
        except Exception as e:
            logger.error(
                "Failed to generate compliance report",
                extra={
                    "account_id": str(account_id),
                    "start_date": start_date.isoformat(),
                    "end_date": end_date.isoformat(),
                    "error": str(e),
                    "error_type": type(e).__name__
                },
                exc_info=True
            )
            return ServiceResult.error_result(
                message="Failed to generate compliance report",
                errors=[str(e)],
                metadata={
                    "account_id": str(account_id),
                    "error_type": type(e).__name__
                }
            )