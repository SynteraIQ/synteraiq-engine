"""
Core models for workflow execution and tracking.

This module provides pure Python dataclasses for defining workflows, 
tracking runtime state, and managing step execution with rules and conditions.

The models are organized into three main categories:
1. Definition Models - Static workflow structure (WorkflowDefinition, StepGroup, Step)
2. Rule Models - Conditional logic for step execution (StepRule, RuleCondition)
3. Runtime Models - Execution tracking (WorkflowRun, StepRun)
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Literal, Union
from uuid import uuid4
from enum import Enum


# ============================================================================
# ENUMS AND CONSTANTS
# ============================================================================

class StepType(str, Enum):
    """Types of workflow steps."""
    APPROVAL = "approval"
    APPROVAL_CHAIN = "approval_chain"  # Composite step that expands at runtime
    VALIDATION = "validation"
    NOTIFICATION = "notification"
    COMPUTATION = "computation"
    DECISION = "decision"
    DATA_FETCH = "data_fetch"
    INTEGRATION = "integration"
    HUMAN_TASK = "human_task"
    AI_TASK = "ai_task"
    ACTION = "action"
    START = "start"
    END = "end"
    TRIGGER = "trigger"
    AUTOMATION = "automation"
    CONDITIONAL = "conditional"


class ExecutionType(str, Enum):
    """How steps in a group should be executed."""
    SEQUENTIAL = "sequential"
    PARALLEL = "parallel"
    CONCURRENT = "concurrent"
    DYNAMIC = "dynamic"


class StepStatus(str, Enum):
    """Runtime status of a step."""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    ERROR = "error"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"
    FAILED = "failed"
    COMPLETED = "completed"
    WAITING = "waiting"
    PAUSED = "paused"
    EXPIRED = "expired"


class WorkflowStatus(str, Enum):
    """Runtime status of a workflow."""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    ERROR = "error"
    CANCELLED = "cancelled"
    PAUSED = "paused"
    FAILED = "failed"
    COMPLETED = "completed"
    EXPIRED = "expired"


class RuleOperator(str, Enum):
    """Operators for rule conditions."""
    EQUALS = "equals"
    NOT_EQUALS = "not_equals"
    GREATER_THAN = "greater_than"
    LESS_THAN = "less_than"
    GREATER_THAN_OR_EQUAL = "greater_than_or_equal"
    LESS_THAN_OR_EQUAL = "less_than_or_equal"
    CONTAINS = "contains"
    NOT_CONTAINS = "not_contains"
    IN = "in"
    NOT_IN = "not_in"
    IS_NULL = "is_null"
    IS_NOT_NULL = "is_not_null"


class RuleAction(str, Enum):
    """Actions that can be taken based on rule evaluation."""
    EXECUTE = "execute"
    SKIP = "skip"
    PAUSE = "pause"
    FAIL = "fail"


# ============================================================================
# SECTION 1: WORKFLOW DEFINITION MODELS
# ============================================================================

@dataclass
class Step:
    """
    Defines a single workflow step.
    
    A step is the atomic unit of work in a workflow, executed by a specific agent.
    """
    id: str
    name: str
    type: StepType
    agent_type: str  # Which agent implementation to use
    inputs: Dict[str, Any] = field(default_factory=dict)
    outputs_schema: Dict[str, Any] = field(default_factory=dict)  # Expected output structure
    timeout_seconds: Optional[int] = 300  # Default 5 minutes
    retries: int = 0
    retry_delay_seconds: int = 60
    rules: List['StepRule'] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    # Backward compatibility
    uses: Optional[str] = None
    
    def __post_init__(self):
        """Post-initialization setup."""
        # Backward compatibility: set uses from agent_type
        if not self.uses:
            self.uses = self.agent_type
        
        # Convert string type to enum if needed
        if isinstance(self.type, str):
            self.type = StepType(self.type)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "id": self.id,
            "name": self.name,
            "type": self.type.value if isinstance(self.type, StepType) else self.type,
            "agent_type": self.agent_type,
            "inputs": self.inputs,
            "outputs_schema": self.outputs_schema,
            "timeout_seconds": self.timeout_seconds,
            "retries": self.retries,
            "retry_delay_seconds": self.retry_delay_seconds,
            "rules": [rule.to_dict() for rule in self.rules],
            "metadata": self.metadata
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Step':
        """Create Step from dictionary."""
        rules = [StepRule.from_dict(r) for r in data.get('rules', [])]

        # Get agent_type with fallback inference from step type
        agent_type = data.get('agent_type') or data.get('uses')
        if not agent_type:
            # Infer agent_type from step type if not provided
            step_type = data.get('type', '')
            agent_type_map = {
                'trigger': 'entity_agent',
                'approval': 'approval_agent',
                'automation': 'entity_agent',
                'conditional': 'workflow_agent',
            }
            agent_type = agent_type_map.get(step_type, 'entity_agent')

        return cls(
            id=data['id'],
            name=data['name'],
            type=StepType(data['type']) if 'type' in data else StepType.AI_TASK,
            agent_type=agent_type,
            inputs=data.get('inputs', {}),
            outputs_schema=data.get('outputs_schema', {}),
            timeout_seconds=data.get('timeout_seconds', 300),
            retries=data.get('retries', 0),
            retry_delay_seconds=data.get('retry_delay_seconds', 60),
            rules=rules,
            metadata=data.get('metadata', {})
        )


@dataclass
class StepGroup:
    """
    A group of steps that execute together.

    Steps within a group can execute sequentially or in parallel.
    Can also represent dynamic groups like approval_chain that expand at runtime.
    """
    id: str
    name: str
    description: Optional[str] = None
    execution_type: ExecutionType = ExecutionType.SEQUENTIAL
    steps: List[Step] = field(default_factory=list)
    stop_on_failure: bool = True
    max_parallel: Optional[int] = None  # For parallel execution throttling
    metadata: Dict[str, Any] = field(default_factory=dict)

    # Fields for dynamic step groups (like approval_chain)
    type: Optional[str] = None  # "step_group", "approval_chain", etc.
    strategy: Optional[str] = None  # Expansion strategy (for approval_chain)
    expansion_config: Dict[str, Any] = field(default_factory=dict)  # Strategy configuration
    
    def __post_init__(self):
        """Post-initialization setup."""
        if isinstance(self.execution_type, str):
            self.execution_type = ExecutionType(self.execution_type)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        result = {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "execution_type": self.execution_type.value,
            "steps": [step.to_dict() for step in self.steps],
            "stop_on_failure": self.stop_on_failure,
            "max_parallel": self.max_parallel,
            "metadata": self.metadata
        }

        # Add dynamic group fields if present
        if self.type:
            result["type"] = self.type
        if self.strategy:
            result["strategy"] = self.strategy
        if self.expansion_config:
            result["expansion_config"] = self.expansion_config

        return result
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'StepGroup':
        """Create StepGroup from dictionary."""
        import logging
        logger = logging.getLogger(__name__)

        group_type = data.get('type')
        strategy = data.get('strategy')
        expansion_config = data.get('expansion_config', {})

        logger.info(
            f"  🔧 StepGroup.from_dict: id={data.get('id')}, name={data.get('name')}, "
            f"type={group_type}, strategy={strategy}, expansion_config={expansion_config}"
        )

        steps = [Step.from_dict(s) for s in data.get('steps', [])]

        group = cls(
            id=data['id'],
            name=data['name'],
            description=data.get('description'),
            execution_type=ExecutionType(data.get('execution_type', 'sequential')),
            steps=steps,
            stop_on_failure=data.get('stop_on_failure', True),
            max_parallel=data.get('max_parallel'),
            metadata=data.get('metadata', {}),
            # Dynamic group fields (for approval_chain, etc.)
            type=group_type,
            strategy=strategy,
            expansion_config=expansion_config
        )

        logger.info(
            f"  ✅ StepGroup created: type={group.type}, strategy={group.strategy}, "
            f"has_expansion_config={bool(group.expansion_config)}"
        )

        return group


@dataclass
class WorkflowDefinition:
    """
    Complete workflow definition.

    Represents the static structure of a workflow as an ordered list of items.
    Each item can be either a Step or a StepGroup, preserving execution order.
    """
    name: str
    description: str
    version: str = "1.0.0"
    items: List[Union[Step, StepGroup]] = field(default_factory=list)  # Ordered workflow items (steps or groups)

    def get_all_steps(self) -> List[Step]:
        """Get all steps from all items (flattened)."""
        all_steps = []
        for item in self.items:
            if isinstance(item, Step):
                all_steps.append(item)
            elif isinstance(item, StepGroup):
                all_steps.extend(item.steps)
        return all_steps
    
    def validate(self) -> List[str]:
        """Validate the workflow definition."""
        errors = []

        # Check for duplicate step IDs across all items
        step_ids = [step.id for step in self.get_all_steps()]
        if len(step_ids) != len(set(step_ids)):
            errors.append("Duplicate step IDs found")

        # Check for empty groups (except dynamic groups like approval_chain)
        for item in self.items:
            if isinstance(item, StepGroup) and not item.steps:
                # Allow empty steps for dynamic groups (approval_chain, etc.)
                is_dynamic = hasattr(item, 'type') and item.type in ['approval_chain']
                if not is_dynamic:
                    errors.append(f"Step group '{item.name}' has no steps")

        return errors

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        items_list = []
        for item in self.items:
            if isinstance(item, (Step, StepGroup)):
                items_list.append(item.to_dict())

        return {
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "items": items_list
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'WorkflowDefinition':
        """Create WorkflowDefinition from dictionary."""
        import logging
        logger = logging.getLogger(__name__)

        logger.info(f"📖 WorkflowDefinition.from_dict: Parsing workflow with {len(data.get('items', []))} items")

        items = []

        # Parse items list (can contain Steps or StepGroups)
        for idx, item_data in enumerate(data.get('items', [])):
            # Detect if it's a StepGroup or Step based on structure
            if 'steps' in item_data and isinstance(item_data['steps'], list):
                # It's a StepGroup (has nested steps)
                logger.info(
                    f"  📦 Item {idx}: StepGroup detected - id={item_data.get('id')}, "
                    f"name={item_data.get('name')}, type={item_data.get('type')}, "
                    f"strategy={item_data.get('strategy')}, steps_count={len(item_data.get('steps', []))}"
                )
                items.append(StepGroup.from_dict(item_data))
            else:
                # It's a Step
                logger.info(
                    f"  📄 Item {idx}: Step detected - id={item_data.get('id')}, "
                    f"name={item_data.get('name')}, type={item_data.get('type')}"
                )
                items.append(Step.from_dict(item_data))

        return cls(
            name=data['name'],
            description=data.get('description', ''),
            version=data.get('version', '1.0.0'),
            items=items
        )


# ============================================================================
# SECTION 2: RULE AND CONDITION MODELS
# ============================================================================

@dataclass
class RuleCondition:
    """
    A single condition for rule evaluation.
    
    Conditions are evaluated against the workflow context to determine
    whether a rule should trigger.
    """
    field: str  # Path to field in context (supports dot notation)
    operator: RuleOperator
    value: Any
    case_sensitive: bool = True
    
    def __post_init__(self):
        """Post-initialization setup."""
        if isinstance(self.operator, str):
            self.operator = RuleOperator(self.operator)
    
    def evaluate(self, context: Dict[str, Any]) -> bool:
        """
        Evaluate the condition against the given context.
        
        Args:
            context: The workflow context to evaluate against
            
        Returns:
            True if the condition is met, False otherwise
        """
        # Get field value from context (supports dot notation)
        field_value = self._get_field_value(context, self.field)
        
        # Apply operator
        if self.operator == RuleOperator.EQUALS:
            return field_value == self.value
        elif self.operator == RuleOperator.NOT_EQUALS:
            return field_value != self.value
        elif self.operator == RuleOperator.GREATER_THAN:
            return field_value > self.value
        elif self.operator == RuleOperator.LESS_THAN:
            return field_value < self.value
        elif self.operator == RuleOperator.GREATER_THAN_OR_EQUAL:
            return field_value >= self.value
        elif self.operator == RuleOperator.LESS_THAN_OR_EQUAL:
            return field_value <= self.value
        elif self.operator == RuleOperator.CONTAINS:
            if not self.case_sensitive and isinstance(field_value, str):
                return str(self.value).lower() in field_value.lower()
            return self.value in field_value
        elif self.operator == RuleOperator.NOT_CONTAINS:
            if not self.case_sensitive and isinstance(field_value, str):
                return str(self.value).lower() not in field_value.lower()
            return self.value not in field_value
        elif self.operator == RuleOperator.IN:
            return field_value in self.value
        elif self.operator == RuleOperator.NOT_IN:
            return field_value not in self.value
        elif self.operator == RuleOperator.IS_NULL:
            return field_value is None
        elif self.operator == RuleOperator.IS_NOT_NULL:
            return field_value is not None
        else:
            return False
    
    def _get_field_value(self, context: Dict[str, Any], field_path: str) -> Any:
        """Get field value from context using dot notation."""
        parts = field_path.split('.')
        value = context
        for part in parts:
            if isinstance(value, dict):
                value = value.get(part)
            else:
                return None
        return value
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "field": self.field,
            "operator": self.operator.value,
            "value": self.value,
            "case_sensitive": self.case_sensitive
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'RuleCondition':
        """Create RuleCondition from dictionary."""
        return cls(
            field=data['field'],
            operator=RuleOperator(data['operator']),
            value=data['value'],
            case_sensitive=data.get('case_sensitive', True)
        )


@dataclass
class StepRule:
    """
    A rule that determines whether and how a step should execute.
    
    Rules can have multiple conditions that must all be met (AND logic).
    For OR logic, use multiple rules.
    """
    name: str
    description: Optional[str] = None
    conditions: List[RuleCondition] = field(default_factory=list)
    action: RuleAction = RuleAction.EXECUTE
    reason: Optional[str] = None  # Human-readable reason for the action
    priority: int = 0  # Higher priority rules are evaluated first
    
    def __post_init__(self):
        """Post-initialization setup."""
        if isinstance(self.action, str):
            self.action = RuleAction(self.action)
    
    def evaluate(self, context: Dict[str, Any]) -> bool:
        """
        Evaluate all conditions (AND logic).
        
        Args:
            context: The workflow context to evaluate against
            
        Returns:
            True if all conditions are met, False otherwise
        """
        if not self.conditions:
            return True  # No conditions means always true
        
        return all(condition.evaluate(context) for condition in self.conditions)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "name": self.name,
            "description": self.description,
            "conditions": [c.to_dict() for c in self.conditions],
            "action": self.action.value,
            "reason": self.reason,
            "priority": self.priority
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'StepRule':
        """Create StepRule from dictionary."""
        conditions = [RuleCondition.from_dict(c) for c in data.get('conditions', [])]
        return cls(
            name=data['name'],
            description=data.get('description'),
            conditions=conditions,
            action=RuleAction(data.get('action', 'execute')),
            reason=data.get('reason'),
            priority=data.get('priority', 0)
        )


# ============================================================================
# SECTION 3: RUNTIME EXECUTION MODELS
# ============================================================================

@dataclass
class StepRun:
    """
    Tracks the runtime state of a single step execution.
    
    This model captures all information about a step's execution,
    including timing, status, inputs/outputs, and any errors.
    """
    step_id: str
    name: Optional[str] = None
    status: StepStatus = StepStatus.PENDING
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    inputs: Dict[str, Any] = field(default_factory=dict)
    outputs: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None
    error_details: Optional[Dict[str, Any]] = None
    duration_ms: Optional[float] = None
    retry_count: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        """Post-initialization setup."""
        if isinstance(self.status, str):
            self.status = StepStatus(self.status)
        
        # Calculate duration if both timestamps exist
        if self.completed_at and self.started_at:
            delta = self.completed_at - self.started_at
            self.duration_ms = delta.total_seconds() * 1000
    
    def mark_started(self) -> None:
        """Mark the step as started."""
        self.started_at = datetime.now(timezone.utc)
        self.status = StepStatus.RUNNING
    
    def mark_completed(
        self, 
        success: bool = True, 
        outputs: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None,
        error_details: Optional[Dict[str, Any]] = None
    ) -> None:
        """Mark the step as completed."""
        self.completed_at = datetime.now(timezone.utc)
        self.status = StepStatus.SUCCESS if success else StepStatus.ERROR
        
        if outputs:
            self.outputs.update(outputs)
        
        if error:
            self.error = error
            self.error_details = error_details or {}
        
        # Calculate duration
        if self.started_at:
            delta = self.completed_at - self.started_at
            self.duration_ms = delta.total_seconds() * 1000
    
    def mark_skipped(self, reason: Optional[str] = None) -> None:
        """Mark the step as skipped."""
        self.completed_at = datetime.now(timezone.utc)
        self.status = StepStatus.SKIPPED
        if reason:
            self.outputs["skip_reason"] = reason
            self.metadata["skip_reason"] = reason
    
    def mark_cancelled(self, reason: Optional[str] = None) -> None:
        """Mark the step as cancelled."""
        self.completed_at = datetime.now(timezone.utc)
        self.status = StepStatus.CANCELLED
        if reason:
            self.metadata["cancel_reason"] = reason
    
    def increment_retry(self) -> None:
        """Increment the retry counter."""
        self.retry_count += 1
        self.metadata[f"retry_{self.retry_count}_at"] = datetime.now(timezone.utc).isoformat()
    
    def is_terminal(self) -> bool:
        """Check if the step is in a terminal state."""
        return self.status in [
            StepStatus.SUCCESS, 
            StepStatus.ERROR, 
            StepStatus.SKIPPED, 
            StepStatus.CANCELLED
        ]
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "step_id": self.step_id,
            "name": self.name,
            "status": self.status.value,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "inputs": self.inputs,
            "outputs": self.outputs,
            "error": self.error,
            "error_details": self.error_details,
            "duration_ms": self.duration_ms,
            "retry_count": self.retry_count,
            "metadata": self.metadata
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'StepRun':
        """Create StepRun from dictionary."""
        return cls(
            step_id=data['step_id'],
            name=data.get('name'),
            status=StepStatus(data.get('status', 'pending')),
            started_at=datetime.fromisoformat(data['started_at']) if data.get('started_at') else None,
            completed_at=datetime.fromisoformat(data['completed_at']) if data.get('completed_at') else None,
            inputs=data.get('inputs', {}),
            outputs=data.get('outputs', {}),
            error=data.get('error'),
            error_details=data.get('error_details'),
            duration_ms=data.get('duration_ms'),
            retry_count=data.get('retry_count', 0),
            metadata=data.get('metadata', {})
        )


@dataclass
class WorkflowRun:
    """
    Tracks the runtime state of a complete workflow execution.
    
    This model represents a single execution instance of a WorkflowDefinition,
    tracking all step runs and overall workflow state.
    """
    id: str = field(default_factory=lambda: str(uuid4()))
    workflow_name: str = ""
    workflow_version: str = "1.0.0"
    status: WorkflowStatus = WorkflowStatus.PENDING
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    steps: List[StepRun] = field(default_factory=list)
    context: Dict[str, Any] = field(default_factory=dict)
    inputs: Dict[str, Any] = field(default_factory=dict)
    outputs: Dict[str, Any] = field(default_factory=dict)
    total_duration_ms: Optional[float] = None
    error: Optional[str] = None
    error_details: Optional[Dict[str, Any]] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    tags: List[str] = field(default_factory=list)
    
    def __post_init__(self):
        """Post-initialization setup."""
        if isinstance(self.status, str):
            self.status = WorkflowStatus(self.status)
        
        # Calculate duration if both timestamps exist
        if self.completed_at and self.started_at:
            delta = self.completed_at - self.started_at
            self.total_duration_ms = delta.total_seconds() * 1000
    
    def mark_started(self) -> None:
        """Mark the workflow as started."""
        self.started_at = datetime.now(timezone.utc)
        self.status = WorkflowStatus.RUNNING
    
    def mark_completed(self, success: bool = True) -> None:
        """Mark the workflow as completed."""
        self.completed_at = datetime.now(timezone.utc)
        self.status = WorkflowStatus.SUCCESS if success else WorkflowStatus.ERROR
        
        # Calculate total duration
        if self.started_at:
            delta = self.completed_at - self.started_at
            self.total_duration_ms = delta.total_seconds() * 1000
        
        # Aggregate any step errors
        step_errors = [s for s in self.steps if s.status == StepStatus.ERROR]
        if step_errors and not self.error:
            self.error = f"{len(step_errors)} step(s) failed"
            self.error_details = {
                "failed_steps": [s.step_id for s in step_errors]
            }
    
    def mark_cancelled(self, reason: Optional[str] = None) -> None:
        """Mark the workflow as cancelled."""
        self.completed_at = datetime.now(timezone.utc)
        self.status = WorkflowStatus.CANCELLED
        if reason:
            self.metadata["cancel_reason"] = reason
    
    def mark_paused(self, reason: Optional[str] = None) -> None:
        """Mark the workflow as paused."""
        self.status = WorkflowStatus.PAUSED
        if reason:
            self.metadata["pause_reason"] = reason
    
    def add_step_run(self, step_run: StepRun) -> None:
        """Add a step run to the workflow."""
        self.steps.append(step_run)
    
    def get_step_run(self, step_id: str) -> Optional[StepRun]:
        """Get a specific step run by ID."""
        for step in self.steps:
            if step.step_id == step_id:
                return step
        return None
    
    def update_step_run(self, step_id: str, step_run: StepRun) -> None:
        """Update an existing step run."""
        for i, step in enumerate(self.steps):
            if step.step_id == step_id:
                self.steps[i] = step_run
                return
        # If not found, add it
        self.add_step_run(step_run)
    
    def has_errors(self) -> bool:
        """Check if any steps have errors."""
        return any(step.status == StepStatus.ERROR for step in self.steps)
    
    def has_running_steps(self) -> bool:
        """Check if any steps are still running."""
        return any(step.status == StepStatus.RUNNING for step in self.steps)
    
    def has_pending_steps(self) -> bool:
        """Check if any steps are pending."""
        return any(step.status == StepStatus.PENDING for step in self.steps)
    
    def is_terminal(self) -> bool:
        """Check if the workflow is in a terminal state."""
        return self.status in [
            WorkflowStatus.SUCCESS,
            WorkflowStatus.ERROR,
            WorkflowStatus.CANCELLED
        ]
    
    def get_summary(self) -> Dict[str, Any]:
        """Get a summary of the workflow run."""
        total_steps = len(self.steps)
        status_counts = {status: 0 for status in StepStatus}
        
        for step in self.steps:
            status_counts[step.status] += 1
        
        return {
            "workflow_run_id": self.id,
            "workflow_name": self.workflow_name,
            "workflow_version": self.workflow_version,
            "status": self.status.value,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "total_duration_ms": self.total_duration_ms,
            "total_steps": total_steps,
            "successful_steps": status_counts[StepStatus.SUCCESS],
            "failed_steps": status_counts[StepStatus.ERROR],
            "skipped_steps": status_counts[StepStatus.SKIPPED],
            "cancelled_steps": status_counts[StepStatus.CANCELLED],
            "running_steps": status_counts[StepStatus.RUNNING],
            "pending_steps": status_counts[StepStatus.PENDING],
            "has_errors": self.has_errors(),
            "is_terminal": self.is_terminal(),
            "error": self.error,
            "tags": self.tags
        }
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "id": self.id,
            "workflow_name": self.workflow_name,
            "workflow_version": self.workflow_version,
            "status": self.status.value,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "steps": [step.to_dict() for step in self.steps],
            "context": self.context,
            "inputs": self.inputs,
            "outputs": self.outputs,
            "total_duration_ms": self.total_duration_ms,
            "error": self.error,
            "error_details": self.error_details,
            "metadata": self.metadata,
            "tags": self.tags,
            "summary": self.get_summary()
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'WorkflowRun':
        """Create WorkflowRun from dictionary."""
        steps = [StepRun.from_dict(s) for s in data.get('steps', [])]
        return cls(
            id=data.get('id', str(uuid4())),
            workflow_name=data.get('workflow_name', ''),
            workflow_version=data.get('workflow_version', '1.0.0'),
            status=WorkflowStatus(data.get('status', 'pending')),
            started_at=datetime.fromisoformat(data['started_at']) if data.get('started_at') else None,
            completed_at=datetime.fromisoformat(data['completed_at']) if data.get('completed_at') else None,
            steps=steps,
            context=data.get('context', {}),
            inputs=data.get('inputs', {}),
            outputs=data.get('outputs', {}),
            total_duration_ms=data.get('total_duration_ms'),
            error=data.get('error'),
            error_details=data.get('error_details'),
            metadata=data.get('metadata', {}),
            tags=data.get('tags', [])
        )
    
    def print_summary(self) -> None:
        """Print a formatted summary of the workflow run."""
        summary = self.get_summary()
        
        print("\n" + "=" * 80)
        print(f"WORKFLOW RUN SUMMARY: {self.workflow_name} (v{self.workflow_version})")
        print("=" * 80)
        print(f"Run ID: {self.id}")
        print(f"Status: {self.status.value.upper()}")
        print(f"Started: {summary['started_at'] or 'Not started'}")
        print(f"Completed: {summary['completed_at'] or 'Still running'}")
        
        if summary['total_duration_ms']:
            duration_sec = summary['total_duration_ms'] / 1000
            print(f"Duration: {duration_sec:.2f}s")
        
        if self.tags:
            print(f"Tags: {', '.join(self.tags)}")
        
        print(f"\nSteps Summary:")
        print(f"  Total: {summary['total_steps']}")
        print(f"  ✅ Success: {summary['successful_steps']}")
        print(f"  ❌ Failed: {summary['failed_steps']}")
        print(f"  ⏭️  Skipped: {summary['skipped_steps']}")
        print(f"  🚫 Cancelled: {summary['cancelled_steps']}")
        print(f"  🔄 Running: {summary['running_steps']}")
        print(f"  ⏸️  Pending: {summary['pending_steps']}")
        
        if self.error:
            print(f"\n⚠️  Error: {self.error}")
        
        if self.steps:
            print("\nStep Details:")
            print("-" * 80)
            for step in self.steps:
                status_icon = {
                    StepStatus.SUCCESS: "✅",
                    StepStatus.ERROR: "❌",
                    StepStatus.SKIPPED: "⏭️",
                    StepStatus.CANCELLED: "🚫",
                    StepStatus.RUNNING: "🔄",
                    StepStatus.PENDING: "⏸️"
                }.get(step.status, "❓")
                
                duration_str = f"{step.duration_ms:.2f}ms" if step.duration_ms else "N/A"
                retry_str = f"(retry {step.retry_count})" if step.retry_count > 0 else ""
                
                print(f"{status_icon} {step.step_id:<30} {step.status.value:<10} "
                      f"{duration_str:<10} {retry_str}")
                
                if step.error:
                    print(f"   └─ Error: {step.error}")
                if step.status == StepStatus.SKIPPED and "skip_reason" in step.metadata:
                    print(f"   └─ Skip Reason: {step.metadata['skip_reason']}")
        
        print("=" * 80)


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def create_workflow_run(
    workflow_def: WorkflowDefinition,
    inputs: Optional[Dict[str, Any]] = None,
    context: Optional[Dict[str, Any]] = None,
    tags: Optional[List[str]] = None
) -> WorkflowRun:
    """
    Create a new workflow run from a workflow definition.
    
    Args:
        workflow_def: The workflow definition to execute
        inputs: Initial inputs for the workflow
        context: Initial context for the workflow
        tags: Tags to associate with the run
        
    Returns:
        A new WorkflowRun instance ready for execution
    """
    return WorkflowRun(
        workflow_name=workflow_def.name,
        workflow_version=workflow_def.version,
        inputs=inputs or {},
        context=context or {},
        tags=tags or [],
        metadata={
            "description": workflow_def.description,
            "total_items": len(workflow_def.items),
            "total_steps": len(workflow_def.get_all_steps())
        }
    )