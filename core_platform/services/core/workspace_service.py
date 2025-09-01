"""
Workspace management service with production-ready features.

Handles workspace creation, management, and membership operations.
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any, Tuple
from uuid import UUID
from datetime import datetime, timezone
import re

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core_platform.entities.core.workspace import Workspace
from core_platform.entities.core.memberships import WorkspaceMembership
from core_platform.entities.core.user import User
from core_platform.repositories import WorkspaceRepository
from core_platform.repositories import WorkspaceMembershipRepository
from core_platform.repositories import UserRepository
from core_platform.exceptions import (
    DuplicateResourceException,
    ResourceNotFoundException,
    ValidationException,
    UnauthorizedException,
    DatabaseException,
    RateLimitException
)
from core_platform.utils.database import DatabaseContext, with_retry
from core_platform.utils.logging import get_logger, LogContext, log_timing
from core_platform.utils.transaction import transactional, TransactionMode
from core_platform.utils.audit_decorator import audit_action, audit_security
from core_platform.utils.slugify import slugify
from ..base_service import BaseService
from ..audit_service import AuditService, AuditSeverity
from core_platform.db.async_session import AsyncSessionLocal as async_session
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus

# Enhanced logging imports
from core_platform.utils.service_logging import (
    create_service_logger,
    ServiceOperation,
    logged_service_method
)

logger = get_logger(__name__)


class WorkspaceService(BaseService):
    """
    Enterprise-grade workspace management service with comprehensive audit.
    
    Features:
    - Workspace lifecycle management with full audit trail
    - Member management with role-based access
    - Hierarchical workspace support
    - Workspace templates and cloning
    - Comprehensive error handling and validation
    - Rate limiting for sensitive operations
    - Security-focused permission checks
    """
    
    # Configuration
    MAX_WORKSPACE_DEPTH = 5  # Maximum hierarchy depth
    MAX_WORKSPACES_PER_ACCOUNT = 100
    MAX_MEMBERS_PER_WORKSPACE = 500
    
    # Reserved slugs that cannot be used
    RESERVED_SLUGS = ['admin', 'api', 'system', 'public', 'private', 'default']
    
    def __init__(
        self,
        session: Optional[AsyncSession] = None,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
        session_id: Optional[str] = None
    ):
        """
        Initialize workspace service with enhanced context.
        
        Args:
            session: Async database session
            current_user_id: ID of the current user
            request_id: Request ID for tracing
            session_id: Session ID for audit
        """
        super().__init__(session, current_user_id, request_id, session_id)
        
        # Initialize enhanced service logger
        self.service_logger = create_service_logger("WorkspaceService")
        
        # Workspace-specific caches
        self._workspace_cache: Dict[UUID, Workspace] = {}
        self._membership_cache: Dict[str, bool] = {}
    
    def get_service_name(self) -> str:
        """Get service name for logging."""
        return "WorkspaceService"
    
    # ========================================================================
    # Clean Architecture Methods with ServiceResult
    # ========================================================================
    
    @log_timing("create_workspace_clean")
    @logged_service_method(
        operation=ServiceOperation.CREATE,
        entity_type="Workspace",
        capture_input=True,
        performance_threshold_ms=5000
    )
    async def create(self, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """
        Create a new workspace using clean architecture patterns.
        
        Args:
            data: Validated input data from router/contract
            
        Returns:
            ServiceResult with created workspace data
        """
        logger.info(
            "Creating workspace",
            extra={
                'workspace_name': data.get('name'),
                'account_id': data.get('account_id'),
                'operation': 'create_workspace'
            }
        )
        
        try:
            # Validate required fields
            if not data.get('name'):
                raise ValidationException("Workspace name is required")
            if not data.get('account_id'):
                raise ValidationException("Account ID is required")
            
            workspace = await self.create_workspace(
                account_id=data['account_id'],
                name=data['name'],
                slug=data.get('slug'),
                description=data.get('description'),
                parent_workspace_id=data.get('parent_workspace_id'),
                settings=data.get('settings'),
                metadata=data.get('metadata'),
                owner_id=data.get('owner_id') or self.current_user_id,
                auto_add_owner=data.get('auto_add_owner', True)
            )
            
            workspace_data = {
                "id": str(workspace.id),
                "name": workspace.name,
                "slug": workspace.slug,
                "description": workspace.description,
                "account_id": str(workspace.account_id),
                "parent_workspace_id": str(workspace.parent_workspace_id) if workspace.parent_workspace_id else None,
                "is_default": workspace.is_default,
                "settings": workspace.settings,
                "created_at": workspace.created_at.isoformat() if workspace.created_at else None
            }
            
            # Log business event for successful workspace creation
            self.service_logger.info(
                "Workspace created successfully",
                extra={
                    'event_type': 'WORKSPACE_CREATED',
                    'workspace_id': str(workspace.id),
                    'workspace_name': workspace.name,
                    'workspace_slug': workspace.slug,
                    'account_id': str(workspace.account_id),
                    'created_by': str(self.current_user_id or 'system'),
                    'is_default': workspace.is_default,
                    'business_impact': 'high',
                    'audit_event': True
                }
            )
            
            return ServiceResult.success_result(
                message="Workspace created successfully",
                data={"workspace": workspace_data},
                metadata={"workspace_id": str(workspace.id)}
            )
            
        except ValidationException as e:
            logger.warning(f"Validation error: {e}")
            return ServiceResult.error_result(
                message="Invalid input data",
                errors=[str(e)],
                metadata={"validation_error": True}
            )
        
        except DuplicateResourceException as e:
            logger.warning(f"Duplicate resource error: {e}")
            return ServiceResult.error_result(
                message=str(e),
                errors=["DUPLICATE_WORKSPACE"],
                metadata={"duplicate_error": True}
            )
        
        except ResourceNotFoundException as e:
            logger.warning(f"Resource not found: {e}")
            return ServiceResult.error_result(
                message=str(e),
                errors=["RESOURCE_NOT_FOUND"],
                metadata={"not_found_error": True}
            )
        
        except Exception as e:
            logger.error(f"Unexpected error creating workspace: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to create workspace",
                errors=["SYSTEM_ERROR"],
                metadata={"error_type": type(e).__name__}
            )
    
    @log_timing("get_workspace_clean")
    @logged_service_method(
        operation=ServiceOperation.READ,
        entity_type="Workspace",
        capture_input=True,
        performance_threshold_ms=2000
    )
    async def get_by_id(self, workspace_id: UUID, account_id: UUID) -> ServiceResult[Dict[str, Any]]:
        """
        Get workspace by ID using clean architecture patterns.
        
        Args:
            workspace_id: Workspace UUID
            account_id: Account UUID for security validation
            
        Returns:
            ServiceResult with workspace data
        """
        logger.info(
            f"Retrieving workspace: {workspace_id}",
            extra={
                'workspace_id': str(workspace_id),
                'account_id': str(account_id),
                'operation': 'get_workspace_by_id'
            }
        )
        
        try:
            workspace = await self.get_workspace(workspace_id)
            
            if not workspace:
                return ServiceResult.error_result(
                    message="Workspace not found",
                    errors=["WORKSPACE_NOT_FOUND"],
                    metadata={"workspace_id": str(workspace_id)}
                )
            
            # Validate account access
            if workspace.account_id != account_id:
                return ServiceResult.error_result(
                    message="Workspace belongs to different account",
                    errors=["UNAUTHORIZED_ACCESS"],
                    metadata={"workspace_id": str(workspace_id)}
                )
            
            workspace_data = {
                "id": str(workspace.id),
                "name": workspace.name,
                "slug": workspace.slug,
                "description": workspace.description,
                "account_id": str(workspace.account_id),
                "parent_workspace_id": str(workspace.parent_workspace_id) if workspace.parent_workspace_id else None,
                "is_default": workspace.is_default,
                "settings": workspace.settings,
                "metadata": workspace.metadata,
                "created_at": workspace.created_at.isoformat() if workspace.created_at else None,
                "updated_at": workspace.updated_at.isoformat() if workspace.updated_at else None
            }
            
            return ServiceResult.success_result(
                message="Workspace retrieved successfully",
                data={"workspace": workspace_data},
                metadata={"workspace_id": str(workspace_id)}
            )
            
        except Exception as e:
            logger.error(f"Error retrieving workspace {workspace_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve workspace",
                errors=["SYSTEM_ERROR"],
                metadata={"workspace_id": str(workspace_id), "error_type": type(e).__name__}
            )
    
    @log_timing("update_workspace_clean")
    @logged_service_method(
        operation=ServiceOperation.UPDATE,
        entity_type="Workspace",
        capture_input=True,
        performance_threshold_ms=3000
    )
    async def update(self, workspace_id: UUID, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """
        Update workspace using clean architecture patterns.
        
        Args:
            workspace_id: Workspace UUID
            data: Validated update data from router/contract
            
        Returns:
            ServiceResult with updated workspace data
        """
        logger.info(
            f"Updating workspace: {workspace_id}",
            extra={
                'workspace_id': str(workspace_id),
                'operation': 'update_workspace'
            }
        )
        
        try:
            # Remove fields that shouldn't be in update_data
            current_user_id = data.pop('current_user_id', self.current_user_id)
            
            updated_workspace = await self.update_workspace(
                workspace_id=workspace_id,
                current_user_id=current_user_id,
                **data
            )
            
            workspace_data = {
                "id": str(updated_workspace.id),
                "name": updated_workspace.name,
                "slug": updated_workspace.slug,
                "description": updated_workspace.description,
                "settings": updated_workspace.settings,
                "metadata": updated_workspace.metadata,
                "updated_at": updated_workspace.updated_at.isoformat() if updated_workspace.updated_at else None
            }
            
            return ServiceResult.success_result(
                message="Workspace updated successfully",
                data={"workspace": workspace_data},
                metadata={
                    "workspace_id": str(workspace_id),
                    "fields_updated": list(data.keys())
                }
            )
            
        except ResourceNotFoundException as e:
            return ServiceResult.error_result(
                message=str(e),
                errors=["WORKSPACE_NOT_FOUND"],
                metadata={"workspace_id": str(workspace_id)}
            )
        
        except ValidationException as e:
            return ServiceResult.error_result(
                message="Invalid input data",
                errors=[str(e)],
                metadata={"validation_error": True}
            )
        
        except Exception as e:
            logger.error(f"Error updating workspace {workspace_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to update workspace",
                errors=["SYSTEM_ERROR"],
                metadata={"workspace_id": str(workspace_id), "error_type": type(e).__name__}
            )
    
    @log_timing("list_workspaces_clean")
    @logged_service_method(
        operation=ServiceOperation.LIST,
        entity_type="Workspace",
        capture_input=True,
        performance_threshold_ms=3000
    )
    async def list(self, account_id: UUID, filters: Optional[Dict[str, Any]] = None) -> ServiceResult[Dict[str, Any]]:
        """
        List workspaces using clean architecture patterns.
        
        Args:
            account_id: Account UUID
            filters: Optional filters (parent_id, is_active, etc.)
            
        Returns:
            ServiceResult with list of workspaces
        """
        logger.info(
            "Listing workspaces",
            extra={
                'account_id': str(account_id),
                'filters': filters,
                'operation': 'list_workspaces'
            }
        )
        
        try:
            filters = filters or {}
            workspaces = await self.list_workspaces(
                account_id=account_id,
                parent_workspace_id=filters.get('parent_workspace_id'),
                is_active=filters.get('is_active', True)
            )
            
            workspaces_data = []
            for workspace in workspaces:
                workspaces_data.append({
                    "id": str(workspace.id),
                    "name": workspace.name,
                    "slug": workspace.slug,
                    "description": workspace.description,
                    "parent_workspace_id": str(workspace.parent_workspace_id) if workspace.parent_workspace_id else None,
                    "is_default": workspace.is_default,
                    "created_at": workspace.created_at.isoformat() if workspace.created_at else None
                })
            
            return ServiceResult.success_result(
                message="Workspaces retrieved successfully",
                data={
                    "workspaces": workspaces_data,
                    "total": len(workspaces_data)
                },
                metadata={
                    "account_id": str(account_id),
                    "filters_applied": list(filters.keys())
                }
            )
            
        except Exception as e:
            logger.error(f"Error listing workspaces: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to list workspaces",
                errors=["SYSTEM_ERROR"],
                metadata={"error_type": type(e).__name__}
            )
    
    @log_timing("delete_workspace_clean")
    async def delete(self, workspace_id: UUID, soft_delete: bool = True) -> ServiceResult[Dict[str, Any]]:
        """
        Delete workspace using clean architecture patterns.
        
        Args:
            workspace_id: Workspace UUID
            soft_delete: Whether to soft delete (default) or hard delete
            
        Returns:
            ServiceResult with deletion status
        """
        logger.info(
            f"Deleting workspace: {workspace_id}",
            extra={
                'workspace_id': str(workspace_id),
                'soft_delete': soft_delete,
                'operation': 'delete_workspace'
            }
        )
        
        try:
            await self.delete_workspace(
                workspace_id=workspace_id,
                soft_delete=soft_delete,
                current_user_id=self.current_user_id
            )
            
            return ServiceResult.success_result(
                message="Workspace deleted successfully",
                data={"deleted": True, "workspace_id": str(workspace_id)},
                metadata={"soft_delete": soft_delete}
            )
            
        except ResourceNotFoundException as e:
            return ServiceResult.error_result(
                message=str(e),
                errors=["WORKSPACE_NOT_FOUND"],
                metadata={"workspace_id": str(workspace_id)}
            )
        
        except Exception as e:
            logger.error(f"Error deleting workspace {workspace_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to delete workspace",
                errors=["SYSTEM_ERROR"],
                metadata={"workspace_id": str(workspace_id), "error_type": type(e).__name__}
            )
    
    @log_timing("add_member_clean")
    @logged_service_method(
        operation=ServiceOperation.CREATE,
        entity_type="WorkspaceMember",
        capture_input=True,
        performance_threshold_ms=4000
    )
    async def add_member(self, workspace_id: UUID, user_id: UUID, role: str = "member") -> ServiceResult[Dict[str, Any]]:
        """
        Add member to workspace using clean architecture patterns.
        
        Args:
            workspace_id: Workspace UUID
            user_id: User UUID to add
            role: Member role (admin, member, viewer)
            
        Returns:
            ServiceResult with membership data
        """
        logger.info(
            "Adding workspace member",
            extra={
                'workspace_id': str(workspace_id),
                'user_id': str(user_id),
                'role': role,
                'operation': 'add_workspace_member'
            }
        )
        
        try:
            membership = await self.add_workspace_member(
                workspace_id=workspace_id,
                user_id=user_id,
                role=role,
                added_by=self.current_user_id
            )
            
            membership_data = {
                "id": str(membership.id),
                "workspace_id": str(membership.workspace_id),
                "user_id": str(membership.user_id),
                "role": membership.attributes.get('role', 'member'),
                "status": membership.status,
                "created_at": membership.created_at.isoformat() if membership.created_at else None
            }
            
            # Log business event for successful member addition
            self.service_logger.info(
                "Member added to workspace successfully",
                extra={
                    'event_type': 'WORKSPACE_MEMBER_ADDED',
                    'workspace_id': str(workspace_id),
                    'user_id': str(user_id),
                    'role': role,
                    'membership_id': str(membership.id),
                    'added_by': str(self.current_user_id or 'system'),
                    'membership_status': membership.status,
                    'business_impact': 'medium',
                    'audit_event': True
                }
            )
            
            return ServiceResult.success_result(
                message="Member added to workspace successfully",
                data={"membership": membership_data},
                metadata={"workspace_id": str(workspace_id), "user_id": str(user_id)}
            )
            
        except DuplicateResourceException as e:
            logger.warning(f"Duplicate membership: {e}")
            return ServiceResult.warning_result(
                message="User is already a member of this workspace",
                warnings=["DUPLICATE_MEMBERSHIP"],
                metadata={"workspace_id": str(workspace_id), "user_id": str(user_id)}
            )
        
        except ResourceNotFoundException as e:
            return ServiceResult.error_result(
                message=str(e),
                errors=["RESOURCE_NOT_FOUND"],
                metadata={"workspace_id": str(workspace_id), "user_id": str(user_id)}
            )
        
        except Exception as e:
            logger.error(f"Error adding member: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to add workspace member",
                errors=["SYSTEM_ERROR"],
                metadata={"error_type": type(e).__name__}
            )
    
    # ========================================================================
    # Original Methods (kept for backward compatibility)
    # ========================================================================
    
    def _validate_workspace_data_internal(
        self,
        name: str,
        slug: str,
        description: Optional[str] = None,
        parent_workspace_id: Optional[UUID] = None
    ):
        """
        Validate workspace data against business rules.
        
        Args:
            name: Workspace name
            slug: Workspace slug
            description: Workspace description
            parent_workspace_id: Parent workspace ID
            
        Raises:
            ValidationException: If validation fails
        """
        errors = []
        
        # Name validation
        if not name or not name.strip():
            errors.append("Workspace name is required")
        elif len(name) > 100:
            errors.append("Workspace name too long (max 100 characters)")
        elif len(name) < 2:
            errors.append("Workspace name too short (min 2 characters)")
        
        # Slug validation
        if not slug:
            errors.append("Workspace slug is required")
        else:
            slug = self.validate_slug(slug, "Workspace slug")
            if slug in self.RESERVED_SLUGS:
                errors.append(f"Workspace slug '{slug}' is reserved")
        
        # Description validation
        if description and len(description) > 500:
            errors.append("Description too long (max 500 characters)")
        
        if errors:
            # Log validation errors
            self.service_logger.warning(
                "Workspace validation failed",
                extra={
                    'event_type': 'VALIDATION_ERROR',
                    'validation_type': 'workspace_data_validation',
                    'workspace_name': name if name else 'invalid',
                    'workspace_slug': slug if slug else 'invalid', 
                    'validation_errors': errors,
                    'parent_workspace_id': str(parent_workspace_id) if parent_workspace_id else None,
                    'error_count': len(errors)
                }
            )
            raise ValidationException("; ".join(errors))
    
    @log_timing("create_workspace")
    @with_retry(max_attempts=3)
    @audit_action("CREATE_WORKSPACE", capture_args=["name", "slug", "account_id"])
    async def create_workspace(
        self,
        *,
        account_id: UUID,
        name: str,
        slug: Optional[str] = None,
        description: Optional[str] = None,
        parent_workspace_id: Optional[UUID] = None,
        settings: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        owner_id: Optional[UUID] = None,
        auto_add_owner: bool = True
    ) -> Workspace:
        """
        Create a new workspace.
        
        Args:
            account_id: Account this workspace belongs to
            name: Workspace name
            slug: URL-friendly identifier (auto-generated if not provided)
            description: Workspace description
            parent_workspace_id: Parent workspace for hierarchical structure
            settings: Workspace settings
            metadata: Additional metadata
            owner_id: Workspace owner (defaults to current user)
            auto_add_owner: Automatically add owner as admin member
            
        Returns:
            Created workspace
            
        Raises:
            ValidationException: Invalid input
            DuplicateResourceException: Slug already exists
            ResourceNotFoundException: Parent workspace not found
        """
        with self.log_context:
            self.log_operation_start(
                "create_workspace",
                workspace_name=name,
                account_id=str(account_id),
                parent_workspace_id=str(parent_workspace_id) if parent_workspace_id else None,
                owner_id=str(owner_id or self.current_user_id)
            )
            
            # Generate slug if not provided
            if not slug:
                slug = slugify(name)
            
            # Comprehensive validation
            try:
                self._validate_workspace_data_internal(name, slug, description, parent_workspace_id)
            except ValidationException as e:
                logger.warning(
                    f"Workspace validation failed",
                    extra={'name': name, 'slug': slug, 'errors': str(e)}
                )
                raise
            
            # Rate limiting check
            rate_limit_key = f"workspace_create:{account_id}"
            self.enforce_rate_limit(rate_limit_key, max_attempts=10, window_seconds=3600)
            
            # Set owner to current user if not specified
            if not owner_id:
                owner_id = self.current_user_id
            
            # Initialize session
            if self.session:
                session = self.session
                own_session = False
            else:
                session = async_session()
                own_session = True
            
            try:
                async with DatabaseContext(session) as db_session:
                    audit_service = self.get_audit_service(db_session)
                    # Check parent workspace if specified
                    if parent_workspace_id:
                        parent_repo = WorkspaceRepository(
                            db_session,
                            current_user_id=self.current_user_id,
                            request_id=self.request_id
                        )
                        parent = await parent_repo.get_by_id(parent_workspace_id)
                        if not parent:
                            logger.warning(
                                f"Parent workspace not found",
                                extra={'parent_workspace_id': str(parent_workspace_id)}
                            )
                            raise ResourceNotFoundException(f"Parent workspace {parent_workspace_id} not found")
                        
                        if parent.account_id != account_id:
                            logger.warning(
                                f"Parent workspace account mismatch",
                                extra={
                                    'parent_account': str(parent.account_id),
                                    'requested_account': str(account_id)
                                }
                            )
                            raise ValidationException("Parent workspace must belong to the same account")
                        
                        # Check hierarchy depth
                        depth = await self._get_workspace_depth(parent_workspace_id, db_session)
                        if depth >= self.MAX_WORKSPACE_DEPTH:
                            raise ValidationException(f"Maximum workspace hierarchy depth ({self.MAX_WORKSPACE_DEPTH}) exceeded")
                
                    # Check for duplicate slug
                    workspace_repo = WorkspaceRepository(
                        db_session,
                        current_user_id=self.current_user_id,
                        request_id=self.request_id
                    )
                    
                    existing = await workspace_repo.get_by_slug(account_id, slug)
                    if existing:
                        logger.warning(
                            f"Duplicate workspace slug attempted",
                            extra={
                                'slug': slug,
                                'account_id': str(account_id),
                                'existing_workspace_id': str(existing.id)
                            }
                        )
                        
                        # Check if it's soft-deleted
                        if hasattr(existing, 'deleted_at') and existing.deleted_at:
                            error_msg = f"Workspace with slug '{slug}' previously existed (archived)"
                        else:
                            error_msg = f"Workspace with slug '{slug}' already exists in this account"
                        
                        raise DuplicateResourceException(error_msg)
                    
                    # Check workspace limit per account
                    workspace_count = await workspace_repo.count_by_account(account_id)
                    if workspace_count >= self.MAX_WORKSPACES_PER_ACCOUNT:
                        logger.warning(
                            f"Workspace limit exceeded for account",
                            extra={
                                'account_id': str(account_id),
                                'current_count': workspace_count,
                                'limit': self.MAX_WORKSPACES_PER_ACCOUNT
                            }
                        )
                        raise ValidationException(
                            f"Account has reached maximum workspace limit ({self.MAX_WORKSPACES_PER_ACCOUNT})"
                        )
                
                    try:
                        # Create workspace with transaction
                        async with db_session.begin():
                            workspace = await workspace_repo.create(
                                account_id=account_id,
                                name=name,
                                slug=slug,
                                description=description,
                                parent_workspace_id=parent_workspace_id,
                                settings=settings or {},
                                metadata={
                                    **(metadata or {}),
                                    'created_via': 'WorkspaceService',
                                    'owner_id': str(owner_id) if owner_id else None
                                },
                                created_by=self.current_user_id,
                                updated_by=self.current_user_id
                            )
                            
                            # Audit workspace creation
                            await audit_service.log_change(
                                entity=workspace,
                                action="WORKSPACE_CREATED",
                                new_values={
                                    'name': name,
                                    'slug': slug,
                                    'account_id': str(account_id),
                                    'parent_workspace_id': str(parent_workspace_id) if parent_workspace_id else None
                                },
                                reason="New workspace created",
                                metadata={
                                    'created_by': str(self.current_user_id) if self.current_user_id else 'system',
                                    'owner_id': str(owner_id) if owner_id else None,
                                    'auto_add_owner': auto_add_owner
                                },
                                severity=AuditSeverity.INFO
                            )
                    
                            # Add owner as admin member if requested
                            if auto_add_owner and owner_id:
                                membership_repo = WorkspaceMembershipRepository(
                                    db_session,
                                    current_user_id=self.current_user_id,
                                    request_id=self.request_id
                                )
                                
                                membership = await membership_repo.add_member(
                                    workspace_id=workspace.id,
                                    user_id=owner_id,
                                    role="admin",
                                    added_by=self.current_user_id
                                )
                                
                                # Audit membership creation
                                await audit_service.log_change(
                                    entity=membership,
                                    action="WORKSPACE_MEMBER_ADDED",
                                    new_values={
                                        'workspace_id': str(workspace.id),
                                        'user_id': str(owner_id),
                                        'role': 'admin'
                                    },
                                    reason="Owner added as admin during workspace creation"
                                )
                                
                                logger.info(
                                    f"Added owner as workspace admin",
                                    extra={
                                        'workspace_id': str(workspace.id),
                                        'owner_id': str(owner_id)
                                    }
                                )
                        
                        # Cache the workspace
                        self._workspace_cache[workspace.id] = workspace
                        
                        self.log_operation_success(
                            "create_workspace",
                            workspace_id=str(workspace.id),
                            workspace_slug=slug,
                            account_id=str(account_id)
                        )
                        
                        return workspace
                        
                    except IntegrityError as e:
                        await db_session.rollback()
                        self.log_operation_error("create_workspace", e, workspace_slug=slug)
                        
                        if "unique" in str(e).lower():
                            raise DuplicateResourceException(f"Workspace slug must be unique: {slug}")
                        elif "foreign key" in str(e).lower():
                            raise ValidationException("Invalid account or parent workspace reference")
                        else:
                            raise DatabaseException(f"Database constraint violation: {str(e)}")
                        
                    except DuplicateResourceException:
                        raise
                    
                    except ResourceNotFoundException:
                        raise
                    
                    except ValidationException:
                        raise
                        
                    except Exception as e:
                        await db_session.rollback()
                        self.log_operation_error("create_workspace", e, workspace_slug=slug)
                        raise DatabaseException(f"Failed to create workspace: {str(e)}")
                        
            finally:
                if own_session:
                    await session.close()
    
    async def _get_workspace_depth(self, workspace_id: UUID, session: AsyncSession) -> int:
        """
        Get the depth of a workspace in the hierarchy.
        
        Args:
            workspace_id: Workspace ID
            session: Database session
            
        Returns:
            Depth in hierarchy (0 for root)
        """
        depth = 0
        current_id = workspace_id
        
        workspace_repo = WorkspaceRepository(session)
        
        while current_id and depth < self.MAX_WORKSPACE_DEPTH + 1:
            workspace = await workspace_repo.get_by_id(current_id)
            if not workspace or not workspace.parent_workspace_id:
                break
            current_id = workspace.parent_workspace_id
            depth += 1
        
        return depth
    
    @log_timing("update_workspace")
    @with_retry(max_attempts=3)
    async def update_workspace(
        self,
        workspace_id: UUID,
        *,
        name: Optional[str] = None,
        slug: Optional[str] = None,
        description: Optional[str] = None,
        settings: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        is_active: Optional[bool] = None
    ) -> Workspace:
        """
        Update workspace details.
        
        Args:
            workspace_id: Workspace to update
            name: New name
            slug: New slug
            description: New description
            settings: Updated settings (merged with existing)
            metadata: Updated metadata (merged with existing)
            is_active: Active status
            
        Returns:
            Updated workspace
            
        Raises:
            ResourceNotFoundException: Workspace not found
            DuplicateResourceException: New slug already exists
        """
        with self.log_context:
            logger.info(f"Updating workspace {workspace_id}")
            
            async with DatabaseContext(self.session) as db_session:
                workspace_repo = WorkspaceRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                
                workspace = await workspace_repo.get_by_id(workspace_id)
                if not workspace:
                    raise ResourceNotFoundException(f"Workspace {workspace_id} not found")
                
                # Check slug uniqueness if changing
                if slug and slug != workspace.slug:
                    existing = await workspace_repo.get_by_slug(workspace.account_id, slug)
                    if existing:
                        raise DuplicateResourceException(f"Slug '{slug}' already exists")
                
                # Prepare update data
                update_data = {}
                if name is not None:
                    update_data["name"] = name
                if slug is not None:
                    update_data["slug"] = slug
                if description is not None:
                    update_data["description"] = description
                if is_active is not None:
                    update_data["is_active"] = is_active
                
                # Merge settings and metadata
                if settings is not None:
                    current_settings = workspace.settings or {}
                    current_settings.update(settings)
                    update_data["settings"] = current_settings
                
                if metadata is not None:
                    current_metadata = workspace.metadata or {}
                    current_metadata.update(metadata)
                    update_data["metadata"] = current_metadata
                
                update_data["updated_by"] = self.current_user_id
                update_data["updated_at"] = datetime.now(timezone.utc)
                
                try:
                    workspace = await workspace_repo.update(workspace_id, **update_data)
                    await db_session.commit()
                    
                    logger.info(f"Workspace {workspace_id} updated successfully")
                    return workspace
                    
                except IntegrityError as e:
                    await db_session.rollback()
                    if "unique" in str(e).lower():
                        raise DuplicateResourceException(f"Workspace slug must be unique")
                    raise DatabaseException(f"Database error updating workspace: {e}")
    
    @log_timing("delete_workspace")
    async def delete_workspace(
        self,
        workspace_id: UUID,
        *,
        force: bool = False,
        cascade: bool = False
    ) -> bool:
        """
        Delete or soft-delete a workspace.
        
        Args:
            workspace_id: Workspace to delete
            force: Hard delete if True, soft delete otherwise
            cascade: Delete child workspaces if True
            
        Returns:
            True if deleted
            
        Raises:
            ResourceNotFoundException: Workspace not found
            ValidationException: Cannot delete workspace with children
        """
        with self.log_context:
            logger.info(f"Deleting workspace {workspace_id} (force={force}, cascade={cascade})")
            
            async with DatabaseContext(self.session) as db_session:
                workspace_repo = WorkspaceRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                
                workspace = await workspace_repo.get_by_id(workspace_id)
                if not workspace:
                    raise ResourceNotFoundException(f"Workspace {workspace_id} not found")
                
                # Check for child workspaces
                children = await workspace_repo.get_children(workspace_id)
                if children and not cascade:
                    raise ValidationException(
                        f"Cannot delete workspace with {len(children)} child workspaces. "
                        "Use cascade=True to delete all."
                    )
                
                try:
                    if cascade and children:
                        # Recursively delete children
                        for child in children:
                            await self.delete_workspace(
                                child.id,
                                force=force,
                                cascade=True
                            )
                    
                    if force:
                        await workspace_repo.hard_delete(workspace_id)
                    else:
                        await workspace_repo.soft_delete(
                            workspace_id,
                            reason="Workspace deleted by user"
                        )
                    
                    await db_session.commit()
                    
                    logger.info(f"Workspace {workspace_id} deleted successfully")
                    return True
                    
                except Exception as e:
                    await db_session.rollback()
                    logger.error(f"Failed to delete workspace: {e}")
                    raise
    
    @log_timing("add_workspace_member")
    @with_retry(max_attempts=3)
    async def add_workspace_member(
        self,
        workspace_id: UUID,
        user_id: UUID,
        *,
        role: str = "member",
        permissions: Optional[List[str]] = None
    ) -> WorkspaceMembership:
        """
        Add a user to a workspace.
        
        Args:
            workspace_id: Workspace ID
            user_id: User to add
            role: Member role (admin, member, viewer)
            permissions: Additional permissions
            
        Returns:
            Created membership
            
        Raises:
            ResourceNotFoundException: Workspace or user not found
            DuplicateResourceException: User already a member
        """
        with self.log_context:
            logger.info(f"Adding user {user_id} to workspace {workspace_id} as {role}")
            
            async with DatabaseContext(self.session) as db_session:
                # Verify workspace exists
                workspace_repo = WorkspaceRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                workspace = await workspace_repo.get_by_id(workspace_id)
                if not workspace:
                    raise ResourceNotFoundException(f"Workspace {workspace_id} not found")
                
                # Verify user exists
                user_repo = UserRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                user = await user_repo.get_by_id(user_id)
                if not user:
                    raise ResourceNotFoundException(f"User {user_id} not found")
                
                # Add membership
                membership_repo = WorkspaceMembershipRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                
                try:
                    membership = await membership_repo.add_member(
                        workspace_id=workspace_id,
                        user_id=user_id,
                        role=role,
                        permissions=permissions,
                        added_by=self.current_user_id
                    )
                    
                    await db_session.commit()
                    
                    logger.info(
                        f"User added to workspace successfully",
                        extra={
                            "workspace_id": str(workspace_id),
                            "user_id": str(user_id),
                            "role": role
                        }
                    )
                    
                    return membership
                    
                except IntegrityError as e:
                    await db_session.rollback()
                    if "unique" in str(e).lower():
                        raise DuplicateResourceException(
                            f"User {user_id} is already a member of workspace {workspace_id}"
                        )
                    raise DatabaseException(f"Database error adding member: {e}")
    
    @log_timing("remove_workspace_member")
    async def remove_workspace_member(
        self,
        workspace_id: UUID,
        user_id: UUID,
        *,
        reason: Optional[str] = None
    ) -> bool:
        """
        Remove a user from a workspace.
        
        Args:
            workspace_id: Workspace ID
            user_id: User to remove
            reason: Reason for removal
            
        Returns:
            True if removed
            
        Raises:
            ResourceNotFoundException: Membership not found
        """
        with self.log_context:
            logger.info(f"Removing user {user_id} from workspace {workspace_id}")
            
            async with DatabaseContext(self.session) as db_session:
                membership_repo = WorkspaceMembershipRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                
                removed = await membership_repo.remove_member(
                    workspace_id=workspace_id,
                    user_id=user_id,
                    reason=reason or "Removed by admin"
                )
                
                if not removed:
                    raise ResourceNotFoundException(
                        f"User {user_id} is not a member of workspace {workspace_id}"
                    )
                
                await db_session.commit()
                
                logger.info(f"User {user_id} removed from workspace {workspace_id}")
                return True
    
    @log_timing("get_workspace_members")
    async def get_workspace_members(
        self,
        workspace_id: UUID,
        *,
        role: Optional[str] = None,
        is_active: Optional[bool] = True
    ) -> List[WorkspaceMembership]:
        """
        Get members of a workspace.
        
        Args:
            workspace_id: Workspace ID
            role: Filter by role
            is_active: Filter by active status
            
        Returns:
            List of memberships
        """
        with self.log_context:
            logger.info(f"Getting members for workspace {workspace_id}")
            
            async with DatabaseContext(self.session) as db_session:
                membership_repo = WorkspaceMembershipRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                
                members = await membership_repo.get_workspace_members(
                    workspace_id=workspace_id,
                    role=role,
                    is_active=is_active
                )
                
                logger.info(f"Found {len(members)} members in workspace {workspace_id}")
                return members
    
    @log_timing("get_user_workspaces")
    async def get_user_workspaces(
        self,
        user_id: Optional[UUID] = None,
        *,
        account_id: Optional[UUID] = None,
        is_active: Optional[bool] = True
    ) -> List[Workspace]:
        """
        Get workspaces for a user.
        
        Args:
            user_id: User ID (defaults to current user)
            account_id: Filter by account
            is_active: Include only active workspaces
            
        Returns:
            List of workspaces
        """
        with self.log_context:
            if not user_id:
                user_id = self.current_user_id
            
            logger.info(f"Getting workspaces for user {user_id}")
            
            async with DatabaseContext(self.session) as db_session:
                membership_repo = WorkspaceMembershipRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                
                workspaces = await membership_repo.get_user_workspaces(
                    user_id=user_id,
                    account_id=account_id,
                    is_active=is_active
                )
                
                logger.info(f"User {user_id} is member of {len(workspaces)} workspaces")
                return workspaces
    
    # ---------- Simple Methods for Router ----------
    
    @log_timing("list_workspaces")
    async def list_workspaces(
        self,
        account_id: UUID,
        *,
        limit: int = 20,
        offset: int = 0,
        search: Optional[str] = None,
        status: Optional[str] = None,
        workspace_type: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> ServiceResult[Dict[str, Any]]:
        """
        List workspaces for an account with pagination and filtering.
        
        Args:
            account_id: Account ID
            limit: Maximum number of items to return
            offset: Number of items to skip
            search: Search by name, slug, or description
            status: Filter by status
            workspace_type: Filter by workspace type
            request_id: Request ID for tracing
            
        Returns:
            ServiceResult containing paginated workspace data
        """
        try:
            with LogContext(request_id=request_id):
                logger.debug(f"Listing workspaces for account: {account_id} (limit={limit}, offset={offset})")
                
                # Convert offset-based to page-based pagination
                page = (offset // limit) + 1
                page_size = limit
                
                # Create repository with session (AccountService pattern)
                workspace_repo = WorkspaceRepository(self.session)
                
                # Use repository pagination
                workspaces, total, total_pages = await workspace_repo.find_by_account_with_pagination(
                    account_id=account_id,
                    page=page,
                    page_size=page_size,
                    search=search,
                    status=status,
                    workspace_type=workspace_type
                )
                
                # Calculate metadata
                has_next = page < total_pages
                has_prev = page > 1
                
                return ServiceResult.success_result(
                    data={
                        "items": workspaces,
                        "total": total,
                        "page": page,
                        "page_size": page_size,
                        "total_pages": total_pages,
                        "has_next": has_next,
                        "has_prev": has_prev
                    },
                    message=f"Retrieved {len(workspaces)} workspaces"
                )
                
        except Exception as e:
            logger.error(f"Error listing workspaces for account {account_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve workspaces",
                errors=[str(e)]
            )
    
    @log_timing("get_workspace")
    async def get_workspace(
        self,
        workspace_id: UUID,
        *,
        request_id: Optional[str] = None,
    ) -> Optional[Workspace]:
        """
        Get a workspace by ID.
        
        Args:
            workspace_id: Workspace ID
            request_id: Request ID for tracing
            
        Returns:
            Workspace or None
        """
        with LogContext(request_id=request_id):
            logger.debug(f"Getting workspace: {workspace_id}")
            
            async with DatabaseContext(async_session, "get_workspace") as ctx:
                workspace_repo = WorkspaceRepository(ctx.session)
                return await workspace_repo.get_by_id(workspace_id)
    
    @log_timing("create_workspace_simple")
    async def create_workspace_simple(
        self,
        *,
        account_id: UUID,
        name: str,
        slug: str,
        description: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        created_by: UUID,
        request_id: Optional[str] = None,
    ) -> Workspace:
        """
        Simple workspace creation that manages its own session.
        
        Args:
            account_id: Account ID
            name: Workspace name
            slug: Workspace slug
            description: Optional description
            metadata: Optional metadata
            created_by: User creating workspace
            request_id: Request ID for tracing
            
        Returns:
            Created workspace
        """
        with LogContext(request_id=request_id):
            logger.info(f"Creating workspace: {name}")
            
            async with DatabaseContext(async_session, "create_workspace_simple") as ctx:
                workspace_repo = WorkspaceRepository(ctx.session)
                
                async with ctx.transaction("create_workspace"):
                    # Check for duplicate slug
                    existing = await workspace_repo.get_by_slug(slug, account_id)
                    if existing:
                        raise DuplicateResourceException(f"Workspace with slug '{slug}' already exists")
                    
                    # Create workspace
                    workspace = Workspace(
                        account_id=account_id,
                        name=name,
                        slug=slug,
                        description=description,
                        metadata=metadata or {},
                        is_active=True,
                        created_by=created_by,
                        updated_by=created_by
                    )
                    
                    ctx.session.add(workspace)
                    await ctx.commit()
                    await ctx.session.refresh(workspace)
                    
                    logger.info(f"Workspace created: {workspace.id}")
                    return workspace
    
    @log_timing("clone_workspace")
    async def clone_workspace(
        self,
        source_workspace_id: UUID,
        *,
        name: str,
        slug: Optional[str] = None,
        clone_members: bool = False,
        clone_settings: bool = True
    ) -> Workspace:
        """
        Clone an existing workspace.
        
        Args:
            source_workspace_id: Workspace to clone
            name: Name for new workspace
            slug: Slug for new workspace
            clone_members: Copy members to new workspace
            clone_settings: Copy settings to new workspace
            
        Returns:
            Cloned workspace
        """
        with self.log_context:
            logger.info(f"Cloning workspace {source_workspace_id}")
            
            async with DatabaseContext(self.session) as db_session:
                workspace_repo = WorkspaceRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                
                # Get source workspace
                source = await workspace_repo.get_by_id(source_workspace_id)
                if not source:
                    raise ResourceNotFoundException(f"Source workspace {source_workspace_id} not found")
                
                # Create new workspace
                new_workspace = await self.create_workspace(
                    account_id=source.account_id,
                    name=name,
                    slug=slug,
                    description=f"Cloned from {source.name}",
                    parent_workspace_id=source.parent_workspace_id,
                    settings=source.settings if clone_settings else {},
                    metadata={
                        "cloned_from": str(source_workspace_id),
                        "cloned_at": datetime.now(timezone.utc).isoformat()
                    },
                    auto_add_owner=True
                )
                
                # Clone members if requested
                if clone_members:
                    membership_repo = WorkspaceMembershipRepository(
                        db_session,
                        current_user_id=self.current_user_id,
                        request_id=self.request_id
                    )
                    
                    members = await membership_repo.get_workspace_members(source_workspace_id)
                    for member in members:
                        try:
                            await self.add_workspace_member(
                                workspace_id=new_workspace.id,
                                user_id=member.user_id,
                                role=member.role,
                                permissions=member.permissions
                            )
                        except DuplicateResourceException:
                            # Member already added (e.g., owner)
                            pass
                
                logger.info(f"Workspace cloned successfully: {new_workspace.id}")
                return new_workspace
    
    @log_timing("get_workspace_hierarchy")
    async def get_workspace_hierarchy(
        self,
        workspace_id: UUID,
        *,
        depth: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Get workspace hierarchy (parent and children).
        
        Args:
            workspace_id: Workspace ID
            depth: Maximum depth to traverse
            
        Returns:
            Hierarchy structure
        """
        with self.log_context:
            logger.info(f"Getting hierarchy for workspace {workspace_id}")
            
            async with DatabaseContext(self.session) as db_session:
                workspace_repo = WorkspaceRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                
                workspace = await workspace_repo.get_by_id(workspace_id)
                if not workspace:
                    raise ResourceNotFoundException(f"Workspace {workspace_id} not found")
                
                hierarchy = {
                    "id": workspace.id,
                    "name": workspace.name,
                    "slug": workspace.slug,
                    "parent": None,
                    "children": []
                }
                
                # Get parent
                if workspace.parent_workspace_id:
                    parent = await workspace_repo.get_by_id(workspace.parent_workspace_id)
                    if parent:
                        hierarchy["parent"] = {
                            "id": parent.id,
                            "name": parent.name,
                            "slug": parent.slug
                        }
                
                # Get children recursively
                async def get_children_recursive(parent_id: UUID, current_depth: int = 0):
                    if depth and current_depth >= depth:
                        return []
                    
                    children = await workspace_repo.get_children(parent_id)
                    result = []
                    
                    for child in children:
                        child_data = {
                            "id": child.id,
                            "name": child.name,
                            "slug": child.slug,
                            "children": await get_children_recursive(child.id, current_depth + 1)
                        }
                        result.append(child_data)
                    
                    return result
                
                hierarchy["children"] = await get_children_recursive(workspace_id)
                
                return hierarchy