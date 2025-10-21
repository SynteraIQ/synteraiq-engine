"""
Workspace Repository - Data access layer for workspace entities

Simplified following KISS principles - only essential methods.
Most functionality inherited from BaseRepository.
"""

from typing import List, Optional
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core_platform.entities.core.workspace import Workspace
from core_platform.entities.audit.core.workspace import WorkspaceAuditLog
from core_platform.repositories.base_repository import BaseRepository


class WorkspaceRepository(BaseRepository[Workspace]):
    """Repository for workspace data operations"""

    def __init__(self, session: AsyncSession):
        super().__init__(Workspace, session)

    # =========================================================================
    # Account-scoped queries (tenant isolation)
    # =========================================================================

    async def list_by_account(
        self,
        account_id: UUID,
        limit: int = 50,
        offset: int = 0
    ) -> List[Workspace]:
        """
        List workspaces for an account with pagination.

        Args:
            account_id: Account ID (tenant isolation)
            limit: Maximum results
            offset: Result offset

        Returns:
            List of workspaces
        """
        stmt = select(Workspace).where(
            and_(
                Workspace.account_id == account_id,
                Workspace.deleted_at.is_(None)
            )
        ).options(
            selectinload(Workspace.account)
        ).order_by(Workspace.name).limit(limit).offset(offset)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_by_account(self, account_id: UUID) -> int:
        """
        Count workspaces in an account.

        Args:
            account_id: Account ID

        Returns:
            Number of workspaces
        """
        stmt = select(func.count(Workspace.id)).where(
            and_(
                Workspace.account_id == account_id,
                Workspace.deleted_at.is_(None)
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar() or 0

    async def update_workspace(
        self,
        workspace_id: UUID,
        **updates
    ) -> tuple[Optional[Workspace], Optional[UUID]]:
        """
        Update a workspace and create audit log.

        Args:
            workspace_id: Workspace ID
            **updates: Fields to update (including updated_by for audit)

        Returns:
            Tuple of (updated workspace, audit_log_id) if found, (None, None) otherwise
        """
        # Define allowed update fields (exclude system fields)
        ALLOWED_UPDATE_FIELDS = {
            'name', 'description', 'is_default', 'type',
            'parent_id', 'manager_id', 'annual_budget', 'settings'
        }

        workspace = await self.get_by_id(workspace_id)
        if not workspace:
            return None, None

        # Capture old values for audit (only fields being updated)
        old_values = {}
        new_values = {}
        changed_fields = []

        for field, value in updates.items():
            if field in ALLOWED_UPDATE_FIELDS and hasattr(workspace, field):
                old_value = getattr(workspace, field)
                # Only track if value actually changed
                if old_value != value:
                    old_values[field] = old_value
                    new_values[field] = value
                    changed_fields.append(field)
                    setattr(workspace, field, value)

        # Always update the updated_at timestamp
        workspace.updated_at = datetime.now(timezone.utc)

        await self.session.flush()
        await self.session.refresh(workspace)

        # Write to workspace_audit_logs
        audit_log_id = None
        if changed_fields:  # Only create audit if something actually changed
            audit_log = WorkspaceAuditLog(
                entity_id=workspace_id,
                action="UPDATE_WORKSPACE",
                performed_by=updates.get('updated_by'),  # Extract from updates
                old_values=old_values,
                new_values=new_values,
                changed_fields=changed_fields,
                # Workspace-specific fields
                account_id=workspace.account_id,
                workspace_slug=workspace.slug,
                workspace_name=workspace.name,
                # Request context (if provided in updates)
                request_id=updates.get('request_id'),
                session_id=updates.get('session_id'),
                ip_address=updates.get('ip_address'),
                user_agent=updates.get('user_agent')
            )
            self.session.add(audit_log)
            await self.session.flush()  # Flush to get audit_log.id
            audit_log_id = audit_log.id

        return workspace, audit_log_id

    async def delete_workspace(
        self,
        workspace_id: UUID,
        deleted_by: Optional[UUID] = None
    ) -> bool:
        """
        Soft delete a workspace.

        Args:
            workspace_id: Workspace ID
            deleted_by: User who is deleting the workspace

        Returns:
            True if deleted, False if not found
        """
        workspace = await self.get_by_id(workspace_id)
        if not workspace:
            return False

        # Perform soft delete
        workspace.deleted_at = datetime.now(timezone.utc)
        workspace.deleted_by = deleted_by

        await self.session.flush()

        return True

