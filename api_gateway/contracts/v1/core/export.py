"""Export and Import contracts for API v1"""

from __future__ import annotations
from uuid import UUID
from datetime import datetime
from typing import Optional, List, Dict, Any, Literal
from pydantic import BaseModel, Field, field_validator, EmailStr
from ..base import BaseRequest, BaseResponse, PaginatedResponse

# ---------- Export/Import Enums ----------

ExportFormat = Literal["csv", "json", "excel", "pdf", "xml"]

ExportStatus = Literal["pending", "processing", "completed", "failed", "expired"]

ExportScope = Literal[
    "account",  # Full account export
    "workspace",  # Single workspace
    "user_data",  # Personal data (GDPR)
    "financial",  # Financial records
    "audit_logs",  # Audit trail
    "custom"  # Custom selection
]

ImportStatus = Literal["pending", "validating", "processing", "completed", "failed", "partial"]

ImportMode = Literal[
    "create",  # Only create new records
    "update",  # Only update existing
    "upsert",  # Create or update
    "replace"  # Delete all and replace
]

DataEntity = Literal[
    "users", "workspaces", "projects", "tasks",
    "workflows", "proposals", "budgets", "invoices",
    "documents", "settings", "permissions"
]

# ---------- Export Models ----------

class ExportJob(BaseModel):
    """Export job details"""
    id: UUID
    name: str
    description: Optional[str] = None
    
    # Scope
    scope: ExportScope
    format: ExportFormat
    entities: List[DataEntity]
    
    # Filters
    account_id: Optional[UUID] = None
    workspace_id: Optional[UUID] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    
    # Status
    status: ExportStatus
    progress_percentage: float = 0.0
    
    # Results
    file_url: Optional[str] = None
    file_size_bytes: Optional[int] = None
    record_count: Optional[int] = None
    
    # Metadata
    requested_by: UUID
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    error_message: Optional[str] = None
    
    created_at: datetime
    updated_at: datetime

# ---------- Export Requests ----------

class CreateExportRequest(BaseRequest):
    """Request to create an export job"""
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    
    # What to export
    scope: ExportScope
    entities: List[DataEntity] = Field(..., min_items=1)
    format: ExportFormat = "json"
    
    # Filters
    workspace_id: Optional[UUID] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    filter_criteria: Optional[Dict[str, Any]] = None
    
    # Options
    include_metadata: bool = True
    include_relations: bool = True
    include_deleted: bool = False
    compress: bool = True
    
    # Delivery
    email_on_completion: bool = True
    email_recipients: List[EmailStr] = Field(default_factory=list, max_items=10)
    webhook_url: Optional[str] = None
    
    # Security
    encrypt: bool = False
    password: Optional[str] = Field(None, min_length=8)
    expires_in_hours: int = Field(72, ge=1, le=168)  # Max 1 week
    
    @field_validator('date_to')
    @classmethod
    def validate_date_range(cls, v: Optional[datetime], info) -> Optional[datetime]:
        """Validate date range"""
        if v and 'date_from' in info.data:
            date_from = info.data['date_from']
            if date_from and v < date_from:
                raise ValueError("date_to must be after date_from")
        return v
    
    @field_validator('password')
    @classmethod
    def validate_encryption(cls, v: Optional[str], info) -> Optional[str]:
        """Validate password is provided if encryption is enabled"""
        if 'encrypt' in info.data and info.data['encrypt'] and not v:
            raise ValueError("Password required when encryption is enabled")
        return v

class BulkExportRequest(BaseRequest):
    """Request for bulk data export"""
    export_type: Literal["full_backup", "archive", "migration"]
    
    # For full backup
    include_all_accounts: bool = False  # Platform admin only
    account_ids: Optional[List[UUID]] = Field(None, max_items=100)
    
    # Format options
    format: ExportFormat = "json"
    split_files: bool = True  # Split large exports
    max_file_size_mb: int = Field(100, ge=10, le=1000)
    
    # Scheduling
    schedule_at: Optional[datetime] = None
    recurring: bool = False
    recurrence_pattern: Optional[Literal["daily", "weekly", "monthly"]] = None

class PersonalDataExportRequest(BaseRequest):
    """GDPR/Privacy compliant personal data export"""
    user_id: UUID
    include_categories: List[Literal[
        "profile", "activity", "preferences", "communications",
        "financial", "documents", "audit_logs"
    ]] = Field(..., min_items=1)
    
    format: ExportFormat = "json"
    redact_sensitive: bool = True  # Redact other users' data
    include_deleted: bool = True  # Include soft-deleted data
    
    # Verification
    verification_code: Optional[str] = Field(None, description="Email verification code")

