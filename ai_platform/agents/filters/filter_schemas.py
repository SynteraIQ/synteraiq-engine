"""
Filter Schema Definitions

Defines available filters for each entity type with validation rules.
Used by filter extractor to parse natural language queries into structured filters.
"""

from enum import Enum
from typing import Any, Dict, List, Optional
from dataclasses import dataclass


class FilterType(str, Enum):
    """Filter value types."""
    STRING = "string"
    ENUM = "enum"
    NUMBER = "number"
    DATE = "date"
    BOOLEAN = "boolean"
    UUID = "uuid"


@dataclass
class FilterSchema:
    """Schema definition for a single filter."""
    key: str  # Filter parameter name
    type: FilterType
    description: str
    values: Optional[List[str]] = None  # For enum types
    extract_from: Optional[str] = None  # Field name to extract from
    aliases: Optional[List[str]] = None  # Alternative names
    relative_values: Optional[List[str]] = None  # For date types (e.g., "today", "this week")


# Platform: Users
USER_FILTERS: Dict[str, FilterSchema] = {
    "status": FilterSchema(
        key="status",
        type=FilterType.ENUM,
        description="User account status",
        values=["active", "inactive", "pending", "suspended"],
        aliases=["user status", "account status"],
    ),
    "department": FilterSchema(
        key="department_name",
        type=FilterType.STRING,
        description="Department name",
        extract_from="department_name",
        aliases=["dept", "department", "in department"],
    ),
    "role": FilterSchema(
        key="role_name",
        type=FilterType.STRING,
        description="Role name",
        extract_from="role_name",
        aliases=["with role", "role", "has role"],
    ),
    "search": FilterSchema(
        key="search_term",
        type=FilterType.STRING,
        description="Search by name or email",
        extract_from="search_term",
        aliases=["named", "called", "email contains"],
    ),
}

# Platform: Roles
ROLE_FILTERS: Dict[str, FilterSchema] = {
    "scope": FilterSchema(
        key="scope",
        type=FilterType.ENUM,
        description="Role scope",
        values=["account", "workspace", "system"],
        aliases=["role scope", "level"],
    ),
    "search": FilterSchema(
        key="search_term",
        type=FilterType.STRING,
        description="Search by name or description",
        extract_from="search_term",
    ),
}

# Platform: Departments
DEPARTMENT_FILTERS: Dict[str, FilterSchema] = {
    "status": FilterSchema(
        key="is_active",
        type=FilterType.BOOLEAN,
        description="Department active status",
        values=["active", "inactive"],
        aliases=["active", "status"],
    ),
    "search": FilterSchema(
        key="search_term",
        type=FilterType.STRING,
        description="Search by name, code, or description",
        extract_from="search_term",
    ),
    "parent": FilterSchema(
        key="parent_department_id",
        type=FilterType.UUID,
        description="Parent department",
        extract_from="parent_department_id",
        aliases=["under", "child of", "within"],
    ),
}

# Platform: Audit Logs
AUDIT_FILTERS: Dict[str, FilterSchema] = {
    "entity_type": FilterSchema(
        key="entity_type",
        type=FilterType.STRING,
        description="Entity type (user, role, proposal, etc.)",
        extract_from="entity_type",
        aliases=["for entity", "entity", "type"],
    ),
    "action": FilterSchema(
        key="action",
        type=FilterType.ENUM,
        description="Action performed",
        values=["created", "updated", "deleted", "approved", "rejected"],
        aliases=["action type", "event type"],
    ),
    "user": FilterSchema(
        key="user_id",
        type=FilterType.UUID,
        description="User who performed action",
        extract_from="actor_id",
        aliases=["by user", "performed by", "actor"],
    ),
    "date": FilterSchema(
        key="start_date",
        type=FilterType.DATE,
        description="Date range start",
        relative_values=["today", "yesterday", "this week", "this month", "7_days_ago", "30_days_ago"],
        aliases=["from", "since", "after"],
    ),
}

