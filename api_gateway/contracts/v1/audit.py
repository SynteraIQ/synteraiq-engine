"""Audit log contracts for API v1"""

from __future__ import annotations
from uuid import UUID
from datetime import datetime
from typing import Optional, List, Dict, Any, Literal
from pydantic import BaseModel, Field, field_validator
from .base import BaseRequest, BaseResponse, PaginatedResponse

# ---------- Audit Enums ----------

AuditAction = Literal[
    # Authentication
    "auth.login", "auth.logout", "auth.failed_login", "auth.password_reset",
    "auth.mfa_enabled", "auth.mfa_disabled", "auth.token_refresh",
    
    # Account
    "account.created", "account.updated", "account.deleted", "account.suspended",
    "account.activated", "account.settings_changed",
    
    # User
    "user.created", "user.updated", "user.deleted", "user.invited",
    "user.activated", "user.suspended", "user.role_changed",
    
    # Workspace
    "workspace.created", "workspace.updated", "workspace.deleted",
    "workspace.member_added", "workspace.member_removed", "workspace.settings_changed",
    
    # Data
    "data.created", "data.read", "data.updated", "data.deleted",
    "data.exported", "data.imported", "data.shared",
    
    # Workflow
    "workflow.started", "workflow.completed", "workflow.failed", "workflow.cancelled",
    "workflow.approved", "workflow.rejected",
    
    # Finance
    "finance.proposal_created", "finance.proposal_approved", "finance.proposal_rejected",
    "finance.payment_processed", "finance.budget_exceeded",
    
    # System
    "system.config_changed", "system.backup_created", "system.maintenance_started",
    "system.error", "system.warning",
    
    # Security
    "security.permission_granted", "security.permission_revoked",
    "security.suspicious_activity", "security.breach_attempt"
]

AuditSeverity = Literal["info", "warning", "error", "critical"]

AuditCategory = Literal[
    "authentication", "authorization", "account", "user", "workspace",
    "data", "workflow", "finance", "system", "security", "compliance"
]

# ---------- Audit Models ----------

class AuditLogEntry(BaseModel):
    """Audit log entry model"""
    id: UUID
    timestamp: datetime
    
    # Action details
    action: AuditAction
    category: AuditCategory
    severity: AuditSeverity
    description: str
    
    # Actor information
    actor_id: Optional[UUID] = None  # User who performed action
    actor_email: Optional[str] = None
    actor_name: Optional[str] = None
    actor_type: Literal["user", "system", "api", "scheduled"] = "user"
    
    # Target information
    target_id: Optional[UUID] = None  # Entity affected
    target_type: Optional[str] = None  # e.g., "account", "user", "workspace"
    target_name: Optional[str] = None
    
    # Context
    account_id: Optional[UUID] = None
    workspace_id: Optional[UUID] = None
    
    # Request information
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    session_id: Optional[str] = None
    request_id: Optional[str] = None
    api_endpoint: Optional[str] = None
    http_method: Optional[str] = None
    
    # Change details
    changes: Optional[Dict[str, ChangeDetail]] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    
    # Result
    success: bool = True
    error_message: Optional[str] = None
    
    # Compliance
    requires_review: bool = False
    reviewed: bool = False
    reviewed_by: Optional[UUID] = None
    reviewed_at: Optional[datetime] = None
    review_notes: Optional[str] = None

class ChangeDetail(BaseModel):
    """Details of a field change"""
    field: str
    old_value: Optional[Any] = None
    new_value: Optional[Any] = None
    field_type: Optional[str] = None

# ---------- Query Contracts ----------

