"""
StepRun Entity to Response Mapper

Handles conversion between StepRun entity and response dicts.
Ensures all display fields (_display) are included.
"""

from typing import Dict, Any, Optional
from datetime import datetime

from core_platform.entities.workflow import StepRun
from api_gateway.mappers.base_display_mapper import BaseDisplayMapper


class StepRunMapper(BaseDisplayMapper):
    """
    Mapper for StepRun entities to response dicts.

    Provides display-formatted fields for all datetime values.
    """

    @staticmethod
    def to_dict(step_run: StepRun) -> Dict[str, Any]:
        """
        Convert StepRun entity to dict with display fields.

        Args:
            step_run: StepRun entity

        Returns:
            Dict with all fields including _display variants
        """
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

            # Context (includes config and resolved_assignees)
            'context': step_run.context if hasattr(step_run, 'context') and step_run.context else {},

            # Result
            'result': step_run.result if hasattr(step_run, 'result') and step_run.result else None,

            # Timestamps - Raw ISO format
            'started_at': step_run.started_at.isoformat() if hasattr(step_run, 'started_at') and step_run.started_at else None,
            'completed_at': step_run.completed_at.isoformat() if hasattr(step_run, 'completed_at') and step_run.completed_at else None,
            'created_at': step_run.created_at.isoformat() if step_run.created_at else None,
            'updated_at': step_run.updated_at.isoformat() if step_run.updated_at else None,

            # Timestamps - Display formatted
            'started_at_display': StepRunMapper.format_datetime(step_run.started_at) if hasattr(step_run, 'started_at') and step_run.started_at else None,
            'started_at_relative': StepRunMapper.format_relative_time(step_run.started_at) if hasattr(step_run, 'started_at') and step_run.started_at else None,
            'completed_at_display': StepRunMapper.format_datetime(step_run.completed_at) if hasattr(step_run, 'completed_at') and step_run.completed_at else None,
            'completed_at_relative': StepRunMapper.format_relative_time(step_run.completed_at) if hasattr(step_run, 'completed_at') and step_run.completed_at else None,
            'created_at_display': StepRunMapper.format_datetime(step_run.created_at) if step_run.created_at else None,
            'updated_at_display': StepRunMapper.format_datetime(step_run.updated_at) if step_run.updated_at else None,

            # Permissions (from entity helper methods if available)
            'can_approve': step_run.can_approve if hasattr(step_run, 'can_approve') else False,
            'can_reject': step_run.can_reject if hasattr(step_run, 'can_reject') else False,
            'can_delegate': step_run.can_delegate if hasattr(step_run, 'can_delegate') else False,
            'can_comment': step_run.can_comment if hasattr(step_run, 'can_comment') else True,
        }

