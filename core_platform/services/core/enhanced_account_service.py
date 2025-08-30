"""
Enhanced Account Service - Clean Architecture Implementation

Demonstrates improved service layer patterns:
1. Input/Output DTOs for type safety and validation
2. Consistent result formatting 
3. Comprehensive error handling
4. Clear separation between input validation and business logic
5. Structured logging and monitoring
6. Testable service methods with predictable signatures
"""

from __future__ import annotations
from typing import Optional, Dict, Any, List, Union
from dataclasses import dataclass
from uuid import UUID
from datetime import datetime
from enum import Enum

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_service import BaseService
from core_platform.repositories import AccountRepository, UserRepository, WorkspaceRepository
from core_platform.entities.core.account import Account
from core_platform.entities.core.user import User
from core_platform.entities.core.workspace import Workspace
from core_platform.exceptions.business import (
    ValidationException,
    DuplicateResourceException,
    ResourceNotFoundException,
    BusinessException
)
from core_platform.utils.logging import get_logger, log_timing
from core_platform.utils.database import with_retry, DatabaseContext

logger = get_logger(__name__)


# ============================================================================
# Service DTOs (Data Transfer Objects)
# ============================================================================

@dataclass
class CreateAccountInput:
    """Input DTO for account creation"""
    name: str
    display_name: Optional[str] = None
    slug: Optional[str] = None
    description: Optional[str] = None
    admin_email: str = ""
    admin_first_name: str = ""
    admin_last_name: str = ""
    admin_password: Optional[str] = None
    default_workspace_name: Optional[str] = None
    request_id: Optional[str] = None

    def __post_init__(self):
        """Validate input data"""
        if not self.name or len(self.name.strip()) < 2:
            raise ValidationException("Account name must be at least 2 characters")
        
        if not self.admin_email or "@" not in self.admin_email:
            raise ValidationException("Valid admin email is required")
        
        if not self.admin_first_name or len(self.admin_first_name.strip()) < 1:
            raise ValidationException("Admin first name is required")
        
        if not self.admin_last_name or len(self.admin_last_name.strip()) < 1:
            raise ValidationException("Admin last name is required")

        # Normalize data
        self.name = self.name.strip()
        self.display_name = self.display_name.strip() if self.display_name else self.name
        self.admin_email = self.admin_email.lower().strip()
        self.admin_first_name = self.admin_first_name.strip()
        self.admin_last_name = self.admin_last_name.strip()


@dataclass
class UpdateAccountInput:
    """Input DTO for account updates"""
    name: Optional[str] = None
    display_name: Optional[str] = None
    description: Optional[str] = None
    request_id: Optional[str] = None

    def __post_init__(self):
        """Validate input data"""
        if self.name is not None and len(self.name.strip()) < 2:
            raise ValidationException("Account name must be at least 2 characters")
        
        # Normalize data
        if self.name:
            self.name = self.name.strip()
        if self.display_name:
            self.display_name = self.display_name.strip()


class OperationStatus(str, Enum):
    """Standard operation status values"""
    SUCCESS = "success"
    WARNING = "warning"
    ERROR = "error"
    PARTIAL = "partial"


