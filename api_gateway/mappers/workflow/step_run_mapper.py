"""
StepRun Entity to Response Mapper

Handles conversion between StepRun entity and response dicts.
Ensures all display fields (_display) are included.
Flattens assignment information from context.config.data.assignment.
"""

from typing import Dict, Any, Optional
from datetime import datetime

from core_platform.entities.workflow import StepRun
from api_gateway.mappers.base_display_mapper import BaseDisplayMapper


class StepRunMapper(BaseDisplayMapper):
    """
    Mapper for StepRun entities to response dicts.

    Provides display-formatted fields for all datetime values.
    Flattens nested assignment information for easier frontend consumption.
    """

    @classmethod
    def to_dict(
        cls,
        step_run: StepRun,
        users_map: Optional[Dict[str, Dict[str, Any]]] = None,
        current_user_id: Optional[str] = None,
        current_user_platform_roles: Optional[set] = None,
        current_user_business_roles: Optional[set] = None
    ) -> Dict[str, Any]:
        """
        Convert StepRun entity to dict with display fields.

        Args:
            step_run: StepRun entity
            users_map: Optional map of user IDs to user info (name, email) for resolving names
            current_user_id: Optional current user ID for computing permissions (can_approve, can_reject, etc.)
            current_user_platform_roles: Optional set of platform role IDs/slugs/names the current user has
            current_user_business_roles: Optional set of business role IDs/codes/names the current user has

        Returns:
            Dict with all fields including _display variants, flattened assignment info, and permissions
        """
        users_map = users_map or {}
        current_user_platform_roles = current_user_platform_roles or set()
        current_user_business_roles = current_user_business_roles or set()

        # Extract assignment information using helper methods
        assignment_info = step_run.get_assignment_info() if hasattr(step_run, 'get_assignment_info') else {}
        assignment_type = assignment_info.get('type') if assignment_info else None

        # Extract resolved user IDs
        resolved_user_ids = step_run.get_resolved_users() if hasattr(step_run, 'get_resolved_users') else []

        # Map user IDs to names
        assigned_to_names = []
        for user_id in resolved_user_ids:
            user_info = users_map.get(str(user_id))
            if user_info and user_info.get('name'):
                assigned_to_names.append(user_info['name'])

        # Build assigned_to display string based on assignment type
        assigned_to_display = None
        if assignment_type == 'user' and assigned_to_names:
            assigned_to_display = ', '.join(assigned_to_names)
        elif assignment_type == 'business_role':
            role_name = assignment_info.get('role_name') or assignment_info.get('role_code')
            if assigned_to_names:
                assigned_to_display = f"{role_name} ({', '.join(assigned_to_names)})"
            else:
                assigned_to_display = f"{role_name} (Unassigned)" if role_name else "Business Role (Unassigned)"
        elif assignment_type == 'role':
            role_name = assignment_info.get('role_name') or assignment_info.get('role_code')
            if assigned_to_names:
                assigned_to_display = f"{role_name} ({', '.join(assigned_to_names)})"
            else:
                assigned_to_display = f"{role_name} (Unassigned)" if role_name else "Role (Unassigned)"
        elif assignment_type == 'dynamic':
            assigned_to_display = ', '.join(assigned_to_names) if assigned_to_names else 'Dynamic Assignment'
        elif assignment_type == 'none':
            assigned_to_display = 'System'

        # Compute permissions based on current user and step status
        can_approve = False
        can_reject = False
        can_delegate = False
        can_comment = True  # Everyone can comment

        if current_user_id and step_run.status == 'pending':
            current_user_id_str = str(current_user_id)
            user_has_permission = False

            # Check permission based on assignment type
            if assignment_type == 'user':
                # For user assignments, check if current user is in resolved_user_ids
                resolved_user_ids_str = [str(uid) for uid in resolved_user_ids]
                user_has_permission = current_user_id_str in resolved_user_ids_str

            elif assignment_type == 'business_role':
                # For business role assignments, check if user has the required role
                # Check role_id, role_code, and role_name
                role_id = assignment_info.get('role_id')
                role_code = assignment_info.get('role_code')
                role_name = assignment_info.get('role_name')

                user_has_permission = (
                    (role_id and str(role_id) in current_user_business_roles) or
                    (role_code and role_code in current_user_business_roles) or
                    (role_name and role_name in current_user_business_roles)
                )

            elif assignment_type == 'role':
                # For platform roles, check if user has the required role OR is in resolved_user_ids
                # Check role_id, role_slug, and role_name
                role_id = assignment_info.get('role_id')
                role_slug = assignment_info.get('role_slug')
                role_name = assignment_info.get('role_name')

                has_role = (
                    (role_id and str(role_id) in current_user_platform_roles) or
                    (role_slug and role_slug in current_user_platform_roles) or
                    (role_name and role_name in current_user_platform_roles)
                )

                # Also check resolved_user_ids (if runtime resolution was done)
                resolved_user_ids_str = [str(uid) for uid in resolved_user_ids]
                is_resolved = current_user_id_str in resolved_user_ids_str

                user_has_permission = has_role or is_resolved

            elif assignment_type == 'dynamic':
                # For dynamic assignments, check if user is in resolved_user_ids (runtime resolved)
                resolved_user_ids_str = [str(uid) for uid in resolved_user_ids]
                user_has_permission = current_user_id_str in resolved_user_ids_str

            elif assignment_type == 'none':
                # No assignment - typically system/automated steps
                user_has_permission = False

            # If user has permission, set approve/reject flags
            if user_has_permission:
                can_approve = True
                can_reject = True

                # Check if delegation is allowed from step config
                step_config = step_run.get_config() if hasattr(step_run, 'get_config') else None
                if step_config:
                    # Try to get allows_delegation from config
                    if hasattr(step_config, 'allows_delegation'):
                        can_delegate = step_config.allows_delegation
                    elif isinstance(step_config, dict):
                        can_delegate = step_config.get('allows_delegation', False)
                else:
                    # Fallback: check context for legacy format
                    context = step_run.context if hasattr(step_run, 'context') and step_run.context else {}
                    step_config_dict = context.get('step_config', {})
                    if not step_config_dict:
                        step_config_dict = context.get('config', {}).get('data', {})
                    can_delegate = step_config_dict.get('allows_delegation', False)

        return {
            # Core fields
            'id': str(step_run.id),
            'workflow_run_id': str(step_run.workflow_run_id),
            'step_id': step_run.step_id,
            'step_name': step_run.step_name,
            'step_type': step_run.step_type,
            'status': step_run.status,

            # Actor
            'actor_id': str(step_run.actor_id) if hasattr(step_run, 'actor_id') and step_run.actor_id else None,

            # Assignment (flattened from context.config.data.assignment)
            'assignment_type': assignment_type,
            'assignment': assignment_info,  # Full assignment object (polymorphic)
            'assigned_to_ids': [str(uid) for uid in resolved_user_ids],  # Resolved user IDs
            'assigned_to': assigned_to_display,  # Display string for UI

            # Context (includes config and resolved_assignees - kept for backward compatibility)
            'context': step_run.context if hasattr(step_run, 'context') and step_run.context else {},

            # Result
            'result': step_run.result if hasattr(step_run, 'result') and step_run.result else None,

            # Timestamps - Raw ISO format
            'started_at': step_run.started_at.isoformat() if hasattr(step_run, 'started_at') and step_run.started_at else None,
            'completed_at': step_run.completed_at.isoformat() if hasattr(step_run, 'completed_at') and step_run.completed_at else None,
            'created_at': step_run.created_at.isoformat() if step_run.created_at else None,
            'updated_at': step_run.updated_at.isoformat() if step_run.updated_at else None,
            
            # Assigned On - when step became available (for pending: created_at, for started: started_at)
            'assigned_on': (step_run.started_at if hasattr(step_run, 'started_at') and step_run.started_at else step_run.created_at).isoformat() if step_run.created_at else None,
            
            # Timestamps - Display formatted (using cls to access inherited methods)
            'started_at_display': cls.format_display_date(step_run.started_at, format_style="us") if hasattr(step_run, 'started_at') and step_run.started_at else None,
            'started_at_relative': cls.format_relative_time(step_run.started_at) if hasattr(step_run, 'started_at') and step_run.started_at else None,
            'completed_at_display': cls.format_display_date(step_run.completed_at, format_style="us") if hasattr(step_run, 'completed_at') and step_run.completed_at else None,
            'completed_at_relative': cls.format_relative_time(step_run.completed_at) if hasattr(step_run, 'completed_at') and step_run.completed_at else None,
            'created_at_display': cls.format_display_date(step_run.created_at, format_style="us") if step_run.created_at else None,
            'updated_at_display': cls.format_display_date(step_run.updated_at, format_style="us") if step_run.updated_at else None,
            'assigned_on_display': cls.format_display_date((step_run.started_at if hasattr(step_run, 'started_at') and step_run.started_at else step_run.created_at), format_style="us") if step_run.created_at else None,
            'assigned_on_relative': cls.format_relative_time((step_run.started_at if hasattr(step_run, 'started_at') and step_run.started_at else step_run.created_at)) if step_run.created_at else None,

            # Permissions (computed based on current user and step assignment)
            'can_approve': can_approve,
            'can_reject': can_reject,
            'can_delegate': can_delegate,
            'can_comment': can_comment,
        }
