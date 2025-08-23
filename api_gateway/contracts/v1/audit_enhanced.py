"""
Enhanced audit and monitoring contracts.

Provides contracts for:
- Audit log management
- System monitoring and metrics
- Health checks and diagnostics
- Alerting and notifications
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, Field, field_validator

from .base import BaseRequest, BaseResponse, PaginationRequest, PaginatedResponse
from .enums import AuditSeverity, AuditAction, AlertPriority, MetricType


# ========== Audit Log Models ==========

class AuditLogBase(BaseModel):
    """Base audit log fields."""
    action: AuditAction = Field(..., description="Action performed")
    entity_type: str = Field(..., max_length=100, description="Type of entity affected")
    entity_id: UUID = Field(..., description="ID of entity affected")
    
    # Actor
    actor_id: Optional[UUID] = Field(None, description="User who performed action")
    actor_type: Literal["user", "system", "api", "scheduled"] = "user"
    actor_ip: Optional[str] = Field(None, description="Actor's IP address")
    actor_user_agent: Optional[str] = Field(None, description="Actor's user agent")
    
    # Context
    account_id: UUID
    workspace_id: Optional[UUID] = None
    session_id: Optional[str] = Field(None, description="Session identifier")
    request_id: Optional[str] = Field(None, description="Request correlation ID")
    
    # Details
    severity: AuditSeverity = AuditSeverity.INFO
    reason: Optional[str] = Field(None, max_length=500, description="Reason for action")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional context")
    
    # Changes
    old_values: Optional[Dict[str, Any]] = Field(None, description="Previous state")
    new_values: Optional[Dict[str, Any]] = Field(None, description="New state")
    changed_fields: List[str] = Field(default_factory=list, description="Fields that changed")


class AuditLogRead(AuditLogBase):
    """Audit log response model."""
    id: UUID
    created_at: datetime
    
    # Expanded info
    actor_email: Optional[str] = None
    actor_name: Optional[str] = None
    entity_name: Optional[str] = None
    workspace_name: Optional[str] = None
    
    # Flags
    is_sensitive: bool = Field(False, description="Contains sensitive information")
    requires_review: bool = Field(False, description="Flagged for review")
    reviewed_at: Optional[datetime] = None
    reviewed_by: Optional[UUID] = None


class AuditLogCreate(AuditLogBase):
    """Create audit log entry."""
    alert: bool = Field(False, description="Trigger alert for this event")
    tags: List[str] = Field(default_factory=list, max_items=10, description="Tags for categorization")


# ========== Audit Operations ==========

class CreateAuditLogRequest(AuditLogCreate):
    """Create audit log request."""
    pass


class CreateAuditLogResponse(BaseResponse):
    """Audit log creation response."""
    audit_log: AuditLogRead
    alert_triggered: bool = False


class ListAuditLogsRequest(PaginationRequest):
    """List audit logs request."""
    # Filters
    account_id: Optional[UUID] = None
    workspace_id: Optional[UUID] = None
    actor_id: Optional[UUID] = None
    entity_type: Optional[str] = None
    entity_id: Optional[UUID] = None
    action: Optional[AuditAction] = None
    severity: Optional[AuditSeverity] = None
    
    # Time range
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    
    # Search
    search: Optional[str] = Field(None, description="Search in reason and metadata")
    session_id: Optional[str] = None
    request_id: Optional[str] = None
    
    # Options
    include_sensitive: bool = Field(False, description="Include sensitive logs")
    include_system: bool = Field(True, description="Include system-generated logs")


class ListAuditLogsResponse(PaginatedResponse[AuditLogRead]):
    """Paginated audit log list."""
    summary: Dict[str, Any] = Field(default_factory=dict, description="Summary statistics")
    severity_distribution: Dict[str, int] = Field(default_factory=dict)
    action_distribution: Dict[str, int] = Field(default_factory=dict)


class ExportAuditLogsRequest(BaseRequest):
    """Export audit logs request."""
    format: Literal["csv", "json", "pdf"] = "csv"
    filters: Dict[str, Any] = Field(default_factory=dict, description="Same as list filters")
    start_date: datetime
    end_date: datetime
    include_sensitive: bool = False
    compress: bool = Field(True, description="Compress the export file")


class ExportAuditLogsResponse(BaseResponse):
    """Export response."""
    export_id: UUID
    status: Literal["pending", "processing", "completed", "failed"]
    download_url: Optional[str] = None
    expires_at: Optional[datetime] = None
    file_size_bytes: Optional[int] = None
    record_count: Optional[int] = None


# ========== Monitoring & Metrics ==========

class MetricPoint(BaseModel):
    """Single metric data point."""
    timestamp: datetime
    value: float
    tags: Dict[str, str] = Field(default_factory=dict)


class MetricSeries(BaseModel):
    """Time series metric data."""
    name: str
    type: MetricType
    unit: Optional[str] = None
    points: List[MetricPoint]
    aggregation: Optional[Literal["sum", "avg", "min", "max", "count"]] = None
    
    # Statistics
    current_value: float
    min_value: float
    max_value: float
    avg_value: float
    sum_value: float
    count: int


class GetMetricsRequest(BaseRequest):
    """Get system metrics."""
    metrics: List[str] = Field(..., min_items=1, description="Metric names to retrieve")
    start_time: datetime
    end_time: datetime
    granularity: Literal["minute", "hour", "day", "week", "month"] = "hour"
    aggregation: Literal["sum", "avg", "min", "max", "count"] = "avg"
    
    # Filters
    account_id: Optional[UUID] = None
    workspace_id: Optional[UUID] = None
    user_id: Optional[UUID] = None
    tags: Dict[str, str] = Field(default_factory=dict)


class GetMetricsResponse(BaseResponse):
    """Metrics response."""
    series: List[MetricSeries]
    period_start: datetime
    period_end: datetime
    granularity: str
    total_points: int


class RecordMetricRequest(BaseRequest):
    """Record custom metric."""
    name: str = Field(..., max_length=100, pattern="^[a-z][a-z0-9_]*[a-z0-9]$")
    value: float
    type: MetricType = MetricType.GAUGE
    unit: Optional[str] = Field(None, max_length=20)
    tags: Dict[str, str] = Field(default_factory=dict, description="Metric tags")
    timestamp: Optional[datetime] = Field(None, description="Defaults to now")


class RecordMetricResponse(BaseResponse):
    """Metric recording response."""
    recorded: bool
    metric_id: UUID


# ========== Health Checks ==========

class ComponentHealth(BaseModel):
    """Health status of a system component."""
    name: str
    status: Literal["healthy", "degraded", "unhealthy", "unknown"]
    response_time_ms: Optional[int] = None
    last_check: datetime
    consecutive_failures: int = 0
    
    # Details
    version: Optional[str] = None
    message: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    
    # Thresholds
    healthy_threshold_ms: int = 1000
    degraded_threshold_ms: int = 3000


class SystemHealth(BaseModel):
    """Overall system health."""
    status: Literal["healthy", "degraded", "unhealthy", "maintenance"]
    timestamp: datetime
    uptime_seconds: int
    version: str
    environment: str
    
    # Components
    components: List[ComponentHealth]
    healthy_components: int
    degraded_components: int
    unhealthy_components: int
    
    # Metrics
    cpu_usage_percent: Optional[float] = None
    memory_usage_percent: Optional[float] = None
    disk_usage_percent: Optional[float] = None
    active_connections: Optional[int] = None
    request_rate_per_second: Optional[float] = None
    error_rate_percent: Optional[float] = None


class GetHealthRequest(BaseRequest):
    """Get health status."""
    include_components: bool = Field(True, description="Include component details")
    include_metrics: bool = Field(True, description="Include system metrics")
    check_dependencies: bool = Field(False, description="Check external dependencies")


class GetHealthResponse(BaseResponse):
    """Health check response."""
    health: SystemHealth
    issues: List[str] = Field(default_factory=list, description="Current issues")
    warnings: List[str] = Field(default_factory=list, description="Potential problems")


# ========== Alerts & Notifications ==========

class Alert(BaseModel):
    """System alert."""
    id: UUID
    title: str
    description: str
    priority: AlertPriority
    category: str
    
    # Source
    source: str = Field(..., description="Component that raised alert")
    source_id: Optional[UUID] = None
    
    # Timing
    triggered_at: datetime
    resolved_at: Optional[datetime] = None
    acknowledged_at: Optional[datetime] = None
    ttl_minutes: Optional[int] = Field(None, description="Auto-dismiss after N minutes")
    
    # Assignment
    assigned_to: Optional[UUID] = None
    acknowledged_by: Optional[UUID] = None
    resolved_by: Optional[UUID] = None
    
    # Context
    account_id: Optional[UUID] = None
    workspace_id: Optional[UUID] = None
    affected_users: List[UUID] = Field(default_factory=list)
    
    # Actions
    action_required: bool = False
    action_url: Optional[str] = None
    runbook_url: Optional[str] = None
    
    # Metadata
    metadata: Dict[str, Any] = Field(default_factory=dict)
    tags: List[str] = Field(default_factory=list)


class CreateAlertRequest(BaseRequest):
    """Create alert request."""
    title: str = Field(..., min_length=1, max_length=255)
    description: str = Field(..., min_length=1, max_length=2000)
    priority: AlertPriority
    category: str = Field(..., max_length=50)
    
    # Source
    source: str = Field(..., max_length=100)
    source_id: Optional[UUID] = None
    
    # Context
    account_id: Optional[UUID] = None
    workspace_id: Optional[UUID] = None
    affected_users: List[UUID] = Field(default_factory=list)
    
    # Options
    auto_resolve_minutes: Optional[int] = Field(None, description="Auto-resolve after N minutes")
    notify_admins: bool = Field(True, description="Notify system admins")
    notify_users: bool = Field(False, description="Notify affected users")
    
    # Metadata
    metadata: Dict[str, Any] = Field(default_factory=dict)
    tags: List[str] = Field(default_factory=list, max_items=10)


class CreateAlertResponse(BaseResponse):
    """Alert creation response."""
    alert: Alert
    notifications_sent: int = 0


class ListAlertsRequest(PaginationRequest):
    """List alerts request."""
    status: Optional[Literal["active", "acknowledged", "resolved"]] = None
    priority: Optional[AlertPriority] = None
    category: Optional[str] = None
    source: Optional[str] = None
    
    # Assignment
    assigned_to: Optional[UUID] = None
    unassigned_only: bool = False
    
    # Time range
    triggered_after: Optional[datetime] = None
    triggered_before: Optional[datetime] = None
    
    # Context
    account_id: Optional[UUID] = None
    workspace_id: Optional[UUID] = None


class ListAlertsResponse(PaginatedResponse[Alert]):
    """Paginated alert list."""
    active_count: int
    acknowledged_count: int
    resolved_count: int
    priority_distribution: Dict[str, int] = Field(default_factory=dict)


class AcknowledgeAlertRequest(BaseRequest):
    """Acknowledge alert request."""
    alert_id: UUID
    notes: Optional[str] = Field(None, max_length=500)


class AcknowledgeAlertResponse(BaseResponse):
    """Acknowledge response."""
    acknowledged: bool
    alert: Alert


class ResolveAlertRequest(BaseRequest):
    """Resolve alert request."""
    alert_id: UUID
    resolution: str = Field(..., min_length=10, max_length=1000, description="Resolution description")
    root_cause: Optional[str] = Field(None, max_length=1000)
    preventive_measures: Optional[str] = Field(None, max_length=1000)


class ResolveAlertResponse(BaseResponse):
    """Resolve response."""
    resolved: bool
    alert: Alert
    duration_minutes: int


# ========== Diagnostics ==========

class DiagnosticCheck(BaseModel):
    """Diagnostic check result."""
    name: str
    category: str
    status: Literal["pass", "warn", "fail", "skip"]
    message: str
    details: Dict[str, Any] = Field(default_factory=dict)
    duration_ms: int
    timestamp: datetime


class RunDiagnosticsRequest(BaseRequest):
    """Run diagnostics request."""
    categories: List[str] = Field(default_factory=list, description="Categories to check (empty = all)")
    quick_check: bool = Field(False, description="Skip time-consuming checks")
    include_sensitive: bool = Field(False, description="Include sensitive information")


class RunDiagnosticsResponse(BaseResponse):
    """Diagnostics response."""
    checks: List[DiagnosticCheck]
    total_checks: int
    passed: int
    warnings: int
    failures: int
    skipped: int
    duration_ms: int
    report_id: UUID
    report_url: Optional[str] = None


# ========== Activity Tracking ==========

class ActivitySummary(BaseModel):
    """Activity summary statistics."""
    period_start: datetime
    period_end: datetime
    
    # Counts
    total_requests: int
    unique_users: int
    unique_sessions: int
    
    # By type
    api_calls: int
    web_requests: int
    background_jobs: int
    
    # Performance
    avg_response_time_ms: float
    p95_response_time_ms: float
    p99_response_time_ms: float
    
    # Errors
    error_count: int
    error_rate: float
    
    # Top items
    top_users: List[Dict[str, Any]] = Field(default_factory=list)
    top_endpoints: List[Dict[str, Any]] = Field(default_factory=list)
    top_errors: List[Dict[str, Any]] = Field(default_factory=list)


class GetActivitySummaryRequest(BaseRequest):
    """Get activity summary."""
    start_date: datetime
    end_date: datetime
    granularity: Literal["hour", "day", "week", "month"] = "day"
    
    # Filters
    account_id: Optional[UUID] = None
    workspace_id: Optional[UUID] = None
    user_id: Optional[UUID] = None
    
    # Options
    include_top_items: bool = True
    top_items_limit: int = Field(10, ge=1, le=100)


class GetActivitySummaryResponse(BaseResponse):
    """Activity summary response."""
    summary: ActivitySummary
    time_series: List[ActivitySummary] = Field(default_factory=list)
    comparisons: Dict[str, float] = Field(default_factory=dict, description="Period-over-period changes")