@dataclass
class ServiceResult:
    """Standardized service result"""
    success: bool
    status: OperationStatus
    message: str
    data: Optional[Dict[str, Any]] = None
    errors: Optional[List[str]] = None
    warnings: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None

    @classmethod
    def success_result(
        cls, 
        message: str, 
        data: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> 'ServiceResult':
        """Create success result"""
        return cls(
            success=True,
            status=OperationStatus.SUCCESS,
            message=message,
            data=data,
            metadata=metadata
        )

    @classmethod
    def error_result(
        cls, 
        message: str, 
        errors: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> 'ServiceResult':
        """Create error result"""
        return cls(
            success=False,
            status=OperationStatus.ERROR,
            message=message,
            errors=errors or [message],
            metadata=metadata
        )

    @classmethod
    def warning_result(
        cls, 
        message: str, 
        data: Optional[Dict[str, Any]] = None,
        warnings: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> 'ServiceResult':
        """Create warning result"""
        return cls(
            success=True,
            status=OperationStatus.WARNING,
            message=message,
            data=data,
            warnings=warnings or [message],
            metadata=metadata
        )


# ============================================================================
# Enhanced Account Service
# ============================================================================

class EnhancedAccountService(BaseService):
    """
    Enhanced account service demonstrating clean architecture patterns.
    
    Key improvements over traditional services:
    1. Strong typing with DTOs
    2. Consistent result format
    3. Input validation at service boundary
    4. Predictable method signatures
    5. Comprehensive error handling
    6. Structured logging
    """

    def get_service_name(self) -> str:
        """Return service name for logging"""
        return "enhanced_account_service"

    # ========================================================================
    # Account Creation
    # ========================================================================

    @log_timing("create_account_with_admin")
    @with_retry(max_attempts=3)
    async def create_account_with_admin(self, input_dto: CreateAccountInput) -> ServiceResult:
        """
        Create account with admin user using clean architecture patterns.
        
        Args:
            input_dto: Validated input data transfer object
            
        Returns:
            ServiceResult with account creation outcome
        """
        logger.info(
            "Creating account with admin",
            extra={
                'account_name': input_dto.name,
                'admin_email': input_dto.admin_email,
                'operation': 'create_account_with_admin',
                'request_id': input_dto.request_id
            }
        )

        try:
            async with DatabaseContext() as session:
                account_repo = AccountRepository(session)
                user_repo = UserRepository(session)
                workspace_repo = WorkspaceRepository(session)

                # Check for existing account with same slug
                existing_account = await account_repo.get_by_slug(input_dto.slug or input_dto.name.lower())
                if existing_account:
                    logger.warning(f"Account slug already exists: {input_dto.slug or input_dto.name}")
                    return ServiceResult.error_result(
                        message="Account with this name already exists",
                        errors=["DUPLICATE_ACCOUNT_SLUG"],
                        metadata={"slug": input_dto.slug or input_dto.name.lower()}
                    )

                # Check for existing user with same email
                existing_user = await user_repo.get_by_email(input_dto.admin_email)
                if existing_user:
                    logger.warning(f"User email already exists: {input_dto.admin_email}")
                    return ServiceResult.error_result(
                        message="User with this email already exists",
                        errors=["DUPLICATE_USER_EMAIL"],
                        metadata={"email": input_dto.admin_email}
                    )

                # Create account
                account_data = {
                    "name": input_dto.name,
                    "display_name": input_dto.display_name,
                    "slug": input_dto.slug or input_dto.name.lower().replace(" ", "-"),
                    "description": input_dto.description,
                    "account_type": "business",
                    "status": "active"
                }
                
                account = await account_repo.create(account_data)
                logger.info(f"Account created: {account.id}")

                # Create admin user
                user_data = {
                    "email": input_dto.admin_email,
                    "first_name": input_dto.admin_first_name,
                    "last_name": input_dto.admin_last_name,
                    "password_hash": self._hash_password(input_dto.admin_password or self._generate_temp_password()),
                    "account_id": account.id,
                    "is_active": True,
                    "role": "admin"
                }
                
                admin_user = await user_repo.create(user_data)
                logger.info(f"Admin user created: {admin_user.id}")

                # Create default workspace
                workspace_name = input_dto.default_workspace_name or f"{input_dto.name} Workspace"
                workspace_data = {
                    "name": workspace_name,
                    "account_id": account.id,
                    "created_by": admin_user.id,
                    "is_active": True
                }
                
                workspace = await workspace_repo.create(workspace_data)
                logger.info(f"Default workspace created: {workspace.id}")

                # Prepare success result
                result_data = {
                    "account": {
                        "id": str(account.id),
                        "name": account.name,
                        "display_name": account.display_name,
                        "slug": account.slug
                    },
                    "admin_user": {
                        "id": str(admin_user.id),
                        "email": admin_user.email,
                        "name": f"{admin_user.first_name} {admin_user.last_name}"
                    },
                    "default_workspace": {
                        "id": str(workspace.id),
                        "name": workspace.name
                    }
                }

                metadata = {
                    "operation_duration": "measured_by_decorator",
                    "entities_created": ["account", "admin_user", "workspace"],
                    "request_id": input_dto.request_id
                }

                return ServiceResult.success_result(
                    message="Account created successfully with admin user and default workspace",
                    data=result_data,
                    metadata=metadata
                )

        except ValidationException as e:
            logger.warning(f"Validation error during account creation: {e}")
            return ServiceResult.error_result(
                message="Invalid input data",
                errors=[str(e)],
                metadata={"validation_error": True}
            )
        
        except DuplicateResourceException as e:
            logger.warning(f"Duplicate resource error: {e}")
            return ServiceResult.error_result(
                message="Resource already exists",
                errors=[str(e)],
                metadata={"duplicate_error": True}
            )

        except Exception as e:
            logger.error(f"Unexpected error during account creation: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to create account due to system error",
                errors=["SYSTEM_ERROR"],
                metadata={"error_type": type(e).__name__}
            )

    # ========================================================================
    # Account Retrieval
    # ========================================================================

    @log_timing("get_account")
    async def get_account(self, account_id: UUID, request_id: Optional[str] = None) -> ServiceResult:
        """
        Get account by ID using clean architecture patterns.
        
        Args:
            account_id: Account UUID
            request_id: Optional request ID for tracing
            
        Returns:
            ServiceResult with account data or error
        """
        logger.info(
            f"Retrieving account: {account_id}",
            extra={
                'account_id': str(account_id),
                'operation': 'get_account',
                'request_id': request_id
            }
        )

        try:
            async with DatabaseContext() as session:
                account_repo = AccountRepository(session)
                account = await account_repo.get_by_id(account_id)

                if not account:
                    logger.info(f"Account not found: {account_id}")
                    return ServiceResult.error_result(
                        message="Account not found",
                        errors=["ACCOUNT_NOT_FOUND"],
                        metadata={"account_id": str(account_id)}
                    )

                # Format account data
                account_data = {
                    "id": str(account.id),
                    "name": account.name,
                    "display_name": account.display_name,
                    "slug": account.slug,
                    "description": account.description,
                    "account_type": account.account_type,
                    "status": account.status,
                    "created_at": account.created_at.isoformat() if account.created_at else None,
                    "updated_at": account.updated_at.isoformat() if account.updated_at else None
                }

                return ServiceResult.success_result(
                    message="Account retrieved successfully",
                    data={"account": account_data},
                    metadata={"request_id": request_id}
                )

        except Exception as e:
            logger.error(f"Error retrieving account {account_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve account",
                errors=["SYSTEM_ERROR"],
                metadata={"account_id": str(account_id), "error_type": type(e).__name__}
            )

    # ========================================================================
    # Account Updates
    # ========================================================================

    @log_timing("update_account")
    @with_retry(max_attempts=2)
    async def update_account(self, account_id: UUID, input_dto: UpdateAccountInput) -> ServiceResult:
        """
        Update account using clean architecture patterns.
        
        Args:
            account_id: Account UUID to update
            input_dto: Validated update data transfer object
            
        Returns:
            ServiceResult with update outcome
        """
        logger.info(
            f"Updating account: {account_id}",
            extra={
                'account_id': str(account_id),
                'operation': 'update_account',
                'request_id': input_dto.request_id
            }
        )

        try:
            async with DatabaseContext() as session:
                account_repo = AccountRepository(session)
                
                account = await account_repo.get_by_id(account_id)
                if not account:
                    return ServiceResult.error_result(
                        message="Account not found",
                        errors=["ACCOUNT_NOT_FOUND"],
                        metadata={"account_id": str(account_id)}
                    )

                # Build update data
                update_data = {}
                if input_dto.name is not None:
                    update_data["name"] = input_dto.name
                if input_dto.display_name is not None:
                    update_data["display_name"] = input_dto.display_name
                if input_dto.description is not None:
                    update_data["description"] = input_dto.description

                if not update_data:
                    return ServiceResult.warning_result(
                        message="No changes provided",
                        data={"account": self._format_account_data(account)},
                        warnings=["NO_CHANGES_PROVIDED"]
                    )

                # Update account
                updated_account = await account_repo.update(account_id, update_data)
                logger.info(f"Account updated: {account_id}")

                return ServiceResult.success_result(
                    message="Account updated successfully",
                    data={"account": self._format_account_data(updated_account)},
                    metadata={
                        "fields_updated": list(update_data.keys()),
                        "request_id": input_dto.request_id
                    }
                )

        except Exception as e:
            logger.error(f"Error updating account {account_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to update account",
                errors=["SYSTEM_ERROR"],
                metadata={"account_id": str(account_id), "error_type": type(e).__name__}
            )

    # ========================================================================
    # Helper Methods
    # ========================================================================

    def _format_account_data(self, account: Account) -> Dict[str, Any]:
        """Format account entity for response"""
        return {
            "id": str(account.id),
            "name": account.name,
            "display_name": account.display_name,
            "slug": account.slug,
            "description": account.description,
            "account_type": account.account_type,
            "status": account.status,
            "created_at": account.created_at.isoformat() if account.created_at else None,
            "updated_at": account.updated_at.isoformat() if account.updated_at else None
        }

    def _hash_password(self, password: str) -> str:
        """Hash password securely"""
        # Implementation would use proper password hashing
        import hashlib
        return hashlib.sha256(password.encode()).hexdigest()

    def _generate_temp_password(self, length: int = 12) -> str:
        """Generate temporary password"""
        import secrets
        import string
        alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
        return ''.join(secrets.choice(alphabet) for _ in range(length))