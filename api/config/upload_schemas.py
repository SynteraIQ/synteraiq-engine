from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional


class FieldType(Enum):
    """Field type enumeration for validation"""

    STRING = "string"
    INTEGER = "integer"
    FLOAT = "float"
    BOOLEAN = "boolean"
    DATE = "date"
    DATETIME = "datetime"
    ENUM = "enum"
    EMAIL = "email"
    URL = "url"
    CURRENCY = "currency"
    PERCENTAGE = "percentage"


class ValidationRule(Enum):
    """Validation rule enumeration"""

    REQUIRED = "required"
    OPTIONAL = "optional"
    UNIQUE = "unique"
    MIN_LENGTH = "min_length"
    MAX_LENGTH = "max_length"
    MIN_VALUE = "min_value"
    MAX_VALUE = "max_value"
    PATTERN = "pattern"
    CUSTOM = "custom"


@dataclass
class FieldDefinition:
    """Field definition with validation rules"""

    name: str
    type: FieldType
    required: bool = False
    default_value: Any = None
    validation_rules: Dict[str, Any] = None
    description: str = ""
    example: str = ""
    enum_values: List[str] = None
    transform_function: str = None  # Name of transform function to apply

    def __post_init__(self):
        if self.validation_rules is None:
            self.validation_rules = {}
        if self.enum_values is None:
            self.enum_values = []


@dataclass
class UploadSchema:
    """Upload schema definition"""

    name: str
    module: str
    upload_purpose: str
    description: str
    allowed_file_types: List[str]
    max_file_size_mb: int
    fields: Dict[str, FieldDefinition]
    required_fields: List[str]
    optional_fields: List[str]
    validation_config: Dict[str, Any] = None
    transform_config: Dict[str, Any] = None

    def __post_init__(self):
        if self.validation_config is None:
            self.validation_config = {}
        if self.transform_config is None:
            self.transform_config = {}


