"""
Workflow System Enums and Imports

Central location for workflow-related enumerations and entity imports.
The actual entity definitions are organized under core/engine/ for clarity.
"""

from enum import Enum as PyEnum

# Import all workflow entities
from .workflow import (
    WorkflowTemplate,
    WorkflowDefinition,
    WorkflowRun,
    StepRun
)


# ============================================================================
# ENUMS
# ============================================================================

class WorkflowStatus(PyEnum):
    """Workflow definition lifecycle status."""
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"
    DEPRECATED = "deprecated"


class RunStatus(PyEnum):
    """Workflow execution status."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"


class StepStatus(PyEnum):
    """Step execution status."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"
    TIMEOUT = "timeout"


class StepType(PyEnum):
    """Types of workflow steps."""
    APPROVAL = "approval"
    VALIDATION = "validation"
    PROCESSING = "processing"
    NOTIFICATION = "notification"
    DECISION = "decision"
    INTEGRATION = "integration"
    HUMAN_TASK = "human_task"
    AI_TASK = "ai_task"
    SYSTEM_TASK = "system_task"


class AgentType(PyEnum):
    """Types of agents that can execute steps."""
    HUMAN = "human"
    AI = "ai"
    SYSTEM = "system"
    EXTERNAL = "external"
    HYBRID = "hybrid"


class ExecutionMode(PyEnum):
    """How steps are executed."""
    SEQUENTIAL = "sequential"
    PARALLEL = "parallel"
    CONDITIONAL = "conditional"
    LOOP = "loop"


class ApprovalDecision(PyEnum):
    """Approval decisions."""
    APPROVED = "approved"
    REJECTED = "rejected"
    RETURNED = "returned"
    ESCALATED = "escalated"
    DELEGATED = "delegated"


# Export everything
__all__ = [
    # Entities (imported from engine)
    "WorkflowTemplate",
    "WorkflowDefinition",
    "WorkflowRun",
    "StepRun",
    
    # Enums
    "WorkflowStatus",
    "RunStatus",
    "StepStatus",
    "StepType",
    "AgentType",
    "ExecutionMode",
    "ApprovalDecision",
]