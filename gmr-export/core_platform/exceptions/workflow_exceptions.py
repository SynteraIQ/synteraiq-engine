"""
Workflow-specific exceptions for better error handling and debugging.

These exceptions provide detailed context for workflow failures and help
with debugging, monitoring, and user feedback.
"""

from typing import Optional, Dict, Any, Set
from uuid import UUID


# =============================================================================
# Temporal Error Codes
# =============================================================================
# These error codes are returned by workflow services when Temporal operations fail.
# They are used to determine appropriate HTTP status codes (400 vs 500).

class TemporalErrorCodes:
    """Standardized error codes for Temporal workflow operations."""

    # Workflow state errors (business errors - return 400)
    WORKFLOW_ALREADY_COMPLETED = "WORKFLOW_ALREADY_COMPLETED"
    WORKFLOW_NOT_FOUND = "WORKFLOW_NOT_FOUND"

    # Temporal communication errors (business errors - return 400)
    TEMPORAL_RPC_ERROR = "TEMPORAL_RPC_ERROR"
    TEMPORAL_ID_MISSING = "TEMPORAL_ID_MISSING"

    # All business errors that should return 400 instead of 500
    BUSINESS_ERRORS: Set[str] = {
        WORKFLOW_ALREADY_COMPLETED,
        WORKFLOW_NOT_FOUND,
        TEMPORAL_RPC_ERROR,
        TEMPORAL_ID_MISSING,
    }

    @classmethod
    def is_business_error(cls, error_code: str) -> bool:
        """Check if an error code represents a business error (should return 400)."""
        return error_code in cls.BUSINESS_ERRORS


class WorkflowException(Exception):
    """Base exception for all workflow-related errors."""
    
    def __init__(
        self,
        message: str,
        error_code: str = "WORKFLOW_ERROR",
        details: Optional[Dict[str, Any]] = None,
        workflow_id: Optional[UUID] = None,
        step_id: Optional[UUID] = None
    ):
        self.message = message
        self.error_code = error_code
        self.details = details or {}
        self.workflow_id = workflow_id
        self.step_id = step_id
        super().__init__(self.message)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert exception to dictionary for API responses."""
        return {
            "error": self.error_code,
            "message": self.message,
            "details": self.details,
            "workflow_id": str(self.workflow_id) if self.workflow_id else None,
            "step_id": str(self.step_id) if self.step_id else None
        }


class WorkflowNotFoundException(WorkflowException):
    """Raised when a workflow or workflow definition is not found."""
    
    def __init__(self, workflow_id: UUID, workflow_type: str = "definition"):
        super().__init__(
            message=f"Workflow {workflow_type} not found: {workflow_id}",
            error_code="WORKFLOW_NOT_FOUND",
            details={"workflow_type": workflow_type},
            workflow_id=workflow_id
        )


class WorkflowAlreadyExistsException(WorkflowException):
    """Raised when attempting to create a duplicate workflow."""
    
    def __init__(self, name: str, workspace_id: UUID):
        super().__init__(
            message=f"Workflow '{name}' already exists in this workspace",
            error_code="WORKFLOW_DUPLICATE",
            details={"name": name, "workspace_id": str(workspace_id)}
        )


class WorkflowValidationException(WorkflowException):
    """Raised when workflow structure or data validation fails."""
    
    def __init__(
        self,
        message: str,
        validation_errors: Dict[str, Any],
        workflow_id: Optional[UUID] = None
    ):
        super().__init__(
            message=message,
            error_code="WORKFLOW_VALIDATION_FAILED",
            details={"validation_errors": validation_errors},
            workflow_id=workflow_id
        )


class WorkflowExecutionException(WorkflowException):
    """Raised when workflow execution fails."""
    
    def __init__(
        self,
        message: str,
        workflow_id: UUID,
        step_id: Optional[UUID] = None,
        error_type: str = "execution_failed"
    ):
        super().__init__(
            message=message,
            error_code="WORKFLOW_EXECUTION_FAILED",
            details={"error_type": error_type},
            workflow_id=workflow_id,
            step_id=step_id
        )


class WorkflowStateException(WorkflowException):
    """Raised when workflow is in invalid state for requested operation."""
    
    def __init__(
        self,
        message: str,
        current_state: str,
        expected_state: str,
        workflow_id: UUID
    ):
        super().__init__(
            message=message,
            error_code="WORKFLOW_INVALID_STATE",
            details={
                "current_state": current_state,
                "expected_state": expected_state
            },
            workflow_id=workflow_id
        )


class ApprovalException(WorkflowException):
    """Base exception for approval-related errors."""
    
    def __init__(
        self,
        message: str,
        error_code: str = "APPROVAL_ERROR",
        details: Optional[Dict[str, Any]] = None,
        approval_id: Optional[UUID] = None
    ):
        super().__init__(message, error_code, details)
        self.approval_id = approval_id


class ApprovalNotFoundException(ApprovalException):
    """Raised when approval request is not found."""
    
    def __init__(self, approval_id: UUID):
        super().__init__(
            message=f"Approval request not found: {approval_id}",
            error_code="APPROVAL_NOT_FOUND",
            approval_id=approval_id
        )


class UnauthorizedApprovalException(ApprovalException):
    """Raised when user is not authorized to approve."""
    
    def __init__(
        self,
        user_id: UUID,
        approval_id: UUID,
        reason: str = "User not in approver list"
    ):
        super().__init__(
            message=f"User {user_id} is not authorized to approve this request",
            error_code="APPROVAL_UNAUTHORIZED",
            details={"user_id": str(user_id), "reason": reason},
            approval_id=approval_id
        )


class ApprovalAlreadyProcessedException(ApprovalException):
    """Raised when approval has already been processed."""
    
    def __init__(
        self,
        approval_id: UUID,
        status: str,
        processed_by: UUID,
        processed_at: str
    ):
        super().__init__(
            message=f"Approval already {status}",
            error_code="APPROVAL_ALREADY_PROCESSED",
            details={
                "status": status,
                "processed_by": str(processed_by),
                "processed_at": processed_at
            },
            approval_id=approval_id
        )


class ThresholdExceededException(WorkflowException):
    """Raised when amount exceeds configured thresholds."""
    
    def __init__(
        self,
        amount: float,
        threshold: float,
        currency: str = "INR"
    ):
        super().__init__(
            message=f"Amount {currency} {amount:,.2f} exceeds threshold {currency} {threshold:,.2f}",
            error_code="THRESHOLD_EXCEEDED",
            details={
                "amount": amount,
                "threshold": threshold,
                "currency": currency
            }
        )


class WorkflowTemplateException(WorkflowException):
    """Base exception for template-related errors."""
    
    def __init__(
        self,
        message: str,
        template_id: Optional[UUID] = None,
        template_name: Optional[str] = None
    ):
        super().__init__(
            message=message,
            error_code="TEMPLATE_ERROR",
            details={
                "template_id": str(template_id) if template_id else None,
                "template_name": template_name
            }
        )


class TemplateNotFoundException(WorkflowTemplateException):
    """Raised when template is not found."""
    
    def __init__(self, template_id: UUID):
        super().__init__(
            message=f"Workflow template not found: {template_id}",
            template_id=template_id
        )


class TemplateVersionException(WorkflowTemplateException):
    """Raised when template version conflict occurs."""
    
    def __init__(
        self,
        template_name: str,
        current_version: str,
        requested_version: str
    ):
        super().__init__(
            message=f"Template version mismatch for {template_name}",
            template_name=template_name
        )
        self.details["current_version"] = current_version
        self.details["requested_version"] = requested_version