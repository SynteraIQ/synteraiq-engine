# api_gateway/contracts/finance/capex/proposal.py
"""
CapEx Proposal Contracts

API contracts for CapEx proposal management.
All monetary values are in the account's base currency.
"""

from pydantic import Field, field_validator, model_validator
from typing import Optional, List, Dict, Any
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from api_gateway.contracts.v1.base import BaseRequest, BaseResponse, TimestampedContract
from api_gateway.contracts.v1.enums import Status, Priority, ApprovalAction, Currency


# ============================================================================
# Request Contracts
# ============================================================================

class CreateProposalRequest(BaseRequest):
    """
    Contract for creating a new CapEx proposal

    Defaults:
    - status: automatically set to 'draft' by the backend
    - category: defaults to 'unbudgeted' if not provided

    Notes:
    - Extra fields not listed here will be ignored (extra="ignore" in BaseRequest)
    - If category is 'budgeted', aop_project_id is required
    - If category is 'unbudgeted', aop_project_id will be ignored even if provided
    """

    # Basic Information
    proposal_no: Optional[str] = Field(
        None,
        max_length=50,
        description="Unique proposal number (auto-generated if not provided)",
        example="CPX-2024-01-AB123"
    )

    name: str = Field(
        ...,
        min_length=3,
        max_length=255,
        description="Name of the project",
        example="Data Center Expansion Phase 2"
    )

    description: str = Field(
        ...,
        min_length=10,
        max_length=2000,
        description="Detailed project description"
    )

    justification: str = Field(
        ...,
        min_length=10,  # Reduced from 20 for MVP
        max_length=5000,
        description="Business justification for the investment"
    )

    payback_roi: Optional[str] = Field(
        None,
        max_length=1000,
        description="Payback period and ROI details"
    )

    notes_for_approval: Optional[str] = Field(
        None,
        max_length=5000,
        description="Notes and instructions for approvers"
    )

    # Category and Linking
    category: str = Field(
        "unbudgeted",  # Default to unbudgeted since it doesn't require AOP project
        description="Category: budgeted or unbudgeted (defaults to 'unbudgeted')",
        example="unbudgeted"
    )

    aop_project_id: Optional[UUID] = Field(
        None,
        description="Linked AOP project ID for budgeted proposals"
    )

    workspace_id: Optional[UUID] = Field(
        None,
        description="Workspace ID (auto-determined if not provided)"
    )

    department_id: Optional[UUID] = Field(
        None,
        description="""Department ID for the proposal.
        - AUTO-RESOLVED if not provided (see department_name or uses user's context)
        - OPTIONAL for budgeted proposals (defaults to AOP project's department)
        - Can be used to override AOP department for cross-department initiatives"""
    )

    department_name: Optional[str] = Field(
        None,
        max_length=255,
        description="""Department name for auto-creation/lookup.
        - Used when department_id is not provided
        - Will create department if it doesn't exist
        - Ignored if department_id is provided"""
    )

    # Budget Amount (in account's default currency unit)
    amount: Decimal = Field(
        ...,
        gt=0,
        description="Budget requested amount in account's default currency unit (e.g., if currency='Lacs', amount=50 means 50 Lacs)",
        example=50.0
    )

    currency: Optional[str] = Field(
        "Lacs",
        description="Currency unit for the amount (Lacs, CR, etc.) - determines the multiplier for absolute value",
        example="Lacs"
    )

    # Cost Breakdown - can be string or dict
    cost_breakdown: Optional[Any] = Field(
        None,
        description='Cost breakdown by type and year, can be string or dict'
    )

    # Additional Fields
    priority: str = Field(
        "medium",
        description="Priority: low, medium, high, critical",
        example="high"
    )

    # Workflow Integration
    workflow_definition_id: Optional[UUID] = Field(
        None,
        description="Workflow definition ID to use for this proposal (optional)"
    )

    # Project Management Fields
    pm_name: Optional[str] = Field(
        None,
        max_length=255,
        description="Project Manager name"
    )
    proposed_start_date: Optional[datetime] = Field(
        None,
        description="Proposed project start date"
    )
    proposed_end_date: Optional[datetime] = Field(
        None,
        description="Proposed project end date"
    )
    total_budget: Optional[Decimal] = Field(
        None,
        description="Total project budget (uses same currency as amount field)"
    )
    total_budget_abs: Optional[Decimal] = Field(
        None,
        description="Total project budget converted to absolute rupees"
    )
    total_budget_display_value: Optional[Decimal] = Field(
        None,
        description="Total project budget in display units (e.g., Lacs)"
    )
    total_budget_currency_unit: Optional[str] = Field(
        None,
        description="Display unit for the total budget amount"
    )

    # Cross-Utilization
    cross_util_type: Optional[str] = Field(
        None,
        description="Cross-utilization type: 'internal', 'external', or 'none'"
    )
    cross_util_initiator_selections: Optional[List[Dict[str, Any]]] = Field(
        None,
        description="Project selections for internal cross-utilization"
    )

    @field_validator('name')
    @classmethod
    def validate_name(cls, v: str) -> str:
        """Validate name field"""
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"[VALIDATOR] name - Input: '{v}' (length: {len(v) if v else 0})")
        if not v or not v.strip():
            logger.error(f"[VALIDATOR] name - FAILED: Empty or whitespace only")
            raise ValueError("Name cannot be empty")
        logger.info(f"[VALIDATOR] name - PASSED")
        return v.strip()

    @field_validator('amount')
    @classmethod
    def validate_amount(cls, v: Decimal) -> Decimal:
        """Validate amount field"""
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"[VALIDATOR] amount - Input: {v} (type: {type(v).__name__})")
        if v <= 0:
            logger.error(f"[VALIDATOR] amount - FAILED: Must be positive, got {v}")
            raise ValueError(f"Amount must be positive, got {v}")
        logger.info(f"[VALIDATOR] amount - PASSED")
        return v

    @field_validator('currency')
    @classmethod
    def validate_currency(cls, v: Optional[str]) -> str:
        """Validate currency field"""
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"[VALIDATOR] currency - Input: '{v}'")

        if v is None or v == '':
            v = 'Lacs'  # Default to Lacs
            logger.info(f"[VALIDATOR] currency - Using default: '{v}'")

        valid_currencies = ['Lacs', 'CR', 'USD', 'EUR', 'GBP', 'INR', 'JPY']
        if v not in valid_currencies:
            logger.error(f"[VALIDATOR] currency - FAILED: Invalid currency '{v}'")
            raise ValueError(f"Currency must be one of {valid_currencies}, got '{v}'")

        logger.info(f"[VALIDATOR] currency - PASSED: '{v}'")
        return v

    @field_validator('category', mode='before')
    @classmethod
    def validate_category(cls, v) -> str:
        """Validate category field and apply default"""
        import logging
        logger = logging.getLogger(__name__)

        # Handle None or empty string - apply default
        if v is None or v == '':
            logger.info(f"[VALIDATOR] category - No value provided, using default: 'unbudgeted'")
            return 'unbudgeted'

        # Convert to lowercase for case-insensitive matching
        v = str(v).lower().strip()
        logger.info(f"[VALIDATOR] category - Input: '{v}'")

        valid_categories = ['budgeted', 'unbudgeted']
        if v not in valid_categories:
            logger.error(f"[VALIDATOR] category - FAILED: Invalid value '{v}'")
            logger.error(f"  Valid categories: {valid_categories}")
            raise ValueError(f"Category must be one of {valid_categories}, got '{v}'")

        logger.info(f"[VALIDATOR] category - PASSED: '{v}'")
        return v

    @field_validator('priority')
    @classmethod
    def validate_priority(cls, v: str) -> str:
        """Validate priority field"""
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"[VALIDATOR] priority - Input: '{v}'")
        valid_priorities = ['low', 'medium', 'high', 'critical']
        if v not in valid_priorities:
            logger.error(f"[VALIDATOR] priority - FAILED: Invalid value '{v}'")
            logger.error(f"  Valid priorities: {valid_priorities}")
            raise ValueError(f"Priority must be one of {valid_priorities}, got '{v}'")
        logger.info(f"[VALIDATOR] priority - PASSED")
        return v

    @field_validator('proposal_no')
    @classmethod
    def validate_proposal_no(cls, v: Optional[str]) -> Optional[str]:
        """Validate proposal number format if provided"""
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"[VALIDATOR] proposal_no - Input: '{v}' (type: {type(v).__name__})")

        if v is not None and v.strip():  # Only validate if not empty
            import re
            # More flexible pattern: allows various formats
            # Examples: CPX-2024-01-001, CAPEX-2025-XXX, etc
            pattern = r'^[A-Z0-9\-]+$'
            if not re.match(pattern, v):
                logger.error(f"[VALIDATOR] proposal_no - FAILED: Invalid format '{v}'")
                logger.error(f"  Expected pattern: {pattern}")
                raise ValueError(
                    f"Invalid proposal number format '{v}'. Use uppercase letters, numbers, and hyphens only."
                )
        result = v if v and v.strip() else None
        logger.info(f"[VALIDATOR] proposal_no - PASSED: Result = '{result}'")
        return result

    @field_validator('total_budget')
    @classmethod
    def validate_total_budget(cls, v: Optional[Decimal]) -> Optional[Decimal]:
        """Validate total_budget field - allow None/0 or positive values"""
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"[VALIDATOR] total_budget - Input: {v} (type: {type(v).__name__ if v is not None else 'None'})")

        if v is None:
            logger.info(f"[VALIDATOR] total_budget - PASSED: None (field is optional)")
            return None

        if v < 0:
            logger.error(f"[VALIDATOR] total_budget - FAILED: Cannot be negative, got {v}")
            raise ValueError(f"Total budget cannot be negative, got {v}")

        logger.info(f"[VALIDATOR] total_budget - PASSED: {v}")
        return v

    @model_validator(mode='after')
    def validate_category_and_aop(self):
        """
        Validate department and AOP linking requirements:
        - Budgeted proposals: Must have AOP project ID (department comes from AOP)
        - Unbudgeted proposals: Will auto-resolve department (flexible validation)
        """
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"[VALIDATOR] category_and_aop - Category: '{self.category}', AOP Project ID: '{self.aop_project_id}', Department ID: '{self.department_id}', Department Name: '{self.department_name}'")

        if self.category == "budgeted" and not self.aop_project_id:
            logger.error(f"[VALIDATOR] category_and_aop - FAILED: Budgeted proposal requires AOP project ID")
            logger.error(f"  Category: {self.category}")
            logger.error(f"  AOP Project ID: {self.aop_project_id}")
            raise ValueError("AOP project ID is required for budgeted proposals. Either provide aop_project_id or change category to 'unbudgeted'")

        if self.category == "unbudgeted":
            if self.aop_project_id:
                # Just log a warning but don't fail - we'll ignore the AOP ID
                logger.warning(f"[VALIDATOR] category_and_aop - WARNING: Unbudgeted proposal has AOP project ID (will be ignored)")
                logger.warning(f"  Category: {self.category}")
                logger.warning(f"  AOP Project ID: {self.aop_project_id}")
                logger.warning(f"  The AOP project ID will be ignored for unbudgeted proposals")
                # Clear the AOP project ID for unbudgeted proposals
                self.aop_project_id = None

            # For unbudgeted proposals, we'll be flexible about department resolution
            # The service layer will handle smart department resolution
            if not self.department_id and not self.department_name:
                logger.info(f"[VALIDATOR] category_and_aop - INFO: No department specified, will be auto-resolved by service")

        logger.info(f"[VALIDATOR] category_and_aop - PASSED")
        return self

    class Config:
        title = "Create Proposal Request"
        description = "Contract for creating new CapEx proposals"
        json_schema_extra = {
            "example": {
                "name": "Data Center Expansion Phase 2",
                "description": "Expand data center capacity to support growing demand",
                "justification": "Current capacity at 85%, need to expand before reaching limit",
                "category": "budgeted",
                "aop_project_id": "550e8400-e29b-41d4-a716-446655440000",
                "amount": 50.0,
                "currency": "Lacs",
                "priority": "high",
                "cost_breakdown": {
                    "capex": {"FY26": 40.0},
                    "opex": {"FY26": 10.0}
                }
            }
        }


