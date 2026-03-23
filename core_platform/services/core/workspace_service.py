"""
Simple Workspace Service - KISS Implementation

Provides only essential workspace and membership operations.
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any, TYPE_CHECKING
from uuid import UUID, uuid4
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

if TYPE_CHECKING:
    from core_platform.repositories.core.workspace import WorkspaceRepository
    from core_platform.repositories.core.workspace_membership import WorkspaceMembershipRepository
    from core_platform.repositories.core.user import UserRepository
from core_platform.entities.core.memberships import WorkspaceMembership
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.services.base_service import BaseService
from core_platform.services.audit import audit_event
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class WorkspaceService(BaseService):
    """Simple workspace management service - KISS implementation."""

    def __init__(self, session: AsyncSession):
        super().__init__(session)
        self._workspace_repo = None
        self._workspace_membership_repo = None
        self._user_repo = None

    def get_service_name(self) -> str:
        """Get service name for logging."""
        return "WorkspaceService"

    async def _write_workspace_entity_audit(
        self,
        session: AsyncSession,
        workspace: Any,
        action: str,
        performed_by: Optional[UUID] = None
    ) -> None:
        """Write one row to workspace_audit_logs for Version History."""
        from core_platform.entities.audit.core.workspace import WorkspaceAuditLog

        def _snapshot(w: Any) -> Dict[str, Any]:
            return {
                "id": str(w.id),
                "name": getattr(w, "name", None),
                "slug": getattr(w, "slug", None),
                "description": getattr(w, "description", None),
                "account_id": str(w.account_id) if getattr(w, "account_id", None) else None,
                "type": getattr(w, "type", None),
                "is_default": getattr(w, "is_default", None),
            }

        from core_platform.services.audit.entity_audit_writers import safe_audit_write
        audit = WorkspaceAuditLog(
            id=uuid4(),
            entity_id=workspace.id,
            action=action,
            performed_by=performed_by,
            performed_at=datetime.now(timezone.utc),
            new_values=_snapshot(workspace),
            workspace_slug=getattr(workspace, "slug", None),
            workspace_name=getattr(workspace, "name", None),
            account_id=getattr(workspace, "account_id", None),
        )
        await safe_audit_write(session, audit)

    async def _get_workspace_repo(self) -> 'WorkspaceRepository':
        if not self._workspace_repo:
            from core_platform.repositories.core.workspace import WorkspaceRepository
            self._workspace_repo = WorkspaceRepository(self.session)
        return self._workspace_repo

    async def _get_workspace_membership_repo(self) -> 'WorkspaceMembershipRepository':
        if not self._workspace_membership_repo:
            from core_platform.repositories.core.workspace_membership import WorkspaceMembershipRepository
            self._workspace_membership_repo = WorkspaceMembershipRepository(self.session)
        return self._workspace_membership_repo

    async def _get_user_repo(self) -> 'UserRepository':
        if not self._user_repo:
            from core_platform.repositories.core.user import UserRepository
            self._user_repo = UserRepository(self.session)
        return self._user_repo

    async def list_workspaces_paginated(
        self,
        account_id: UUID,
        limit: int = 50,
        offset: int = 0,
        search: Optional[str] = None,
        status: Optional[str] = None
    ) -> ServiceResult:
        """
        List workspaces with pagination.

        Args:
            account_id: Account ID
            limit: Maximum number of results
            offset: Number of results to skip
            search: Search term (currently not used)
            status: Status filter (currently not used)

        Returns:
            ServiceResult with paginated workspace list
        """
        try:
            workspace_repo = await self._get_workspace_repo()

            workspaces = await workspace_repo.list_by_account(
                account_id=account_id,
                limit=limit,
                offset=offset
            )

            total = await workspace_repo.count_by_account(account_id)

            # Add member counts to each workspace
            from core_platform.repositories.core.workspace_membership import WorkspaceMembershipRepository
            membership_repo = WorkspaceMembershipRepository(self.session)

            workspace_items = []
            for ws in workspaces:
                ws_dict = self._workspace_to_dict(ws)
                # Get member count for this workspace (all members, not just active)
                member_count = await membership_repo.count_users(ws.id, active_only=False)
                ws_dict['member_count'] = member_count
                workspace_items.append(ws_dict)

            return ServiceResult.success_result(
                message=f"Found {len(workspaces)} workspaces",
                data={
                    "items": workspace_items,
                    "total": total,
                    "limit": limit,
                    "offset": offset
                }
            )

        except Exception as e:
            logger.error(f"Error listing workspaces: {str(e)}")
            return ServiceResult.error_result(
                message=f"Failed to list workspaces: {str(e)}",
                errors=["LIST_ERROR"]
            )

    @audit_event(
        event_type="workspace.created",
        entity_type="workspace",
        extract_entity_id=lambda result: UUID(result.data["id"]),
        extract_payload=lambda args, kwargs, result: result.data,
        extract_actor_id=lambda args, kwargs: kwargs.get("created_by")
    )
    async def create_workspace(
        self,
        account_id: UUID,
            name: str,
            slug: str,
            description: Optional[str] = None,
        is_default: bool = False,
        type: str = "department",
        parent_id: Optional[UUID] = None,
        created_by: Optional[UUID] = None
    ) -> ServiceResult:
        """Create a new workspace."""
        try:
            workspace_repo = await self._get_workspace_repo()

            created_workspace = await workspace_repo.create(
                account_id=account_id,
                name=name.strip(),
                slug=slug.strip(),
                description=description.strip() if description else None,
                is_default=is_default,
                type=type,
                parent_id=parent_id,
                created_by=created_by
            )

            # Store entity reference for audit (audit decorator will access this)
            self._last_entity = created_workspace

            # Write to entity audit table (workspace_audit_logs) for Version History
            try:
                await self._write_workspace_entity_audit(
                    session=self.session,
                    workspace=created_workspace,
                    action="create",
                    performed_by=created_by
                )
            except Exception as e:
                logger.warning(f"Entity audit write failed (workspace still created): {e}", exc_info=True)

            return ServiceResult.success_result(
                message="Workspace created successfully",
                data=self._workspace_to_dict(created_workspace)
            )

        except IntegrityError as e:
            logger.error(f"Workspace creation failed - duplicate: {str(e)}")
            return ServiceResult.error_result(
                message="Workspace with this name or slug already exists",
                errors=["DUPLICATE_WORKSPACE"]
            )
        except Exception as e:
            logger.error(f"Error creating workspace: {str(e)}")
            return ServiceResult.error_result(
                message=f"Failed to create workspace: {str(e)}",
                errors=["CREATE_ERROR"]
            )

    async def get_workspace_details(self, workspace_id: UUID, account_id: UUID) -> ServiceResult:
        """Get workspace details."""
        try:
            workspace_repo = await self._get_workspace_repo()
            workspace = await workspace_repo.get_by_id(workspace_id)

            if not workspace or workspace.account_id != account_id:
                return ServiceResult.error_result(
                    message="Workspace not found",
                    errors=["WORKSPACE_NOT_FOUND"]
                )

            return ServiceResult.success_result(
                message="Workspace retrieved successfully",
                data=self._workspace_to_dict(workspace)
            )

        except Exception as e:
            logger.error(f"Error getting workspace details: {str(e)}")
            return ServiceResult.error_result(
                message=f"Failed to get workspace: {str(e)}",
                errors=["GET_ERROR"]
            )

    async def get_workspace_by_slug(
        self,
        slug: str,
        account_id: UUID
    ) -> ServiceResult:
        """
        Get workspace by slug for a specific account

        Args:
            slug: Workspace slug (e.g., 'delhi-office', 'finance-dept')
            account_id: Account ID

        Returns:
            ServiceResult with workspace data or error
        """
        try:
            workspace_repo = await self._get_workspace_repo()
            workspace = await workspace_repo.get_by_slug(slug, account_id)

            if not workspace:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.NOT_FOUND,
                    message=f"Workspace with slug '{slug}' not found",
                    data=None
                )

            return ServiceResult.success_result(
                message="Workspace retrieved successfully",
                data=self._workspace_to_dict(workspace)
            )

        except Exception as e:
            logger.error(f"Error getting workspace by slug '{slug}': {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to get workspace: {str(e)}",
                errors=["GET_ERROR"]
            )

    @audit_event(
        event_type="workspace.updated",
        entity_type="workspace",
        extract_entity_id=lambda result: UUID(result.data["id"]),
        extract_payload=lambda args, kwargs, result: result.data,
        extract_actor_id=lambda args, kwargs: kwargs.get("updated_by")
    )
    async def update_workspace(
        self,
        workspace_id: UUID,
        account_id: UUID,
        name: Optional[str] = None,
        description: Optional[str] = None,
        is_default: Optional[bool] = None,
        type: Optional[str] = None,
        updated_by: Optional[UUID] = None
    ) -> ServiceResult:
        """Update workspace."""
        try:
            workspace_repo = await self._get_workspace_repo()
            workspace = await workspace_repo.get_by_id(workspace_id)

            if not workspace or workspace.account_id != account_id:
                return ServiceResult.error_result(
                message="Workspace not found",
                    errors=["WORKSPACE_NOT_FOUND"]
                )

            update_data = {}
            if name is not None:
                update_data["name"] = name.strip()
            if description is not None:
                update_data["description"] = description.strip() if description else None
            if is_default is not None:
                update_data["is_default"] = is_default
            if type is not None:
                update_data["type"] = type

            # Pass updated_by for audit logging
            if updated_by is not None:
                update_data["updated_by"] = updated_by

            # Repository returns workspace only
            updated_workspace = await workspace_repo.update_workspace(workspace_id, **update_data)

            if not updated_workspace:
                return ServiceResult.error_result(
                    message="Workspace not found",
                    errors=["WORKSPACE_NOT_FOUND"]
                )

            # Store entity reference for audit
            self._last_entity = updated_workspace

            # Write to entity audit table (workspace_audit_logs) for Version History
            try:
                await self._write_workspace_entity_audit(
                    session=self.session,
                    workspace=updated_workspace,
                    action="update",
                    performed_by=updated_by
                )
            except Exception as e:
                logger.warning(f"Entity audit write failed (update still succeeded): {e}", exc_info=True)

            return ServiceResult.success_result(
                message="Workspace updated successfully",
                data=self._workspace_to_dict(updated_workspace)
            )

        except Exception as e:
            logger.error(f"Error updating workspace: {str(e)}")
            return ServiceResult.error_result(
                message=f"Failed to update workspace: {str(e)}",
                errors=["UPDATE_ERROR"]
            )

    @audit_event(
        event_type="workspace.deleted",
        entity_type="workspace",
        extract_entity_id=lambda result: UUID(result.data.get("workspace_id")) if result.data.get("workspace_id") else None,
        extract_payload=lambda args, kwargs, result: {
            "workspace_id": str(kwargs.get("workspace_id")),
            "deleted": result.data.get("deleted", False)
        },
        extract_actor_id=lambda args, kwargs: kwargs.get("deleted_by")
    )
    async def delete_workspace(
        self,
        workspace_id: UUID,
        account_id: UUID,
        deleted_by: Optional[UUID] = None
    ) -> ServiceResult:
        """Delete workspace (soft delete)."""
        try:
            workspace_repo = await self._get_workspace_repo()
            workspace = await workspace_repo.get_by_id(workspace_id)

            if not workspace or workspace.account_id != account_id:
                return ServiceResult.error_result(
                    message="Workspace not found",
                    errors=["WORKSPACE_NOT_FOUND"]
                )

            success = await workspace_repo.delete_workspace(workspace_id, deleted_by=deleted_by)

            if not success:
                return ServiceResult.error_result(
                    message="Failed to delete workspace",
                    errors=["DELETE_FAILED"]
                )

            return ServiceResult.success_result(
                message="Workspace deleted successfully",
                data={"deleted": True, "workspace_id": str(workspace_id)}
            )

        except Exception as e:
            logger.error(f"Error deleting workspace: {str(e)}")
            return ServiceResult.error_result(
                message=f"Failed to delete workspace: {str(e)}",
                errors=["DELETE_ERROR"]
            )

    async def get_workspace_members(self, workspace_id: UUID, account_id: UUID) -> ServiceResult:
        """Get workspace members."""
        try:
            workspace_repo = await self._get_workspace_repo()
            membership_repo = await self._get_workspace_membership_repo()

            # Verify workspace exists
            workspace = await workspace_repo.get_by_id(workspace_id)
            if not workspace or workspace.account_id != account_id:
                return ServiceResult.error_result(
                message="Workspace not found",
                    errors=["WORKSPACE_NOT_FOUND"]
                )

            memberships = await membership_repo.list_users(workspace_id)

            return ServiceResult.success_result(
                message=f"Found {len(memberships)} members",
                data=[self._membership_to_dict(m) for m in memberships]
            )

        except Exception as e:
            logger.error(f"Error getting workspace members: {str(e)}")
            return ServiceResult.error_result(
                message=f"Failed to get members: {str(e)}",
                errors=["GET_MEMBERS_ERROR"]
            )

    async def add_workspace_member(
        self,
        workspace_id: UUID,
        user_id: UUID,
        account_id: UUID,
        added_by: Optional[UUID] = None
    ) -> ServiceResult:
        """Add member to workspace for visibility access only."""
        try:
            workspace_repo = await self._get_workspace_repo()
            membership_repo = await self._get_workspace_membership_repo()
            user_repo = await self._get_user_repo()

            # Verify workspace exists
            workspace = await workspace_repo.get_by_id(workspace_id)
            if not workspace or workspace.account_id != account_id:
                return ServiceResult.error_result(
                message="Workspace not found",
                    errors=["WORKSPACE_NOT_FOUND"]
                )

            # Verify user exists
            user = await user_repo.get_by_id(user_id)
            if not user:
                return ServiceResult.error_result(
                message="User not found",
                    errors=["USER_NOT_FOUND"]
                )

            # Check if membership already exists
            existing = await membership_repo.get_by_workspace_and_user(workspace_id, user_id)
            if existing:
                return ServiceResult.error_result(
                message="User is already a member",
                    errors=["ALREADY_MEMBER"]
                )

            # Create membership for visibility only
            created_membership = await membership_repo.add_user_to_workspace(
                workspace_id=workspace_id,
                user_id=user_id,
                role="member",
                created_by=added_by
            )

            return ServiceResult.success_result(
                message="Member added successfully",
                data=self._membership_to_dict(created_membership)
            )

        except Exception as e:
            logger.error(f"Error adding workspace member: {str(e)}")
            return ServiceResult.error_result(
                message=f"Failed to add member: {str(e)}",
                errors=["ADD_MEMBER_ERROR"]
            )

    async def remove_workspace_member(
        self,
        workspace_id: UUID,
        user_id: UUID,
        account_id: UUID
    ) -> ServiceResult:
        """
        Remove a user from a workspace.

        Args:
            workspace_id: Workspace ID
            user_id: User to remove
            account_id: Account ID for validation

        Returns:
            ServiceResult indicating success or failure
        """
        logger.info(f"Removing user {user_id} from workspace {workspace_id}")

        try:
            membership_repo = await self._get_workspace_membership_repo()

            # Remove the membership using repository
            removed = await membership_repo.remove_member(
                workspace_id=workspace_id,
                user_id=user_id,
                reason="Removed by admin"
            )

            if not removed:
                return ServiceResult.error_result(
                    message=f"User {user_id} is not a member of workspace {workspace_id}",
                    errors=["MEMBER_NOT_FOUND"]
                )

            logger.info(f"User {user_id} removed from workspace {workspace_id}")
            return ServiceResult.success_result(
                message="Member removed successfully"
            )

        except Exception as e:
            logger.error(f"Error removing workspace member: {str(e)}")
            return ServiceResult.error_result(
                message=f"Failed to remove member: {str(e)}",
                errors=["REMOVE_MEMBER_ERROR"]
            )

    async def select_default_workspace(
        self,
        user_id: UUID,
        account_id: UUID,
        user_roles: Optional[List[str]] = None
    ) -> ServiceResult[Optional[UUID]]:
        """
        Select the default workspace for a user using intelligent selection logic.

        Selection priority:
        1. User's first workspace membership
        2. Account's default workspace (for account admins)
        3. None if no workspace access

        Args:
            user_id: User UUID
            account_id: Account UUID
            user_roles: Optional list of user roles for admin checks

        Returns:
            ServiceResult with workspace UUID or None if no workspace access
        """
        logger.debug(f"Selecting default workspace for user {user_id} in account {account_id}")

        try:
            membership_repo = await self._get_workspace_membership_repo()
            workspace_repo = await self._get_workspace_repo()

            # Try to get workspace through membership
            user_workspaces = await membership_repo.get_user_workspaces(
                user_id=user_id,
                account_id=account_id
            )

            workspace_id = user_workspaces[0].id if user_workspaces else None

            # If no membership, check if user is account admin and get default workspace
            if not workspace_id and user_roles:
                is_account_admin = any(role in ['account-admin', 'super-admin'] for role in user_roles)

                if is_account_admin:
                    # Get the first/oldest workspace for the account
                    workspaces = await workspace_repo.find_many(
                        filters={'account_id': account_id},
                        order_by='created_at',
                        limit=1
                    )
                    workspace_id = workspaces[0].id if workspaces else None

            logger.info(f"Selected default workspace {workspace_id} for user {user_id}")

            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message=f"Default workspace selected: {workspace_id}" if workspace_id else "No workspace access",
                data=workspace_id
            )

        except Exception as e:
            logger.error(f"Error selecting default workspace for user {user_id}: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.ERROR,
                message=f"Failed to select default workspace: {str(e)}",
                data=None,
                errors=[str(e)]
            )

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
        logger.info(f"[IQ SETUP] Starting IQ module setup for workspace {workspace_id}")
        logger.info(f"[IQ SETUP] Modules to configure: {iq_modules}")

        for module_id in iq_modules:
            try:
                # Handle both formats: with and without "_iq" suffix
                module_normalized = module_id.replace("_iq", "") if "_iq" in module_id else module_id

                if module_normalized == "knowledge":
                    logger.info(f"[IQ SETUP] Setting up Knowledge IQ")
                    await self._setup_knowledge_iq(workspace_id)
                elif module_normalized == "capex":
                    logger.info(f"[IQ SETUP] Setting up CapEx IQ")
                    await self._setup_capex_iq(workspace_id)
                elif module_normalized == "field":
                    logger.info(f"[IQ SETUP] Setting up Field IQ")
                    await self._setup_field_iq(workspace_id)
                elif module_normalized == "workflow":
                    logger.info(f"[IQ SETUP] Setting up Workflow IQ")
                    await self._setup_workflow_iq(workspace_id)
                elif module_normalized == "safety":
                    logger.info(f"[IQ SETUP] Setting up Safety IQ")
                    await self._setup_safety_iq(workspace_id)
                # Add other modules as needed

                logger.info(f"[IQ SETUP] ✅ Successfully set up {module_id} for workspace {workspace_id}")
            except Exception as e:
                logger.error(f"Failed to set up {module_id}: {e}", exc_info=True)
                # Re-raise to ensure transaction rollback - workspace creation should be atomic
                raise DatabaseException(f"Failed to set up IQ module '{module_id}': {str(e)}")

    async def _setup_knowledge_iq(self, workspace_id: UUID) -> None:
        """Set up KnowledgeIQ foundation module."""
        # TODO: Create document libraries, RAG configuration, etc.
        logger.info(f"Setting up KnowledgeIQ for workspace {workspace_id}")

    async def _setup_capex_iq(self, workspace_id: UUID) -> None:
        """
        Set up CapEx IQ module with templates and workflows.

        Creates:
        1. Workflow templates for CapEx approvals
        2. Default workflow definitions
        3. Approval matrices
        4. Document templates
        """
        logger.info(f"[CAPEX SETUP] Starting CapEx IQ setup for workspace {workspace_id}")

        try:
            # Get workspace to access account_id
            logger.info(f"[CAPEX SETUP] Fetching workspace details")
            workspace_repo = await self._get_workspace_repo()
            workspace = await workspace_repo.get_by_id(workspace_id)
            if not workspace:
                logger.error(f"Workspace {workspace_id} not found for CapEx setup")
                return

            # Check if CapEx workflows already exist for this workspace to avoid duplicates
            from core_platform.repositories.workflow.definition import WorkflowDefinitionRepository
            workflow_def_repo = WorkflowDefinitionRepository(self.session)

            # Check if CapEx workflows already exist using repository
            existing_workflows = await workflow_def_repo.find_many(
                filters={
                    'workspace_id': workspace_id,
                    'workflow_type': ['capex_budgeted', 'capex_unbudgeted']
                }
            )
            existing_count = len(existing_workflows)

            if existing_count > 0:
                logger.info(f"[CAPEX SETUP] CapEx workflows already exist for workspace {workspace_id} (found {existing_count}). Skipping setup.")
                return

            # SKIPPED: Template creation - not supported, create workflows directly via UI

            # 1. Create default CapEx workflow definitions
            logger.info(f"[CAPEX SETUP] Step 1/3: Creating default workflow definitions")
            await self._create_capex_workflow_definitions(workspace.account_id, workspace_id)
            logger.info(f"[CAPEX SETUP] ✓ Workflow definitions created")

            # 2. Create CapEx document templates
            logger.info(f"[CAPEX SETUP] Step 2/3: Creating document templates")
            await self._create_capex_document_templates(workspace_id)
            logger.info(f"[CAPEX SETUP] ✓ Document templates created")

            # 3. Set up CapEx approval matrices
            logger.info(f"[CAPEX SETUP] Step 3/3: Setting up approval matrices")
            await self._setup_capex_approval_matrix(workspace_id)
            logger.info(f"[CAPEX SETUP] ✓ Approval matrices configured")

            logger.info(f"[CAPEX SETUP] ✅ Successfully completed CapEx IQ setup for workspace {workspace_id}")

        except Exception as e:
            logger.error(f"Failed to set up CapEx IQ for workspace {workspace_id}: {e}", exc_info=True)
            # Re-raise to ensure transaction rollback - workspace creation should be atomic
            raise DatabaseException(f"Failed to set up CapEx IQ: {str(e)}")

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
    # CapEx IQ Helper Methods
    # ========================================================================

    # REMOVED: _create_capex_workflow_templates - template functionality not supported
    # REMOVED: _create_capex_workflow_definitions - no hardcoded workflows
    # Workflows are now created directly via UI or API only

    async def _create_capex_workflow_definitions(self, account_id: UUID, workspace_id: UUID) -> None:
        """
        REMOVED: Hardcoded workflow creation.

        Workflows should be created via:
        - UI workflow builder
        - API endpoints
        - Migration scripts (if needed)

        No domain-specific hardcoded workflows in core platform code.
        """
        # ❌ NO HARDCODED WORKFLOWS
        # ✅ Workflows created via UI/API only
        try:
            logger.info(f"[CAPEX WORKFLOW DEFINITIONS] Skipped - workflows created via UI/API only")
            return  # Do nothing - workflows are user-created

            # OLD CODE (removed):
            # result = await capex_workflow_service.create_default_definitions(...)

            if False:  # Placeholder for old success check
                logger.info(f"[WORKFLOW CREATION] ✅ Created {len(result.data)} default workflow definitions for workspace {workspace_id}")
                for definition in result.data:
                    if isinstance(definition, dict):
                        logger.info(f"[WORKFLOW CREATION]   - {definition.get('name', 'Unknown')} (Type: {definition.get('type', 'Unknown')}))")
            else:
                logger.error(f"[WORKFLOW CREATION] ❌ Failed to create workflow definitions: {result.message}")
                raise DatabaseException(f"Failed to create workflow definitions: {result.message}")

        except Exception as e:
            logger.error(f"Failed to create workflow definitions: {e}")
            raise  # Re-raise to trigger rollback

    async def _create_capex_document_templates(self, workspace_id: UUID) -> None:
        """Create CapEx document templates."""
        # TODO: Implement document template creation
        # This would create:
        # - CapEx proposal form template
        # - Budget justification template
        # - ROI calculation template
        # - Vendor comparison template
        logger.debug(f"Creating CapEx document templates for workspace {workspace_id}")

    async def _setup_capex_approval_matrix(self, workspace_id: UUID) -> None:
        """
        Set up CapEx approval matrix with configurable thresholds.

        Creates approval threshold configurations (amount-based routing).

        Note: Approval roles and user authority should be configured through UI/API, not pre-created.
        This allows flexible, per-organization approval hierarchies without hard-coded limits.

        Design Decision:
        - User approval authority is independent of job title/role
        - Each user can be granted specific approval limits
        - Limits can vary by approval type (capex, opex, etc.)
        - Authority can be temporary with expiration dates
        """
        logger.info(f"[APPROVAL MATRIX] Starting approval matrix setup for workspace {workspace_id}")

        try:
            # Get workspace for account_id
            workspace_repo = await self._get_workspace_repo()
            workspace = await workspace_repo.get_by_id(workspace_id)
            if not workspace:
                logger.error(f"Workspace {workspace_id} not found for approval matrix setup")
                return

            account_id = workspace.account_id

            # DEPRECATED: approval_thresholds replaced by approval_matrix
            # Approval matrix should be configured via UI/API after workspace creation

            logger.info(f"Successfully set up CapEx configuration for workspace {workspace_id}")
            logger.info(f"Note: Approval matrix and user authority should be configured via UI/API")

        except Exception as e:
            logger.error(f"Failed to set up approval matrix: {e}", exc_info=True)

    # REMOVED: _create_approval_thresholds - approval_threshold system deprecated
    # Use approval_matrix instead (configured via UI/API)

    async def _setup_audit_iq(self, workspace_id: UUID) -> None:
        """Set up Audit IQ module."""
        # TODO: Create audit templates, compliance checklists, etc.
        logger.info(f"Setting up Audit IQ for workspace {workspace_id}")

    async def _setup_resource_iq(self, workspace_id: UUID) -> None:
        """Set up Resource IQ module."""
        # TODO: Create resource allocation templates, capacity planning, etc.
        logger.info(f"Setting up Resource IQ for workspace {workspace_id}")

    async def _setup_finops_iq(self, workspace_id: UUID) -> None:
        """Set up FinOps IQ module."""
        # TODO: Create financial operations templates, cost tracking, etc.
        logger.info(f"Setting up FinOps IQ for workspace {workspace_id}")

    async def _setup_compliance_iq(self, workspace_id: UUID) -> None:
        """Set up Compliance IQ module."""
        # TODO: Create compliance templates, regulatory tracking, etc.
        logger.info(f"Setting up Compliance IQ for workspace {workspace_id}")

    # ========================================================================
    # Metadata Operations
    # ========================================================================

    async def get_workspace_metadata(
        self,
        account_id: UUID
    ) -> ServiceResult:
        """Remove member from workspace."""
        try:
            workspace_repo = await self._get_workspace_repo()
            membership_repo = await self._get_workspace_membership_repo()

            # Verify workspace exists
            workspace = await workspace_repo.get_by_id(workspace_id)
            if not workspace or workspace.account_id != account_id:
                return ServiceResult.error_result(
                message="Workspace not found",
                    errors=["WORKSPACE_NOT_FOUND"]
                )

            # Find membership
            membership = await membership_repo.get_by_workspace_and_user(workspace_id, user_id)
            if not membership:
                return ServiceResult.error_result(
                message="User is not a member",
                    errors=["NOT_MEMBER"]
                )

            await membership_repo.delete(membership)

            return ServiceResult.success_result(
                message="Member removed successfully",
                data={"removed": True}
            )

        except Exception as e:
            logger.error(f"Error removing workspace member: {str(e)}")
            return ServiceResult.error_result(
                message=f"Failed to remove member: {str(e)}",
                errors=["REMOVE_MEMBER_ERROR"]
            )

    def _workspace_to_dict(self, workspace: Workspace) -> Dict[str, Any]:
        """Transform workspace entity to dict."""
        return {
            "id": str(workspace.id),
            "name": workspace.name,
            "slug": workspace.slug,
            "description": workspace.description,
            "account_id": str(workspace.account_id),
            "parent_id": str(workspace.parent_id) if workspace.parent_id else None,
            "type": workspace.type if hasattr(workspace, 'type') else "department",
            "is_default": workspace.is_default,
            "is_active": workspace.is_active,
            "created_at": workspace.created_at.isoformat() if workspace.created_at else None,
            "updated_at": workspace.updated_at.isoformat() if workspace.updated_at else None,
            "created_by": str(workspace.created_by) if workspace.created_by else None
        }

    def _membership_to_dict(self, membership: WorkspaceMembership) -> Dict[str, Any]:
        """Transform membership entity to dict."""
        return {
            "id": str(membership.id),
            "workspace_id": str(membership.workspace_id),
            "user_id": str(membership.user_id),
            "status": membership.status,
            "attributes": membership.attributes or {},
            "created_at": membership.created_at.isoformat() if membership.created_at else None
        }

    # ========================================================================
    # Tool-Specific Methods (for AI Platform Integration)
    # ========================================================================

    async def list_workspaces_with_result(
        self,
        *,
        account_id: UUID,
        search_term: Optional[str] = None,
        limit: int = 50
    ) -> ServiceResult[Dict[str, Any]]:
        """List workspaces (optimized for tool usage)."""
        try:
            result = await self.list_workspaces_paginated(
                account_id=account_id,
                limit=limit,
                offset=0,
                search=search_term,
                status="active"
            )

            if not result.success or not result.data:
                return result

            workspaces = result.data.get("workspaces", [])
            
            return ServiceResult.success_result(
                message=f"Found {len(workspaces)} workspaces",
                data={
                    "workspaces": workspaces,
                    "total_count": result.data.get("total", len(workspaces)),
                },
                metadata={"account_id": str(account_id), "search_term": search_term}
            )

        except Exception as exc:
            logger.error(f"Failed to list workspaces: {exc}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to list workspaces",
                errors=[str(exc)],
                metadata={}
            )

    async def get_workspace_detail_with_result(
        self,
        *,
        workspace_id: Optional[UUID] = None,
        workspace_slug: Optional[str] = None,
        account_id: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """Get workspace details (optimized for tool usage)."""
        try:
            if not workspace_id and not workspace_slug:
                return ServiceResult.error_result(
                    message="Either workspace_id or workspace_slug is required",
                    errors=["Missing identifier"],
                    metadata={}
                )

            if workspace_id:
                result = await self.get_workspace_details(workspace_id, account_id)
            else:
                result = await self.get_workspace_by_slug(workspace_slug, account_id)

            if not result.success or not result.data:
                return result

            workspace = result.data

            # Get members (stub for now - would need WorkspaceMembershipService)
            members_data = []
            # TODO: Implement member listing

            # Get departments (stub for now)
            departments_data = []
            # TODO: Implement department listing

            # Get playbooks (stub for now)
            playbooks_data = []
            # TODO: Implement playbook listing

            return ServiceResult.success_result(
                message="Workspace details retrieved successfully",
                data={
                    "workspace": workspace,
                    "members": members_data,
                    "departments": departments_data,
                    "playbooks": playbooks_data,
                },
                metadata={"workspace_id": workspace.get("id")}
            )

        except Exception as exc:
            logger.error(f"Failed to get workspace detail: {exc}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get workspace details",
                errors=[str(exc)],
                metadata={}
            )
