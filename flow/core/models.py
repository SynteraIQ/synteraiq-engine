"""
Core models for workflow execution and tracking.

This module provides dataclasses for defining workflows, tracking runtime state,
and managing step execution with rules and conditions.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Literal
from uuid import uuid4


@dataclass
class StepRun:
    """
    Tracks the runtime state of a single step execution.
    
    Attributes:
        step_id: Unique identifier for the step
        name: Human-readable name of the step
        started_at: When the step started executing
        completed_at: When the step finished (None if still running)
        status: Current status of the step
        inputs: Input data provided to the step
        outputs: Output data produced by the step
        error: Error message if step failed
        duration_ms: Execution duration in milliseconds
    """
    step_id: str
    name: Optional[str]
    started_at: datetime
    completed_at: Optional[datetime]
    status: Literal["pending", "running", "success", "error", "skipped"]
    inputs: Dict[str, Any]
    outputs: Dict[str, Any]
    error: Optional[str] = None
    duration_ms: Optional[float] = None
    
    def __post_init__(self):
        """Calculate duration if completed."""
        if self.completed_at and self.started_at:
            delta = self.completed_at - self.started_at
            self.duration_ms = delta.total_seconds() * 1000
    
    def mark_started(self):
        """Mark the step as started."""
        self.started_at = datetime.now(timezone.utc)
        self.status = "running"
    
    def mark_completed(self, success: bool = True, outputs: Dict[str, Any] = None, error: str = None):
        """Mark the step as completed."""
        self.completed_at = datetime.now(timezone.utc)
        self.status = "success" if success else "error"
        if outputs:
            self.outputs = outputs
        if error:
            self.error = error
        # Calculate duration
        if self.started_at:
            delta = self.completed_at - self.started_at
            self.duration_ms = delta.total_seconds() * 1000
    
    def mark_skipped(self, reason: str = None):
        """Mark the step as skipped."""
        self.completed_at = datetime.now(timezone.utc)
        self.status = "skipped"
        if reason:
            self.outputs["skip_reason"] = reason
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "step_id": self.step_id,
            "name": self.name,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "status": self.status,
            "inputs": self.inputs,
            "outputs": self.outputs,
            "error": self.error,
            "duration_ms": self.duration_ms
        }


@dataclass
class WorkflowRun:
    """
    Tracks the runtime state of a complete workflow execution.
    
    Attributes:
        id: Unique identifier for this workflow run
        workflow_name: Name of the workflow being executed
        started_at: When the workflow started
        completed_at: When the workflow finished (None if still running)
        status: Current status of the workflow
        steps: List of StepRun instances for each step
        context: Workflow execution context
        total_duration_ms: Total execution time in milliseconds
    """
    id: str
    workflow_name: str
    started_at: datetime
    completed_at: Optional[datetime]
    status: Literal["pending", "running", "success", "error", "cancelled"]
    steps: List[StepRun] = field(default_factory=list)
    context: Dict[str, Any] = field(default_factory=dict)
    total_duration_ms: Optional[float] = None
    
    def __post_init__(self):
        """Initialize workflow run ID if not provided."""
        if not self.id:
            self.id = str(uuid4())
    
    def mark_started(self):
        """Mark the workflow as started."""
        self.started_at = datetime.now(timezone.utc)
        self.status = "running"
    
    def mark_completed(self, success: bool = True):
        """Mark the workflow as completed."""
        self.completed_at = datetime.now(timezone.utc)
        self.status = "success" if success else "error"
        # Calculate total duration
        if self.started_at:
            delta = self.completed_at - self.started_at
            self.total_duration_ms = delta.total_seconds() * 1000
    
    def mark_cancelled(self):
        """Mark the workflow as cancelled."""
        self.completed_at = datetime.now(timezone.utc)
        self.status = "cancelled"
    
    def add_step_run(self, step_run: StepRun):
        """Add a step run to the workflow."""
        self.steps.append(step_run)
    
    def get_step_run(self, step_id: str) -> Optional[StepRun]:
        """Get a specific step run by ID."""
        for step in self.steps:
            if step.step_id == step_id:
                return step
        return None
    
    def has_errors(self) -> bool:
        """Check if any steps have errors."""
        return any(step.status == "error" for step in self.steps)
    
    def has_running_steps(self) -> bool:
        """Check if any steps are still running."""
        return any(step.status == "running" for step in self.steps)
    
    def get_summary(self) -> Dict[str, Any]:
        """Get a summary of the workflow run."""
        total_steps = len(self.steps)
        successful_steps = sum(1 for s in self.steps if s.status == "success")
        failed_steps = sum(1 for s in self.steps if s.status == "error")
        skipped_steps = sum(1 for s in self.steps if s.status == "skipped")
        running_steps = sum(1 for s in self.steps if s.status == "running")
        pending_steps = sum(1 for s in self.steps if s.status == "pending")
        
        return {
            "workflow_run_id": self.id,
            "workflow_name": self.workflow_name,
            "status": self.status,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "total_duration_ms": self.total_duration_ms,
            "total_steps": total_steps,
            "successful_steps": successful_steps,
            "failed_steps": failed_steps,
            "skipped_steps": skipped_steps,
            "running_steps": running_steps,
            "pending_steps": pending_steps,
            "has_errors": self.has_errors()
        }
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "id": self.id,
            "workflow_name": self.workflow_name,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "status": self.status,
            "steps": [step.to_dict() for step in self.steps],
            "context": self.context,
            "total_duration_ms": self.total_duration_ms,
            "summary": self.get_summary()
        }
    
    def print_summary(self):
        """Print a formatted summary of the workflow run."""
        summary = self.get_summary()
        
        print("\n" + "=" * 80)
        print(f"WORKFLOW RUN SUMMARY: {self.workflow_name}")
        print("=" * 80)
        print(f"Run ID: {self.id}")
        print(f"Status: {self.status.upper()}")
        print(f"Started: {summary['started_at']}")
        print(f"Completed: {summary['completed_at'] or 'Still running'}")
        print(f"Duration: {summary['total_duration_ms']:.2f}ms" if summary['total_duration_ms'] else "Duration: N/A")
        print(f"\nSteps: Total={summary['total_steps']}, "
              f"Success={summary['successful_steps']}, "
              f"Failed={summary['failed_steps']}, "
              f"Skipped={summary['skipped_steps']}, "
              f"Running={summary['running_steps']}, "
              f"Pending={summary['pending_steps']}")
        
        if self.steps:
            print("\nStep Details:")
            print("-" * 80)
            for step in self.steps:
                status_icon = {
                    "success": "✅",
                    "error": "❌",
                    "skipped": "⏭️",
                    "running": "🔄",
                    "pending": "⏸️"
                }.get(step.status, "❓")
                
                duration_str = f"{step.duration_ms:.2f}ms" if step.duration_ms else "N/A"
                print(f"{status_icon} {step.step_id:<30} {step.status:<10} {duration_str:<10}")
                if step.error:
                    print(f"   Error: {step.error}")
        
        print("=" * 80)


@dataclass
class RuleCondition:
    """Represents a condition for rule evaluation."""
    field: str
    operator: str  # equals, not_equals, greater_than, less_than, etc.
    value: Any
    

@dataclass
class StepRule:
    """Represents a rule for conditional step execution."""
    name: str
    conditions: List[RuleCondition]
    action: str  # "execute" or "skip"
    reason: Optional[str] = None
    

@dataclass 
class Step:
    """Defines a workflow step."""
    id: str
    name: str
    type: str  # approval, validation, notification, etc.
    agent_type: str  # Which agent to use
    inputs: Dict[str, Any] = field(default_factory=dict)
    rules: List[StepRule] = field(default_factory=list)
    uses: Optional[str] = None  # Backward compatibility
    
    def __post_init__(self):
        """Set uses from agent_type for backward compatibility."""
        if not self.uses:
            self.uses = self.agent_type


@dataclass
class StepGroup:
    """Represents a group of steps to execute."""
    id: str
    name: str
    execution_type: str  # "parallel" or "sequential"
    steps: List[Step]
    stop_on_failure: bool = True
    

@dataclass
class WorkflowDefinition:
    """Complete workflow definition."""
    name: str
    description: str
    version: str
    step_groups: List[StepGroup]
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'WorkflowDefinition':
        """Create WorkflowDefinition from dictionary."""
        step_groups = []
        for group_data in data.get('step_groups', []):
            steps = []
            for step_data in group_data.get('steps', []):
                rules = []
                for rule_data in step_data.get('rules', []):
                    conditions = []
                    for cond_data in rule_data.get('conditions', []):
                        conditions.append(RuleCondition(
                            field=cond_data['field'],
                            operator=cond_data['operator'],
                            value=cond_data['value']
                        ))
                    rules.append(StepRule(
                        name=rule_data['name'],
                        conditions=conditions,
                        action=rule_data['action'],
                        reason=rule_data.get('reason')
                    ))
                
                steps.append(Step(
                    id=step_data['id'],
                    name=step_data['name'],
                    type=step_data['type'],
                    agent_type=step_data.get('agent_type', step_data.get('uses', '')),
                    inputs=step_data.get('inputs', {}),
                    rules=rules
                ))
            
            step_groups.append(StepGroup(
                id=group_data['id'],
                name=group_data['name'],
                execution_type=group_data['execution_type'],
                steps=steps,
                stop_on_failure=group_data.get('stop_on_failure', True)
            ))
        
        return cls(
            name=data['name'],
            description=data.get('description', ''),
            version=data.get('version', '1.0.0'),
            step_groups=step_groups,
            metadata=data.get('metadata', {})
        )