class UpdateProposalRequest(BaseRequest):
    """Contract for updating an existing proposal"""

    # All fields optional for partial updates
    name: Optional[str] = Field(
        None,
        min_length=3,
        max_length=255,
        description="Updated project name"
    )

    description: Optional[str] = Field(
        None,
        min_length=10,
        max_length=2000,
        description="Updated description"
    )

    justification: Optional[str] = Field(
        None,
        min_length=10,  # Reduced from 20 for MVP
        max_length=5000,
        description="Updated justification"
    )

    payback_roi: Optional[str] = Field(
        None,
        max_length=1000,
        description="Updated ROI details"
    )

    notes_for_approval: Optional[str] = Field(
        None,
        max_length=5000,
        description="Updated notes for approvers"
    )

    # Category and Linking
    category: Optional[str] = Field(
        None,
        description="Updated category"
    )

    aop_project_id: Optional[UUID] = Field(
        None,
        description="Updated AOP link"
    )

    department_id: Optional[UUID] = Field(
        None,
        description="Updated department ID"
    )

    # Budget Update (single currency - MVP approach)
    amount: Optional[Decimal] = Field(
        None,
        gt=0,
        description="Updated cost estimate in base currency"
    )

    cost_breakdown: Optional[Dict[str, Dict[str, float]]] = Field(
        None,
        description="Updated cost breakdown"
    )

    # Additional Fields
    priority: Optional[str] = Field(
        None,
        description="Updated priority"
    )

    expected_completion_date: Optional[datetime] = Field(
        None,
        description="Updated completion date"
    )

    # Project Management Fields
    pm_name: Optional[str] = Field(
        None,
        max_length=255,
        description="Updated Project Manager name"
    )
    proposed_start_date: Optional[datetime] = Field(
        None,
        description="Updated proposed start date"
    )
    proposed_end_date: Optional[datetime] = Field(
        None,
        description="Updated proposed end date"
    )
    total_budget: Optional[Decimal] = Field(
        None,
        description="Updated total project budget (uses same currency as amount field)"
    )

    # Cross-Utilization
    cross_util_type: Optional[str] = Field(
        None,
        description="Updated cross-utilization type: 'internal', 'external', or 'none'"
    )
    cross_util_initiator_selections: Optional[List[Dict[str, Any]]] = Field(
        None,
        description="Updated project selections for internal cross-utilization"
    )

    class Config:
        title = "Update Proposal Request"
        description = "Contract for updating existing proposals"