# ---------- Import Models ----------

class ImportJob(BaseModel):
    """Import job details"""
    id: UUID
    name: str
    description: Optional[str] = None
    
    # Source
    source_type: Literal["file", "url", "api"]
    source_url: Optional[str] = None
    file_name: Optional[str] = None
    file_size_bytes: Optional[int] = None
    
    # Configuration
    mode: ImportMode
    entities: List[DataEntity]
    format: ExportFormat
    
    # Mapping
    field_mappings: Optional[Dict[str, str]] = None
    default_values: Optional[Dict[str, Any]] = None
    
    # Validation
    validation_rules: Optional[Dict[str, Any]] = None
    skip_validation: bool = False
    
    # Status
    status: ImportStatus
    progress_percentage: float = 0.0
    
    # Results
    total_records: int = 0
    processed_records: int = 0
    created_count: int = 0
    updated_count: int = 0
    skipped_count: int = 0
    error_count: int = 0
    
    # Errors
    errors: List[ImportErrorDetail] = Field(default_factory=list)
    warnings: List[ImportWarningDetail] = Field(default_factory=list)
    
    # Metadata
    imported_by: UUID
    workspace_id: Optional[UUID] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    
    # Rollback
    can_rollback: bool = False
    rollback_id: Optional[UUID] = None
    
    created_at: datetime
    updated_at: datetime

class ImportErrorDetail(BaseModel):
    """Import error detail"""
    row_number: Optional[int] = None
    field: Optional[str] = None
    value: Optional[Any] = None
    error_code: str
    error_message: str

class ImportWarningDetail(BaseModel):
    """Import warning detail"""
    row_number: Optional[int] = None
    field: Optional[str] = None
    warning_code: str
    warning_message: str

# ---------- Import Requests ----------

class CreateImportRequest(BaseRequest):
    """Request to create an import job"""
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    
    # Source
    source_type: Literal["file", "url"] = "file"
    file_id: Optional[UUID] = None  # If file already uploaded
    source_url: Optional[str] = None  # For URL imports
    
    # Configuration
    mode: ImportMode = "upsert"
    entities: List[DataEntity] = Field(..., min_items=1)
    format: ExportFormat
    
    # Target
    workspace_id: Optional[UUID] = None
    
    # Mapping
    field_mappings: Optional[Dict[str, str]] = Field(
        None, 
        description="Map source fields to target fields"
    )
    default_values: Optional[Dict[str, Any]] = Field(
        None,
        description="Default values for missing fields"
    )
    
    # Options
    skip_validation: bool = False
    dry_run: bool = False  # Validate without importing
    create_backup: bool = True  # Backup before import
    send_notifications: bool = False
    
    # Duplicate handling
    duplicate_strategy: Literal["skip", "update", "create_new"] = "skip"
    duplicate_key_fields: List[str] = Field(default_factory=list)
    
    @field_validator('source_url', 'file_id')
    @classmethod
    def validate_source(cls, v, info):
        """Ensure either file_id or source_url is provided"""
        if info.field_name == 'source_url' and v is None:
            if 'file_id' not in info.data or info.data['file_id'] is None:
                raise ValueError("Either file_id or source_url must be provided")
        return v

class ValidateImportRequest(BaseRequest):
    """Validate import data without importing"""
    file_id: UUID
    format: ExportFormat
    entities: List[DataEntity]
    field_mappings: Optional[Dict[str, str]] = None
    
    # Validation options
    sample_size: int = Field(100, ge=10, le=1000)  # Rows to validate
    strict_mode: bool = True  # Fail on any error

class ImportMappingTemplate(BaseModel):
    """Template for field mappings"""
    id: UUID
    name: str
    description: Optional[str] = None
    entity_type: DataEntity
    
    # Mappings
    field_mappings: Dict[str, str]
    default_values: Dict[str, Any]
    transformations: Optional[Dict[str, str]] = None  # Field transformation rules
    
    # Validation
    required_fields: List[str]
    unique_fields: List[str]
    
    created_at: datetime
    updated_at: datetime

# ---------- Migration ----------

