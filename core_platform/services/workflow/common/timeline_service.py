"""
Workflow Timeline Service

Generates formatted timeline data for workflow visualization.

Features:
- Chronological event timeline
- Duration calculations
- Actor information
- Step summaries
- Export formats
"""

from typing import Dict, Any, List, Optional
from uuid import UUID
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.workflow import WorkflowRun
from core_platform.repositories import WorkflowTrackingRepository
from core_platform.repositories.workflow.run import WorkflowRunRepository
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class TimelineService:
    """
    Service for generating workflow timelines.
    
    Provides formatted timeline data for visualization, including:
    - All events chronologically
    - Duration calculations
    - Actor names and types
    - Step summaries
    - Formatted descriptions
    
    Usage:
        service = TimelineService(session)
        
        # Get timeline for a workflow run
        timeline = await service.get_workflow_timeline(run_id)
        
        # Export timeline
        csv_data = await service.export_timeline_csv(run_id)
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.tracking_repo = WorkflowTrackingRepository(session)
        self.run_repo = WorkflowRunRepository(session)
    
    async def get_workflow_timeline(
        self,
        workflow_run_id: UUID,
        include_step_summary: bool = True
    ) -> Dict[str, Any]:
        """
        Get formatted timeline for a workflow run.
        
        Args:
            workflow_run_id: Workflow run ID
            include_step_summary: Include step-level summary
            
        Returns:
            Formatted timeline dictionary
            
        Example:
            timeline = await service.get_workflow_timeline(run_id)
            # {
            #     "workflow_run_id": "uuid",
            #     "workflow_name": "CapEx Approval",
            #     "run_number": "WF-2025-001234",
            #     "status": "completed",
            #     "started_at": "2025-10-20T10:00:00Z",
            #     "completed_at": "2025-10-20T12:30:00Z",
            #     "total_duration_hours": 2.5,
            #     "timeline": [
            #         {
            #             "timestamp": "2025-10-20T10:00:00Z",
            #             "event_type": "workflow_started",
            #             "actor": {
            #                 "name": "John Doe",
            #                 "type": "user"
            #             },
            #             "description": "Workflow started by John Doe"
            #         },
            #         ...
            #     ],
            #     "step_summary": [...]
            # }
        """
        try:
            # Get workflow run
            workflow_run = await self.run_repo.get_by_id(workflow_run_id)
            if not workflow_run:
                return {
                    "success": False,
                    "error": f"Workflow run {workflow_run_id} not found"
                }
            
            # Get timeline events
            events = await self.tracking_repo.get_workflow_timeline(
                workflow_run_id=workflow_run_id,
                include_actor=True
            )
            
            # Format timeline events
            timeline = []
            for event in events:
                timeline_item = {
                    "timestamp": event.timestamp.isoformat(),
                    "event_type": event.event_type.value,
                    "description": self._format_event_description(event),
                }
                
                # Add actor info
                if event.actor:
                    timeline_item["actor"] = {
                        "name": event.actor.full_name if hasattr(event.actor, 'full_name') else str(event.actor_id),
                        "type": event.actor_type or "user"
                    }
                elif event.actor_type == "system":
                    timeline_item["actor"] = {
                        "name": "System",
                        "type": "system"
                    }
                
                # Add step info if available
                if event.step_id:
                    timeline_item["step"] = {
                        "id": event.step_id,
                        "name": event.step_name
                    }
                
                # Add metadata
                if event.event_metadata:
                    timeline_item["metadata"] = event.event_metadata
                
                # Add duration if available
                if event.event_metadata and "duration_ms" in event.event_metadata:
                    duration_ms = event.event_metadata["duration_ms"]
                    timeline_item["duration"] = {
                        "ms": duration_ms,
                        "seconds": round(duration_ms / 1000, 2),
                        "human_readable": self._format_duration(duration_ms)
                    }
                
                timeline.append(timeline_item)
            
            # Calculate total duration
            total_duration_hours = None
            if workflow_run.started_at and workflow_run.completed_at:
                duration_seconds = (workflow_run.completed_at - workflow_run.started_at).total_seconds()
                total_duration_hours = round(duration_seconds / 3600, 2)
            
            # Build response
            response = {
                "workflow_run_id": str(workflow_run.id),
                "workflow_name": workflow_run.workflow_definition.name if workflow_run.workflow_definition else "Unknown",
                "run_number": workflow_run.run_number,
                "status": workflow_run.status,
                "started_at": workflow_run.started_at.isoformat() if workflow_run.started_at else None,
                "completed_at": workflow_run.completed_at.isoformat() if workflow_run.completed_at else None,
                "total_duration_hours": total_duration_hours,
                "progress_percentage": workflow_run.progress_percentage,
                "sla_deadline": workflow_run.sla_deadline.isoformat() if workflow_run.sla_deadline else None,
                "sla_status": workflow_run.sla_status,
                "timeline": timeline,
                "event_count": len(timeline)
            }
            
            # Add step summary if requested
            if include_step_summary:
                response["step_summary"] = await self._generate_step_summary(workflow_run_id, events)
            
            return response
            
        except Exception as e:
            logger.error(f"Error generating timeline: {e}", exc_info=True)
            raise
    
    def _format_event_description(self, event) -> str:
        """
        Format a human-readable description for an event.
        
        Args:
            event: Tracking event
            
        Returns:
            Formatted description string
        """
        event_type = event.event_type.value
        step_name = event.step_name or "Unknown Step"
        actor_name = event.actor.full_name if event.actor and hasattr(event.actor, 'full_name') else "System"
        
        descriptions = {
            "workflow_started": f"Workflow started by {actor_name}",
            "workflow_paused": f"Workflow paused by {actor_name}",
            "workflow_resumed": f"Workflow resumed by {actor_name}",
            "workflow_completed": f"Workflow completed successfully",
            "workflow_failed": f"Workflow failed",
            "workflow_cancelled": f"Workflow cancelled by {actor_name}",
            "step_started": f"Step '{step_name}' started",
            "step_completed": f"Step '{step_name}' completed successfully",
            "step_failed": f"Step '{step_name}' failed",
            "step_skipped": f"Step '{step_name}' skipped",
            "step_retried": f"Step '{step_name}' retried",
            "step_timeout": f"Step '{step_name}' timed out",
            "approval_requested": f"Approval requested for '{step_name}' from {actor_name}",
            "approval_approved": f"Approval for '{step_name}' approved by {actor_name}",
            "approval_rejected": f"Approval for '{step_name}' rejected by {actor_name}",
            "approval_delegated": f"Approval for '{step_name}' delegated by {actor_name}",
            "approval_timeout": f"Approval for '{step_name}' timed out",
            "sla_warning": f"SLA warning: approaching deadline",
            "sla_breached": f"SLA breached: deadline exceeded",
            "error_occurred": f"Error occurred",
            "retry_attempted": f"Retry attempted"
        }
        
        return descriptions.get(event_type, f"Event: {event_type}")
    
    def _format_duration(self, duration_ms: int) -> str:
        """
        Format duration in human-readable format.
        
        Args:
            duration_ms: Duration in milliseconds
            
        Returns:
            Formatted duration string
        """
        if duration_ms < 1000:
            return f"{duration_ms}ms"
        elif duration_ms < 60000:
            return f"{round(duration_ms / 1000, 1)}s"
        elif duration_ms < 3600000:
            return f"{round(duration_ms / 60000, 1)}min"
        else:
            return f"{round(duration_ms / 3600000, 1)}h"
    
    async def _generate_step_summary(
        self,
        workflow_run_id: UUID,
        events: List
    ) -> List[Dict[str, Any]]:
        """
        Generate a step-level summary from events.
        
        Args:
            workflow_run_id: Workflow run ID
            events: List of tracking events
            
        Returns:
            List of step summaries
        """
        step_summaries = {}
        
        for event in events:
            if not event.step_id:
                continue
            
            step_id = event.step_id
            if step_id not in step_summaries:
                step_summaries[step_id] = {
                    "step_id": step_id,
                    "step_name": event.step_name,
                    "started_at": None,
                    "completed_at": None,
                    "status": "pending",
                    "duration_ms": None,
                    "actor": None
                }
            
            step = step_summaries[step_id]
            
            if event.event_type.value == "step_started":
                step["started_at"] = event.timestamp.isoformat()
                step["status"] = "running"
            
            elif event.event_type.value == "step_completed":
                step["completed_at"] = event.timestamp.isoformat()
                step["status"] = "completed"
                if event.event_metadata and "duration_ms" in event.event_metadata:
                    step["duration_ms"] = event.event_metadata["duration_ms"]
                    step["duration_human"] = self._format_duration(event.event_metadata["duration_ms"])
            
            elif event.event_type.value == "step_failed":
                step["completed_at"] = event.timestamp.isoformat()
                step["status"] = "failed"
                if event.event_metadata and "error" in event.event_metadata:
                    step["error"] = event.event_metadata["error"]
            
            elif event.event_type.value == "step_skipped":
                step["status"] = "skipped"
            
            # Track actor
            if event.actor and hasattr(event.actor, 'full_name'):
                step["actor"] = event.actor.full_name
        
        # Convert to list and sort by start time
        summary_list = list(step_summaries.values())
        summary_list.sort(key=lambda x: x["started_at"] if x["started_at"] else "")
        
        return summary_list
    
    async def export_timeline_csv(
        self,
        workflow_run_id: UUID
    ) -> str:
        """
        Export timeline as CSV format.
        
        Args:
            workflow_run_id: Workflow run ID
            
        Returns:
            CSV string
            
        Example:
            csv_data = await service.export_timeline_csv(run_id)
            # Returns CSV string with columns:
            # Timestamp, Event Type, Description, Actor, Step, Duration
        """
        try:
            timeline_data = await self.get_workflow_timeline(workflow_run_id, include_step_summary=False)
            
            # Build CSV
            csv_lines = [
                "Timestamp,Event Type,Description,Actor,Actor Type,Step,Duration (ms)"
            ]
            
            for event in timeline_data.get("timeline", []):
                timestamp = event.get("timestamp", "")
                event_type = event.get("event_type", "")
                description = event.get("description", "").replace(",", ";")  # Escape commas
                actor = event.get("actor", {}).get("name", "") if "actor" in event else ""
                actor_type = event.get("actor", {}).get("type", "") if "actor" in event else ""
                step = event.get("step", {}).get("name", "") if "step" in event else ""
                duration = event.get("duration", {}).get("ms", "") if "duration" in event else ""
                
                csv_lines.append(
                    f"{timestamp},{event_type},{description},{actor},{actor_type},{step},{duration}"
                )
            
            return "\n".join(csv_lines)
            
        except Exception as e:
            logger.error(f"Error exporting timeline CSV: {e}", exc_info=True)
            raise
    
    async def get_timeline_statistics(
        self,
        workflow_run_id: UUID
    ) -> Dict[str, Any]:
        """
        Get statistics about a workflow timeline.
        
        Args:
            workflow_run_id: Workflow run ID
            
        Returns:
            Timeline statistics
            
        Example:
            stats = await service.get_timeline_statistics(run_id)
            # {
            #     "total_events": 15,
            #     "total_steps": 5,
            #     "completed_steps": 4,
            #     "failed_steps": 1,
            #     "total_approvals": 2,
            #     "approved": 2,
            #     "rejected": 0,
            #     "unique_actors": 3
            # }
        """
        try:
            events = await self.tracking_repo.get_workflow_timeline(
                workflow_run_id=workflow_run_id
            )
            
            # Count event types
            event_counts = {}
            actors = set()
            steps = set()
            
            for event in events:
                event_type = event.event_type.value
                event_counts[event_type] = event_counts.get(event_type, 0) + 1
                
                if event.actor_id:
                    actors.add(str(event.actor_id))
                
                if event.step_id:
                    steps.add(event.step_id)
            
            return {
                "total_events": len(events),
                "total_steps": len(steps),
                "completed_steps": event_counts.get("step_completed", 0),
                "failed_steps": event_counts.get("step_failed", 0),
                "skipped_steps": event_counts.get("step_skipped", 0),
                "total_approvals": (
                    event_counts.get("approval_approved", 0) +
                    event_counts.get("approval_rejected", 0)
                ),
                "approved": event_counts.get("approval_approved", 0),
                "rejected": event_counts.get("approval_rejected", 0),
                "unique_actors": len(actors),
                "event_breakdown": event_counts
            }
            
        except Exception as e:
            logger.error(f"Error getting timeline statistics: {e}", exc_info=True)
            raise