class ProposalListRequest(BaseRequest):
    """Contract for listing proposals with filters"""

    # Pagination
    page: int = Field(
        1,
        ge=1,
        description="Page number"
    )

    page_size: int = Field(
        20,
        ge=1,
        le=100,
        description="Items per page"
    )

    # Filters
    status: Optional[str] = Field(
        None,
        description="Filter by status"
    )

    category: Optional[str] = Field(
        None,
        description="Filter by category (budgeted/unbudgeted)"
    )

    priority: Optional[str] = Field(
        None,
        description="Filter by priority"
    )

    workspace_id: Optional[UUID] = Field(
        None,
        description="Filter by workspace"
    )

    aop_project_id: Optional[UUID] = Field(
        None,
        description="Filter by AOP project"
    )

    # Date filters
    created_after: Optional[datetime] = Field(
        None,
        description="Filter proposals created after this date"
    )

    created_before: Optional[datetime] = Field(
        None,
        description="Filter proposals created before this date"
    )

    # Budget filters (in base currency)
    min_budget: Optional[Decimal] = Field(
        None,
        description="Minimum budget amount"
    )

    max_budget: Optional[Decimal] = Field(
        None,
        description="Maximum budget amount"
    )

    # Sorting
    sort_by: str = Field(
        "created_at",
        description="Sort field: created_at, updated_at, budget_base, priority"
    )

    sort_order: str = Field(
        "desc",
        description="Sort order: asc or desc"
    )

    class Config:
        title = "Proposal List Request"
        description = "Contract for listing proposals with filters"


class ProposalSubmitRequest(BaseRequest):
    """Contract for submitting a proposal for approval"""

    comments: Optional[str] = Field(
        None,
        max_length=1000,
        description="Submission comments"
    )

    urgent: bool = Field(
        False,
        description="Mark as urgent approval needed"
    )

    class Config:
        title = "Proposal Submit Request"
        description = "Contract for submitting proposals for approval"


class ProposalApprovalRequest(BaseRequest):
    """Contract for approval actions on proposals"""

    action: str = Field(
        ...,
        description="Action: approve, reject, hold",
        example="approve"
    )

    comments: str = Field(
        ...,
        min_length=10,
        max_length=1000,
        description="Comments for the approval action"
    )

    conditions: Optional[List[str]] = Field(
        None,
        description="Optional conditions for approval"
    )

    escalate_to: Optional[UUID] = Field(
        None,
        description="User ID to escalate to (if action is escalate)"
    )

    class Config:
        title = "Proposal Approval Request"
        description = "Contract for approval actions"


