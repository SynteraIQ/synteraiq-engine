"""
WorkflowRun Entity to Response Mapper

Handles conversion between WorkflowRun entity and response dicts.
Ensures all display fields (_display) are included.
"""

from typing import Dict, Any, Optional
from datetime import datetime

from core_platform.entities.workflow import WorkflowRun
from api_gateway.mappers.base_display_mapper import BaseDisplayMapper


class WorkflowRunMapper(BaseDisplayMapper):
    """
    Mapper for WorkflowRun entities to response dicts.

    Provides display-formatted fields for all datetime values.
    """

    @classmethod
    def to_dict(cls, workflow_run: WorkflowRun) -> Dict[str, Any]:
        """
        Convert WorkflowRun entity to dict with display fields.

        Args:
            workflow_run: WorkflowRun entity

        Returns:
            Dict with all fields including _display variants
        """
        return {
            # Core fields
            'id': str(workflow_run.id),
            'workflow_definition_id': str(workflow_run.workflow_definition_id) if workflow_run.workflow_definition_id else None,
            'workspace_id': str(workflow_run.workspace_id) if workflow_run.workspace_id else None,
            'account_id': str(workflow_run.account_id) if workflow_run.account_id else None,
            'run_number': workflow_run.run_number,
            'entity_type': workflow_run.entity_type,
            'entity_id': str(workflow_run.entity_id) if workflow_run.entity_id else None,
            'status': workflow_run.status,
            'current_step': workflow_run.current_step,

            # User IDs
            'started_by': str(workflow_run.started_by) if workflow_run.started_by else None,
            'completed_by': str(workflow_run.completed_by) if workflow_run.completed_by else None,

            # Temporal workflow ID
            'temporal_workflow_id': workflow_run.temporal_workflow_id if hasattr(workflow_run, 'temporal_workflow_id') else None,

            # Context
            'context': workflow_run.context if hasattr(workflow_run, 'context') and workflow_run.context else {},

            # Timestamps - Raw ISO format
            'started_at': workflow_run.started_at.isoformat() if workflow_run.started_at else None,
            'completed_at': workflow_run.completed_at.isoformat() if workflow_run.completed_at else None,
            'created_at': workflow_run.created_at.isoformat() if workflow_run.created_at else None,
            'updated_at': workflow_run.updated_at.isoformat() if workflow_run.updated_at else None,

            # Timestamps - Display formatted (using cls to access inherited methods)
            'started_at_display': cls.format_display_date(workflow_run.started_at, format_style="us") if workflow_run.started_at else None,
            'started_at_relative': cls.format_relative_time(workflow_run.started_at) if workflow_run.started_at else None,
            'completed_at_display': cls.format_display_date(workflow_run.completed_at, format_style="us") if workflow_run.completed_at else None,
            'completed_at_relative': cls.format_relative_time(workflow_run.completed_at) if workflow_run.completed_at else None,
            'created_at_display': cls.format_display_date(workflow_run.created_at, format_style="us") if workflow_run.created_at else None,
            'updated_at_display': cls.format_display_date(workflow_run.updated_at, format_style="us") if workflow_run.updated_at else None,
        }