# ============================================================================
# CAPEX UPLOAD SCHEMAS  # ============================================================================
CAPEX_AOP_PLAN_SCHEMA = UploadSchema(
    name="aop_plan",
    module="capex",
    upload_purpose="aop_planning",
    description="Annual Operating Plan upload schema for CapEx projects",
    allowed_file_types=[".xlsx", ".xls", ".csv"],
    max_file_size_mb=20,
    fields={
        "item_name": FieldDefinition(
            name="item_name",
            type=FieldType.STRING,
            required=True,
            description="Project/Item name",
            example="Equipment Upgrade Project",
            validation_rules={
                ValidationRule.MIN_LENGTH: 3,
                ValidationRule.MAX_LENGTH: 255,
            },
        ),
        "budgeted_amount": FieldDefinition(
            name="budgeted_amount",
            type=FieldType.CURRENCY,
            required=True,
            description="Budgeted amount for the project",
            example="50000.00",
            validation_rules={ValidationRule.MIN_VALUE: 0},
        ),
        "category": FieldDefinition(
            name="category",
            type=FieldType.ENUM,
            required=True,
            description="Project category",
            example="equipment",
            enum_values=[
                "equipment",
                "software",
                "infrastructure",
                "building",
                "vehicle",
                "technology",
                "other",
            ],
            transform_function="parse_project_category",
        ),
        "item_description": FieldDefinition(
            name="item_description",
            type=FieldType.STRING,
            required=False,
            description="Detailed project description",
            example="Upgrade manufacturing equipment for increased efficiency",
            validation_rules={ValidationRule.MAX_LENGTH: 1000},
        ),
        "project_no": FieldDefinition(
            name="project_no",
            type=FieldType.STRING,
            required=False,
            description="Project number/code",
            example="PRJ-2024-001",
            validation_rules={ValidationRule.MAX_LENGTH: 100},
        ),
        "department": FieldDefinition(
            name="department",
            type=FieldType.STRING,
            required=False,
            description="Department responsible for the project",
            example="Manufacturing",
            validation_rules={ValidationRule.MAX_LENGTH: 100},
        ),
        "project_type": FieldDefinition(
            name="project_type",
            type=FieldType.STRING,
            required=False,
            description="Type of project (New, Carryforward, etc.)",
            example="New",
            enum_values=["new", "carryforward", "replacement", "upgrade", "expansion"],
        ),
        "nature_of_project": FieldDefinition(
            name="nature_of_project",
            type=FieldType.STRING,
            required=False,
            description="Nature/scope of the project",
            example="Equipment replacement",
            validation_rules={ValidationRule.MAX_LENGTH: 100},
        ),
        "priority_level": FieldDefinition(
            name="priority_level",
            type=FieldType.INTEGER,
            required=False,
            default_value=1,
            description="Priority level (1=High, 2=Medium, 3=Low)",
            example="1",
            validation_rules={ValidationRule.MIN_VALUE: 1, ValidationRule.MAX_VALUE: 3},
            transform_function="parse_priority_level",
        ),
        "io_wbs_issued": FieldDefinition(
            name="io_wbs_issued",
            type=FieldType.BOOLEAN,
            required=False,
            description="Whether IO/WBS has been issued",
            example="Yes",
            transform_function="parse_boolean",
        ),
        "wbs_number": FieldDefinition(
            name="wbs_number",
            type=FieldType.STRING,
            required=False,
            description="Work Breakdown Structure number",
            example="WBS-001",
            validation_rules={ValidationRule.MAX_LENGTH: 100},
        ),
        "project_cost": FieldDefinition(
            name="project_cost",
            type=FieldType.CURRENCY,
            required=False,
            description="Project cost in INR Lacs",
            example="50.00",
            transform_function="parse_numeric",
        ),
        "planned_start_date": FieldDefinition(
            name="planned_start_date",
            type=FieldType.DATE,
            required=False,
            description="Planned start date",
            example="2024-01-01",
            transform_function="parse_date",
        ),
        "planned_end_date": FieldDefinition(
            name="planned_end_date",
            type=FieldType.DATE,
            required=False,
            description="Planned end date",
            example="2024-12-31",
            transform_function="parse_date",
        ),
    },
    required_fields=["item_name", "budgeted_amount", "category"],
    optional_fields=[
        "item_description",
        "project_no",
        "department",
        "project_type",
        "nature_of_project",
        "priority_level",
        "io_wbs_issued",
        "wbs_number",
        "project_cost",
        "planned_start_date",
        "planned_end_date",
    ],
    validation_config={
        "allow_extra_fields": True,
        "strict_mode": False,
        "case_sensitive": False,
    },
    transform_config={
        "auto_calculate_budget_status": True,
        "default_currency": "USD",
        "date_format": ["%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y"],
    },
)

CAPEX_PROPOSAL_ATTACHMENT_SCHEMA = UploadSchema(
    name="proposal_attachment",
    module="capex",
    upload_purpose="proposal_attachment",
    description="CapEx proposal attachment upload schema",
    allowed_file_types=[
        ".pdf",
        ".doc",
        ".docx",
        ".xlsx",
        ".xls",
        ".csv",
        ".jpg",
        ".png",
    ],
    max_file_size_mb=25,
    fields={
        "filename": FieldDefinition(
            name="filename",
            type=FieldType.STRING,
            required=True,
            description="Original filename",
            validation_rules={ValidationRule.MAX_LENGTH: 255},
        ),
        "attachment_type": FieldDefinition(
            name="attachment_type",
            type=FieldType.ENUM,
            required=True,
            description="Type of attachment",
            enum_values=[
                "business_case",
                "financial_analysis",
                "technical_spec",
                "quote",
                "other",
            ],
        ),
    },
    required_fields=["filename", "attachment_type"],
    optional_fields=[],
    validation_config={"allow_extra_fields": False, "strict_mode": True},
)

