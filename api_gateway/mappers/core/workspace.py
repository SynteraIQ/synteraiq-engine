"""
Workspace Mapper - Maps workspace entities to response contracts

Following the established pattern from ProposalMapper:
- Direct entity to contract mapping
- No intermediate dict conversions
- Returns Pydantic response models
"""

from typing import List, Optional, Dict, Any
from datetime import datetime
from uuid import UUID

from core_platform.entities.core.workspace import Workspace
from api_gateway.contracts.v1.core.workspace import (
    WorkspaceResponse,
    WorkspaceDetailResponse,
    WorkspaceListResponse
)


class WorkspaceMapper:
    """Maps workspace entities to response contracts"""

    @staticmethod
    def to_response(workspace: Workspace) -> WorkspaceResponse:
        """
        Convert Workspace entity to WorkspaceResponse contract.
        Maps ALL fields from the Workspace entity.

        Args:
            workspace: Workspace entity

        Returns:
            WorkspaceResponse instance with all fields
        """
        # Direct field mapping from entity - ALL workspace fields
        workspace_dict = {
            # Primary key
            'id': workspace.id,

            # Core workspace fields (from Workspace entity)
            'name': workspace.name,  # Required field
            'slug': workspace.slug,  # Required field
            'description': workspace.description or '',
            'account_id': workspace.account_id,  # Required field
            'is_default': workspace.is_default,  # Boolean with default false

            # Active status (derived from soft delete)
            'is_active': workspace.deleted_at is None if hasattr(workspace, 'deleted_at') else True,

            # Settings - check for metadata field if it exists
            'settings': {},  # Default empty, will be populated if metadata exists

            # Member count - will be enriched by service
            'member_count': 0,

            # Timestamps (from BaseEntity)
            'created_at': workspace.created_at.isoformat() if workspace.created_at else None,
            'updated_at': workspace.updated_at.isoformat() if workspace.updated_at else None,

            # Audit fields (from BaseEntity)
            'created_by': workspace.created_by if hasattr(workspace, 'created_by') and workspace.created_by else None
        }

        # Try to extract settings from metadata if it exists
        if hasattr(workspace, 'metadata') and workspace.metadata:
            if isinstance(workspace.metadata, dict):
                workspace_dict['settings'] = workspace.metadata.get('settings', {})

        return WorkspaceResponse.model_validate(workspace_dict)

    @staticmethod
    def to_detail_response(
        workspace: Workspace,
        members: Optional[List[Dict[str, Any]]] = None,
        owner: Optional[Dict[str, Any]] = None,
        stats: Optional[Dict[str, Any]] = None
    ) -> WorkspaceDetailResponse:
        """
        Convert Workspace entity to WorkspaceDetailResponse with additional data.

        Args:
            workspace: Workspace entity
            members: List of workspace members
            owner: Workspace owner details
            stats: Workspace statistics

        Returns:
            WorkspaceDetailResponse instance with all fields
        """
        # Get base response data
        base_response = WorkspaceMapper.to_response(workspace)

        # Build detailed response dict
        detail_dict = base_response.model_dump()
        detail_dict['members'] = members
        detail_dict['owner'] = owner
        detail_dict['stats'] = stats

        # Update member count if members provided
        if members:
            detail_dict['member_count'] = len(members)

        return WorkspaceDetailResponse.model_validate(detail_dict)

    @staticmethod
    def to_list_response(
        workspaces: List[Workspace],
        total: int = 0
    ) -> WorkspaceListResponse:
        """
        Convert list of Workspace entities to WorkspaceListResponse.

        Args:
            workspaces: List of Workspace entities
            total: Total count for pagination

        Returns:
            WorkspaceListResponse instance
        """
        items = [WorkspaceMapper.to_response(workspace) for workspace in workspaces]

        return WorkspaceListResponse(
            items=items,
            total=total,
            count=len(items)
        )