class AttachmentUploadRequest(BaseRequest):
    """Contract for uploading attachments"""

    attachment_type: str = Field(
        "supporting",
        description="Type of attachment (quotation, invoice, technical_spec, etc.)"
    )

    description: Optional[str] = Field(
        None,
        max_length=500,
        description="File description"
    )

    class Config:
        title = "Attachment Upload Request"
        description = "Contract for uploading attachments to proposals"


# ============================================================================
# Response Contracts
# ============================================================================

class ProposalDetailResponse(BaseResponse):
    """Streamlined UI-focused detailed proposal response"""

    # ========== Core Fields ==========
    id: str  # String for UI consistency
    proposal_no: str
    name: str
    description: str
    justification: str
    payback_roi: Optional[str] = None
    notes_for_approval: Optional[str] = None

    # ========== Status & Priority ==========
    status: str
    status_semantic: str
    status_display: str
    priority: str
    priority_display: str
    priority_semantic: str

    # ========== Category & Budget ==========
    category_label: str
    is_budgeted: bool
    fiscal_year_display: str

    # ========== Organization ==========
    department_name: str
    workspace_name: str
    aop_project_name: Optional[str] = None

    # ========== Financial Display ==========
    amount_display: str
    capex_display: str
    opex_display: str
    total_cost_display: str

    # Cost breakdown for UI charts
    cost_breakdown_display: Optional[Dict[str, Any]] = Field(
        None,
        description="UI-formatted cost breakdown"
    )

    # ========== People ==========
    requester_name: Optional[str] = None
    requester_email: Optional[str] = None
    requester_avatar: Optional[str] = None

    submitter_name: Optional[str] = None
    submitter_email: Optional[str] = None

    approver_name: Optional[str] = None
    approver_email: Optional[str] = None
    approval_notes: Optional[str] = None
    rejection_reason: Optional[str] = None

    # ========== Dates ==========
    created_at_display: str
    created_at_relative: str
    updated_at_display: str
    updated_at_relative: str

    submitted_at_display: Optional[str] = None
    submitted_at_relative: Optional[str] = None

    approved_at_display: Optional[str] = None
    approved_at_relative: Optional[str] = None

    expected_completion_display: Optional[str] = None

    # ========== Workflow ==========
    workflow_run_id: Optional[str] = None
    workflow_status_semantic: str
    current_step_name: Optional[str] = None
    next_step_name: Optional[str] = None
    workflow_steps: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Workflow steps for UI display"
    )

    # ========== Attachments ==========
    has_attachments: bool
    attachment_count: int
    attachments: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Attachment list for UI"
    )

    # ========== Actions ==========
    available_actions: List[str] = Field(
        default_factory=list,
        description="Actions available to current user"
    )
    is_editable: bool
    is_deletable: bool
    is_submittable: bool
    is_approvable: bool

    # ========== Metrics ==========
    tat_display: Optional[str] = None
    submission_count: int = 0
    revision_count: int = 0

    # ========== Vendor Information ==========
    vendor_name: Optional[str] = None
    vendor_contact: Optional[str] = None
    has_vendor_details: bool = False


