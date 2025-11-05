"""
Workflow Detail Mapper

Transforms workflow run data into flattened, UI-friendly format.
Handles all the data extraction, flattening, and formatting needed
for the frontend to directly consume without transformation.
"""

from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from api_gateway.contracts.v1.workflow.workflow_detail import (
    WorkflowDetailResponse,
    WorkflowStepDetail,
    CurrentStepInfo
)
from api_gateway.mappers.base_display_mapper import BaseDisplayMapper


class WorkflowDetailMapper(BaseDisplayMapper):
    """
    Mapper for transforming workflow data into detailed UI-friendly format.
    """

    # Status mappings
    STATUS_SEMANTICS = {
        'running': 'processing',
        'completed': 'success',
        'failed': 'error',
        'cancelled': 'neutral',
        'pending': 'neutral',
        'approved': 'success',
        'rejected': 'error',
        'in_progress': 'processing'
    }

    STATUS_LABELS = {
        'running': 'Processing',
        'completed': 'Completed',
        'failed': 'Failed',
        'cancelled': 'Cancelled',
        'pending': 'Not Started',  # Changed from 'Pending' to be clearer
        'pending_approval': 'Awaiting Approval',
        'approved': 'Approved',
        'rejected': 'Rejected',
        'in_progress': 'In Progress',
        'on_hold': 'On Hold',
        'returned': 'Returned for Revision',
        'delegated': 'Delegated',
        'escalated': 'Escalated',
        'expired': 'Expired',
        'draft': 'Draft',
        'submitted': 'Submitted',
        'paused': 'Paused'
    }

    PRIORITY_LABELS = {
        'low': 'Low Priority',
        'medium': 'Medium Priority',
        'high': 'High Priority',
        'critical': 'Critical Priority'
    }

    SLA_SEMANTICS = {
        'on_track': 'success',
        'at_risk': 'warning',
        'breached': 'error'
    }

    @staticmethod
    def to_workflow_detail(
        workflow_run: Dict[str, Any],
        users_map: Dict[str, Dict[str, str]] = None,
        workspace_info: Dict[str, Any] = None,
        current_user_id: str = None
    ) -> WorkflowDetailResponse:
        """
        Transform workflow run data into detailed UI response.

        Args:
            workflow_run: Complete workflow run data from service
            users_map: Map of user IDs to user info (name, email)
            workspace_info: Workspace and department information
            current_user_id: Current user ID for permissions

        Returns:
            WorkflowDetailResponse with all flattened fields
        """
        users_map = users_map or {}
        workspace_info = workspace_info or {}

        # Extract context data
        context = workflow_run.get('context', {})

        # Extract and format amount
        amount = float(context.get('amount', 0))
        amount_display = WorkflowDetailMapper.format_currency(amount)  # Use base mapper method

        # Extract priority and category
        priority = context.get('priority', 'medium')
        category = context.get('category', 'unbudgeted')

        # Get user information
        started_by_id = str(workflow_run.get('started_by', ''))
        started_by_info = users_map.get(started_by_id, {})

        submitter_id = str(context.get('submitter_id', ''))
        submitter_info = users_map.get(submitter_id, {})

        # Process steps
        steps = workflow_run.get('steps', [])
        processed_steps = []
        completed_count = 0
        current_step_info = None
        first_pending_idx = None

        # First pass: identify the first pending step
        for idx, step in enumerate(steps):
            if step.get('status') == 'pending' and first_pending_idx is None:
                first_pending_idx = idx
                break

        for idx, step in enumerate(steps):
            # Pass whether this is the first pending step to the processor
            is_first_pending = (idx == first_pending_idx)
            step_detail = WorkflowDetailMapper._process_step(
                step, idx + 1, users_map, current_user_id, is_first_pending
            )
            processed_steps.append(step_detail)

            if step_detail.status == 'completed':
                completed_count += 1
            elif step_detail.status in ['pending', 'in_progress'] and not current_step_info:
                # First pending/in_progress step is current
                current_step_info = CurrentStepInfo(
                    id=step_detail.step_id,
                    name=step_detail.step_name,
                    number=step_detail.sequence,
                    assignee_id=step_detail.assigned_to_id,
                    assignee_name=step_detail.assigned_to_name
                )

        total_steps = len(steps)
        progress_percentage = (completed_count / total_steps * 100) if total_steps > 0 else 0

        # Build response
        return WorkflowDetailResponse(
            # Workflow Run Information
            id=str(workflow_run.get('id', '')),
            run_number=workflow_run.get('run_number', ''),
            workflow_definition_id=str(workflow_run.get('workflow_definition_id', '')),
            workflow_definition_name=workflow_run.get('workflow_definition_name', 'Workflow'),

            # Status
            status=workflow_run.get('status', 'pending'),
            status_semantic=WorkflowDetailMapper.STATUS_SEMANTICS.get(
                workflow_run.get('status', 'pending'), 'neutral'
            ),
            status_label=WorkflowDetailMapper.STATUS_LABELS.get(
                workflow_run.get('status', 'pending'), 'Not Started'
            ),

            # Entity Information (flattened from context)
            entity_type=workflow_run.get('entity_type', ''),
            entity_id=str(workflow_run.get('entity_id', '')),
            entity_no=context.get('proposal_no', ''),
            entity_name=context.get('proposal_name', ''),

            # Business Context (flattened from context)
            amount=amount,
            amount_display=amount_display,
            category=category,
            priority=priority,
            priority_display=WorkflowDetailMapper.PRIORITY_LABELS.get(priority, 'Normal'),

            # People (with names)
            started_by_id=started_by_id,
            started_by_name=started_by_info.get('name', 'Unknown'),
            started_by_email=started_by_info.get('email'),

            submitter_id=submitter_id if submitter_id else None,
            submitter_name=submitter_info.get('name') if submitter_id else None,

            # Organization
            workspace_id=str(workflow_run.get('workspace_id', '')),
            workspace_name=workspace_info.get('workspace_name', ''),
            department_ids=workspace_info.get('department_ids', []),
            department_names=workspace_info.get('department_names', []),
            account_id=str(workflow_run.get('account_id', '')),

            # Progress Summary
            current_step=current_step_info,
            total_steps=total_steps,
            completed_steps=completed_count,
            progress_percentage=progress_percentage,

            # Timestamps - Raw values
            started_at=workflow_run.get('started_at', datetime.utcnow()),
            completed_at=workflow_run.get('completed_at'),
            updated_at=workflow_run.get('updated_at', datetime.utcnow()),

            # Timestamps - Formatted display values
            started_at_display=WorkflowDetailMapper.format_date_only(workflow_run.get('started_at')),
            started_at_relative=WorkflowDetailMapper.format_relative_time(workflow_run.get('started_at')),
            completed_at_display=WorkflowDetailMapper.format_date_only(workflow_run.get('completed_at')) if workflow_run.get('completed_at') else None,
            completed_at_relative=WorkflowDetailMapper.format_relative_time(workflow_run.get('completed_at')) if workflow_run.get('completed_at') else None,
            updated_at_display=WorkflowDetailMapper.format_date_only(workflow_run.get('updated_at')),
            updated_at_relative=WorkflowDetailMapper.format_relative_time(workflow_run.get('updated_at')),

            # Progress display
            progress_display=f"{completed_count} of {total_steps} steps",

            # Steps Array
            steps=processed_steps
        )

    @staticmethod
    def _process_step(
        step: Dict[str, Any],
        sequence: int,
        users_map: Dict[str, Dict[str, str]],
        current_user_id: str = None,
        is_first_pending: bool = False
    ) -> WorkflowStepDetail:
        """
        Process a single step into UI-friendly format.

        Flattens context data, resolves user names, calculates SLA status.
        """
        step_context = step.get('context', {})
        step_config = step_context.get('step_config', {})

        # Extract assigned user (flatten from array in context)
        assigned_to_list = step_context.get('assigned_to', [])
        assigned_to_id = None
        assigned_to_info = {}

        if assigned_to_list and isinstance(assigned_to_list, list) and len(assigned_to_list) > 0:
            assigned_to_id = str(assigned_to_list[0])
            assigned_to_info = users_map.get(assigned_to_id, {})
        elif step.get('assigned_to'):
            assigned_to_id = str(step['assigned_to'])
            assigned_to_info = users_map.get(assigned_to_id, {})

        # Get completed by user info
        completed_by_id = str(step.get('completed_by', '')) if step.get('completed_by') else None
        completed_by_info = users_map.get(completed_by_id, {}) if completed_by_id else {}

        # Calculate days pending
        days_pending = 0
        if step_context.get('assigned_on'):
            assigned_on = WorkflowDetailMapper._parse_datetime(step_context.get('assigned_on'))
            if assigned_on:
                # Use timezone-aware datetime for comparison
                now = datetime.now(timezone.utc)
                # Ensure assigned_on is timezone-aware
                if assigned_on.tzinfo is None:
                    assigned_on = assigned_on.replace(tzinfo=timezone.utc)
                days_pending = (now - assigned_on).days

        # Determine SLA status semantic
        sla_status = step_context.get('sla_status', 'on_track')
        sla_semantic = WorkflowDetailMapper.SLA_SEMANTICS.get(sla_status, 'success')

        # Determine step status semantic
        step_status = step.get('status', 'pending')
        status_semantic = WorkflowDetailMapper.STATUS_SEMANTICS.get(step_status, 'neutral')

        # Determine the status label based on step type and status
        step_type = step.get('step_type', 'approval')

        if step_status == 'pending' and is_first_pending:
            status_label = 'Awaiting Approval'
        elif step_status == 'completed' and step_type == 'approval':
            # For approval steps, "completed" means "approved"
            status_label = 'Approved'
        else:
            status_label = WorkflowDetailMapper.STATUS_LABELS.get(step_status, step_status.title())

        # Determine permissions for current user
        can_approve = False
        can_reject = False
        can_delegate = False

        if current_user_id and step_status == 'pending':
            # Check if user is in the list of approved approvers
            # This list is populated by resolving business roles to actual users
            # Check both locations: context.resolved_assignees and metadata.approver_user_ids
            resolved_assignees = step_context.get('resolved_assignees', [])
            metadata = step_context.get('metadata', {})
            approver_user_ids = metadata.get('approver_user_ids', [])

            # Combine both lists
            all_approvers = resolved_assignees + approver_user_ids

            # Convert to strings for comparison
            approver_user_ids_str = [str(uid) for uid in all_approvers if uid]
            current_user_id_str = str(current_user_id)

            if current_user_id_str in approver_user_ids_str:
                can_approve = True
                can_reject = True
                # Delegate permission could be based on role/level
                can_delegate = step_config.get('allow_delegation', False)

        return WorkflowStepDetail(
            # Core identification
            id=str(step.get('id', '')),
            step_id=step.get('step_id', ''),
            step_name=step.get('step_name', ''),
            step_type=step.get('step_type', 'approval'),
            sequence=sequence,

            # Status
            status=step_status,
            status_semantic=status_semantic,
            status_label=status_label,

            # Assignee (flattened)
            assigned_to_id=assigned_to_id,
            assigned_to_name=assigned_to_info.get('name'),
            assigned_to_email=assigned_to_info.get('email'),
            assigned_on=WorkflowDetailMapper._parse_datetime(step_context.get('assigned_on')),

            # Completer
            completed_by_id=completed_by_id,
            completed_by_name=completed_by_info.get('name'),
            completed_by_email=completed_by_info.get('email'),

            # Role/Level (flattened from step_config)
            role=step_config.get('role'),
            level=step_config.get('level'),
            required=step_config.get('required', True),

            # SLA/Timing
            due_date=WorkflowDetailMapper._parse_datetime(step_context.get('due_date')),
            sla_status=sla_status,
            sla_status_semantic=sla_semantic,
            timeout_hours=step_config.get('timeout_hours'),
            days_pending=days_pending,

            # Timestamps - Raw values
            started_at=WorkflowDetailMapper._parse_datetime(step.get('started_at')),
            completed_at=WorkflowDetailMapper._parse_datetime(step.get('completed_at')),

            # Timestamps - Formatted display values
            started_at_display=WorkflowDetailMapper.format_date_only(step.get('started_at')) if step.get('started_at') else None,
            started_at_relative=WorkflowDetailMapper.format_relative_time(step.get('started_at')) if step.get('started_at') else None,
            completed_at_display=WorkflowDetailMapper.format_date_only(step.get('completed_at')) if step.get('completed_at') else None,
            completed_at_relative=WorkflowDetailMapper.format_relative_time(step.get('completed_at')) if step.get('completed_at') else None,
            assigned_on_display=WorkflowDetailMapper.format_date_only(WorkflowDetailMapper._parse_datetime(step_context.get('assigned_on'))) if step_context.get('assigned_on') else None,
            assigned_on_relative=WorkflowDetailMapper.format_relative_time(WorkflowDetailMapper._parse_datetime(step_context.get('assigned_on'))) if step_context.get('assigned_on') else None,
            due_date_display=WorkflowDetailMapper.format_date_only(step_context.get('due_date')) if step_context.get('due_date') else None,
            due_date_relative=WorkflowDetailMapper.format_relative_time(step_context.get('due_date')) if step_context.get('due_date') else None,

            # Business context
            amount_threshold=float(step_context.get('amount', 0)) if step_context.get('amount') else None,
            amount_threshold_display=WorkflowDetailMapper.format_currency(float(step_context.get('amount', 0))) if step_context.get('amount') else None,

            # Full context (includes metadata with cross-util info)
            context=step_context,

            # Permissions
            can_approve=can_approve,
            can_reject=can_reject,
            can_delegate=can_delegate,
            can_comment=True,  # Usually everyone can comment

            # Error handling
            error_message=step.get('error_message'),
            retry_count=step.get('retry_count', 0)
        )

    @staticmethod
    def _parse_datetime(dt_value: Any) -> Optional[datetime]:
        """Parse datetime from various formats."""
        if not dt_value:
            return None
        if isinstance(dt_value, datetime):
            return dt_value
        if isinstance(dt_value, str):
            try:
                return datetime.fromisoformat(dt_value.replace('Z', '+00:00'))
            except:
                return None
        return None
