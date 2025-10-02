"""
Field Mappings - Defines searchable, sortable, and filterable fields for entities
"""

from typing import Dict, List

# Searchable fields for each entity (text search)
SEARCHABLE_FIELDS: Dict[str, List[str]] = {
    "AOPUploadHistory": [
        "filename",
        "original_filename",
        "processing_notes",
        "message",
        "status"
    ],
    "AOPProject": [
        "project_no",
        "name",
        "description",
        "wbs_number",
        "location",
        "category"
    ],
    "CapExProposal": [
        "proposal_no",
        "name",
        "description",
        "justification",
        "benefits",
        "requirements"
    ],
    "WorkflowRun": [
        "entity_id",
        "current_stage",
        "error_message",
        "notes"
    ],
    "User": [
        "email",
        "first_name",
        "last_name",
        "department"
    ],
}

# Sortable fields for each entity
SORTABLE_FIELDS: Dict[str, List[str]] = {
    "AOPUploadHistory": [
        "uploaded_at",
        "file_size",
        "filename",
        "status",
        "projects_created",
        "projects_updated",
        "success_rate",
        "processing_time"
    ],
    "AOPProject": [
        "created_at",
        "updated_at",
        "project_no",
        "name",
        "status",
        "priority",
        "type",
        "nature",
        "fiscal_year"
    ],
    "CapExProposal": [
        "created_at",
        "updated_at",
        "proposal_no",
        "name",
        "amount",
        "status",
        "priority",
        "submission_date",
        "category"
    ],
    "WorkflowRun": [
        "started_at",
        "completed_at",
        "status",
        "current_stage",
        "priority",
        "updated_at"
    ],
    "User": [
        "created_at",
        "email",
        "first_name",
        "last_name",
        "last_login_at"
    ],
}

# Default sort field for each entity
DEFAULT_SORT_FIELDS: Dict[str, str] = {
    "AOPUploadHistory": "uploaded_at",
    "AOPProject": "created_at",
    "CapExProposal": "created_at",
    "WorkflowRun": "started_at",
    "User": "created_at",
}

# Filterable fields with their types
FILTERABLE_FIELDS: Dict[str, Dict[str, str]] = {
    "AOPUploadHistory": {
        "status": "enum",
        "file_type": "string",
        "uploaded_by": "uuid",
        "uploaded_at": "datetime",
        "file_size": "integer",
        "projects_created": "integer",
        "projects_updated": "integer",
        "error_count": "integer",
        "success_rate": "integer",
    },
    "AOPProject": {
        "status": "enum",
        "priority": "enum",
        "type": "enum",
        "nature": "enum",
        "department_id": "uuid",
        "fiscal_year": "integer",
        "io_wbs_issued": "boolean",
        "created_at": "datetime",
        "updated_at": "datetime",
    },
    "CapExProposal": {
        "status": "enum",
        "priority": "enum",
        "category": "enum",
        "department_id": "uuid",
        "amount": "decimal",
        "submission_date": "date",
        "approval_date": "date",
        "created_at": "datetime",
    },
    "WorkflowRun": {
        "status": "enum",
        "entity_type": "string",
        "current_stage": "string",
        "priority": "integer",
        "started_at": "datetime",
        "completed_at": "datetime",
        "is_paused": "boolean",
    },
    "User": {
        "is_active": "boolean",
        "is_verified": "boolean",
        "role": "string",
        "department": "string",
        "created_at": "datetime",
        "last_login_at": "datetime",
    },
}

# Status enums for common entities
STATUS_ENUMS: Dict[str, List[str]] = {
    "AOPUploadHistory": ["PROCESSING", "SUCCESS", "PARTIAL", "FAILED"],
    "AOPProject": ["draft", "planned", "approved", "in_progress", "completed", "cancelled"],
    "CapExProposal": ["draft", "pending_approval", "approved", "rejected", "on_hold", "cancelled"],
    "WorkflowRun": ["pending", "running", "completed", "failed", "cancelled", "paused"],
}

# Priority enums for common entities
PRIORITY_ENUMS: Dict[str, List[str]] = {
    "AOPProject": ["low", "medium", "high", "critical"],
    "CapExProposal": ["low", "medium", "high", "urgent", "critical"],
    "WorkflowRun": [1, 2, 3, 4, 5],  # Numeric priorities
}

# Category enums
CATEGORY_ENUMS: Dict[str, List[str]] = {
    "AOPProject": ["infrastructure", "equipment", "software", "facilities", "other"],
    "CapExProposal": ["budgeted", "unbudgeted"],
}


def get_searchable_fields(entity_name: str) -> List[str]:
    """Get searchable fields for an entity"""
    return SEARCHABLE_FIELDS.get(entity_name, [])


def get_sortable_fields(entity_name: str) -> List[str]:
    """Get sortable fields for an entity"""
    return SORTABLE_FIELDS.get(entity_name, [])


def get_default_sort_field(entity_name: str) -> str:
    """Get default sort field for an entity"""
    return DEFAULT_SORT_FIELDS.get(entity_name, "created_at")


def get_filterable_fields(entity_name: str) -> Dict[str, str]:
    """Get filterable fields with their types for an entity"""
    return FILTERABLE_FIELDS.get(entity_name, {})


def get_field_type(entity_name: str, field_name: str) -> str:
    """Get the type of a field for an entity"""
    fields = FILTERABLE_FIELDS.get(entity_name, {})
    return fields.get(field_name, "string")


def get_enum_values(entity_name: str, field_name: str) -> List:
    """Get enum values for a field"""
    if field_name == "status":
        return STATUS_ENUMS.get(entity_name, [])
    elif field_name == "priority":
        return PRIORITY_ENUMS.get(entity_name, [])
    elif field_name == "category":
        return CATEGORY_ENUMS.get(entity_name, [])
    return []