class ProposalResponse(TimestampedContract):
    """Legacy proposal response - kept for backward compatibility"""

    # Core Fields
    id: UUID = Field(
        ...,
        description="Unique proposal identifier"
    )

    account_id: UUID = Field(
        ...,
        description="Account ID for multi-tenancy"
    )

    proposal_no: str = Field(
        ...,
        description="Human-readable proposal number",
        example="CPX-2024-01-AB123"
    )

    # Basic Information
    name: str = Field(
        ...,
        description="Project name"
    )

    description: Optional[str] = Field(
        None,
        description="Project description"
    )

    justification: Optional[str] = Field(
        None,
        description="Business justification"
    )

    payback_roi: Optional[str] = Field(
        None,
        description="ROI details"
    )

    instructions: Optional[str] = Field(
        None,
        description="Implementation instructions and notes"
    )

    notes_for_approval: Optional[str] = Field(
        None,
        description="Special notes for approvers"
    )

    # Project Management Fields
    pm_name: Optional[str] = Field(
        None,
        description="Project Manager name"
    )

    proposed_start_date: Optional[datetime] = Field(
        None,
        description="Proposed project start date"
    )

    proposed_end_date: Optional[datetime] = Field(
        None,
        description="Proposed project end date"
    )

    total_budget: Optional[Decimal] = Field(
        None,
        description="Total project budget (uses same currency as amount field)"
    )

    # Category and Status
    category: str = Field(
        ...,
        description="Category: budgeted or unbudgeted"
    )

    status: str = Field(
        ...,
        description="Current proposal status"
    )

    priority: str = Field(
        ...,
        description="Proposal priority"
    )

    # Workspace and Department
    workspace_id: UUID = Field(
        ...,
        description="Workspace ID"
    )

    workspace_name: Optional[str] = Field(
        None,
        description="Workspace/Department name"
    )

    department_id: Optional[UUID] = Field(
        None,
        description="Department ID"
    )

    fiscal_year: Optional[int] = Field(
        None,
        description="Fiscal year for the proposal"
    )

    # AOP Linking
    aop_project_id: Optional[UUID] = Field(
        None,
        description="Linked AOP project ID"
    )

    aop_project_name: Optional[str] = Field(
        None,
        description="Linked AOP project name"
    )

    is_budgeted: bool = Field(
        False,
        description="Whether proposal is linked to AOP"
    )

    # Multi-Currency Budget
    currency: str = Field(
        ...,
        description="Original request currency"
    )

    # Financial amount
    amount: Optional[Decimal] = Field(
        None,
        description="Proposal amount in the configured display unit (e.g., Lacs)"
    )
    amount_abs: Optional[Decimal] = Field(
        None,
        description="Proposal amount converted to absolute rupees"
    )
    amount_display_value: Optional[Decimal] = Field(
        None,
        description="Proposal amount in the display unit as a numeric value"
    )
    amount_currency_unit: Optional[str] = Field(
        None,
        description="Display unit used for the amount (e.g., LACS, CR)"
    )
    total_capex_abs: Optional[Decimal] = Field(
        None,
        description="CapEx amount converted to absolute rupees"
    )
    total_capex_display_value: Optional[Decimal] = Field(
        None,
        description="CapEx amount in display units"
    )
    total_capex_currency_unit: Optional[str] = Field(
        None,
        description="Display unit used for CapEx"
    )
    total_opex_abs: Optional[Decimal] = Field(
        None,
        description="OpEx amount converted to absolute rupees"
    )
    total_opex_display_value: Optional[Decimal] = Field(
        None,
        description="OpEx amount in display units"
    )
    total_opex_currency_unit: Optional[str] = Field(
        None,
        description="Display unit used for OpEx"
    )
    total_cost_abs: Optional[Decimal] = Field(
        None,
        description="Total cost converted to absolute rupees"
    )
    total_cost_display_value: Optional[Decimal] = Field(
        None,
        description="Total cost in display units"
    )
    total_cost_currency_unit: Optional[str] = Field(
        None,
        description="Display unit used for total cost"
    )

    # Cost Breakdown (in base currency)
    cost_breakdown: Optional[Dict[str, Dict[str, float]]] = Field(
        None,  # Make optional for MVP
        description="Cost breakdown in BASE CURRENCY"
    )

    # Submission and Approval
    submitted_by: Optional[UUID] = Field(
        None,
        description="Submitter user ID"
    )

    submitter_name: Optional[str] = Field(
        None,
        description="Submitter name"
    )

    submitted_at: Optional[datetime] = Field(
        None,
        description="Submission timestamp"
    )

    submission_count: int = Field(
        0,
        description="Number of times proposal has been submitted"
    )

    approved_by: Optional[UUID] = Field(
        None,
        description="Approver user ID"
    )

    approver_name: Optional[str] = Field(
        None,
        description="Approver name"
    )

    approved_at: Optional[datetime] = Field(
        None,
        description="Approval timestamp"
    )

    approval_notes: Optional[str] = Field(
        None,
        description="Approval notes"
    )

    rejection_reason: Optional[str] = Field(
        None,
        description="Rejection reason if rejected"
    )

    # Additional Information
    expected_completion_date: Optional[datetime] = Field(
        None,
        description="Expected completion date"
    )

    vendor_details: Dict[str, Any] = Field(
        default_factory=dict,
        description="Vendor information"
    )

    # Attachments
    attachment_count: int = Field(
        0,
        description="Number of attachments"
    )

    has_attachments: bool = Field(
        False,
        description="Whether proposal has attachments"
    )

    attachments: List["AttachmentResponse"] = Field(
        default_factory=list,
        description="List of attachments"
    )

    # Workflow
    workflow_definition_id: Optional[UUID] = Field(
        None,
        description="Workflow definition ID (template for the workflow)"
    )

    workflow_run_id: Optional[UUID] = Field(
        None,
        description="Current workflow run ID (active workflow execution)"
    )

    workflow_state: Dict[str, Any] = Field(
        default_factory=dict,
        description="Current workflow state"
    )

    # Computed Flags
    is_approved: bool = Field(
        False,
        description="Whether proposal is approved"
    )

    is_editable: bool = Field(
        True,
        description="Whether proposal can be edited"
    )

    # Version Information (for versioned entities)
    version: Optional[int] = Field(
        None,
        description="Version number for tracking changes"
    )

    version_number: Optional[int] = Field(
        None,
        description="Sequential version number"
    )

    version_tag: Optional[str] = Field(
        None,
        description="Version tag or label"
    )

    version_type: Optional[str] = Field(
        None,
        description="Type of version (major, minor, patch)"
    )

    parent_version_id: Optional[UUID] = Field(
        None,
        description="Parent version ID for tracking history"
    )

    # Soft Delete
    deleted_at: Optional[datetime] = Field(
        None,
        description="Soft delete timestamp"
    )

    @classmethod
    def from_entity(cls, entity):
        """Create response from CapExProposal entity"""
        from decimal import Decimal

        return cls(
            id=entity.id,
            account_id=entity.account_id,
            proposal_no=entity.proposal_no or f"CPX-{entity.id.hex[:8].upper()}",
            name=entity.name,  # Entity field is 'name' not 'title'
            description=entity.description,
            justification=entity.justification,
            payback_roi=entity.payback_roi,
            instructions=entity.notes_for_approval if hasattr(entity, 'notes_for_approval') else None,
            notes_for_approval=entity.notes_for_approval if hasattr(entity, 'notes_for_approval') else None,
            category=entity.category,
            status=entity.status,
            priority=entity.priority,
            workspace_id=entity.workspace_id,
            workspace_name=None,  # TODO: Load from relationship
            department_id=entity.department_id if hasattr(entity, 'department_id') else None,
            fiscal_year=entity.fiscal_year if hasattr(entity, 'fiscal_year') else None,
            aop_project_id=entity.aop_project_id,
            aop_project_name=None,  # TODO: Load from relationship
            is_budgeted=entity.category == 'budgeted',
            currency=entity.currency or 'INR',
            amount=entity.amount,
            cost_breakdown=entity.cost_breakdown if hasattr(entity, 'cost_breakdown') else None,
            submitted_by=entity.submitted_by if hasattr(entity, 'submitted_by') else None,
            submitter_name=None,  # TODO: Load from relationship
            submitted_at=entity.submitted_at if hasattr(entity, 'submitted_at') else None,
            submission_count=entity.submission_count if hasattr(entity, 'submission_count') else 0,
            approved_by=entity.approved_by if hasattr(entity, 'approved_by') else None,
            approver_name=None,  # TODO: Load from relationship
            approved_at=entity.approved_at if hasattr(entity, 'approved_at') else None,
            approval_notes=entity.approval_notes if hasattr(entity, 'approval_notes') else None,
            rejection_reason=entity.rejection_reason if hasattr(entity, 'rejection_reason') else None,
            expected_completion_date=None,  # Field doesn't exist in entity
            vendor_details={},
            attachment_count=0,
            has_attachments=False,
            attachments=[],
            workflow_definition_id=entity.workflow_definition_id if hasattr(entity, 'workflow_definition_id') else None,
            workflow_run_id=entity.workflow_run_id if hasattr(entity, 'workflow_run_id') else None,
            workflow_state=entity.workflow_state if hasattr(entity, 'workflow_state') and entity.workflow_state else {},
            is_approved=entity.status == 'approved',
            is_editable=entity.status in ['draft', 'pending'],
            # Version fields
            version=entity.version if hasattr(entity, 'version') else None,
            version_number=entity.version_number if hasattr(entity, 'version_number') else None,
            version_tag=entity.version_tag if hasattr(entity, 'version_tag') else None,
            version_type=entity.version_type if hasattr(entity, 'version_type') else None,
            parent_version_id=entity.parent_version_id if hasattr(entity, 'parent_version_id') else None,
            # Soft delete
            deleted_at=entity.deleted_at if hasattr(entity, 'deleted_at') else None,
            # Timestamps
            created_at=entity.created_at,
            updated_at=entity.updated_at
        )

    class Config:
        title = "Proposal Response"
        description = "Complete proposal data response"