class AuditLogQueryRequest(PaginatedResponse):
    """Query audit logs with filters"""
    # Time range
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    
    # Filters
    action: Optional[AuditAction] = None
    category: Optional[AuditCategory] = None
    severity: Optional[AuditSeverity] = None
    
    # Actor filters
    actor_id: Optional[UUID] = None
    actor_email: Optional[str] = None
    actor_type: Optional[Literal["user", "system", "api", "scheduled"]] = None
    
    # Target filters
    target_id: Optional[UUID] = None
    target_type: Optional[str] = None
    
    # Context filters
    account_id: Optional[UUID] = None
    workspace_id: Optional[UUID] = None
    
    # Request filters
    ip_address: Optional[str] = None
    session_id: Optional[str] = None
    request_id: Optional[str] = None
    
    # Status filters
    success: Optional[bool] = None
    requires_review: Optional[bool] = None
    reviewed: Optional[bool] = None
    
    # Search
    search: Optional[str] = Field(None, description="Search in description and metadata")
    
    # Sorting
    sort_by: Literal["timestamp", "severity", "action"] = "timestamp"
    sort_order: Literal["asc", "desc"] = "desc"
    
    @field_validator('end_date')
    @classmethod
    def validate_date_range(cls, v: Optional[datetime], info) -> Optional[datetime]:
        """Validate end date is after start date"""
        if v and 'start_date' in info.data:
            start_date = info.data['start_date']
            if start_date and v < start_date:
                raise ValueError("End date must be after start date")
        return v

class AuditLogExportRequest(BaseRequest):
    """Export audit logs"""
    format: Literal["csv", "json", "pdf"] = "csv"
    
    # Filters (same as query)
    start_date: datetime
    end_date: datetime
    category: Optional[AuditCategory] = None
    severity: Optional[AuditSeverity] = None
    account_id: Optional[UUID] = None
    
    # Options
    include_metadata: bool = False
    include_changes: bool = True
    compress: bool = True  # Zip the output
    
    # Delivery
    email_to: Optional[str] = None  # Email the export
    webhook_url: Optional[str] = None  # POST to webhook

# ---------- Compliance & Review ----------

class AuditReviewRequest(BaseRequest):
    """Mark audit entries as reviewed"""
    entry_ids: List[UUID] = Field(..., min_items=1, max_items=100)
    review_notes: Optional[str] = Field(None, max_length=1000)
    action_taken: Optional[Literal["approved", "flagged", "escalated"]] = None

class AuditComplianceReport(BaseModel):
    """Compliance report based on audit logs"""
    report_id: UUID
    period_start: datetime
    period_end: datetime
    
    # Summary
    total_events: int
    critical_events: int
    suspicious_events: int
    failed_logins: int
    
    # By category
    events_by_category: Dict[AuditCategory, int]
    events_by_severity: Dict[AuditSeverity, int]
    events_by_actor: List[ActorSummary]
    
    # Compliance metrics
    compliance_score: float  # 0-100
    issues_found: List[ComplianceIssue]
    recommendations: List[str]
    
    # Review status
    reviewed_percentage: float
    pending_review_count: int
    
    generated_at: datetime
    generated_by: UUID

class ActorSummary(BaseModel):
    """Summary of actions by an actor"""
    actor_id: Optional[UUID]
    actor_email: str
    actor_name: str
    event_count: int
    critical_event_count: int
    last_activity: datetime

class ComplianceIssue(BaseModel):
    """Compliance issue found in audit logs"""
    severity: AuditSeverity
    category: AuditCategory
    description: str
    event_count: int
    example_event_ids: List[UUID]
    recommendation: str

# ---------- Real-time Monitoring ----------

class AuditAlertRule(BaseModel):
    """Rule for triggering audit alerts"""
    id: UUID
    name: str
    description: Optional[str] = None
    enabled: bool = True
    
    # Conditions
    conditions: AuditAlertConditions
    
    # Actions
    alert_channels: List[Literal["email", "slack", "webhook", "sms"]]
    alert_recipients: List[str]
    
    # Rate limiting
    max_alerts_per_hour: int = Field(10, ge=1, le=100)
    cooldown_minutes: int = Field(5, ge=1, le=60)
    
    created_at: datetime
    updated_at: datetime

class AuditAlertConditions(BaseModel):
    """Conditions for triggering audit alert"""
    # Match conditions (ALL must match if provided)
    action: Optional[AuditAction] = None
    category: Optional[AuditCategory] = None
    severity: Optional[List[AuditSeverity]] = None
    
    # Thresholds
    event_count: Optional[int] = Field(None, description="Trigger after N events")
    time_window_minutes: Optional[int] = Field(None, description="Within time window")
    
    # Patterns
    failed_login_threshold: Optional[int] = None
    ip_address_pattern: Optional[str] = None
    suspicious_patterns: List[str] = Field(default_factory=list)