# CapEx: Proposals
PROPOSAL_FILTERS: Dict[str, FilterSchema] = {
    "status": FilterSchema(
        key="status",
        type=FilterType.ENUM,
        description="Proposal status",
        values=["draft", "pending", "submitted", "approved", "rejected", "cancelled"],
        aliases=["proposal status", "state"],
    ),
    "department": FilterSchema(
        key="department_name",
        type=FilterType.STRING,
        description="Department name",
        extract_from="department_name",
        aliases=["dept", "from department"],
    ),
    "priority": FilterSchema(
        key="priority",
        type=FilterType.ENUM,
        description="Proposal priority",
        values=["high", "medium", "low"],
        aliases=["priority level"],
    ),
    "category": FilterSchema(
        key="category",
        type=FilterType.STRING,
        description="Proposal category",
        extract_from="category",
    ),
    "created_by_me": FilterSchema(
        key="created_by_me",
        type=FilterType.BOOLEAN,
        description="Created by current user",
        values=["my proposals", "created by me", "mine"],
        aliases=["my", "mine", "created by me"],
    ),
    "search": FilterSchema(
        key="search_term",
        type=FilterType.STRING,
        description="Search by name or number",
        extract_from="search_term",
    ),
}

# CapEx: Approvals
APPROVAL_FILTERS: Dict[str, FilterSchema] = {
    "status": FilterSchema(
        key="status",
        type=FilterType.ENUM,
        description="Approval status",
        values=["pending", "approved", "rejected", "on_hold"],
        aliases=["approval status", "state"],
    ),
    "my_approvals": FilterSchema(
        key="my_approvals",
        type=FilterType.BOOLEAN,
        description="Assigned to current user",
        values=["my approvals", "assigned to me", "mine"],
        aliases=["my", "mine", "assigned to me"],
    ),
    "search": FilterSchema(
        key="search_term",
        type=FilterType.STRING,
        description="Search by proposal name or number",
        extract_from="search_term",
    ),
}

# CapEx: Budgets
BUDGET_FILTERS: Dict[str, FilterSchema] = {
    "department": FilterSchema(
        key="department_filter",
        type=FilterType.STRING,
        description="Department name",
        extract_from="department_filter",
        aliases=["dept", "for department"],
    ),
    "fiscal_year": FilterSchema(
        key="fiscal_year_filter",
        type=FilterType.NUMBER,
        description="Fiscal year",
        extract_from="fiscal_year_filter",
        aliases=["year", "FY", "fiscal year"],
    ),
}

# CapEx: Projects
PROJECT_FILTERS: Dict[str, FilterSchema] = {
    "status": FilterSchema(
        key="status_filter",
        type=FilterType.STRING,
        description="Project status",
        extract_from="status_filter",
        aliases=["project status", "state"],
    ),
    "department": FilterSchema(
        key="department_filter",
        type=FilterType.STRING,
        description="Department name",
        extract_from="department_filter",
        aliases=["dept", "from department"],
    ),
    "fiscal_year": FilterSchema(
        key="fiscal_year",
        type=FilterType.NUMBER,
        description="Fiscal year",
        extract_from="fiscal_year",
        aliases=["year", "FY"],
    ),
    "search": FilterSchema(
        key="search_term",
        type=FilterType.STRING,
        description="Search by project name or code",
        extract_from="search_term",
    ),
}


# Registry mapping entity types to their filter schemas
ENTITY_FILTER_SCHEMAS: Dict[str, Dict[str, FilterSchema]] = {
    "users": USER_FILTERS,
    "roles": ROLE_FILTERS,
    "departments": DEPARTMENT_FILTERS,
    "audit": AUDIT_FILTERS,
    "proposals": PROPOSAL_FILTERS,
    "approvals": APPROVAL_FILTERS,
    "budgets": BUDGET_FILTERS,
    "projects": PROJECT_FILTERS,
}


def get_filter_schema(entity_type: str) -> Dict[str, FilterSchema]:
    """Get filter schema for an entity type."""
    return ENTITY_FILTER_SCHEMAS.get(entity_type, {})


def get_filter_descriptions(entity_type: str) -> str:
    """Get human-readable filter descriptions for an entity type."""
    schema = get_filter_schema(entity_type)
    if not schema:
        return "No filters available."
    
    lines = [f"Available filters for {entity_type}:"]
    for filter_key, filter_schema in schema.items():
        line = f"  - {filter_schema.key}: {filter_schema.description}"
        if filter_schema.values:
            line += f" (options: {', '.join(filter_schema.values)})"
        if filter_schema.aliases:
            line += f" (also: {', '.join(filter_schema.aliases)})"
        lines.append(line)
    
    return "\n".join(lines)