class ProposalListItemResponse(BaseResponse):
    """Streamlined UI-focused proposal list item response"""

    # ========== Core Fields ==========
    id: str  # String for UI consistency
    proposal_no: str
    name: str
    description: Optional[str] = None
    justification: Optional[str] = Field(
        None,
        description="Business justification for the expenditure"
    )
    payback_roi: Optional[str] = Field(
        None,
        description="Payback period and ROI details"
    )
    notes_for_approval: Optional[str] = Field(
        None,
        description="Special notes or instructions for approvers"
    )

    # ========== Status & Priority ==========
    status: str
    status_semantic: str = Field(
        ...,
        description="Semantic status for UI styling (success, warning, error, info)"
    )
    status_display: str = Field(
        ...,
        description="Human-readable status display"
    )
    priority: str
    priority_display: str = Field(
        ...,
        description="Human-readable priority label"
    )
    priority_semantic: str = Field(
        ...,
        description="Semantic priority for UI styling (critical, high, medium, low)"
    )
    category: str = Field(
        "budgeted",
        description="Category of proposal (budgeted or unbudgeted)"
    )

    # ========== Category & Budget ==========
    category_label: str = Field(
        ...,
        description="Human-readable category (Budgeted/Unbudgeted)"
    )
    is_budgeted: bool
    fiscal_year_display: str = Field(
        ...,
        description="Fiscal year display (e.g., 'FY25')"
    )

    # ========== Organization ==========
    department_id: Optional[str] = Field(
        None,
        description="Primary department ID"
    )
    department_name: Optional[str] = None
    department_ids: List[str] = Field(
        default_factory=list,
        description="List of department IDs for multi-department support"
    )
    department_names: List[str] = Field(
        default_factory=list,
        description="List of department names for multi-department support"
    )
    workspace_name: Optional[str] = None
    aop_project_id: Optional[str] = Field(
        None,
        description="AOP Project ID (for budgeted proposals)"
    )
    aop_project_name: Optional[str] = None

    # ========== Financial Data ==========
    # Raw values for calculations/sorting
    amount: float = Field(
        ...,
        description="Raw amount value"
    )
    amount_abs: Optional[Decimal] = Field(
        None,
        description="Amount converted to absolute rupees"
    )
    amount_display_value: Optional[Decimal] = Field(
        None,
        description="Amount value in the display unit (e.g., Lacs)"
    )
    amount_currency_unit: Optional[str] = Field(
        None,
        description="Display unit used for the amount (e.g., LACS, CR)"
    )
    total_capex: float = Field(
        ...,
        description="Raw CapEx value"
    )
    total_capex_abs: Optional[Decimal] = Field(
        None,
        description="CapEx amount converted to absolute rupees"
    )
    total_capex_display_value: Optional[Decimal] = Field(
        None,
        description="CapEx amount in display units"
    )
    total_capex_currency_unit: Optional[str] = Field(
        None,
        description="Display unit used for CapEx"
    )
    total_opex: float = Field(
        ...,
        description="Raw OpEx value"
    )
    total_opex_abs: Optional[Decimal] = Field(
        None,
        description="OpEx amount converted to absolute rupees"
    )
    total_opex_display_value: Optional[Decimal] = Field(
        None,
        description="OpEx amount in display units"
    )
    total_opex_currency_unit: Optional[str] = Field(
        None,
        description="Display unit used for OpEx"
    )
    currency: str = Field(
        "Lacs",
        description="Currency code for the budget amount"
    )
    cost_breakdown: Optional[Dict[str, Any]] = Field(
        None,
        description="Cost breakdown by type and fiscal year"
    )

    # Formatted display values
    amount_display: str = Field(
        ...,
        description="Formatted amount with currency (e.g., '₹30.0 L')"
    )
    amount_display_full: str = Field(
        ...,
        description="Full formatted amount (e.g., '₹30,00,000')"
    )
    total_cost_abs: Optional[Decimal] = Field(
        None,
        description="Total cost converted to absolute rupees"
    )
    total_cost_display_value: Optional[Decimal] = Field(
        None,
        description="Total cost in display units"
    )
    total_cost_currency_unit: Optional[str] = Field(
        None,
        description="Display unit used for total cost"
    )
    capex_display: str = Field(
        ...,
        description="Formatted CapEx amount"
    )
    opex_display: str = Field(
        ...,
        description="Formatted OpEx amount"
    )
    total_cost_display: str = Field(
        ...,
        description="Formatted total cost"
    )

    # ========== Budget Allocation (from AOP Project) ==========
    budget_available: Optional[float] = Field(
        None,
        description="Available budget from AOP project allocation"
    )
    budget_allocated: Optional[float] = Field(
        None,
        description="Already allocated budget from AOP project"
    )
    budget_reserved: Optional[float] = Field(
        None,
        description="Reserved/locked budget from AOP project"
    )
    budget_available_display: Optional[str] = Field(
        None,
        description="Formatted available budget"
    )
    budget_allocated_display: Optional[str] = Field(
        None,
        description="Formatted allocated budget"
    )
    budget_reserved_display: Optional[str] = Field(
        None,
        description="Formatted reserved budget"
    )
    budget_available_abs: Optional[Decimal] = Field(
        None,
        description="Budget available converted to absolute rupees"
    )
    budget_available_display_value: Optional[Decimal] = Field(
        None,
        description="Budget available in display units"
    )
    budget_available_currency_unit: Optional[str] = Field(
        None,
        description="Display unit used for budget available"
    )
    budget_allocated_abs: Optional[Decimal] = Field(
        None,
        description="Budget allocated converted to absolute rupees"
    )
    budget_allocated_display_value: Optional[Decimal] = Field(
        None,
        description="Budget allocated in display units"
    )
    budget_allocated_currency_unit: Optional[str] = Field(
        None,
        description="Display unit used for budget allocated"
    )
    budget_reserved_abs: Optional[Decimal] = Field(
        None,
        description="Budget reserved converted to absolute rupees"
    )
    budget_reserved_display_value: Optional[Decimal] = Field(
        None,
        description="Budget reserved in display units"
    )
    budget_reserved_currency_unit: Optional[str] = Field(
        None,
        description="Display unit used for budget reserved"
    )
    budget_available_abs: Optional[Decimal] = Field(
        None,
        description="Budget available converted to absolute rupees"
    )
    budget_available_display_value: Optional[Decimal] = Field(
        None,
        description="Budget available in display units"
    )
    budget_available_currency_unit: Optional[str] = Field(
        None,
        description="Display unit used for budget available"
    )
    budget_allocated_abs: Optional[Decimal] = Field(
        None,
        description="Budget allocated converted to absolute rupees"
    )
    budget_allocated_display_value: Optional[Decimal] = Field(
        None,
        description="Budget allocated in display units"
    )
    budget_allocated_currency_unit: Optional[str] = Field(
        None,
        description="Display unit used for budget allocated"
    )
    budget_reserved_abs: Optional[Decimal] = Field(
        None,
        description="Budget reserved converted to absolute rupees"
    )
    budget_reserved_display_value: Optional[Decimal] = Field(
        None,
        description="Budget reserved in display units"
    )
    budget_reserved_currency_unit: Optional[str] = Field(
        None,
        description="Display unit used for budget reserved"
    )

    # ========== People ==========
    submitted_by: Optional[str] = Field(
        None,
        description="UUID of the user who submitted the proposal"
    )
    submitted_by_name: Optional[str] = Field(
        None,
        description="Name of the user who submitted the proposal"
    )
    requester_name: Optional[str] = Field(
        None,
        description="Name of proposal creator (None if user not found)"
    )
    approver_name: Optional[str] = None

    # ========== Dates ==========
    # Raw timestamps (ISO format)
    created_at: datetime = Field(
        ...,
        description="Creation timestamp (ISO format)"
    )
    updated_at: datetime = Field(
        ...,
        description="Last update timestamp (ISO format)"
    )
    submitted_at: Optional[datetime] = Field(
        None,
        description="Submission timestamp (ISO format)"
    )
    approved_at: Optional[datetime] = Field(
        None,
        description="Approval timestamp (ISO format)"
    )

    # Formatted display values
    created_at_display: str = Field(
        ...,
        description="Formatted creation date (DD/MM/YYYY)"
    )
    created_at_relative: str = Field(
        ...,
        description="Relative time (e.g., '2 days ago')"
    )
    updated_at_display: str = Field(
        ...,
        description="Formatted update date (DD/MM/YYYY)"
    )
    updated_at_relative: str = Field(
        ...,
        description="Relative time since update"
    )
    submitted_at_display: Optional[str] = None
    submitted_at_relative: Optional[str] = None
    approved_at_display: Optional[str] = None
    approved_at_relative: Optional[str] = None

    # ========== Workflow Progress ==========
    workflow_run_id: Optional[str] = Field(
        None,
        description="Workflow run ID if workflow exists"
    )
    current_step_name: Optional[str] = Field(
        None,
        description="Name of current workflow step"
    )

    # ========== Metrics ==========
    tat_display: Optional[str] = Field(
        None,
        description="Turn around time display (e.g., '5 days')"
    )
    submission_count: int = Field(
        0,
        description="Number of submissions"
    )

    # ========== Flags ==========
    has_attachments: bool = Field(
        False,
        description="Has attachments"
    )
    attachment_count: int = Field(
        0,
        description="Number of attachments"
    )
    is_editable: bool = Field(
        True,
        description="Can be edited by current user"
    )
    is_locked: bool = Field(
        False,
        description="Whether the proposal is locked (from LockedMixin)"
    )
    is_urgent: bool = Field(
        False,
        description="Marked as urgent"
    )
    has_notes: bool = Field(
        False,
        description="Has approval notes"
    )

    # ========== Cross-Utilization ==========
    cross_util_type: Optional[str] = Field(
        None,
        description="Cross-utilization type: 'internal', 'external', or 'none'"
    )
    cross_util_initiator_selections: Optional[List[Dict[str, Any]]] = Field(
        None,
        description="Project selections for internal cross-utilization"
    )

    class Config:
        title = "Proposal List Item"
        description = "Lightweight proposal for list views"


