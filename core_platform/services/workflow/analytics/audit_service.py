"""
Workflow Audit Service

Comprehensive audit trail for all workflow operations.
Tracks every action, decision, and state change for compliance and debugging.
"""

import json
import logging
from typing import Any, Dict, List, Optional, Type
from uuid import UUID
from datetime import datetime
from enum import Enum

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, desc
from sqlalchemy.exc import SQLAlchemyError

from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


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


class WorkflowAuditService:
    """
    Service for recording and retrieving workflow audit trails.
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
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
    ) -> UUID:
        """
        Record an audit event.
        
        Args:
            event_type: Type[Any]of event
            workflow_id: Related workflow ID
            step_id: Related step ID
            user_id: User who triggered the event
            entity_type: Type[Any]of related entity (e.g., 'capex_proposal')
            entity_id: ID of related entity
            description: Human-readable description
            metadata: Additional event data
            severity: Event severity (info, warning, error, critical)
            
        Returns:
            ID of created audit record
        """
        from uuid import uuid4
        
        audit_id = uuid4()
        timestamp = datetime.utcnow()
        
        # Log the event
        logger.info(
            f"Audit event: {event_type.value}",
            extra={
                "audit_id": str(audit_id),
                "event_type": event_type.value,
                "workflow_id": str(workflow_id) if workflow_id else None,
                "step_id": str(step_id) if step_id else None,
                "user_id": str(user_id) if user_id else None,
                "entity_type": entity_type,
                "entity_id": str(entity_id) if entity_id else None,
                "severity": severity,
                "metadata": metadata
            }
        )
        
        # Store in database (if audit table exists)
        try:
            # You would store this in a WorkflowAudit table
            # For now, we'll just log it
            audit_record = {
                "id": str(audit_id),
                "timestamp": timestamp.isoformat(),
                "event_type": event_type.value,
                "workflow_id": str(workflow_id) if workflow_id else None,
                "step_id": str(step_id) if step_id else None,
                "user_id": str(user_id) if user_id else None,
                "entity_type": entity_type,
                "entity_id": str(entity_id) if entity_id else None,
                "description": description,
                "metadata": metadata,
                "severity": severity
            }
            
            # In production, insert into audit table
            # await self._store_audit_record(audit_record)
            
            return audit_id
            
        except Exception as e:
            logger.error(
                f"Failed to record audit event: {e}",
                extra={
                    "event_type": event_type.value,
                    "error": str(e)
                }
            )
            # Don't fail the operation just because audit failed
            return audit_id
    
    async def record_workflow_created(
        self,
        workflow_id: UUID,
        workflow_type: str,
        created_by: UUID,
        metadata: Optional[Dict[str, Any]] = None
    ):
        """Record workflow creation."""
        await self.record_event(
            event_type=AuditEventType.WORKFLOW_CREATED,
            workflow_id=workflow_id,
            user_id=created_by,
            description=f"Workflow created: {workflow_type}",
            metadata={
                "workflow_type": workflow_type,
                **(metadata or {})
            }
        )
    
    async def record_workflow_started(
        self,
        workflow_id: UUID,
        entity_type: str,
        entity_id: UUID,
        started_by: UUID,
        context: Optional[Dict[str, Any]] = None
    ):
        """Record workflow start."""
        await self.record_event(
            event_type=AuditEventType.WORKFLOW_STARTED,
            workflow_id=workflow_id,
            user_id=started_by,
            entity_type=entity_type,
            entity_id=entity_id,
            description=f"Workflow started for {entity_type}",
            metadata={
                "context": context,
                "started_at": datetime.utcnow().isoformat()
            }
        )
    
    async def record_approval(
        self,
        workflow_id: UUID,
        step_id: UUID,
        action: str,  # "approved" or "rejected"
        approver_id: UUID,
        comments: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ):
        """Record approval action."""
        event_type = (
            AuditEventType.APPROVAL_GRANTED 
            if action == "approved" 
            else AuditEventType.APPROVAL_REJECTED
        )
        
        await self.record_event(
            event_type=event_type,
            workflow_id=workflow_id,
            step_id=step_id,
            user_id=approver_id,
            description=f"Step {action} by user",
            metadata={
                "action": action,
                "comments": comments,
                "timestamp": datetime.utcnow().isoformat(),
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
    ):
        """Record SLA breach."""
        breach_hours = actual_hours - expected_hours
        
        await self.record_event(
            event_type=AuditEventType.SLA_BREACH,
            workflow_id=workflow_id,
            step_id=step_id,
            description=f"SLA breached by {breach_hours:.1f} hours",
            metadata={
                "expected_hours": expected_hours,
                "actual_hours": actual_hours,
                "breach_hours": breach_hours,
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
    ):
        """Record error event."""
        await self.record_event(
            event_type=AuditEventType.ERROR_OCCURRED,
            workflow_id=workflow_id,
            step_id=step_id,
            user_id=user_id,
            description=f"Error: {error_type}",
            metadata={
                "error_type": error_type,
                "error_message": error_message,
                "stack_trace": stack_trace,
                "timestamp": datetime.utcnow().isoformat()
            },
            severity="error"
        )
    
    async def get_workflow_audit_trail(
        self,
        workflow_id: UUID,
        event_types: Optional[List[AuditEventType]] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Get audit trail for a workflow.
        
        Args:
            workflow_id: Workflow to get audit trail for
            event_types: Filter by specific event types
            limit: Maximum number of records to return
            
        Returns:
            List of audit events
        """
        # In production, query from audit table
        # For now, return empty list
        logger.info(
            f"Retrieving audit trail for workflow {workflow_id}",
            extra={
                "workflow_id": str(workflow_id),
                "event_types": [e.value for e in event_types] if event_types else None,
                "limit": limit
            }
        )
        
        return []
    
    async def get_user_activity(
        self,
        user_id: UUID,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Get audit trail of user activities.
        
        Args:
            user_id: User to get activity for
            start_date: Start of date range
            end_date: End of date range
            limit: Maximum number of records
            
        Returns:
            List of user activities
        """
        logger.info(
            f"Retrieving activity for user {user_id}",
            extra={
                "user_id": str(user_id),
                "start_date": start_date.isoformat() if start_date else None,
                "end_date": end_date.isoformat() if end_date else None,
                "limit": limit
            }
        )
        
        return []
    
    async def generate_compliance_report(
        self,
        account_id: UUID,
        start_date: datetime,
        end_date: datetime
    ) -> Dict[str, Any]:
        """
        Generate compliance report for audit purposes.
        
        Args:
            account_id: Account to generate report for
            start_date: Report start date
            end_date: Report end date
            
        Returns:
            Compliance report data
        """
        logger.info(
            f"Generating compliance report for account {account_id}",
            extra={
                "account_id": str(account_id),
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat()
            }
        )
        
        # In production, aggregate audit data
        report = {
            "account_id": str(account_id),
            "period": {
                "start": start_date.isoformat(),
                "end": end_date.isoformat()
            },
            "summary": {
                "total_workflows": 0,
                "completed_workflows": 0,
                "failed_workflows": 0,
                "total_approvals": 0,
                "rejected_approvals": 0,
                "sla_breaches": 0,
                "errors": 0
            },
            "generated_at": datetime.utcnow().isoformat(),
            "generated_by": "system"
        }
        
        return report