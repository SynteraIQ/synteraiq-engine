"""
Simple Workspace Service following clean logging patterns.

Handles workspace creation, management, and membership operations with
simple logging like auth_service and account_service.
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from core_platform.entities.core.workspace import Workspace
from core_platform.entities.core.memberships import WorkspaceMembership
from core_platform.repositories import WorkspaceRepository
from core_platform.repositories import WorkspaceMembershipRepository
from core_platform.repositories import UserRepository
from core_platform.services.interfaces.service_protocols import ServiceResult

from core_platform.exceptions.business import (
    DuplicateResourceException,
    ValidationException,
    DatabaseException
)

from core_platform.utils.logging import get_logger
from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus

logger = get_logger(__name__)


class WorkspaceService(BaseService):
    """
    Simple workspace management service following clean architecture patterns.

    Features:
    - Workspace CRUD operations
    - Member management
    - Simple logging like auth_service
    """

    def __init__(self, session: Optional[AsyncSession] = None):
        super().__init__(session)

    def get_service_name(self) -> str:
        """Get service name for logging."""
        return "WorkspaceService"

    # ========================================================================
    # Core Workspace Operations
    # ========================================================================

    async def create_workspace(
        self,
        *,
        account_id: UUID,
        name: str,
        slug: Optional[str] = None,
        description: Optional[str] = None,
        is_default: bool = False,
        iq_modules: Optional[List[str]] = None
    ) -> Workspace:
        """
        Create a new workspace.

        Args:
            account_id: Account this workspace belongs to
            name: Workspace name
            slug: URL-friendly identifier (auto-generated if not provided)
            description: Workspace description
            is_default: Whether this is the default workspace for the account
            iq_modules: List of IQ module IDs to enable for this workspace

        Returns:
            Created workspace

        Raises:
            ValidationException: Invalid input
            DuplicateResourceException: Slug already exists
        """
        logger.info(f"Creating workspace: {name} for account: {account_id}")

        # Validate required fields
        if not name or not name.strip():
            logger.warning("Workspace creation failed: missing name")
            raise ValidationException("Workspace name is required")

        if not account_id:
            logger.warning("Workspace creation failed: missing account_id")
            raise ValidationException("Account ID is required")

        # Generate slug if not provided
        if not slug:
            import re
            slug = re.sub(r'[^a-z0-9-]', '-', name.lower().strip()).strip('-')
            if not slug:
                slug = 'workspace'

        try:
            workspace_repo = WorkspaceRepository(self.session)

            # Check for duplicate slug within account
            existing = await workspace_repo.get_by_slug(slug, account_id)
            if existing:
                logger.warning(f"Duplicate workspace slug: {slug} in account {account_id}")
                raise DuplicateResourceException(f"Workspace with slug '{slug}' already exists in this account")

            # Prepare metadata with IQ modules if provided
            metadata = {}
            if iq_modules:
                metadata['iq_modules'] = iq_modules
                logger.info(f"Enabling IQ modules for workspace: {iq_modules}")
            
            # Create workspace using BaseRepository.create_entity() with pre-constructed entity
            workspace = Workspace(
                account_id=account_id,
                name=name,
                slug=slug,
                description=description,
                is_default=is_default,
                metadata=metadata
            )
            
            workspace = await workspace_repo.create_entity(workspace)
            
            # Create templates for each IQ module
            if iq_modules:
                await self._create_iq_templates(workspace.id, iq_modules)

            await self.session.commit()

            logger.info(f"Workspace created successfully: {workspace.id}")
            return workspace

        except IntegrityError as e:
            logger.error(f"Database integrity error creating workspace: {e}")
            await self.session.rollback()

            if "unique" in str(e).lower():
                raise DuplicateResourceException(f"Workspace slug '{slug}' already exists")
            else:
                raise DatabaseException(f"Database constraint violation: {str(e)}")

        except Exception as e:
            logger.error(f"Unexpected error creating workspace: {e}", exc_info=True)
            await self.session.rollback()
            raise DatabaseException(f"Failed to create workspace: {str(e)}")

    async def get_workspace(self, workspace_id: UUID) -> Optional[Workspace]:
        """
        Get workspace by ID.

        Args:
            workspace_id: Workspace UUID

        Returns:
            Workspace or None if not found
        """
        logger.debug(f"Getting workspace: {workspace_id}")

        try:
            workspace_repo = WorkspaceRepository(self.session)
            workspace = await workspace_repo.get_by_id(workspace_id)

            if workspace:
                logger.debug(f"Workspace found: {workspace.name}")
            else:
                logger.warning(f"Workspace not found: {workspace_id}")

            return workspace

        except Exception as e:
            logger.error(f"Error retrieving workspace {workspace_id}: {e}", exc_info=True)
            return None

    async def get_workspace_by_slug(self, account_id: UUID, slug: str) -> Optional[Workspace]:
        """
        Get workspace by slug within an account.

        Args:
            account_id: Account UUID
            slug: Workspace slug

        Returns:
            Workspace or None if not found
        """
        logger.debug(f"Getting workspace by slug: {slug} in account: {account_id}")

        try:
            workspace_repo = WorkspaceRepository(self.session)
            return await workspace_repo.get_by_slug(account_id, slug)

        except Exception as e:
            logger.error(f"Error retrieving workspace by slug {slug}: {e}", exc_info=True)
            return None


    async def list_workspaces_paginated(
        self,
        account_id: UUID,
        *,
        limit: int = 20,
        offset: int = 0,
        search: Optional[str] = None,
        status: Optional[str] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        List workspaces with pagination and filtering.

        Args:
            account_id: Account UUID
            limit: Maximum number of workspaces to return
            offset: Number of workspaces to skip
            search: Search term for name or description
            status: Filter by status

        Returns:
            Dict with items and total count
        """
        logger.debug(f"Listing workspaces with pagination for account: {account_id}")

        try:
            workspace_repo = WorkspaceRepository(self.session)

            # Get paginated results
            page = (offset // limit) + 1 if limit > 0 else 1
            result = await workspace_repo.find_by_account_with_pagination(
                account_id=account_id,
                page=page,
                page_size=limit,
                search=search,
                status=status
            )

            workspaces = result[0]  # items
            total = result[1]       # total count

            # Convert SQLAlchemy entities to dicts to avoid serialization issues
            # This is necessary because ServiceResult will be serialized by FastAPI
            serializable_workspaces = []
            for workspace in workspaces:
                workspace_dict = {
                    "id": workspace.id,
                    "name": workspace.name,
                    "slug": workspace.slug,
                    "description": workspace.description,
                    "account_id": workspace.account_id,
                    "is_default": workspace.is_default,
                    "created_at": workspace.created_at,
                    "updated_at": workspace.updated_at
                }
                serializable_workspaces.append(workspace_dict)

            logger.info(f"Found {len(workspaces)} workspaces (total: {total}) for account {account_id}")

            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message=f"Found {total} workspaces",
                data={
                    "items": serializable_workspaces,
                    "total": total
                }
            )

        except Exception as e:
            logger.error(f"Error listing workspaces with pagination for account {account_id}: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.ERROR,
                message="Failed to list workspaces",
                data={"items": [], "total": 0},
                errors=[str(e)]
            )

    async def get_workspace_details(
        self,
        workspace_id: UUID,
        account_id: UUID
    ) -> ServiceResult[Optional[Workspace]]:
        """
        Get workspace details by ID with account scoping.

        Args:
            workspace_id: Workspace UUID
            account_id: Account UUID for security scoping

        Returns:
            ServiceResult with workspace details or None if not found
        """
        logger.debug(f"Getting workspace details: {workspace_id} for account: {account_id}")

        try:
            workspace_repo = WorkspaceRepository(self.session)
            workspace = await workspace_repo.get_by_id(workspace_id)

            if not workspace:
                logger.warning(f"Workspace not found: {workspace_id}")
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.ERROR,
                    message="Workspace not found",
                    data=None,
                    errors=["NOT_FOUND"]
                )

            # Ensure workspace belongs to the account (security check)
            if workspace.account_id != account_id:
                logger.warning(f"Workspace {workspace_id} does not belong to account {account_id}")
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.ERROR,
                    message="Workspace not found",
                    data=None,
                    errors=["NOT_FOUND"]
                )

            # Convert SQLAlchemy entity to dict to avoid serialization issues
            workspace_dict = {
                "id": workspace.id,
                "name": workspace.name,
                "slug": workspace.slug,
                "description": workspace.description,
                "account_id": workspace.account_id,
                "is_default": workspace.is_default,
                "created_at": workspace.created_at,
                "updated_at": workspace.updated_at
            }

            logger.debug(f"Workspace found: {workspace.name}")
            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message="Workspace details retrieved successfully",
                data=workspace_dict
            )

        except Exception as e:
            logger.error(f"Error retrieving workspace {workspace_id}: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.ERROR,
                message="Failed to retrieve workspace details",
                data=None,
                errors=[str(e)]
            )

    async def update_workspace(
        self,
        workspace_id: UUID,
        *,
        name: Optional[str] = None,
        description: Optional[str] = None,
        settings: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Optional[Workspace]:
        """
        Update workspace details.

        Args:
            workspace_id: Workspace to update
            name: New name
            description: New description
            settings: Updated settings (merged with existing)
            metadata: Updated metadata (merged with existing)

        Returns:
            Updated workspace or None if not found
        """
        logger.info(f"Updating workspace: {workspace_id}")

        try:
            workspace_repo = WorkspaceRepository(self.session)
            workspace = await workspace_repo.get_by_id(workspace_id)

            if not workspace:
                logger.warning(f"Workspace not found for update: {workspace_id}")
                return None

            # Prepare update data
            update_data = {}
            if name is not None:
                update_data["name"] = name
            if description is not None:
                update_data["description"] = description

            # Merge settings and metadata with existing
            if settings is not None:
                current_settings = workspace.settings or {}
                current_settings.update(settings)
                update_data["settings"] = current_settings

            if metadata is not None:
                current_metadata = workspace.metadata or {}
                current_metadata.update(metadata)
                update_data["metadata"] = current_metadata

            if update_data:
                updated_workspace = await workspace_repo.update_by_id(workspace_id, **update_data)
                await self.session.commit()

                logger.info(f"Workspace updated successfully: {workspace_id}")
                return updated_workspace

            return workspace

        except Exception as e:
            logger.error(f"Error updating workspace {workspace_id}: {e}", exc_info=True)
            await self.session.rollback()
            return None

    async def delete_workspace(
        self,
        workspace_id: UUID,
        *,
        soft_delete: bool = True,
        current_user_id: Optional[UUID] = None
    ) -> bool:
        """
        Delete workspace (soft delete by default).

        Args:
            workspace_id: Workspace to delete
            soft_delete: Whether to soft delete (default) or hard delete
            current_user_id: User performing deletion

        Returns:
            True if deleted successfully
        """
        logger.info(f"Deleting workspace: {workspace_id} (soft_delete={soft_delete})")

        try:
            workspace_repo = WorkspaceRepository(self.session)

            success = await workspace_repo.delete_by_id(workspace_id, soft=soft_delete)

            if success:
                await self.session.commit()
                logger.info(f"Workspace deleted successfully: {workspace_id}")
            else:
                logger.warning(f"Workspace not found for deletion: {workspace_id}")

            return success

        except Exception as e:
            logger.error(f"Error deleting workspace {workspace_id}: {e}", exc_info=True)
            await self.session.rollback()
            return False

    async def setup_workspace_domain(
        self,
        workspace_id: UUID,
        domain: str,
        settings: Optional[Dict[str, Any]] = None,
        user_id: Optional[UUID] = None
    ) -> ServiceResult:
        """
        Setup workspace with domain-specific configuration and templates.
        
        Args:
            workspace_id: Workspace to setup
            domain: Domain to enable (finance, hr, it, etc.)
            settings: Domain-specific settings
            user_id: User performing the setup
            
        Returns:
            ServiceResult with setup details including templates created
        """
        logger.info(f"Setting up workspace {workspace_id} for domain: {domain}")
        
        try:
            # Get workspace
            workspace_repo = WorkspaceRepository(self.session)
            workspace = await workspace_repo.get_by_id(workspace_id)
            
            if not workspace:
                return ServiceResult(
                    success=False,
                    message="Workspace not found",
                    errors=["WORKSPACE_NOT_FOUND"]
                )
            
            # Track what we create
            templates_created = []
            definitions_created = []
            roles_created = []
            
            # Use service layer instead of repositories
            from core_platform.services.workflow.management.template_service import WorkflowTemplateService
            from core_platform.services.workflow.management.definition_service import WorkflowDefinitionService
            from core_platform.services.core.role_service import RoleService
            from core_platform.services.core.user_role_service import UserRoleService
            
            template_service = WorkflowTemplateService(self.session)
            definition_service = WorkflowDefinitionService(self.session)
            role_service = RoleService(self.session)
            user_role_service = UserRoleService(self.session)
            
            # Create domain-specific workflow templates
            if domain == "finance":
                # Create workspace-specific finance workflow templates using service
                templates_result = await template_service.create_core_templates(
                    account_id=workspace.account_id,
                    created_by=user_id
                )
                
                if templates_result.success:
                    for template in templates_result.data:
                        templates_created.append({
                            "id": str(template.id),
                            "name": template.name,
                            "type": "approval",
                            "domain": template.domain,
                            "category": template.category
                        })
                        logger.info(f"Created finance template: {template.name}")
                        
                        # Create workflow definitions from templates
                        definition_result = await definition_service.create_workflow(
                            template_id=template.id,
                            account_id=workspace.account_id,
                            workspace_id=workspace_id,
                            name=f"{template.name} - {workspace.name}",
                            description=f"Workspace-specific {template.description}",
                            workflow_type="finance_approval",
                            created_by=user_id
                        )
                        
                        if definition_result.success:
                            definitions_created.append({
                                "id": str(definition_result.data.id),
                                "name": definition_result.data.name,
                                "workflow_type": definition_result.data.workflow_type
                            })
                            logger.info(f"Created workflow definition: {definition_result.data.name}")
                        else:
                            logger.warning(f"Failed to create definition from template {template.name}: {definition_result.errors}")
                else:
                    logger.warning(f"Failed to create finance templates: {templates_result.errors}")
                    
                # Create finance-specific workspace roles
                finance_roles = [
                    {
                        "name": "Workspace Admin",
                        "account_id": workspace.account_id,
                        "description": "Full control over workspace",
                        "permissions": ["workspace.admin", "workspace.manage", "workflow.create", "workflow.manage"],
                        "created_by": user_id
                    },
                    {
                        "name": "Finance Manager", 
                        "account_id": workspace.account_id,
                        "description": "Approve finance requests",
                        "permissions": ["workflow.approve", "finance.manage", "proposal.approve"],
                        "created_by": user_id
                    },
                    {
                        "name": "Department Head",
                        "account_id": workspace.account_id,
                        "description": "Approve department expenses", 
                        "permissions": ["department.manage", "proposal.approve.department"],
                        "created_by": user_id
                    },
                    {
                        "name": "CFO",
                        "account_id": workspace.account_id,
                        "description": "Approve high-value items",
                        "permissions": ["finance.cfo", "proposal.approve.high_value"],
                        "created_by": user_id
                    },
                    {
                        "name": "Finance Reviewer",
                        "account_id": workspace.account_id,
                        "description": "Review and process requests",
                        "permissions": ["finance.review", "proposal.process"],
                        "created_by": user_id
                    },
                    {
                        "name": "Finance Viewer",
                        "account_id": workspace.account_id,
                        "description": "Read-only access to finance data",
                        "permissions": ["finance.view", "proposal.view"],
                        "created_by": user_id
                    }
                ]
                
                for role_data in finance_roles:
                    try:
                        role_result = await role_service.create(role_data)
                        if role_result.success:
                            role_info = role_result.data["role"]
                            roles_created.append({
                                "id": role_info["id"],
                                "name": role_info["name"],
                                "description": role_info["description"]
                            })
                            logger.info(f"Created workspace role: {role_info['name']}")
                            
                            # Assign workspace admin role to the user who setup the workspace
                            if role_info["name"] == "Workspace Admin" and user_id:
                                assignment_result = await user_role_service.assign_role(
                                    user_id=user_id,
                                    role_id=UUID(role_info["id"]),
                                    scope="workspace",
                                    account_id=workspace.account_id,
                                    workspace_id=workspace_id,
                                    assigned_by=user_id
                                )
                                
                                if assignment_result.success:
                                    logger.info(f"Assigned Workspace Admin role to user {user_id}")
                                else:
                                    logger.warning(f"Failed to assign admin role: {assignment_result.errors}")
                        else:
                            logger.warning(f"Failed to create role {role_data['name']}: {role_result.errors}")
                    except Exception as e:
                        logger.warning(f"Failed to create role {role_data['name']}: {e}")
                        
            elif domain == "hr":
                # Create HR workflow templates
                # TODO: Add HR-specific templates (leave approval, onboarding, etc.)
                pass
                
            elif domain == "it":
                # Create IT workflow templates
                # TODO: Add IT-specific templates (access request, incident management, etc.)
                pass
            
            # Update workspace metadata to track enabled domains
            current_metadata = workspace.metadata or {}
            enabled_domains = current_metadata.get("enabled_domains", [])
            if domain not in enabled_domains:
                enabled_domains.append(domain)
            current_metadata["enabled_domains"] = enabled_domains
            
            # Add domain-specific settings
            if settings:
                domain_settings = current_metadata.get("domain_settings", {})
                domain_settings[domain] = settings
                current_metadata["domain_settings"] = domain_settings
            
            # Update workspace
            await workspace_repo.update_by_id(
                workspace_id,
                metadata=current_metadata
            )
            
            await self.session.commit()
            
            logger.info(f"Workspace {workspace_id} setup completed for {domain} domain")
            
            return ServiceResult(
                success=True,
                message=f"Workspace setup completed for {domain} domain",
                data={
                    "workspace_id": str(workspace_id),
                    "domain": domain,
                    "templates_created": templates_created,
                    "definitions_created": definitions_created,
                    "roles_created": roles_created,
                    "enabled_domains": enabled_domains,
                    "setup_summary": {
                        "templates_count": len(templates_created),
                        "definitions_count": len(definitions_created),
                        "roles_count": len(roles_created),
                        "admin_assigned": any(role["name"] == "Workspace Admin" for role in roles_created)
                    }
                }
            )
            
        except Exception as e:
            logger.error(f"Error setting up workspace domain: {e}", exc_info=True)
            await self.session.rollback()
            return ServiceResult(
                success=False,
                message=f"Failed to setup workspace: {str(e)}",
                errors=["SETUP_ERROR"]
            )

    # ========================================================================
    # Workspace Membership Operations
    # ========================================================================

    async def add_workspace_member(
        self,
        workspace_id: UUID,
        user_id: UUID,
        role: str = "member",
        added_by: Optional[UUID] = None
    ) -> Optional[WorkspaceMembership]:
        """
        Add a user to a workspace.

        Args:
            workspace_id: Workspace UUID
            user_id: User UUID to add
            role: Member role (admin, member, viewer)
            added_by: User adding the member

        Returns:
            Created membership or None if failed
        """
        logger.info(f"Adding user {user_id} to workspace {workspace_id} as {role}")

        try:
            # Verify workspace exists
            workspace_repo = WorkspaceRepository(self.session)
            workspace = await workspace_repo.get_by_id(workspace_id)
            if not workspace:
                logger.warning(f"Workspace not found: {workspace_id}")
                return None

            # Verify user exists
            user_repo = UserRepository(self.session)
            user = await user_repo.get_by_id(user_id)
            if not user:
                logger.warning(f"User not found: {user_id}")
                return None

            # Add membership
            membership_repo = WorkspaceMembershipRepository(self.session)
            membership = await membership_repo.create(
                workspace_id=workspace_id,
                user_id=user_id,
                status="active",
                attributes={
                    "role": role,
                    "added_by": str(added_by) if added_by else None
                }
            )

            await self.session.commit()

            logger.info(f"User added to workspace successfully: {membership.id}")
            return membership

        except IntegrityError as e:
            logger.warning(f"User {user_id} already member of workspace {workspace_id}")
            await self.session.rollback()
            return None

        except Exception as e:
            logger.error(f"Error adding member to workspace: {e}", exc_info=True)
            await self.session.rollback()
            return None

    async def remove_workspace_member(
        self,
        workspace_id: UUID,
        user_id: UUID
    ) -> bool:
        """
        Remove a user from a workspace.

        Args:
            workspace_id: Workspace UUID
            user_id: User UUID to remove

        Returns:
            True if removed successfully
        """
        logger.info(f"Removing user {user_id} from workspace {workspace_id}")

        try:
            membership_repo = WorkspaceMembershipRepository(self.session)
            success = await membership_repo.remove_member(workspace_id, user_id)

            if success:
                await self.session.commit()
                logger.info(f"User removed from workspace successfully")
            else:
                logger.warning(f"Membership not found for removal")

            return success

        except Exception as e:
            logger.error(f"Error removing member from workspace: {e}", exc_info=True)
            await self.session.rollback()
            return False

    async def get_workspace_members(
        self,
        workspace_id: UUID,
        *,
        role: Optional[str] = None,
        is_active: bool = True
    ) -> List[WorkspaceMembership]:
        """
        Get members of a workspace.

        Args:
            workspace_id: Workspace UUID
            role: Filter by role
            is_active: Filter by active status

        Returns:
            List of memberships
        """
        logger.debug(f"Getting members for workspace {workspace_id}")

        try:
            membership_repo = WorkspaceMembershipRepository(self.session)
            members = await membership_repo.find_by_workspace(
                workspace_id=workspace_id,
                role=role,
                is_active=is_active
            )

            logger.debug(f"Found {len(members)} members in workspace {workspace_id}")
            return members

        except Exception as e:
            logger.error(f"Error getting workspace members: {e}", exc_info=True)
            return []
    
    # ========================================================================
    # IQ Module Operations
    # ========================================================================
    
    async def _create_iq_templates(self, workspace_id: UUID, iq_modules: List[str]) -> None:
        """
        Create templates and configurations for enabled IQ modules.
        
        Args:
            workspace_id: Workspace UUID
            iq_modules: List of IQ module IDs to set up
        """
        logger.info(f"Creating IQ templates for workspace {workspace_id}: {iq_modules}")
        
        for module_id in iq_modules:
            try:
                if module_id == "knowledge_iq":
                    await self._setup_knowledge_iq(workspace_id)
                elif module_id == "capex_iq":
                    await self._setup_capex_iq(workspace_id)
                elif module_id == "field_iq":
                    await self._setup_field_iq(workspace_id)
                elif module_id == "workflow_iq":
                    await self._setup_workflow_iq(workspace_id)
                elif module_id == "safety_iq":
                    await self._setup_safety_iq(workspace_id)
                # Add other modules as needed
                
                logger.info(f"Successfully set up {module_id} for workspace {workspace_id}")
            except Exception as e:
                logger.error(f"Failed to set up {module_id}: {e}", exc_info=True)
                # Continue with other modules even if one fails
    
    async def _setup_knowledge_iq(self, workspace_id: UUID) -> None:
        """Set up KnowledgeIQ foundation module."""
        # TODO: Create document libraries, RAG configuration, etc.
        logger.info(f"Setting up KnowledgeIQ for workspace {workspace_id}")
    
    async def _setup_capex_iq(self, workspace_id: UUID) -> None:
        """Set up CapEx IQ module with templates."""
        # TODO: Create CapEx proposal templates, approval workflows, etc.
        logger.info(f"Setting up CapEx IQ for workspace {workspace_id}")
    
    async def _setup_field_iq(self, workspace_id: UUID) -> None:
        """Set up Field IQ module."""
        # TODO: Create field report templates, asset tracking, etc.
        logger.info(f"Setting up Field IQ for workspace {workspace_id}")
    
    async def _setup_workflow_iq(self, workspace_id: UUID) -> None:
        """Set up Workflow IQ module."""
        # TODO: Create workflow templates, automation rules, etc.
        logger.info(f"Setting up Workflow IQ for workspace {workspace_id}")
    
    async def _setup_safety_iq(self, workspace_id: UUID) -> None:
        """Set up Safety IQ module."""
        # TODO: Create safety checklists, incident templates, etc.
        logger.info(f"Setting up Safety IQ for workspace {workspace_id}")
    
    # ========================================================================
    # Metadata Operations
    # ========================================================================
    
    async def get_workspace_metadata(
        self,
        account_id: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get comprehensive metadata for workspace configuration.
        
        Args:
            account_id: Account UUID
            
        Returns:
            ServiceResult with metadata including workspace types, limits, and statistics
        """
        logger.info(f"Getting workspace metadata for account {account_id}")
        
        try:
            workspace_repo = WorkspaceRepository(self.session)
            
            # Get workspace statistics
            workspaces = await workspace_repo.find_by_account(account_id)
            active_workspaces = [w for w in workspaces if not w.deleted_at]
            
            # Count active IQ modules across all workspaces
            active_iq_modules = set()
            for workspace in active_workspaces:
                if workspace.metadata and 'iq_modules' in workspace.metadata:
                    active_iq_modules.update(workspace.metadata['iq_modules'])
            
            metadata = {
                "workspace_types": [
                    {"id": "default", "name": "Standard Workspace", "description": "General purpose workspace"},
                    {"id": "project", "name": "Project Workspace", "description": "Project-focused workspace"},
                    {"id": "department", "name": "Department Workspace", "description": "Department-specific workspace"},
                    {"id": "regional", "name": "Regional Workspace", "description": "Regional operations workspace"}
                ],
                "settings_schema": {
                    "theme": {"type": "string", "enum": ["light", "dark", "auto"]},
                    "timezone": {"type": "string", "format": "timezone"},
                    "currency": {"type": "string", "enum": ["USD", "EUR", "INR", "GBP"]},
                    "fiscal_year_start": {"type": "integer", "min": 1, "max": 12}
                },
                "limits": {
                    "max_users": 1000,
                    "max_projects": 10000,
                    "max_storage_gb": 1000,
                    "max_api_calls_per_month": 1000000,
                    "max_iq_modules": 10
                },
                "statistics": {
                    "total_workspaces": len(workspaces),
                    "active_workspaces": len(active_workspaces),
                    "active_iq_modules": list(active_iq_modules),
                    "storage_used_gb": 0  # TODO: Calculate actual storage
                }
            }
            
            return ServiceResult(
                success=True,
                data=metadata,
                message="Metadata retrieved successfully"
            )
            
        except Exception as e:
            logger.error(f"Error getting workspace metadata: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                message=f"Failed to get workspace metadata: {str(e)}",
                errors=["METADATA_ERROR"]
            )