class DataMigrationRequest(BaseRequest):
    """Request for data migration between accounts/systems"""
    source_account_id: UUID
    target_account_id: UUID
    
    # What to migrate
    entities_to_migrate: List[DataEntity] = Field(..., min_items=1)
    
    # Options
    preserve_ids: bool = False  # Keep original IDs
    preserve_timestamps: bool = True
    preserve_relations: bool = True
    
    # User mapping
    map_users: bool = True
    user_mapping: Optional[Dict[UUID, UUID]] = None  # Source -> Target user ID
    
    # Conflict resolution
    conflict_strategy: Literal["skip", "overwrite", "rename"] = "skip"
    
    # Scheduling
    schedule_at: Optional[datetime] = None
    estimate_only: bool = False  # Just estimate without migrating

class DataMigrationEstimate(BaseModel):
    """Migration estimate"""
    total_records: int
    estimated_time_minutes: int
    estimated_size_mb: float
    
    # By entity
    entity_counts: Dict[DataEntity, int]
    
    # Potential issues
    conflicts_detected: int
    missing_relations: int
    warnings: List[str]

# ---------- Response Models ----------

class ExportJobResponse(BaseResponse):
    """Export job response"""
    job: ExportJob

class ExportJobListResponse(PaginatedResponse[ExportJob]):
    """List of export jobs"""
    pass

class ImportJobResponse(BaseResponse):
    """Import job response"""
    job: ImportJob

class ImportJobListResponse(PaginatedResponse[ImportJob]):
    """List of import jobs"""
    pass

class ImportValidationResponse(BaseResponse):
    """Import validation results"""
    valid: bool
    total_rows: int
    valid_rows: int
    invalid_rows: int
    
    # Issues
    errors: List[ImportErrorDetail]
    warnings: List[ImportWarningDetail]
    
    # Field analysis
    detected_fields: List[str]
    missing_required_fields: List[str]
    unmapped_fields: List[str]
    
    # Recommendations
    suggested_mappings: Dict[str, str]
    suggested_defaults: Dict[str, Any]

class MigrationEstimateResponse(BaseResponse):
    """Migration estimate response"""
    estimate: DataMigrationEstimate
    can_proceed: bool
    estimated_cost: Optional[float] = None

class ExportProgressResponse(BaseResponse):
    """Export progress update"""
    job_id: UUID
    status: ExportStatus
    progress_percentage: float
    current_entity: Optional[str] = None
    records_processed: int
    estimated_completion: Optional[datetime] = None

class ImportProgressResponse(BaseResponse):
    """Import progress update"""
    job_id: UUID
    status: ImportStatus
    progress_percentage: float
    current_entity: Optional[str] = None
    records_processed: int
    created_count: int
    updated_count: int
    error_count: int
    estimated_completion: Optional[datetime] = None

# ---------- Templates ----------

class ExportTemplate(BaseModel):
    """Reusable export template"""
    id: UUID
    name: str
    description: Optional[str] = None
    
    # Configuration
    scope: ExportScope
    entities: List[DataEntity]
    format: ExportFormat
    filters: Optional[Dict[str, Any]] = None
    
    # Options
    include_metadata: bool
    include_relations: bool
    compress: bool
    
    # Usage
    use_count: int = 0
    last_used_at: Optional[datetime] = None
    
    created_by: UUID
    created_at: datetime
    updated_at: datetime

class CreateExportTemplateRequest(BaseRequest):
    """Create export template"""
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    
    scope: ExportScope
    entities: List[DataEntity]
    format: ExportFormat
    filters: Optional[Dict[str, Any]] = None
    
    include_metadata: bool = True
    include_relations: bool = True
    compress: bool = True

# ---------- Rollback ----------

class ImportRollbackRequest(BaseRequest):
    """Request to rollback an import"""
    import_job_id: UUID
    reason: str = Field(..., min_length=1, max_length=500)
    
    # Options
    rollback_mode: Literal["full", "partial"] = "full"
    entities_to_rollback: Optional[List[DataEntity]] = None  # For partial
    
    # Confirmation
    confirm: bool = Field(
        ..., 
        description="Must be true to confirm rollback"
    )

class RollbackStatus(BaseModel):
    """Rollback operation status"""
    rollback_id: UUID
    import_job_id: UUID
    status: Literal["pending", "in_progress", "completed", "failed"]
    
    # Progress
    progress_percentage: float
    records_rolled_back: int
    total_records: int
    
    # Results
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None