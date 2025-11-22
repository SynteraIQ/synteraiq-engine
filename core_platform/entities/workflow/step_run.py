"""
Step Run Entity

Represents the execution of an individual step within a workflow run.
Tracks approvals, validations, and other step-level operations.
"""

from datetime import datetime
from typing import Optional, Dict, Any, List
from uuid import UUID as UUIDType
from sqlalchemy import (
    Column, String, Text, ForeignKey,
    DateTime, Integer, JSON, Index, CheckConstraint, Boolean, UniqueConstraint
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from ..base import BaseEntity
from ..mixins import TenantScopedMixin, WorkspaceScopedMixin
from core_platform.constants import (
    STEP_STATUS_PENDING,
    STEP_STATUS_RUNNING,
    STEP_STATUS_COMPLETED,
    STEP_STATUS_FAILED,
    STEP_STATUS_SKIPPED,
    STEP_STATUS_WAITING,
    StepStatus,
    STEP_TYPE_APPROVAL,
    STEP_TYPE_NOTIFICATION,
    STEP_TYPE_CONDITION,
    STEP_TYPE_ACTION,
    STEP_TYPE_PARALLEL,
    STEP_TYPE_WAIT,
    StepType,
    APPROVAL_ACTION_APPROVE,
    APPROVAL_ACTION_REJECT,
    APPROVAL_ACTION_REQUEST_INFO,
    APPROVAL_ACTION_ESCALATE,
    ApprovalAction,
    validate_value
)


class StepRun(BaseEntity, TenantScopedMixin, WorkspaceScopedMixin):
    """
    Execution record for an individual workflow step.

    Tracks the state and outcome of each step in a workflow run,
    including approvals, validations, notifications, and custom actions.

    Production Features:
    - Immutable audit trail of step execution
    - Approval tracking with decision and comments
    - Performance metrics per step
    - Assignment and delegation support
    - SLA/deadline tracking
    """

    __tablename__ = "step_runs"
    __table_args__ = (
        Index("ix_step_run_workflow", "workflow_run_id"),
        Index("ix_step_run_status", "status"),
        Index("ix_step_run_actor", "actor_id"),
        Index("ix_step_run_type_status", "step_type", "status"),
        Index("ix_step_run_definition", "step_definition_id"),
        UniqueConstraint(
            "workflow_run_id", "step_definition_id",
            name="uq_workflow_run_step_definition"
        ),
    )

    # ========== Parent Workflow ==========
    workflow_run_id = Column(
        UUID(as_uuid=True),
        ForeignKey('workflow_runs.id', ondelete='CASCADE'),
        nullable=False,
        comment="Parent workflow run"
    )

    # ========== Step Identity ==========
    step_definition_id = Column(
        String(100),
        nullable=False,
        comment="Logical step identifier from workflow definition (e.g., 'approval_level_1'). Same across all instances of this workflow."
    )

    step_name = Column(
        String(255),
        nullable=False,
        comment="Human-readable step name"
    )

    step_type = Column(
        String(50),
        nullable=False,
        comment="Type of step (approval, validation, notification, action, etc.)"
    )

    parent_group_id = Column(
        String(100),
        nullable=True,
        index=True,
        comment="Parent step group ID (for steps that belong to a group like approval_chain)"
    )


    # ========== Actor/Assignment ==========
    actor_id = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        index=True,
        comment="User who performed the action"
    )

    action = Column(
        String(100),
        nullable=True,
        comment="Action taken on this step"
    )


    # ========== Execution State ==========
    status = Column(
        String(50),
        nullable=False,
        default=STEP_STATUS_PENDING,
        comment="Status: pending, running, completed, failed, skipped, waiting"
    )

    sequence = Column(
        Integer,
        nullable=False,
        default=0,
        comment="Step sequence number in workflow (for ordering)"
    )


    # ========== Timing ==========
    started_at = Column(
        DateTime,
        nullable=True,
        comment="When step execution started"
    )

    completed_at = Column(
        DateTime,
        nullable=True,
        comment="When step execution completed"
    )


    # ========== Results and Metadata ==========
    result = Column(
        JSON,
        nullable=True,
        comment="Step execution result data"
    )

    context = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="Step execution context and configuration"
    )

    # ========== Error Handling ==========
    error_message = Column(
        Text,
        nullable=True,
        comment="Error message if step failed"
    )



    # ========== Relationships ==========
    workflow_run = relationship(
        "WorkflowRun",
        backref="steps"
    )

    actor = relationship(
        "User",
        foreign_keys=[actor_id]
    )

    # ========== Deserialization Methods (Centralized!) ==========

    def get_config(self):
        """
        Deserialize step configuration to typed Pydantic model.

        CENTRALIZED DESERIALIZATION - use this instead of direct JSON access!

        Returns:
            Typed step config (ApprovalStep, TriggerStep, AutomationStep, etc.)

        Raises:
            ValueError: If config is missing or invalid

        Example:
            step_run = await repo.get_by_id(step_id)
            config = step_run.get_config()  # ✅ Returns typed Pydantic model!

            # Type-safe access
            if isinstance(config, ApprovalStep):
                print(config.assignment.role_code)  # IDE autocomplete!
                print(config.level)
                print(config.decision_type)
        """
        from core_platform.entities.workflow.steps import parse_step_config

        if not self.context:
            raise ValueError(
                f"Step run {self.id} ('{self.step_name}') has no context"
            )

        # Context IS the config now (flattened structure - no config/data wrappers)
        # All step fields are directly in context

        # CRITICAL: Ensure 'name' is always a valid string (required by Pydantic BaseStep model)
        # Use step_name from database if name is missing or None in context
        context = dict(self.context) if isinstance(self.context, dict) else self.context
        if isinstance(context, dict):
            if 'name' not in context or context.get('name') is None or not isinstance(context.get('name'), str) or not context.get('name', '').strip():
                context['name'] = self.step_name or 'Unnamed Step'

        return parse_step_config(context)

    def get_assignment_type(self) -> str:
        """
        Get assignment type without full deserialization.

        Returns:
            Assignment type: 'user', 'role', 'business_role', 'dynamic', 'none'

        Example:
            if step_run.get_assignment_type() == 'business_role':
                # Handle business role resolution
        """
        config = self.get_config()
        return config.assignment.type

    def get_assignment_info(self) -> Dict[str, Any]:
        """
        Get assignment details in a generic dict format.

        Useful for logging and display without isinstance checks.

        Returns:
            Dict with assignment type and relevant fields

        Example:
            info = step_run.get_assignment_info()
            # {
            #   'type': 'business_role',
            #   'role_code': 'CFO',
            #   'role_id': 'uuid',
            #   'role_name': 'Chief Financial Officer'
            # }
        """
        from core_platform.entities.workflow.steps import (
            UserAssignment,
            RoleAssignment,
            BusinessRoleAssignment,
            DynamicAssignment,
            NoAssignment
        )

        config = self.get_config()

        # Check if this step type has an assignment
        # Group steps (like approval_chain) don't have direct assignments
        if not hasattr(config, 'assignment'):
            return {
                'type': 'group',
                'is_dynamic': getattr(config, 'is_dynamic', False),
                'strategy': getattr(config, 'strategy', None)
            }

        assignment = config.assignment

        result = {'type': assignment.type}

        if isinstance(assignment, UserAssignment):
            result['users'] = [str(uid) for uid in assignment.users]
            result['user_count'] = len(assignment.users)
        elif isinstance(assignment, RoleAssignment):
            result['role_slug'] = assignment.role_slug
        elif isinstance(assignment, BusinessRoleAssignment):
            result['role_code'] = assignment.role_code
            result['role_id'] = str(assignment.role_id) if assignment.role_id else None
            result['role_name'] = assignment.role_name
        elif isinstance(assignment, DynamicAssignment):
            result['path'] = assignment.path

        return result

    def get_resolved_users(self) -> List[str]:
        """
        Get list of resolved user IDs.

        Returns users from context['resolved_assignees'] or empty list.

        Returns:
            List of user ID strings

        Example:
            users = step_run.get_resolved_users()
            if current_user_id in users:
                # User can act on this step
        """
        if not self.context:
            return []
        return self.context.get('resolved_assignees', [])

    def is_assigned_to_user(self, user_id: UUIDType) -> bool:
        """
        Check if a user is assigned to this step.

        Args:
            user_id: User UUID to check

        Returns:
            True if user is assigned

        Example:
            if step_run.is_assigned_to_user(current_user_id):
                # User can approve this step
        """
        resolved_users = self.get_resolved_users()
        return str(user_id) in resolved_users

    def requires_runtime_resolution(self) -> bool:
        """
        Check if this step needs runtime user resolution.

        Returns:
            True if assignment type is BUSINESS_ROLE, ROLE, or DYNAMIC

        Example:
            if step_run.requires_runtime_resolution():
                # Need to resolve users before step can be assigned
        """
        try:
            config = self.get_config()
            return config.is_runtime_resolution
        except Exception:
            return False

    # ========== Properties ==========
    @property
    def duration_seconds(self) -> Optional[float]:
        """Calculate step duration in seconds"""
        if self.started_at and self.completed_at:
            return (self.completed_at - self.started_at).total_seconds()
        return None

    @property
    def is_approval_step(self) -> bool:
        """Check if this is an approval step"""
        return self.step_type == StepType.APPROVAL.value

    @property
    def is_waiting(self) -> bool:
        """Check if step is waiting for action"""
        return self.status == StepStatus.WAITING_FOR_APPROVAL.value

    @property
    def is_complete(self) -> bool:
        """Check if step execution is complete"""
        return self.status in [
            StepStatus.COMPLETED.value,
            StepStatus.APPROVED.value,
            StepStatus.REJECTED.value,
            StepStatus.FAILED.value,
            StepStatus.SKIPPED.value,
            StepStatus.CANCELLED.value
        ]

    @property
    def has_errors(self) -> bool:
        """Check if step has errors"""
        if self.error_message:
            return True
        if isinstance(self.step_metadata, dict):
            validation = self.step_metadata.get('validation', {})
            return bool(validation.get('errors'))
        return False

    @property
    def decision(self) -> Optional[str]:
        """Get decision from result for approval steps"""
        if self.is_approval_step and isinstance(self.result, dict):
            return self.result.get('decision')
        return None

    @property
    def comments(self) -> Optional[str]:
        """Get comments from result"""
        if isinstance(self.result, dict):
            return self.result.get('comments')
        return None

    def __repr__(self) -> Any:
        return f"<StepRun(id={self.id}, step={self.step_name}, status={self.status})>"
