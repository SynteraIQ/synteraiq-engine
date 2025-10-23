"""
Centralized Error Messages for CapEx Module

User-friendly, professional error messages that enhance the customer experience.
These messages provide clear guidance on what went wrong and how to fix it.

Usage:
    from core_platform.configuration.error_messages import CapExErrors

    raise BusinessException(
        message=CapExErrors.PROPOSAL_LOCKED,
        code="PROPOSAL_LOCKED"
    )
"""


class CapExErrors:
    """
    CapEx Module Error Messages

    Professional, user-friendly error messages for all CapEx operations.
    Each message clearly explains the issue and suggests a resolution.
    """

    # ============================================================================
    # Proposal Errors
    # ============================================================================

    # Validation Errors
    PROPOSAL_INVALID_AMOUNT = (
        "Proposal amount must be greater than zero. "
        "Please enter a valid amount for your capital expenditure request."
    )

    PROPOSAL_MISSING_TITLE = (
        "Proposal title is required. "
        "Please provide a descriptive title for your capital expenditure request."
    )

    PROPOSAL_MISSING_DESCRIPTION = (
        "Proposal description is required. "
        "Please provide details about the purpose and justification for this expenditure."
    )

    PROPOSAL_INVALID_FISCAL_YEAR = (
        "Invalid fiscal year. "
        "Please select a valid fiscal year for your proposal."
    )

    PROPOSAL_INVALID_CATEGORY = (
        "Invalid proposal category. "
        "Please select a valid category from the available options."
    )

    PROPOSAL_INVALID_PRIORITY = (
        "Invalid priority level. "
        "Please select a valid priority (Low, Medium, High, or Critical)."
    )

    # State Errors
    PROPOSAL_NOT_FOUND = (
        "Proposal not found. "
        "The requested proposal does not exist or you do not have permission to access it."
    )

    PROPOSAL_ALREADY_SUBMITTED = (
        "This proposal has already been submitted and cannot be edited. "
        "If you need to make changes, please contact your approver or create a new proposal."
    )

    PROPOSAL_ALREADY_APPROVED = (
        "This proposal has already been approved and cannot be modified. "
        "To make changes, please create a new proposal or request reversal from an administrator."
    )

    PROPOSAL_ALREADY_REJECTED = (
        "This proposal has been rejected. "
        "You can create a new proposal addressing the rejection feedback."
    )

    PROPOSAL_LOCKED = (
        "This proposal is currently locked for approval and cannot be edited. "
        "Please wait for the approval process to complete or contact the approver."
    )

    PROPOSAL_CANNOT_DELETE_APPROVED = (
        "Cannot delete an approved proposal. "
        "Approved proposals are archived for audit purposes. "
        "If this proposal is no longer needed, please contact an administrator."
    )

    PROPOSAL_CANNOT_DELETE_IN_APPROVAL = (
        "Cannot delete a proposal that is currently in the approval process. "
        "Please wait for approval to complete or withdraw the proposal first."
    )

    # Business Rule Errors
    PROPOSAL_MISSING_AOP_LINK = (
        "Budgeted proposals must be linked to an AOP (Annual Operating Plan) project. "
        "Please select an AOP project or change the proposal type to non-budgeted."
    )

    PROPOSAL_EXCEEDS_AOP_BUDGET = (
        "Proposal amount exceeds available AOP project budget. "
        "Please reduce the amount or link to a different AOP project with sufficient budget."
    )

    PROPOSAL_INVALID_AOP_PROJECT = (
        "The selected AOP project is invalid or inactive. "
        "Please select an active AOP project with available budget."
    )

    PROPOSAL_DEPARTMENT_MISMATCH = (
        "The selected AOP project belongs to a different department. "
        "Please select an AOP project from your department or change the proposal's department."
    )

    # Permission Errors
    PROPOSAL_NO_PERMISSION_EDIT = (
        "You do not have permission to edit this proposal. "
        "Only the proposal creator or administrators can make changes."
    )

    PROPOSAL_NO_PERMISSION_DELETE = (
        "You do not have permission to delete this proposal. "
        "Please contact an administrator if this proposal needs to be removed."
    )

    PROPOSAL_NO_PERMISSION_SUBMIT = (
        "You do not have permission to submit this proposal for approval. "
        "Please contact your manager or an administrator."
    )

    # ============================================================================
    # Approval Errors
    # ============================================================================

    APPROVAL_NOT_FOUND = (
        "Approval request not found. "
        "The approval may have been completed or you do not have permission to access it."
    )

    APPROVAL_ALREADY_COMPLETED = (
        "This approval has already been completed. "
        "No further action is required."
    )

    APPROVAL_NOT_ASSIGNED = (
        "You are not assigned to this approval. "
        "Only assigned approvers can approve or reject this request."
    )

    APPROVAL_MISSING_REASON = (
        "Approval decision requires a reason or note. "
        "Please provide feedback explaining your decision."
    )

    APPROVAL_INVALID_DECISION = (
        "Invalid approval decision. "
        "Please select either Approve or Reject."
    )

    APPROVAL_WORKFLOW_ERROR = (
        "An error occurred in the approval workflow. "
        "Please contact an administrator or try again later."
    )

    APPROVAL_CANNOT_APPROVE_OWN = (
        "You cannot approve your own proposal. "
        "Proposals must be approved by a different user."
    )

    APPROVAL_CONDITIONS_NOT_MET = (
        "Approval conditions have not been met. "
        "Please ensure all required documents and information are provided."
    )

    # ============================================================================
    # AOP Project Errors
    # ============================================================================

    AOP_NOT_FOUND = (
        "AOP project not found. "
        "The requested project does not exist or you do not have permission to access it."
    )

    AOP_INVALID_YEAR = (
        "Invalid fiscal year for AOP project. "
        "Fiscal year must be a valid 4-digit year."
    )

    AOP_DUPLICATE_PROJECT_NO = (
        "An AOP project with this project number already exists. "
        "Please use a unique project number."
    )

    AOP_INVALID_BUDGET = (
        "Invalid budget amount. "
        "Budget must be greater than zero."
    )

    AOP_HAS_ACTIVE_PROPOSALS = (
        "Cannot delete AOP project with active proposals. "
        "Please complete or reassign all linked proposals before deleting this project."
    )

    AOP_UPLOAD_INVALID_FORMAT = (
        "Invalid file format. "
        "Please upload an Excel file (.xlsx, .xls) or CSV file (.csv)."
    )

    AOP_UPLOAD_FILE_TOO_LARGE = (
        "File size exceeds the maximum limit of 10MB. "
        "Please reduce the file size and try again."
    )

    AOP_UPLOAD_PARSING_ERROR = (
        "Error parsing AOP file. "
        "Please ensure the file follows the required format and contains valid data."
    )

    AOP_UPLOAD_MISSING_COLUMNS = (
        "Required columns are missing from the uploaded file. "
        "Please ensure all required columns are present: Project Number, Project Name, Department, Budget."
    )

    AOP_UPLOAD_INVALID_DATA = (
        "Invalid data in uploaded file. "
        "Please check the file for errors and ensure all values are in the correct format."
    )

    # ============================================================================
    # Document/Attachment Errors
    # ============================================================================

    ATTACHMENT_NOT_FOUND = (
        "Attachment not found. "
        "The requested file does not exist or has been deleted."
    )

    ATTACHMENT_FILE_TOO_LARGE = (
        "File size exceeds the maximum limit of 50MB. "
        "Please reduce the file size or split into multiple files."
    )

    ATTACHMENT_INVALID_TYPE = (
        "Invalid file type. "
        "Allowed file types: PDF, Word (.doc, .docx), Excel (.xls, .xlsx), Images (.jpg, .png), and ZIP files."
    )

    ATTACHMENT_UPLOAD_FAILED = (
        "File upload failed. "
        "Please check your connection and try again. If the problem persists, contact support."
    )

    ATTACHMENT_INTEGRITY_CHECK_FAILED = (
        "File integrity check failed. "
        "The uploaded file may be corrupted. Please try uploading again."
    )

    ATTACHMENT_VIRUS_DETECTED = (
        "Security scan detected potential threat in uploaded file. "
        "For security reasons, this file cannot be uploaded."
    )

    # ============================================================================
    # Budget Errors
    # ============================================================================

    BUDGET_INSUFFICIENT = (
        "Insufficient budget available. "
        "The requested amount exceeds the available budget for this period."
    )

    BUDGET_ALLOCATION_FAILED = (
        "Budget allocation failed. "
        "Please contact your finance team or administrator."
    )

    BUDGET_PERIOD_CLOSED = (
        "The budget period for this fiscal year is closed. "
        "No further allocations can be made for this period."
    )

    # ============================================================================
    # Workflow Errors
    # ============================================================================

    WORKFLOW_NOT_FOUND = (
        "Workflow not found. "
        "The workflow may have been deleted or you do not have permission to access it."
    )

    WORKFLOW_STEP_NOT_FOUND = (
        "Workflow step not found. "
        "The requested step does not exist in this workflow."
    )

    WORKFLOW_ALREADY_COMPLETED = (
        "This workflow has already been completed. "
        "No further action is required."
    )

    WORKFLOW_STEP_NOT_READY = (
        "This workflow step is not ready for execution. "
        "Please ensure all previous steps are completed first."
    )

    WORKFLOW_INVALID_TRANSITION = (
        "Invalid workflow transition. "
        "This action is not allowed in the current workflow state."
    )

    WORKFLOW_EXECUTION_FAILED = (
        "Workflow execution failed. "
        "Please contact an administrator or try again later."
    )

    # ============================================================================
    # General System Errors
    # ============================================================================

    SYSTEM_ERROR = (
        "An unexpected error occurred. "
        "Please try again later. If the problem persists, contact support with error reference: {error_id}"
    )

    DATABASE_ERROR = (
        "A database error occurred. "
        "Your data has not been saved. Please try again or contact support."
    )

    VALIDATION_ERROR = (
        "Validation failed. "
        "Please check the highlighted fields and correct any errors."
    )

    UNAUTHORIZED = (
        "You are not authorized to perform this action. "
        "Please contact your administrator if you believe you should have access."
    )

    FORBIDDEN = (
        "Access forbidden. "
        "You do not have the required permissions to access this resource."
    )

    NOT_FOUND = (
        "Resource not found. "
        "The requested item does not exist or you do not have permission to access it."
    )

    CONFLICT = (
        "A conflict occurred. "
        "The resource you are trying to modify has been changed by another user. Please refresh and try again."
    )

    RATE_LIMIT_EXCEEDED = (
        "Too many requests. "
        "Please wait a moment before trying again."
    )

    # ============================================================================
    # Multi-Currency Errors
    # ============================================================================

    CURRENCY_INVALID = (
        "Invalid currency code. "
        "Please select a valid currency from the supported list."
    )

    CURRENCY_CONVERSION_FAILED = (
        "Currency conversion failed. "
        "Unable to retrieve current exchange rates. Please try again later."
    )

    CURRENCY_MISMATCH = (
        "Currency mismatch. "
        "The proposal currency must match the AOP project currency or be convertible."
    )