class CreateAuditAlertRuleRequest(BaseRequest):
    """Create audit alert rule"""
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    conditions: AuditAlertConditions
    alert_channels: List[Literal["email", "slack", "webhook", "sms"]]
    alert_recipients: List[str] = Field(..., min_items=1)
    enabled: bool = True

# ---------- Statistics ----------

class AuditStatisticsRequest(BaseRequest):
    """Get audit statistics"""
    period: Literal["hour", "day", "week", "month", "year"] = "day"
    start_date: datetime
    end_date: datetime
    group_by: List[Literal["category", "severity", "actor", "action"]] = Field(
        default_factory=lambda: ["category"]
    )
    account_id: Optional[UUID] = None
    workspace_id: Optional[UUID] = None

class AuditStatisticsResponse(BaseResponse):
    """Audit statistics response"""
    period: str
    start_date: datetime
    end_date: datetime
    
    # Time series data
    time_series: List[TimeSeriesPoint]
    
    # Aggregations
    total_events: int
    events_by_category: Dict[AuditCategory, int]
    events_by_severity: Dict[AuditSeverity, int]
    top_actors: List[ActorSummary]
    top_actions: List[ActionSummary]
    
    # Trends
    trend_percentage: float  # Change from previous period
    anomalies_detected: List[AnomalyDetail]

class TimeSeriesPoint(BaseModel):
    """Time series data point"""
    timestamp: datetime
    count: int
    category_breakdown: Optional[Dict[AuditCategory, int]] = None
    severity_breakdown: Optional[Dict[AuditSeverity, int]] = None

class ActionSummary(BaseModel):
    """Summary of an action type"""
    action: AuditAction
    count: int
    success_rate: float
    avg_response_time_ms: Optional[float] = None

class AnomalyDetail(BaseModel):
    """Anomaly detected in audit patterns"""
    timestamp: datetime
    type: Literal["spike", "unusual_pattern", "new_behavior"]
    description: str
    severity: AuditSeverity
    affected_events: int

# ---------- Response Models ----------

class AuditLogResponse(BaseResponse):
    """Single audit log response"""
    entry: AuditLogEntry

class AuditLogListResponse(PaginatedResponse[AuditLogEntry]):
    """Paginated audit log response"""
    pass

class AuditExportResponse(BaseResponse):
    """Audit export response"""
    export_id: UUID
    status: Literal["pending", "processing", "completed", "failed"]
    download_url: Optional[str] = None
    expires_at: Optional[datetime] = None
    row_count: Optional[int] = None
    file_size_bytes: Optional[int] = None

class AuditAlertRuleResponse(BaseResponse):
    """Alert rule response"""
    rule: AuditAlertRule

class AuditComplianceReportResponse(BaseResponse):
    """Compliance report response"""
    report: AuditComplianceReport

# ---------- Retention ----------

class AuditRetentionPolicy(BaseModel):
    """Audit log retention policy"""
    id: UUID
    name: str
    description: Optional[str] = None
    
    # Retention rules
    retention_days: int = Field(365, ge=30, le=2555)  # 30 days to 7 years
    
    # What to retain
    categories_to_retain: Optional[List[AuditCategory]] = None  # None = all
    severities_to_retain: Optional[List[AuditSeverity]] = None  # None = all
    
    # Archive settings
    archive_after_days: Optional[int] = Field(None, ge=7, le=365)
    archive_location: Optional[Literal["s3", "azure", "gcs"]] = None
    
    # Deletion settings
    auto_delete: bool = False
    delete_after_archive: bool = False
    
    enabled: bool = True
    created_at: datetime
    updated_at: datetime

class UpdateAuditRetentionPolicyRequest(BaseRequest):
    """Update retention policy"""
    retention_days: Optional[int] = Field(None, ge=30, le=2555)
    categories_to_retain: Optional[List[AuditCategory]] = None
    severities_to_retain: Optional[List[AuditSeverity]] = None
    archive_after_days: Optional[int] = None
    auto_delete: Optional[bool] = None
    enabled: Optional[bool] = None