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

            # Settings from dedicated field
            'settings': workspace.settings if hasattr(workspace, 'settings') and workspace.settings else {},

            # Member count - will be enriched by service
            'member_count': 0,

            # Timestamps (from BaseEntity)
            'created_at': workspace.created_at.isoformat() if workspace.created_at else None,
            'updated_at': workspace.updated_at.isoformat() if workspace.updated_at else None,

            # Audit fields (from BaseEntity)
            'created_by': workspace.created_by if hasattr(workspace, 'created_by') and workspace.created_by else None,

            # Workspace type (optional)
            'type': getattr(workspace, 'type', None),

            # Hierarchy fields (optional for backward compatibility)
            'parent_id': getattr(workspace, 'parent_id', None),
            'manager_id': getattr(workspace, 'manager_id', None),
            'annual_budget': getattr(workspace, 'annual_budget', None),

            # Computed hierarchy fields (will be calculated by service if needed)
            'depth': None,  # To be populated by service layer
            'path': None,   # To be populated by service layer
            'has_children': None  # To be populated by service layer
        }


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
    def to_list_item_response(
        workspace_data: Dict[str, Any],
        member_count: int = 0,
        active_projects: int = 0,
        enabled_modules: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Transform workspace entity to enhanced list item response with display values.
        Similar to proposal list item response - includes both raw and display values.

        Args:
            workspace_data: Dict with 'entity' (Workspace) and 'created_by_info' (user details)
            member_count: Number of members in workspace
            active_projects: Number of active projects
            enabled_modules: List of enabled IQ module IDs

        Returns:
            Dictionary formatted for workspace list with raw and display values
        """
        from datetime import datetime, timezone

        # Extract workspace entity and creator info from enriched data
        workspace = workspace_data['entity'] if isinstance(workspace_data, dict) else workspace_data
        created_by_info = workspace_data.get('created_by_info') if isinstance(workspace_data, dict) else None

        now = datetime.now(timezone.utc)
        created_at = workspace.created_at if workspace.created_at else now
        updated_at = workspace.updated_at if workspace.updated_at else now

        # Calculate relative times
        created_diff = now - created_at
        updated_diff = now - updated_at

        def format_relative_time(diff):
            days = diff.days
            hours = diff.seconds // 3600
            if days > 365:
                years = days // 365
                return f"{years} year{'s' if years > 1 else ''} ago"
            elif days > 30:
                months = days // 30
                return f"{months} month{'s' if months > 1 else ''} ago"
            elif days > 0:
                return f"{days} day{'s' if days > 1 else ''} ago"
            elif hours > 0:
                return f"{hours} hour{'s' if hours > 1 else ''} ago"
            else:
                return "Just now"

        # Format workspace type and status labels
        type_labels = {
            'default': 'Default',
            'project': 'Project',
            'department': 'Department',
            'regional': 'Regional',
            'personal': 'Personal',
            'location': 'Location',
            'business_unit': 'Business Unit'
        }

        status_labels = {
            'active': 'Active',
            'archived': 'Archived',
            'suspended': 'Suspended'
        }

        # Map IQ modules to display names
        module_display_names = {
            'knowledge': 'KnowledgeIQ',
            'capex': 'CapExIQ',
            'field': 'FieldIQ'
        }

        enabled_modules = enabled_modules or []
        if workspace.settings and isinstance(workspace.settings, dict):
            enabled_modules = workspace.settings.get('iq_modules', [])

        # Build response with dual value pattern
        return {
            # Core Identification
            "id": str(workspace.id),
            "name": workspace.name,
            "slug": workspace.slug,
            "description": workspace.description or '',
            "is_default": workspace.is_default,
            "account_id": str(workspace.account_id),

            # Type with display value
            "type": getattr(workspace, 'type', 'default'),
            "type_display": type_labels.get(getattr(workspace, 'type', 'default'), 'Default'),

            # Status with display value
            "status": getattr(workspace, 'status', 'active'),
            "status_display": status_labels.get(getattr(workspace, 'status', 'active'), 'Active'),
            "is_active": workspace.deleted_at is None if hasattr(workspace, 'deleted_at') else True,

            # Metrics
            "member_count": member_count,
            "member_count_display": f"{member_count} member{'s' if member_count != 1 else ''}",
            "active_projects": active_projects,
            "active_projects_display": f"{active_projects} project{'s' if active_projects != 1 else ''}",

            # IQ Modules
            "enabled_modules": enabled_modules,
            "enabled_modules_display": [module_display_names.get(m, m) for m in enabled_modules],
            "module_count": len(enabled_modules),
            "module_summary": f"{len(enabled_modules)} module{'s' if len(enabled_modules) != 1 else ''} enabled",

            # Hierarchy fields
            "parent_id": str(workspace.parent_id) if getattr(workspace, 'parent_id', None) else None,
            "manager_id": str(workspace.manager_id) if getattr(workspace, 'manager_id', None) else None,
            "annual_budget": str(workspace.annual_budget) if getattr(workspace, 'annual_budget', None) else None,

            # Settings
            "settings": workspace.settings if hasattr(workspace, 'settings') else {},
            "max_users": getattr(workspace, 'max_users', 100),

            # Timestamps with relative display
            "created_at": created_at.isoformat() if created_at else None,
            "created_at_display": format_relative_time(created_diff),
            "updated_at": updated_at.isoformat() if updated_at else None,
            "updated_at_display": format_relative_time(updated_diff),

            # Audit fields
            "created_by": workspace.created_by if hasattr(workspace, 'created_by') else None,
            "created_by_display": created_by_info['full_name'] if created_by_info else 'System',

            # Quick status indicators for UI
            "badges": {
                "is_default": workspace.is_default,
                "has_modules": len(enabled_modules) > 0,
                "is_active": workspace.deleted_at is None if hasattr(workspace, 'deleted_at') else True
            }
        }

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

