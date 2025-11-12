"""
Workflow entities module.

Generic workflow engine entities that can be used across different business domains.

Updated for Enterprise Architecture (Phase 1):
- WorkflowDefinition: Added domain, entity_type, entity_schema (Step 1.1)
- WorkflowRun: Added entity_snapshot, SLA tracking, progress (Step 1.2)
- WorkflowTrackingEvent: Complete event tracking (Step 1.3)
- DomainRegistry, EntityTypeRegistry: Multi-domain support (Step 1.4)
- AgentRegistry: Dynamic agent resolution (Step 1.5)
"""

from .workflow_template import WorkflowTemplate  # DEPRECATED - kept for DB migrations only
from .workflow_definition import WorkflowDefinition
from .workflow_run import WorkflowRun
from .step_run import StepRun
from .approval_request import ApprovalRequest
from .workflow_event import WorkflowEvent, WorkflowEventStatus
from .workflow_event_dlq import WorkflowEventDLQ

# Enterprise Architecture Entities
from .workflow_tracking_event import WorkflowTrackingEvent, TrackingEventType
from .domain_registry import DomainRegistry, EntityTypeRegistry
from .agent_registry import AgentRegistry, AgentTypeEnum

# Import status types from constants and provide aliases for backward compatibility
from core_platform.constants import RunStatus, StepStatus

# Aliases for backward compatibility
WorkflowRunStatus = RunStatus
StepRunStatus = StepStatus

__all__ = [
    # Core workflow entities
    "WorkflowTemplate",  # DEPRECATED - kept for DB migrations only
    "WorkflowDefinition",
    "WorkflowRun",
    "StepRun",
    "WorkflowEvent",
    "WorkflowEventDLQ",
    "ApprovalRequest",

    # Enterprise architecture entities
    "WorkflowTrackingEvent",
    "TrackingEventType",
    "DomainRegistry",
    "EntityTypeRegistry",
    "AgentRegistry",
    "AgentTypeEnum",
    "WorkflowEventStatus",

    # Status types
    "WorkflowRunStatus",
    "StepRunStatus",
    "RunStatus",
    "StepStatus",
]