# ============================================================================
# OPEX UPLOAD SCHEMAS  # ============================================================================
OPEX_EXPENSE_SCHEMA = UploadSchema(
    name="opex_expense",
    module="opex",
    upload_purpose="opex_expense",
    description="OpEx expense upload schema",
    allowed_file_types=[".xlsx", ".xls", ".csv"],
    max_file_size_mb=15,
    fields={
        "expense_description": FieldDefinition(
            name="expense_description",
            type=FieldType.STRING,
            required=True,
            description="Description of the expense",
            example="Office supplies for Q1",
            validation_rules={
                ValidationRule.MIN_LENGTH: 5,
                ValidationRule.MAX_LENGTH: 500,
            },
        ),
        "amount": FieldDefinition(
            name="amount",
            type=FieldType.CURRENCY,
            required=True,
            description="Expense amount",
            example="150.00",
            validation_rules={ValidationRule.MIN_VALUE: 0},
            transform_function="parse_numeric",
        ),
        "category": FieldDefinition(
            name="category",
            type=FieldType.ENUM,
            required=True,
            description="Expense category",
            example="office_supplies",
            enum_values=[
                "office_supplies",
                "travel",
                "utilities",
                "rent",
                "salaries",
                "marketing",
                "other",
            ],
        ),
        "expense_date": FieldDefinition(
            name="expense_date",
            type=FieldType.DATE,
            required=False,
            description="Date of expense",
            example="2024-01-15",
            transform_function="parse_date",
        ),
        "department": FieldDefinition(
            name="department",
            type=FieldType.STRING,
            required=False,
            description="Department responsible",
            example="Administration",
            validation_rules={ValidationRule.MAX_LENGTH: 100},
        ),
        "vendor": FieldDefinition(
            name="vendor",
            type=FieldType.STRING,
            required=False,
            description="Vendor name",
            example="Office Supplies Co.",
            validation_rules={ValidationRule.MAX_LENGTH: 200},
        ),
        "invoice_number": FieldDefinition(
            name="invoice_number",
            type=FieldType.STRING,
            required=False,
            description="Invoice number",
            example="INV-2024-001",
            validation_rules={ValidationRule.MAX_LENGTH: 100},
        ),
        "payment_method": FieldDefinition(
            name="payment_method",
            type=FieldType.ENUM,
            required=False,
            description="Payment method",
            example="credit_card",
            enum_values=["credit_card", "bank_transfer", "cash", "check", "other"],
        ),
        "approval_status": FieldDefinition(
            name="approval_status",
            type=FieldType.ENUM,
            required=False,
            description="Approval status",
            example="pending",
            enum_values=["pending", "approved", "rejected", "cancelled"],
        ),
        "notes": FieldDefinition(
            name="notes",
            type=FieldType.STRING,
            required=False,
            description="Additional notes",
            example="Urgent office supplies needed",
            validation_rules={ValidationRule.MAX_LENGTH: 1000},
        ),
    },
    required_fields=["expense_description", "amount", "category"],
    optional_fields=[
        "expense_date",
        "department",
        "vendor",
        "invoice_number",
        "payment_method",
        "approval_status",
        "notes",
    ],
    validation_config={"allow_extra_fields": True, "strict_mode": False},
)

