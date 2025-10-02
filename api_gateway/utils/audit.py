"""
Audit Logging Utility - Track all state changes for compliance

Provides structured audit logging for security and compliance.
"""

from datetime import datetime, timezone
from enum import Enum
import json
import logging
from typing import Any, Dict, Optional, Type
import asyncio
from uuid import UUID


class AuditAction(Enum):
    """Standard audit actions for tracking."""
    # Account actions
    ACCOUNT_CREATE = "account.create"
    ACCOUNT_UPDATE = "account.update"
    ACCOUNT_DELETE = "account.delete"

    # Authentication actions
    AUTH_LOGIN = "auth.login"
    AUTH_LOGOUT = "auth.logout"
    AUTH_FAILED = "auth.failed"
    AUTH_TOKEN_REFRESH = "auth.token_refresh"
    AUTH_PASSWORD_RESET_REQUEST = "auth.password_reset_request"
    AUTH_PASSWORD_RESET_CONFIRM = "auth.password_reset_confirm"
    AUTH_WORKSPACE_SWITCH = "auth.workspace_switch"

    # Proposal actions
    PROPOSAL_CREATE = "proposal.create"
    PROPOSAL_UPDATE = "proposal.update"
    PROPOSAL_DELETE = "proposal.delete"
    PROPOSAL_SUBMIT = "proposal.submit"
    PROPOSAL_APPROVE = "proposal.approve"
    PROPOSAL_REJECT = "proposal.reject"

    # Workflow actions
    WORKFLOW_START = "workflow.start"
    WORKFLOW_COMPLETE = "workflow.complete"
    WORKFLOW_CANCEL = "workflow.cancel"
    WORKFLOW_PAUSE = "workflow.pause"
    WORKFLOW_RESUME = "workflow.resume"

    # File actions
    FILE_UPLOAD = "file.upload"
    FILE_DOWNLOAD = "file.download"
    FILE_DELETE = "file.delete"

    # Permission actions
    PERMISSION_GRANT = "permission.grant"
    PERMISSION_REVOKE = "permission.revoke"

    # Role management actions
    ROLE_CREATE = "role.create"
    ROLE_UPDATE = "role.update"
    ROLE_DELETE = "role.delete"
    ROLE_ASSIGN = "role.assign"
    ROLE_REMOVE = "role.remove"

    # Data export actions
    DATA_EXPORT = "data.export"
    DATA_IMPORT = "data.import"


