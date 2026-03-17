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
from core_platform.constants import StepStatusEnum, STEP_STATUS_SEMANTIC_MAP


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
        current_user_business_roles: Optional[set] = None,
        precomputed_permissions: Optional[Dict[str, bool]] = None,
        account_timezone: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Convert StepRun entity to dict with display fields.

        ✅ NOW USES PRE-COMPUTED PERMISSIONS from WorkflowPermissionResolver
        ✅ Supports timezone-aware datetime formatting

        Args:
            step_run: StepRun entity
            users_map: Optional map of user IDs to user info (name, email) for resolving names
            current_user_id: Optional current user ID (kept for backward compatibility)
            current_user_platform_roles: Deprecated - kept for backward compatibility
            current_user_business_roles: Deprecated - kept for backward compatibility
            precomputed_permissions: Pre-computed permissions from WorkflowPermissionResolver
            account_timezone: Account timezone for datetime formatting (e.g., 'Asia/Kolkata')

        Returns:
            Dict with all fields including _display variants, flattened assignment info, and permissions
        """
        users_map = users_map or {}
        precomputed_permissions = precomputed_permissions or {}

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

        # ✅ Use pre-computed permissions from WorkflowPermissionResolver
        # This ensures consistency between Query (workflow detail) and Command (step action) services
        can_approve = precomputed_permissions.get('can_approve', False)
        can_reject = precomputed_permissions.get('can_reject', False)
        can_delegate = precomputed_permissions.get('can_delegate', False)
        can_comment = precomputed_permissions.get('can_comment', True)

        # Note: Metadata is available at context.config.data.metadata
        # Frontend should read directly from that path for complete data

        # Format status for display
        status_display_map = {
            'pending': 'Not Started',
            'running': 'Running',
            'completed': 'Completed',
            'failed': 'Failed',
            'skipped': 'Skipped',
            'on_hold': 'On Hold',
            'OnHold': 'On Hold',  # Handle both formats
            'waiting': 'Waiting',
            'cancelled': 'Cancelled',
        }
        normalized_status = StepStatusEnum.normalize_for_display(step_run.status)

        status_display = status_display_map.get(step_run.status, step_run.status.replace('_', ' ').title() if step_run.status else 'Unknown')
        status_semantic = cls.get_status_semantic(step_run.status, STEP_STATUS_SEMANTIC_MAP)
        status_style = cls.get_status_style(step_run.status)

        is_trigger_step = step_run.step_type == "trigger"

        # Rejection/hold reasons for workflow timeline (from result or result.outputs)
        result_data = step_run.result if hasattr(step_run, 'result') and step_run.result else {}
        if not isinstance(result_data, dict):
            result_data = {}
        outputs = result_data.get("outputs") or {}
        rejection_reason = result_data.get("rejection_reason") or outputs.get("rejection_reason")
        hold_reason = result_data.get("hold_reason") or outputs.get("hold_reason")
        approval_notes = result_data.get("approval_notes") or outputs.get("approval_notes") or result_data.get("comment")

        submitted_by_id = None
        submitted_by_name = None
        submitted_at = None

        if step_run.actor_id:
            submitted_by_id = str(step_run.actor_id)
            user_info = users_map.get(submitted_by_id)
            if user_info and user_info.get("name"):
                submitted_by_name = user_info["name"]

        if step_run.completed_at:
            submitted_at = step_run.completed_at
        elif step_run.started_at:
            submitted_at = step_run.started_at

        if is_trigger_step:
            status_display = "Recorded"
            status_semantic = "info"
            status_style = cls.get_status_style("waiting")
            normalized_status = "completed"  # retain completed for downstream logic

        # Assigned On - when step became available
        # For approval steps: Use created_at (when step became available, before decision is made)
        # For automation steps: Use started_at if available (same time as execution start), otherwise created_at
        is_approval_step = step_run.step_type == "approval"
        if is_approval_step:
            # Approval step: assigned_on = when step became available (created_at)
            assigned_on_timestamp = step_run.created_at
        else:
            # Automation step: assigned_on = started_at (same time as execution start)
            assigned_on_timestamp = step_run.started_at if hasattr(step_run, 'started_at') and step_run.started_at else step_run.created_at

        return {
            # Core fields
            'id': str(step_run.id),  # StepRun UUID (database primary key) - use this for API calls
            'step_run_id': str(step_run.id),  # Alias for clarity - same as 'id'
            'workflow_run_id': str(step_run.workflow_run_id),
            'step_definition_id': step_run.step_definition_id,  # Logical step ID from workflow definition (e.g., "approval_level_1")
            'step_name': step_run.step_name,
            'step_type': step_run.step_type,
            'parent_group_id': step_run.parent_group_id,  # Parent approval_chain ID (for nested execution UI grouping)
            'status': normalized_status,
            'status_raw': step_run.status,
            'status_display': status_display,
            'status_semantic': status_semantic,
            'status_style': status_style,
            'status_color': status_style.get('color'),
            'is_trigger_step': is_trigger_step,
            'submitted_by_id': submitted_by_id,
            'submitted_by_name': submitted_by_name,
            'submitted_at': submitted_at.isoformat() if submitted_at else None,
            'submitted_at_display': cls.format_display_date(submitted_at, format_style="us", account_timezone=account_timezone) if submitted_at else None,
            'submitted_at_relative': cls.format_relative_time(submitted_at, account_timezone=account_timezone) if submitted_at else None,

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

            # Assigned On - when step became available
            'assigned_on': assigned_on_timestamp.isoformat() if assigned_on_timestamp else None,

            # Timestamps - Display formatted (using cls to access inherited methods with timezone)
            'started_at_display': cls.format_display_date(step_run.started_at, format_style="us", account_timezone=account_timezone) if hasattr(step_run, 'started_at') and step_run.started_at else None,
            'started_at_relative': cls.format_relative_time(step_run.started_at, account_timezone=account_timezone) if hasattr(step_run, 'started_at') and step_run.started_at else None,
            'completed_at_display': cls.format_display_date(step_run.completed_at, format_style="us", account_timezone=account_timezone) if hasattr(step_run, 'completed_at') and step_run.completed_at else None,
            'completed_at_relative': cls.format_relative_time(step_run.completed_at, account_timezone=account_timezone) if hasattr(step_run, 'completed_at') and step_run.completed_at else None,
            'created_at_display': cls.format_display_date(step_run.created_at, format_style="us", account_timezone=account_timezone) if step_run.created_at else None,
            'updated_at_display': cls.format_display_date(step_run.updated_at, format_style="us", account_timezone=account_timezone) if step_run.updated_at else None,
            'assigned_on_display': cls.format_display_date(assigned_on_timestamp, format_style="us", account_timezone=account_timezone) if assigned_on_timestamp else None,
            'assigned_on_relative': cls.format_relative_time(assigned_on_timestamp, account_timezone=account_timezone) if assigned_on_timestamp else None,

            # Permissions (computed based on current user and step assignment)
            'can_approve': can_approve,
            'can_reject': can_reject,
            'can_delegate': can_delegate,
            'can_comment': can_comment,

            # Rejection/hold/approval reasons and notes for workflow timeline
            'rejection_reason': rejection_reason,
            'hold_reason': hold_reason,
            'approval_notes': approval_notes,
        }
