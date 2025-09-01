"""
Production-ready Account Service with improved logging and transaction handling.

This version demonstrates best practices for:
1. Robust logging with context
2. Proper session lifecycle management
3. Clear transaction boundaries
4. Comprehensive error handling
5. Performance monitoring
"""

from __future__ import annotations
from typing import Optional, Dict, Any, Tuple, List
from uuid import UUID

from sqlalchemy.exc import IntegrityError

from core_platform.db.async_session import AsyncSessionLocal as async_session
from core_platform.repositories import AccountRepository
from core_platform.repositories import UserRepository
from core_platform.repositories import WorkspaceRepository
from core_platform.repositories import BaseRepository

from core_platform.entities.core.account import Account
from core_platform.entities.core.memberships import AccountMembership, WorkspaceMembership
from core_platform.constants import (
    ACCOUNT_TYPE_BUSINESS,
    ACCOUNT_STATUS_ACTIVE,
    MEMBERSHIP_STATUS_ACTIVE
)

from core_platform.exceptions.business import (
    ValidationException,
    DuplicateResourceException,
    ResourceNotFoundException,
    DatabaseException
)

from core_platform.utils.logging import (
    get_logger,
    log_timing,
    LogContext,
    LogEvent,
    log_audit_trail,
    log_security_event
)
from core_platform.utils.service_logging import (
    create_service_logger,
    ServiceOperation,
    logged_service_method
)
from core_platform.utils.database import DatabaseContext, with_retry
from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus

logger = get_logger(__name__)

# Enhanced service logging
service_logger = create_service_logger("account_service")