class AuditLogger:
    """
    Structured audit logger for compliance and security tracking.

    Usage:
        audit = AuditLogger()
        audit.log(
            action=AuditAction.PROPOSAL_CREATE,
            user_id=current_user.id,
            entity_type="proposal",
            entity_id=proposal.id,
            details={"amount": proposal.amount}
        )
    """

    def __init__(self, logger_name: str = "audit"):
        """
        Initialize audit logger.

        Args:
            logger_name: Name for the logger instance
        """
        self.logger = logging.getLogger(logger_name)
        # Ensure audit logs are always captured
        if not self.logger.handlers:
            handler = logging.StreamHandler()
            handler.setFormatter(
                logging.Formatter(
                    '%(asctime)s - AUDIT - %(message)s',
                    datefmt='%Y-%m-%d %H:%M:%S'
                )
            )
            self.logger.addHandler(handler)
            self.logger.setLevel(logging.INFO)

    def log(
        self,
        action: AuditAction,
        user_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None,
        entity_type: Optional[str] = None,
        entity_id: Optional[UUID] = None,
        details: Optional[Dict[str, Any]] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        request_id: Optional[str] = None,
        success: bool = True,
        error_message: Optional[str] = None
    ):
        """
        Log an audit event with structured data.

        Args:
            action: The action being performed
            user_id: ID of user performing action
            account_id: Account ID for multi-tenancy
            entity_type: Type[Any]of entity being acted upon
            entity_id: ID of entity being acted upon
            details: Additional details about the action
            ip_address: Client IP address
            user_agent: Client user agent
            request_id: Request tracking ID
            success: Whether action was successful
            error_message: Error message if failed
        """
        audit_entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": action.value,
            "success": success,
            "user_id": str(user_id) if user_id else None,
            "account_id": str(account_id) if account_id else None,
            "entity_type": entity_type,
            "entity_id": str(entity_id) if entity_id else None,
            "ip_address": ip_address,
            "user_agent": user_agent,
            "request_id": request_id,
            "details": details or {},
            "error_message": error_message
        }

        # Remove None values for cleaner logs
        audit_entry = {k: v for k, v in audit_entry.items() if v is not None}

        # Log as structured JSON
        self.logger.info(json.dumps(audit_entry))

    def log_success(
        self,
        action: AuditAction,
        message: str,
        **kwargs
    ):
        """
        Log a successful action.

        Args:
            action: The action performed
            message: Success message
            **kwargs: Additional audit fields
        """
        self.log(
            action=action,
            success=True,
            details={"message": message},
            **kwargs
        )

    def log_failure(
        self,
        action: AuditAction,
        error: str,
        **kwargs
    ):
        """
        Log a failed action.

        Args:
            action: The action attempted
            error: Error message
            **kwargs: Additional audit fields
        """
        self.log(
            action=action,
            success=False,
            error_message=error,
            **kwargs
        )

    def log_authentication(
        self,
        success: bool,
        email: str,
        ip_address: str,
        user_agent: Optional[str] = None,
        error: Optional[str] = None,
        user_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None,
        request_id: Optional[str] = None
    ):
        """Log authentication attempts."""
        self.log(
            action=AuditAction.AUTH_LOGIN if success else AuditAction.AUTH_FAILED,
            success=success,
            user_id=user_id,
            account_id=account_id,
            request_id=request_id,
            details={"email": email},
            ip_address=ip_address,
            user_agent=user_agent,
            error_message=error
        )

    async def log_authentication_async(
        self,
        success: bool,
        email: str,
        ip_address: str,
        user_agent: Optional[str] = None,
        error: Optional[str] = None,
        user_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None,
        request_id: Optional[str] = None
    ):
        """Async wrapper to log authentication without blocking request path."""
        await asyncio.to_thread(
            self.log_authentication,
            success,
            email,
            ip_address,
            user_agent,
            error,
            user_id,
            account_id,
            request_id
        )

    def log_data_access(
        self,
        user_id: UUID,
        entity_type: str,
        entity_id: UUID,
        action: str,
        fields_accessed: Optional[list] = None,
        **kwargs
    ):
        """Log data access for privacy compliance (GDPR, etc)."""
        details = {"access_type": action, "fields": fields_accessed}
        self.log(
            action=AuditAction.DATA_EXPORT if action == "export" else AuditAction.ACCOUNT_UPDATE,
            user_id=user_id,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details,
            **kwargs
        )


# Global audit logger instance
audit_logger = AuditLogger()


def audit_action(action: AuditAction):
    """
    Decorator to automatically audit function calls.

    Usage:
        @audit_action(AuditAction.PROPOSAL_CREATE)
        async def create_proposal(...):
            ...
    """
    def decorator(func) -> Any:
        async def wrapper(*args, **kwargs) -> Any:
            # Extract context from kwargs
            request_id = kwargs.get('request_id')
            current_user = kwargs.get('current_user')

            try:
                result = await func(*args, **kwargs)

                # Log success
                audit_logger.log_success(
                    action=action,
                    message=f"{func.__name__} completed successfully",
                    user_id=current_user.id if current_user else None,
                    request_id=request_id
                )

                return result

            except Exception as e:
                # Log failure
                audit_logger.log_failure(
                    action=action,
                    error=str(e),
                    user_id=current_user.id if current_user else None,
                    request_id=request_id
                )
                raise

        return wrapper
    return decorator
