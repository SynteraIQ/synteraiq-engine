"""
Audit MVP contracts - Phase 1 only.
Simple audit logging.
"""

from __future__ import annotations
from typing import Optional, Dict, Any
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, Field

from ..base import BaseRequest, BaseResponse, PaginationRequest, PaginatedResponse


class AuditLogEntry(BaseModel):
    """Simple audit log entry."""
    id: UUID
    action: str  # CREATE, UPDATE, DELETE, LOGIN, LOGOUT, etc.
    entity_type: str  # User, Workspace, Account, etc.
    entity_id: UUID
    actor_id: UUID
    created_at: datetime
    
    # Optional details
    ip_address: Optional[str] = None
    details: Optional[Dict[str, Any]] = None


class ListAuditLogsRequest(PaginationRequest):
    """List audit logs with basic filtering."""
    entity_type: Optional[str] = None
    entity_id: Optional[UUID] = None
    actor_id: Optional[UUID] = None
    action: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None


class ListAuditLogsResponse(PaginatedResponse[AuditLogEntry]):
    """Paginated audit logs."""
    pass


class CreateAuditLogRequest(BaseRequest):
    """Create audit log entry (usually automatic)."""
    action: str
    entity_type: str
    entity_id: UUID
    details: Optional[Dict[str, Any]] = None


class CreateAuditLogResponse(BaseResponse):
    """Audit log created."""
    audit_log: AuditLogEntry