class ProposalListResponse(BaseResponse):
    """Contract for paginated proposal list"""

    items: List[ProposalListItemResponse] = Field(
        ...,
        description="List of proposals"
    )

    total: int = Field(
        ...,
        description="Total number of proposals"
    )

    page: int = Field(
        ...,
        description="Current page number"
    )

    page_size: int = Field(
        ...,
        description="Items per page"
    )

    total_pages: int = Field(
        ...,
        description="Total number of pages"
    )

    has_next: bool = Field(
        ...,
        description="Whether there's a next page"
    )

    has_prev: bool = Field(
        ...,
        description="Whether there's a previous page"
    )

    class Config:
        title = "Proposal List Response"
        description = "Paginated list of proposals"


class DashboardMetricsResponse(BaseResponse):
    """Contract for dashboard metrics"""

    # Currency Info
    base_currency: str = Field(
        ...,
        description="Account's base currency for all totals"
    )

    # Counts by Status
    total_proposals: int = Field(
        ...,
        description="Total number of proposals"
    )

    draft_count: int = Field(
        0,
        description="Number of draft proposals"
    )

    pending_approval_count: int = Field(
        0,
        description="Number pending approval"
    )

    approved_count: int = Field(
        0,
        description="Number approved"
    )

    rejected_count: int = Field(
        0,
        description="Number rejected"
    )

    on_hold_count: int = Field(
        0,
        description="Number on hold"
    )

    # Budget Totals (in base currency)
    total_budget_requested: Decimal = Field(
        ...,
        description="Total budget requested in BASE CURRENCY"
    )

    total_budget_approved: Decimal = Field(
        ...,
        description="Total budget approved in BASE CURRENCY"
    )

    total_budget_pending: Decimal = Field(
        ...,
        description="Total budget pending approval in BASE CURRENCY"
    )

    # Category Breakdown
    budgeted_count: int = Field(
        0,
        description="Number of budgeted proposals"
    )

    unbudgeted_count: int = Field(
        0,
        description="Number of unbudgeted proposals"
    )

    # Recent Activity
    recent_submissions: int = Field(
        0,
        description="Proposals submitted in last 7 days"
    )

    recent_approvals: int = Field(
        0,
        description="Proposals approved in last 7 days"
    )

    # Approval Metrics
    average_approval_days: Optional[float] = Field(
        None,
        description="Average days to approval"
    )

    approval_rate: Optional[float] = Field(
        None,
        description="Approval rate percentage"
    )

    class Config:
        title = "Dashboard Metrics"
        description = "Dashboard summary metrics"