OPEX_BUDGET_SCHEMA = UploadSchema(
    name="opex_budget",
    module="opex",
    upload_purpose="opex_budget",
    description="OpEx budget upload schema",
    allowed_file_types=[".xlsx", ".xls", ".csv"],
    max_file_size_mb=10,
    fields={
        "department": FieldDefinition(
            name="department",
            type=FieldType.STRING,
            required=True,
            description="Department name",
            example="Marketing",
            validation_rules={ValidationRule.MAX_LENGTH: 100},
        ),
        "category": FieldDefinition(
            name="category",
            type=FieldType.ENUM,
            required=True,
            description="Budget category",
            example="marketing",
            enum_values=[
                "marketing",
                "operations",
                "hr",
                "it",
                "finance",
                "legal",
                "other",
            ],
        ),
        "budget_amount": FieldDefinition(
            name="budget_amount",
            type=FieldType.CURRENCY,
            required=True,
            description="Budget amount",
            example="50000.00",
            validation_rules={ValidationRule.MIN_VALUE: 0},
            transform_function="parse_numeric",
        ),
        "subcategory": FieldDefinition(
            name="subcategory",
            type=FieldType.STRING,
            required=False,
            description="Budget subcategory",
            example="digital_marketing",
            validation_rules={ValidationRule.MAX_LENGTH: 100},
        ),
        "monthly_allocation": FieldDefinition(
            name="monthly_allocation",
            type=FieldType.CURRENCY,
            required=False,
            description="Monthly budget allocation",
            example="4166.67",
            transform_function="parse_numeric",
        ),
        "quarterly_allocation": FieldDefinition(
            name="quarterly_allocation",
            type=FieldType.CURRENCY,
            required=False,
            description="Quarterly budget allocation",
            example="12500.00",
            transform_function="parse_numeric",
        ),
        "notes": FieldDefinition(
            name="notes",
            type=FieldType.STRING,
            required=False,
            description="Budget notes",
            example="Includes digital marketing campaigns",
            validation_rules={ValidationRule.MAX_LENGTH: 500},
        ),
        "approver": FieldDefinition(
            name="approver",
            type=FieldType.STRING,
            required=False,
            description="Budget approver",
            example="John Doe",
            validation_rules={ValidationRule.MAX_LENGTH: 100},
        ),
        "budget_code": FieldDefinition(
            name="budget_code",
            type=FieldType.STRING,
            required=False,
            description="Budget code",
            example="BUD-2024-MKT-001",
            validation_rules={ValidationRule.MAX_LENGTH: 50},
        ),
    },
    required_fields=["department", "category", "budget_amount"],
    optional_fields=[
        "subcategory",
        "monthly_allocation",
        "quarterly_allocation",
        "notes",
        "approver",
        "budget_code",
    ],
    validation_config={"allow_extra_fields": True, "strict_mode": False},
)

# ============================================================================
# SCHEMA REGISTRY  # ============================================================================
UPLOAD_SCHEMAS = {
    # CapEx schemas
    "capex.aop_plan": CAPEX_AOP_PLAN_SCHEMA,
    "capex.proposal_attachment": CAPEX_PROPOSAL_ATTACHMENT_SCHEMA,  # OpEx schemas
    "opex.expense": OPEX_EXPENSE_SCHEMA,
    "opex.budget": OPEX_BUDGET_SCHEMA,
}


def get_schema(schema_key: str) -> Optional[UploadSchema]:
    """Get upload schema by key"""
    return UPLOAD_SCHEMAS.get(schema_key)


def get_schemas_by_module(module: str) -> Dict[str, UploadSchema]:
    """Get all schemas for a specific module"""
    return {k: v for k, v in UPLOAD_SCHEMAS.items() if k.startswith(f"{module}.")}


def get_required_fields(schema_key: str) -> List[str]:
    """Get required fields for a schema"""
    schema = get_schema(schema_key)
    return schema.required_fields if schema else []


def get_optional_fields(schema_key: str) -> List[str]:
    """Get optional fields for a schema"""
    schema = get_schema(schema_key)
    return schema.optional_fields if schema else []


def get_field_definition(schema_key: str, field_name: str) -> Optional[FieldDefinition]:
    """Get field definition for a specific field"""
    schema = get_schema(schema_key)
    return schema.fields.get(field_name) if schema else None


def validate_schema_exists(schema_key: str) -> bool:
    """Check if schema exists"""
    return schema_key in UPLOAD_SCHEMAS