class ErrorFormatter:
    """
    Utility class for formatting error messages with context
    """

    @staticmethod
    def format(message: str, **kwargs) -> str:
        """
        Format error message with context variables

        Args:
            message: Error message template
            **kwargs: Context variables to insert

        Returns:
            Formatted error message

        Example:
            formatted = ErrorFormatter.format(
                CapExErrors.SYSTEM_ERROR,
                error_id="ERR-12345"
            )
        """
        try:
            return message.format(**kwargs)
        except KeyError:
            # If placeholder is missing, return original message
            return message

    @staticmethod
    def with_details(message: str, details: list[str]) -> str:
        """
        Add detailed validation errors to a message

        Args:
            message: Main error message
            details: List of specific validation errors

        Returns:
            Message with details appended

        Example:
            error = ErrorFormatter.with_details(
                CapExErrors.VALIDATION_ERROR,
                ["Amount must be positive", "Title is required"]
            )
        """
        if not details:
            return message

        details_str = "\n".join(f"  • {detail}" for detail in details)
        return f"{message}\n\nDetails:\n{details_str}"


# ============================================================================
# Success Messages (for consistency)
# ============================================================================


class CapExSuccessMessages:
    """
    Success messages to complement error messages
    """

    PROPOSAL_CREATED = "Proposal created successfully. You can now submit it for approval."
    PROPOSAL_UPDATED = "Proposal updated successfully."
    PROPOSAL_DELETED = "Proposal deleted successfully."
    PROPOSAL_SUBMITTED = "Proposal submitted for approval. You will be notified when a decision is made."

    APPROVAL_APPROVED = "Proposal approved successfully. The next approval step has been initiated."
    APPROVAL_REJECTED = "Proposal rejected. The initiator has been notified."

    AOP_CREATED = "AOP project created successfully."
    AOP_UPDATED = "AOP project updated successfully."
    AOP_DELETED = "AOP project deleted successfully."
    AOP_UPLOADED = "AOP projects uploaded successfully. {count} projects imported."

    ATTACHMENT_UPLOADED = "File uploaded successfully."
    ATTACHMENT_DELETED = "File deleted successfully."