class AccountService(BaseService):
    """
    Production-ready business logic for Accounts with improved patterns.
    
    Key improvements:
    1. Comprehensive logging at every decision point
    2. Clear session and transaction management
    3. Explicit error handling with context
    4. Performance monitoring
    5. Retry logic for transient failures
    6. Clean architecture with DTOs and ServiceResult
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.service_logger = create_service_logger("account_service")
    
    def get_service_name(self) -> str:
        """Return service name for logging and identification."""
        return "AccountService"

    # ========================================================================
    # Clean Architecture Methods with ServiceResult
    # ========================================================================

    @logged_service_method(
        operation=ServiceOperation.CREATE,
        entity_type="Account",
        capture_input=True,
        performance_threshold_ms=10000  # Higher threshold for complex account creation
    )
    @log_timing("create_account_clean")
    @with_retry(max_attempts=3)
    async def create_account(self, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """
        Create account with admin user using clean architecture patterns.
        
        Args:
            data: Validated input data from router/contract
            
        Returns:
            ServiceResult with account creation outcome
        """
        logger.info(
            "Creating account with admin",
            extra={
                'account_name': data.get('name'),
                'admin_email': data.get('admin_email'),
                'operation': 'create_account',
                'request_id': data.get('request_id')
            }
        )

        try:
            # Extract and validate required fields
            if not data.get('name') or len(data['name'].strip()) < 2:
                self.service_logger.log_validation_error(
                    field="name",
                    value=data.get('name', '<empty>'),
                    rule="minimum_length_2",
                    entity_type="Account"
                )
                raise ValidationException("Account name must be at least 2 characters")
            
            if not data.get('admin_email') or "@" not in data['admin_email']:
                self.service_logger.log_validation_error(
                    field="admin_email",
                    value=data.get('admin_email', '<empty>'),
                    rule="valid_email_required",
                    entity_type="Account"
                )
                raise ValidationException("Valid admin email is required")
            
            # Call the existing implementation
            account_data = {
                "name": data['name'],
                "display_name": data.get('display_name', data['name']),
                "slug": data.get('slug'),
                "description": data.get('description'),
                "type": data.get('account_type', 'business'),
                "primary_email": data.get('admin_email'),
                "country": data.get('country', 'IND'),
                "currency": data.get('currency', 'INR'),
                "timezone": data.get('timezone', 'Asia/Kolkata'),
                "language": data.get('language', 'en-IN'),
                "subscription_tier": data.get('subscription_tier', 'trial'),
                "max_workspaces": data.get('max_workspaces', 10),
                "max_users": data.get('max_users', 50),
                "ui_labels": data.get('ui_labels', {}),
                "settings": data.get('settings', {}),
                "metadata": data.get('metadata', {})
            }

            account, workspace_id, user_id, temp_password = await self.create_account_with_admin(
                account_data=account_data,
                admin_email=data['admin_email'],
                admin_first_name=data['admin_first_name'],
                admin_last_name=data['admin_last_name'],
                admin_password=data.get('admin_password'),
                default_workspace_name=data.get('default_workspace_name'),
                request_id=data.get('request_id')
            )

            result_data = {
                "account": {
                    "id": str(account.id),
                    "name": account.name,
                    "display_name": account.display_name,
                    "slug": account.slug,
                    "type": account.type,
                    "status": account.status
                },
                "workspace": {
                    "id": str(workspace_id),
                    "name": data.get('default_workspace_name', 'Default')
                },
                "admin_user": {
                    "id": str(user_id),
                    "email": data['admin_email'],
                    "name": f"{data['admin_first_name']} {data['admin_last_name']}"
                },
                "temp_password": temp_password
            }

            # Log successful account creation with audit trail
            log_audit_trail(
                action="CREATE_ACCOUNT_WITH_ADMIN",
                entity_type="Account",
                entity_id=account.id,
                user_id=user_id,
                changes={
                    "account_created": True,
                    "account_name": account.name,
                    "admin_user_created": True,
                    "admin_email": data['admin_email'],
                    "workspace_created": True,
                    "workspace_id": str(workspace_id)
                }
            )
            
            # Log security event for new account creation
            log_security_event(
                event=LogEvent.ACCOUNT_CREATED,
                message=f"Account '{account.name}' created with admin user {data['admin_email']}",
                level="INFO",
                user_id=user_id,
                extra={
                    'account_id': str(account.id),
                    'account_name': account.name,
                    'admin_email': data['admin_email'],
                    'temp_password_generated': temp_password is not None
                }
            )
            
            return ServiceResult.success_result(
                message="Account created successfully with admin user and default workspace",
                data=result_data,
                metadata={
                    "operation_duration": "measured_by_decorator",
                    "entities_created": ["account", "admin_user", "workspace"],
                    "request_id": data.get('request_id')
                }
            )

        except ValidationException as e:
            logger.warning(
                f"Account creation validation error: {e}",
                extra={
                    'account_name': data.get('name'),
                    'admin_email': data.get('admin_email'),
                    'validation_error': str(e),
                    'error_type': type(e).__name__
                }
            )
            return ServiceResult.error_result(
                message="Invalid input data",
                errors=[str(e)],
                metadata={"validation_error": True}
            )
        
        except DuplicateResourceException as e:
            logger.warning(
                f"Account creation duplicate resource error: {e}",
                extra={
                    'account_name': data.get('name'),
                    'admin_email': data.get('admin_email'),
                    'duplicate_error': str(e),
                    'error_type': type(e).__name__
                }
            )
            
            # Log security event for duplicate account creation attempt
            log_security_event(
                event=LogEvent.SECURITY_VIOLATION,
                message=f"Duplicate account creation attempt: {data.get('name', 'unknown')}",
                level="WARNING",
                extra={
                    'account_name': data.get('name'),
                    'admin_email': data.get('admin_email'),
                    'violation_type': 'duplicate_account_creation',
                    'duplicate_resource': str(e)
                }
            )
            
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

    @logged_service_method(
        operation=ServiceOperation.READ,
        entity_type="Account",
        performance_threshold_ms=1000
    )
    @log_timing("get_account_clean")
    async def get_account_by_id(self, account_id: UUID, request_id: Optional[str] = None) -> ServiceResult[Dict[str, Any]]:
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
                'operation': 'get_account_by_id',
                'request_id': request_id
            }
        )

        try:
            account = await self.get_account(account_id, request_id)

            account_data = {
                "id": str(account.id),
                "name": account.name,
                "display_name": account.display_name,
                "slug": account.slug,
                "description": account.description,
                "type": account.type,
                "status": account.status,
                "primary_email": account.primary_email,
                "country": account.country,
                "currency": account.currency,
                "timezone": account.timezone,
                "language": account.language,
                "subscription_tier": account.subscription_tier,
                "max_workspaces": account.max_workspaces,
                "max_users": account.max_users,
                "settings": account.settings,
                "ui_labels": account.ui_labels,
                "created_at": account.created_at.isoformat() if account.created_at else None,
                "updated_at": account.updated_at.isoformat() if account.updated_at else None
            }

            return ServiceResult.success_result(
                message="Account retrieved successfully",
                data={"account": account_data},
                metadata={"request_id": request_id}
            )

        except ResourceNotFoundException as e:
            logger.info(f"Account not found: {account_id}")
            
            self.service_logger.log_validation_error(
                field="account_id",
                value=str(account_id),
                rule="account_exists",
                entity_type="Account"
            )
            
            return ServiceResult.error_result(
                message=str(e),
                errors=["ACCOUNT_NOT_FOUND"],
                metadata={"account_id": str(account_id)}
            )

        except Exception as e:
            logger.error(f"Error retrieving account {account_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve account",
                errors=["SYSTEM_ERROR"],
                metadata={"account_id": str(account_id), "error_type": type(e).__name__}
            )

    @logged_service_method(
        operation=ServiceOperation.UPDATE,
        entity_type="Account",
        capture_input=True,
        performance_threshold_ms=3000
    )
    @log_timing("update_account_clean")
    @with_retry(max_attempts=2)
    async def update_account_data(self, account_id: UUID, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """
        Update account using clean architecture patterns.
        
        Args:
            account_id: Account UUID to update
            data: Validated update data from router/contract
            
        Returns:
            ServiceResult with update outcome
        """
        logger.info(
            f"Updating account: {account_id}",
            extra={
                'account_id': str(account_id),
                'operation': 'update_account',
                'request_id': data.get('request_id')
            }
        )

        try:
            # Build update data from provided fields
            update_data = {}
            if 'name' in data:
                update_data["name"] = data['name']
            if 'display_name' in data:
                update_data["display_name"] = data['display_name']
            if 'description' in data:
                update_data["description"] = data['description']
            if 'settings' in data:
                update_data["settings"] = data['settings']
            if 'ui_labels' in data:
                update_data["ui_labels"] = data['ui_labels']

            if not update_data:
                return ServiceResult.warning_result(
                    message="No changes provided",
                    warnings=["NO_CHANGES_PROVIDED"]
                )

            updated_account = await self.update_account(
                account_id=account_id,
                update_data=update_data,
                request_id=data.get('request_id')
            )

            account_data = {
                "id": str(updated_account.id),
                "name": updated_account.name,
                "display_name": updated_account.display_name,
                "slug": updated_account.slug,
                "description": updated_account.description,
                "type": updated_account.type,
                "status": updated_account.status,
                "settings": updated_account.settings,
                "ui_labels": updated_account.ui_labels,
                "updated_at": updated_account.updated_at.isoformat() if updated_account.updated_at else None
            }

            # Log successful account update with audit trail
            log_audit_trail(
                action="UPDATE",
                entity_type="Account",
                entity_id=account_id,
                user_id=data.get('updated_by'),
                changes={
                    "updated_fields": list(update_data.keys()),
                    "account_name": updated_account.name,
                    "updated_by": str(data.get('updated_by')) if data.get('updated_by') else 'system'
                }
            )
            
            return ServiceResult.success_result(
                message="Account updated successfully",
                data={"account": account_data},
                metadata={
                    "fields_updated": list(update_data.keys()),
                    "request_id": data.get('request_id')
                }
            )

        except ResourceNotFoundException as e:
            return ServiceResult.error_result(
                message=str(e),
                errors=["ACCOUNT_NOT_FOUND"],
                metadata={"account_id": str(account_id)}
            )

        except Exception as e:
            logger.error(f"Error updating account {account_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to update account",
                errors=["SYSTEM_ERROR"],
                metadata={"account_id": str(account_id), "error_type": type(e).__name__}
            )

    @logged_service_method(
        operation=ServiceOperation.VALIDATE,
        entity_type="Account",
        performance_threshold_ms=1000
    )
    @log_timing("check_slug_availability_clean")
    async def check_slug(self, slug: str, request_id: Optional[str] = None) -> ServiceResult[Dict[str, Any]]:
        """
        Check slug availability using clean architecture patterns.
        
        Args:
            slug: Slug to check
            request_id: Optional request ID for tracing
            
        Returns:
            ServiceResult with availability status and suggestions
        """
        logger.info(
            f"Checking slug availability: {slug}",
            extra={
                'slug': slug,
                'operation': 'check_slug',
                'request_id': request_id
            }
        )

        try:
            is_available, suggestions = await self.check_slug_availability(slug, request_id)

            result_data = {
                "slug": slug,
                "available": is_available,
                "suggestions": suggestions
            }

            if is_available:
                return ServiceResult.success_result(
                    message=f"Slug '{slug}' is available",
                    data=result_data,
                    metadata={"request_id": request_id}
                )
            else:
                return ServiceResult.warning_result(
                    message=f"Slug '{slug}' is not available",
                    data=result_data,
                    warnings=["SLUG_NOT_AVAILABLE"],
                    metadata={"request_id": request_id}
                )

        except Exception as e:
            logger.error(f"Error checking slug availability: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to check slug availability",
                errors=["SYSTEM_ERROR"],
                metadata={"slug": slug, "error_type": type(e).__name__}
            )

    # ========================================================================
    # Original Methods (kept for backward compatibility)
    # ========================================================================

    # ---------- Create ----------

    @logged_service_method(
        operation=ServiceOperation.CREATE,
        entity_type="Account",
        capture_input=True,
        performance_threshold_ms=15000  # Very high threshold for complex multi-entity creation
    )
    @log_timing("create_account_with_admin")
    @with_retry(max_attempts=3)
    async def create_account_with_admin(
        self,
        *,
        account_data: Dict[str, Any],
        admin_email: str,
        admin_first_name: str,
        admin_last_name: str,
        admin_password: Optional[str] = None,
        default_workspace_name: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> Tuple[ UUID, UUID, Optional[str]]:
        """
        Create account with admin user - production-ready version.
        
        Improvements:
        1. Detailed logging at each step
        2. Clear transaction boundaries
        3. Proper rollback on any failure
        4. Performance metrics
        5. Request tracing
        """
        # Set logging context for entire operation
        with LogContext(request_id=request_id):
            logger.info(
                "Starting account creation",
                extra={
                    'account_name': account_data.get('name'),
                    'admin_email': admin_email,
                    'operation': 'create_account_with_admin'
                }
            )
            
            # Validate inputs
            account_name = account_data.get("name")
            if not account_name:
                logger.warning("Account creation failed: missing account name")
                
                self.service_logger.log_validation_error(
                    field="name",
                    value="<empty>",
                    rule="required_field",
                    entity_type="Account"
                )
                
                raise ValidationException("Account name is required")
            
            display_name = account_data.get("display_name") or account_name
            
            # Use database context for proper session management
            async with DatabaseContext(async_session, "create_account_flow") as ctx:
                # Initialize repositories with session
                account_repo = AccountRepository(ctx.session)
                user_repo = UserRepository(ctx.session)
                workspace_repo = WorkspaceRepository(ctx.session)
                acct_membership_repo = BaseRepository(AccountMembership, ctx.session)
                ws_membership_repo = BaseRepository(WorkspaceMembership, ctx.session)
                
                try:
                    # Step 1: Pre-transaction validations
                    logger.debug("Performing pre-transaction validations")
                    
                    # Generate unique slug
                    requested_slug = (account_data.get("slug") or account_name).strip()
                    final_slug = await account_repo.generate_unique_slug(requested_slug)
                    logger.debug(f"Generated slug: {final_slug} (requested: {requested_slug})")
                    
                    # Check for duplicate email
                    logger.debug(f"Checking if email exists: {admin_email}")
                    if await user_repo.exists_by_email(admin_email):
                        logger.warning(
                            f"Duplicate email detected: {admin_email}",
                            extra={'operation': 'email_check', 'email': admin_email}
                        )
                        
                        # Log security event for duplicate email in account creation
                        log_security_event(
                            event=LogEvent.SECURITY_VIOLATION,
                            message=f"Duplicate admin email attempt in account creation: {admin_email}",
                            level="WARNING",
                            extra={
                                'admin_email': admin_email,
                                'account_name': account_name,
                                'violation_type': 'duplicate_admin_email'
                            }
                        )
                        
                        raise DuplicateResourceException(f"User with email '{admin_email}' already exists")
                    
                    # Generate temporary password if needed
                    temp_password = None
                    if not admin_password:
                        temp_password = self._generate_temporary_password()
                        admin_password = temp_password
                        logger.info("Generated temporary password for admin user")
                    
                    # Step 2: Main transaction - all or nothing
                    async with ctx.transaction("create_all_entities"):
                        logger.debug("Starting main transaction for entity creation")
                        
                        # Create Account
                        logger.debug(f"Creating account: {account_name}")
                        account = await account_repo.create(
                            name=account_name,
                            display_name=display_name,
                            slug=final_slug,
                            description=account_data.get("description"),
                            type=(account_data.get("type") or ACCOUNT_TYPE_BUSINESS),
                            status=ACCOUNT_STATUS_ACTIVE,
                            primary_email=account_data.get("primary_email", admin_email),
                            primary_phone=account_data.get("primary_phone"),
                            country=account_data.get("country", "IND"),
                            currency=account_data.get("currency", "INR"),
                            timezone=account_data.get("timezone", "Asia/Kolkata"),
                            language=account_data.get("language", "en-IN"),
                            subscription_tier=account_data.get("subscription_tier", "trial"),
                            max_workspaces=account_data.get("max_workspaces", 10),
                            max_users=account_data.get("max_users", 50),
                            ui_labels=account_data.get("ui_labels") or {},
                            settings=account_data.get("settings") or {},
                            config=account_data.get("metadata") or {},
                        )
                        logger.info(
                            f"Account created successfully",
                            extra={'account_id': str(account.id), 'account_slug': account.slug}
                        )
                        
                        # Create Default Workspace
                        ws_name = default_workspace_name or "Default"
                        ws_slug = await self._unique_workspace_slug(workspace_repo, account.id, ws_name)
                        logger.debug(f"Creating default workspace: {ws_name} (slug: {ws_slug})")
                        
                        workspace = await workspace_repo.create(
                            account_id=account.id,
                            name=ws_name,
                            slug=ws_slug,
                            description="Default workspace",
                            is_default=True,
                        )
                        logger.info(
                            f"Default workspace created",
                            extra={'workspace_id': str(workspace.id), 'workspace_slug': workspace.slug}
                        )
                        
                        # Initialize workflow templates and definitions for the workspace
                        from core_platform.services.workflow.workflow_initialization_service import WorkflowInitializationService
                        workflow_init_service = WorkflowInitializationService(ctx.session)
                        
                        # First initialize account-level templates
                        template_result = await workflow_init_service.initialize_account_workflows(
                            account_id=account.id,
                            created_by=account.id  # System user for initial creation
                        )
                        logger.info(f"Initialized {template_result['templates_created']} workflow templates for account")
                        
                        # Then create workspace-specific workflow definitions
                        definition_result = await workflow_init_service.initialize_workspace_workflows(
                            account_id=account.id,
                            workspace_id=workspace.id,
                            created_by=account.id,  # System user for initial creation
                            workspace_type="default"
                        )
                        logger.info(f"Initialized {definition_result['definitions_created']} workflow definitions for workspace")
                        
                        # Create Admin User
                        logger.debug(f"Creating admin user: {admin_email}")
                        user = await user_repo.create_user(
                            email=admin_email.lower(),
                            first_name=admin_first_name,
                            last_name=admin_last_name,
                            display_name=f"{admin_first_name} {admin_last_name}",
                            status="active",
                            meta_data={"created_as": "account_admin", "account_id": str(account.id)},
                        )
                        
                        if admin_password:
                            user.set_password(admin_password)
                            await user_repo.flush()
                            logger.debug("Admin user password set")
                        
                        logger.info(
                            f"Admin user created",
                            extra={'user_id': str(user.id), 'user_email': user.email}
                        )
                        
                        # Create Account Membership
                        logger.debug("Creating account membership")
                        account_membership = await acct_membership_repo.create(
                            account_id=account.id,
                            user_id=user.id,
                            status=MEMBERSHIP_STATUS_ACTIVE,
                            attributes={
                                "role": "admin",
                                "created_during": "account_signup"
                            },
                        )
                        logger.debug(f"Account membership created")
                        
                        # Create Workspace Membership
                        logger.debug("Creating workspace membership")
                        workspace_membership = await ws_membership_repo.create(
                            workspace_id=workspace.id,
                            user_id=user.id,
                            status=MEMBERSHIP_STATUS_ACTIVE,
                            attributes={
                                "role": "admin",
                                "created_during": "account_signup"
                            },
                        )
                        logger.debug(f"Workspace membership created")
                        
                        # All entities created successfully within transaction
                        logger.info(
                            "All entities created successfully in transaction",
                            extra={
                                'account_id': str(account.id),
                                'workspace_id': str(workspace.id),
                                'user_id': str(user.id),
                                'transaction': 'create_all_entities'
                            }
                        )
                    
                    # Step 3: Commit the session (outside transaction context)
                    await ctx.commit()
                    
                    logger.info(
                        "Account creation completed successfully",
                        extra={
                            'account_id': str(account.id),
                            'account_name': account.name,
                            'workspace_id': str(workspace.id),
                            'admin_user_id': str(user.id),
                            'admin_email': admin_email,
                            'has_temp_password': temp_password is not None
                        }
                    )
                    
                    return account, workspace.id, user.id, temp_password
                
                except IntegrityError as e:
                    # This shouldn't happen due to pre-checks, but handle it
                    logger.error(
                        f"Integrity error during account creation: {str(e)}",
                        extra={'error_type': 'integrity_error', 'detail': str(e.orig)}
                    )
                    await ctx.rollback()
                    
                    # Provide specific error message based on constraint
                    if "email" in str(e).lower():
                        raise DuplicateResourceException(f"Email '{admin_email}' is already registered")
                    elif "slug" in str(e).lower():
                        raise DuplicateResourceException(f"Account slug '{final_slug}' already exists")
                    else:
                        raise DatabaseException(f"Database constraint violation: {str(e.orig)}")
                
                except DuplicateResourceException:
                    # Re-raise business exceptions
                    await ctx.rollback()
                    raise
                
                except Exception as e:
                    # Unexpected error - log with full context
                    logger.error(
                        f"Unexpected error during account creation",
                        extra={
                            'error_type': type(e).__name__,
                            'error_message': str(e),
                            'account_name': account_name,
                            'admin_email': admin_email
                        }
                    )
                    await ctx.rollback()
                    raise DatabaseException(f"Failed to create account: {str(e)}")

    # ---------- Read ----------

    async def check_slug_availability(
        self, 
        slug: str, 
        request_id: Optional[str] = None
    ) -> Tuple[ list[str]]:
        """
        Check if a slug is available and provide suggestions if not.
        
        Args:
            slug: The slug to check
            request_id: Request correlation ID
            
        Returns:
            Tuple of (is_available, suggestions)
        """
        with LogContext(request_id=request_id):
            logger.debug(f"Checking slug availability: {slug}")
            
            async with async_session() as session:
                repo = AccountRepository(session=session, request_id=request_id)
                
                # Check if slug exists
                existing = await repo.get_by_slug(slug)
                is_available = existing is None
                
                suggestions = []
                if not is_available:
                    # Generate suggestions
                    import random
                    base_slug = slug.rstrip('-0123456789')  # Remove trailing numbers
                    suggestions = [
                        f"{base_slug}-{random.randint(100, 999)}",
                        f"{base_slug}-2025",
                        f"{base_slug}-corp",
                        f"{base_slug}-inc",
                        f"{base_slug}-llc"
                    ]
                    
                    # Check which suggestions are actually available
                    available_suggestions = []
                    for suggestion in suggestions:
                        if await repo.get_by_slug(suggestion) is None:
                            available_suggestions.append(suggestion)
                            if len(available_suggestions) >= 3:
                                break
                    suggestions = available_suggestions
                
                logger.info(
                    f"Slug availability check: '{slug}' - Available: {is_available}",
                    extra={'slug': slug, 'available': is_available, 'suggestions': suggestions}
                )
                
                return is_available, suggestions

    @logged_service_method(
        operation=ServiceOperation.READ,
        entity_type="Account",
        performance_threshold_ms=1000
    )
    @log_timing("get_account")
    async def get_account(self, account_id: UUID, request_id: Optional[str] = None) -> Account:
        """Get account with proper logging."""
        with LogContext(request_id=request_id):
            logger.debug(f"Fetching account: {account_id}")
            
            async with async_session() as session:
                repo = AccountRepository(session)
                account = await repo.get_by_id(account_id)
                
                if not account:
                    logger.warning(f"Account not found: {account_id}")
                    
                    self.service_logger.log_validation_error(
                        field="account_id",
                        value=str(account_id),
                        rule="account_exists_for_retrieval",
                        entity_type="Account"
                    )
                    
                    raise ResourceNotFoundException(f"Account {account_id} not found")
                
                logger.debug(f"Account retrieved: {account.name} ({account.status})")
                return account

    @logged_service_method(
        operation=ServiceOperation.READ,
        entity_type="Account",
        performance_threshold_ms=1000
    )
    @log_timing("get_account_by_slug")
    async def get_account_by_slug(self, slug: str, request_id: Optional[str] = None) -> Account:
        """Get account by slug with proper logging."""
        with LogContext(request_id=request_id):
            logger.debug(f"Fetching account by slug: {slug}")
            
            async with async_session() as session:
                repo = AccountRepository(session)
                account = await repo.get_by_slug(slug)
                
                if not account:
                    logger.warning(f"Account not found with slug: {slug}")
                    
                    self.service_logger.log_validation_error(
                        field="slug",
                        value=slug,
                        rule="account_exists_by_slug",
                        entity_type="Account"
                    )
                    
                    raise ResourceNotFoundException(f"Account with slug '{slug}' not found")
                
                logger.debug(f"Account retrieved: {account.name} (ID: {account.id})")
                return account

    # ---------- Update ----------

    @logged_service_method(
        operation=ServiceOperation.UPDATE,
        entity_type="Account",
        capture_input=True,
        performance_threshold_ms=3000
    )
    @log_timing("update_account")
    async def update_account(
        self,
        account_id: UUID,
        update_data: Dict[str, Any],
        request_id: Optional[str] = None
    ) -> Account:
        """Update account with proper logging and transaction handling."""
        with LogContext(request_id=request_id):
            logger.info(
                f"Updating account",
                extra={'account_id': str(account_id), 'fields': list(update_data.keys())}
            )
            
            # Remove protected fields
            protected = {"id", "slug", "created_at", "type", "deleted_at"}
            for field in protected:
                if field in update_data:
                    logger.debug(f"Removing protected field from update: {field}")
                    update_data.pop(field, None)
            
            async with DatabaseContext(async_session, "update_account") as ctx:
                repo = AccountRepository(ctx.session)
                
                async with ctx.transaction("update_account_transaction"):
                    updated = await repo.update_by_id(account_id, **update_data)
                    
                    if not updated:
                        logger.warning(f"Account not found for update: {account_id}")
                        
                        self.service_logger.log_validation_error(
                            field="account_id",
                            value=str(account_id),
                            rule="account_exists_for_update",
                            entity_type="Account"
                        )
                        
                        raise ResourceNotFoundException(f"Account {account_id} not found")
                    
                    logger.info(
                        f"Account updated successfully",
                        extra={'account_id': str(account_id), 'updated_fields': list(update_data.keys())}
                    )
                
                await ctx.commit()
                return updated

    # ---------- Helpers ----------

    def _generate_temporary_password(self, length: int = 12) -> str:
        """Generate a secure temporary password."""
        import secrets
        import string
        alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
        password = ''.join(secrets.choice(alphabet) for _ in range(length))
        logger.debug("Generated temporary password")
        return password

    async def _unique_workspace_slug(
        self,
        ws_repo: WorkspaceRepository,
        account_id: UUID,
        base_name: str
    ) -> str:
        """Generate unique workspace slug."""
        import re
        base = re.sub(r"[^a-z0-9-]", "-", base_name.lower()).strip("-")
        candidate = base or "default"
        
        if not await ws_repo.exists_by_slug(account_id, candidate):
            return candidate
        
        # Try numeric suffixes
        for i in range(1, 11):
            cand = f"{candidate}-{i}"
            if not await ws_repo.exists_by_slug(account_id, cand):
                logger.debug(f"Generated unique workspace slug: {cand}")
                return cand
        
        # Fallback to timestamp
        from datetime import datetime, timezone
        slug = f"{candidate}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
        logger.debug(f"Generated timestamp-based workspace slug: {slug}")
        return slug
    
    @logged_service_method(
        operation=ServiceOperation.DELETE,
        entity_type="Account",
        capture_input=True,
        performance_threshold_ms=5000
    )
    async def soft_delete_account(
        self,
        account_id: UUID,
        user_id: UUID,
        reason: str,
        cascade_workspaces: bool = True,
        cascade_memberships: bool = True,
        request_id: Optional[str] = None
    ) -> Optional[Account]:
        """
        Soft delete account with optional cascade.
        
        Args:
            account_id: Account to delete
            user_id: User performing deletion
            reason: Reason for deletion
            cascade_workspaces: Also soft delete workspaces
            cascade_memberships: Also deactivate memberships
            request_id: Request correlation ID
            
        Returns:
            Deleted account or None
        """
        with LogContext(request_id=request_id, account_id=str(account_id)):
            logger.info(f"Soft deleting account {account_id}")
            
            async with async_session() as session:
                # Use audited repository for automatic audit trail
                from core_platform.repositories import AuditedRepository
                from core_platform.repositories import AccountRepository
                
                repo = AccountRepository(
                    session=session,
                    current_user_id=user_id,
                    request_id=request_id
                )
                
                try:
                    # Perform soft delete with cascade
                    deleted_account = await repo.soft_delete_account(
                        account_id=account_id,
                        reason=reason,
                        cascade_workspaces=cascade_workspaces,
                        cascade_memberships=cascade_memberships
                    )
                    
                    await session.commit()
                    
                    if deleted_account:
                        logger.info(f"Successfully soft deleted account {account_id}")
                        
                        # Log account deletion with security event
                        log_security_event(
                            event=LogEvent.ACCOUNT_DELETED,
                            message=f"Account {account_id} soft deleted: {reason}",
                            level="WARNING",
                            user_id=user_id,
                            extra={
                                'account_id': str(account_id),
                                'account_name': deleted_account.name,
                                'deletion_reason': reason,
                                'cascade_workspaces': cascade_workspaces,
                                'cascade_memberships': cascade_memberships,
                                'deleted_by': str(user_id)
                            }
                        )
                        
                        # Log audit trail for account deletion
                        log_audit_trail(
                            action="SOFT_DELETE",
                            entity_type="Account",
                            entity_id=account_id,
                            user_id=user_id,
                            changes={
                                "status": {"old": "active", "new": "deleted"},
                                "deletion_reason": reason,
                                "cascade_options": {
                                    "workspaces": cascade_workspaces,
                                    "memberships": cascade_memberships
                                }
                            }
                        )
                        
                    else:
                        logger.warning(f"Account {account_id} not found for deletion")
                        
                        self.service_logger.log_validation_error(
                            field="account_id",
                            value=str(account_id),
                            rule="account_exists_for_deletion",
                            entity_type="Account"
                        )
                    
                    return deleted_account
                    
                except Exception as e:
                    await session.rollback()
                    logger.error(f"Failed to soft delete account: {str(e)}")
                    raise DatabaseException(f"Failed to soft delete account: {str(e)}")
    
    @logged_service_method(
        operation=ServiceOperation.UPDATE,
        entity_type="Account",
        capture_input=True,
        performance_threshold_ms=5000
    )
    async def restore_account(
        self,
        account_id: UUID,
        user_id: UUID,
        reason: str,
        restore_workspaces: bool = True,
        restore_memberships: bool = True,
        request_id: Optional[str] = None
    ) -> Optional[Account]:
        """
        Restore a soft-deleted account.
        
        Args:
            account_id: Account to restore
            user_id: User performing restoration
            reason: Reason for restoration
            restore_workspaces: Also restore workspaces
            restore_memberships: Also restore memberships
            request_id: Request correlation ID
            
        Returns:
            Restored account or None
        """
        with LogContext(request_id=request_id, account_id=str(account_id)):
            logger.info(f"Restoring account {account_id}")
            
            async with async_session() as session:
                from core_platform.repositories import AccountRepository
                
                repo = AccountRepository(
                    session=session,
                    current_user_id=user_id,
                    request_id=request_id
                )
                
                try:
                    # Restore account with cascade
                    restored_account = await repo.restore_account(
                        account_id=account_id,
                        reason=reason,
                        restore_workspaces=restore_workspaces,
                        restore_memberships=restore_memberships
                    )
                    
                    await session.commit()
                    
                    if restored_account:
                        logger.info(f"Successfully restored account {account_id}")
                        
                        # Log account restoration with security event
                        log_security_event(
                            event=LogEvent.ACCOUNT_RESTORED,
                            message=f"Account {account_id} restored: {reason}",
                            level="INFO",
                            user_id=user_id,
                            extra={
                                'account_id': str(account_id),
                                'account_name': restored_account.name,
                                'restoration_reason': reason,
                                'restore_workspaces': restore_workspaces,
                                'restore_memberships': restore_memberships,
                                'restored_by': str(user_id)
                            }
                        )
                        
                        # Log audit trail for account restoration
                        log_audit_trail(
                            action="RESTORE",
                            entity_type="Account",
                            entity_id=account_id,
                            user_id=user_id,
                            changes={
                                "status": {"old": "deleted", "new": "active"},
                                "restoration_reason": reason,
                                "restore_options": {
                                    "workspaces": restore_workspaces,
                                    "memberships": restore_memberships
                                }
                            }
                        )
                        
                    else:
                        logger.warning(f"Account {account_id} not found or not deleted")
                        
                        self.service_logger.log_validation_error(
                            field="account_id",
                            value=str(account_id),
                            rule="account_exists_and_deleted_for_restoration",
                            entity_type="Account"
                        )
                    
                    return restored_account
                    
                except Exception as e:
                    await session.rollback()
                    logger.error(f"Failed to restore account: {str(e)}")
                    raise DatabaseException(f"Failed to restore account: {str(e)}")
    
    async def get_deletion_impact(
        self,
        account_id: UUID,
        request_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Get impact analysis for account deletion.
        
        Args:
            account_id: Account to analyze
            request_id: Request correlation ID
            
        Returns:
            Dictionary with impact analysis
        """
        with LogContext(request_id=request_id, account_id=str(account_id)):
            logger.debug(f"Getting deletion impact for account {account_id}")
            
            async with async_session() as session:
                from core_platform.repositories import AccountRepository
                
                repo = AccountRepository(
                    session=session,
                    request_id=request_id
                )
                
                try:
                    impact = await repo.get_deletion_impact(account_id)
                    logger.debug(f"Deletion impact: {impact}")
                    return impact
                    
                except Exception as e:
                    logger.error(f"Failed to get deletion impact: {str(e)}")
                    raise DatabaseException(f"Failed to get deletion impact: {str(e)}")
    
    async def get_audit_history(
        self,
        account_id: UUID,
        limit: int = 100,
        request_id: Optional[str] = None
    ) -> List[Any]:
        """
        Get audit history for an account.
        
        Args:
            account_id: Account to get history for
            limit: Maximum number of audit logs
            request_id: Request correlation ID
            
        Returns:
            List of audit log entries
        """
        with LogContext(request_id=request_id, account_id=str(account_id)):
            logger.debug(f"Getting audit history for account {account_id}")
            
            async with async_session() as session:
                from core_platform.repositories import AccountRepository
                
                repo = AccountRepository(
                    session=session,
                    request_id=request_id
                )
                
                try:
                    audit_logs = await repo.get_audit_history(account_id, limit)
                    logger.debug(f"Retrieved {len(audit_logs)} audit logs")
                    return audit_logs
                    
                except Exception as e:
                    logger.error(f"Failed to get audit history: {str(e)}")
                    raise DatabaseException(f"Failed to get audit history: {str(e)}")