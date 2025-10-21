"""
Simple Workspace Service - KISS Implementation

Provides only essential workspace and membership operations.
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any, TYPE_CHECKING
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

if TYPE_CHECKING:
    from core_platform.repositories.core.workspace import WorkspaceRepository
    from core_platform.repositories.core.workspace_membership import WorkspaceMembershipRepository
    from core_platform.repositories.core.user import UserRepository

from core_platform.entities.core.workspace import Workspace
from core_platform.entities.core.memberships import WorkspaceMembership
from core_platform.services.interfaces.service_protocols import ServiceResult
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

            return ServiceResult.success_result(
                message=f"Found {len(workspaces)} workspaces",
                data={
                    "items": [self._workspace_to_dict(ws) for ws in workspaces],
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