class AttachmentResponse(BaseResponse):
    """Contract for attachment response"""

    id: UUID = Field(
        ...,
        description="Attachment ID"
    )

    proposal_id: UUID = Field(
        ...,
        description="Parent proposal ID"
    )

    file_name: str = Field(
        ...,
        description="Original file name"
    )

    file_extension: str = Field(
        ...,
        description="File extension"
    )

    mime_type: str = Field(
        ...,
        description="MIME type"
    )

    file_size: int = Field(
        ...,
        description="File size in bytes"
    )

    attachment_type: str = Field(
        ...,
        description="Type of attachment (quotation, invoice, technical_spec, etc.)"
    )

    description: Optional[str] = Field(
        None,
        description="File description"
    )

    status: str = Field(
        ...,
        description="Attachment status (uploaded, available, failed, etc.)"
    )

    uploaded_by: UUID = Field(
        ...,
        description="Uploader user ID"
    )

    uploader_name: str = Field(
        ...,
        description="Uploader name"
    )

    uploaded_at: datetime = Field(
        ...,
        description="Upload timestamp"
    )

    download_url: Optional[str] = Field(
        None,
        description="Presigned download URL"
    )

    is_image: bool = Field(
        False,
        description="Whether file is an image"
    )

    is_document: bool = Field(
        False,
        description="Whether file is a document"
    )

    class Config:
        title = "Attachment Response"
        description = "Attachment details"


# ============================================================================
# Error Response Contracts
# ============================================================================

class ErrorResponse(BaseResponse):
    """Standard error response"""

    detail: str = Field(
        ...,
        description="Error message"
    )

    code: Optional[str] = Field(
        None,
        description="Error code"
    )

    field: Optional[str] = Field(
        None,
        description="Field that caused the error"
    )

    class Config:
        title = "Error Response"
        description = "Standard error response format"


class ValidationErrorResponse(BaseResponse):
    """Validation error response"""

    detail: str = Field(
        "Validation failed",
        description="Error message"
    )

    errors: List[Dict[str, Any]] = Field(
        ...,
        description="List of validation errors"
    )

    class Config:
        title = "Validation Error"
        description = "Validation error details"
