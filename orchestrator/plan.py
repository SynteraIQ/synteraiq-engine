"""
Plan and Step definitions for orchestration

This module defines the core data structures for orchestration plans,
including steps, execution modes, and results.
"""

import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Set
from pydantic import BaseModel, Field, field_validator, model_validator
import json


class NodeKind(str, Enum):
    """Types of execution nodes in the orchestration plan"""
    AGENT = "agent"
    RAG = "rag"
    LLM = "llm"
    TOOL = "tool"
    PARALLEL = "parallel"
    SEQUENTIAL = "sequential"


class ExecutionStatus(str, Enum):
    """Status of step execution"""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"
    RETRY = "retry"


class ExecutionMode(str, Enum):
    """Plan execution mode"""
    SEQUENTIAL = "sequential"  # Execute steps one by one
    PARALLEL = "parallel"      # Execute independent steps in parallel
    ADAPTIVE = "adaptive"      # Dynamically decide based on dependencies


class RetryPolicy(BaseModel):
    """Retry configuration for step execution"""
    
    max_attempts: int = Field(default=3, ge=1, le=10, description="Maximum retry attempts")
    initial_delay: float = Field(default=1.0, ge=0, description="Initial delay in seconds")
    max_delay: float = Field(default=30.0, ge=0, description="Maximum delay between retries")
    exponential_base: float = Field(default=2.0, ge=1, description="Exponential backoff base")
    jitter: bool = Field(default=True, description="Add jitter to retry delays")
    
    @field_validator("max_delay")
    @classmethod
    def validate_max_delay(cls, v: float, values: Dict[str, Any]) -> float:
        """Ensure max_delay is greater than initial_delay"""
        initial = values.get("initial_delay", 1.0)
        if v < initial:
            raise ValueError(f"max_delay ({v}) must be >= initial_delay ({initial})")
        return v
    
    def calculate_delay(self, attempt: int) -> float:
        """Calculate delay for a given attempt number"""
        import random
        
        delay = min(
            self.initial_delay * (self.exponential_base ** (attempt - 1)),
            self.max_delay
        )
        
        if self.jitter:
            delay *= (0.5 + random.random())
        
        return delay


class Step(BaseModel):
    """Individual step in an orchestration plan"""
    
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), description="Unique step identifier")
    name: str = Field(..., description="Human-readable step name")
    kind: NodeKind = Field(..., description="Type of execution node")
    params: Dict[str, Any] = Field(default_factory=dict, description="Step parameters")
    dependencies: List[str] = Field(default_factory=list, description="Step IDs this step depends on")
    retry_policy: Optional[RetryPolicy] = Field(default=None, description="Retry configuration")
    timeout: Optional[float] = Field(default=30.0, ge=0, description="Timeout in seconds")
    condition: Optional[str] = Field(default=None, description="Condition expression for step execution")
    on_failure: Optional[str] = Field(default="fail", description="Action on failure: fail, continue, skip")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")
    
    @field_validator("dependencies")
    @classmethod
    def validate_dependencies(cls, v: List[str]) -> List[str]:
        """Ensure no duplicate dependencies"""
        unique_deps = list(set(v))
        if len(unique_deps) != len(v):
            raise ValueError("Duplicate dependencies found")
        return unique_deps
    
    @field_validator("on_failure")
    @classmethod
    def validate_on_failure(cls, v: str) -> str:
        """Validate on_failure action"""
        valid_actions = {"fail", "continue", "skip"}
        if v not in valid_actions:
            raise ValueError(f"on_failure must be one of {valid_actions}")
        return v
    
    def __hash__(self) -> int:
        """Make Step hashable for use in sets"""
        return hash(self.id)
    
    def can_execute(self, completed_steps: Set[str]) -> bool:
        """Check if step can be executed based on dependencies"""
        return all(dep in completed_steps for dep in self.dependencies)


class Plan(BaseModel):
    """Orchestration plan containing multiple steps"""
    
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), description="Unique plan identifier")
    name: str = Field(..., description="Plan name")
    description: Optional[str] = Field(default=None, description="Plan description")
    steps: List[Step] = Field(..., min_length=1, description="List of steps to execute")
    execution_mode: ExecutionMode = Field(default=ExecutionMode.ADAPTIVE, description="Execution mode")
    created_at: datetime = Field(default_factory=datetime.utcnow, description="Creation timestamp")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")
    max_parallel: int = Field(default=10, ge=1, le=100, description="Maximum parallel executions")
    global_timeout: Optional[float] = Field(default=None, ge=0, description="Global plan timeout")
    
    @model_validator(mode="after")
    def validate_plan(self) -> "Plan":
        """Validate the entire plan structure"""
        # Check for duplicate step IDs
        step_ids = [step.id for step in self.steps]
        if len(step_ids) != len(set(step_ids)):
            raise ValueError("Duplicate step IDs found in plan")
        
        # Validate dependencies exist
        valid_ids = set(step_ids)
        for step in self.steps:
            invalid_deps = set(step.dependencies) - valid_ids
            if invalid_deps:
                raise ValueError(f"Step '{step.id}' has invalid dependencies: {invalid_deps}")
        
        # Check for circular dependencies
        if self._has_circular_dependencies():
            raise ValueError("Circular dependencies detected in plan")
        
        return self
    
    def _has_circular_dependencies(self) -> bool:
        """Check for circular dependencies using DFS"""
        visited = set()
        rec_stack = set()
        
        def has_cycle(step_id: str) -> bool:
            visited.add(step_id)
            rec_stack.add(step_id)
            
            step = self.get_step(step_id)
            if step:
                for dep_id in step.dependencies:
                    if dep_id not in visited:
                        if has_cycle(dep_id):
                            return True
                    elif dep_id in rec_stack:
                        return True
            
            rec_stack.remove(step_id)
            return False
        
        for step in self.steps:
            if step.id not in visited:
                if has_cycle(step.id):
                    return True
        
        return False
    
    def get_step(self, step_id: str) -> Optional[Step]:
        """Get a step by ID"""
        for step in self.steps:
            if step.id == step_id:
                return step
        return None
    
    def get_execution_order(self) -> List[List[Step]]:
        """
        Get steps in execution order using topological sort.
        Returns list of step batches that can be executed in parallel.
        """
        # Build dependency graph
        in_degree = {step.id: len(step.dependencies) for step in self.steps}
        dependents = {step.id: [] for step in self.steps}
        
        for step in self.steps:
            for dep in step.dependencies:
                if dep in dependents:
                    dependents[dep].append(step.id)
        
        # Topological sort with level grouping
        result = []
        queue = [step.id for step in self.steps if in_degree[step.id] == 0]
        
        while queue:
            current_level = []
            next_queue = []
            
            for step_id in queue:
                step = self.get_step(step_id)
                if step:
                    current_level.append(step)
                    
                    # Reduce in-degree for dependents
                    for dependent_id in dependents[step_id]:
                        in_degree[dependent_id] -= 1
                        if in_degree[dependent_id] == 0:
                            next_queue.append(dependent_id)
            
            if current_level:
                result.append(current_level)
            queue = next_queue
        
        return result
    
    def to_mermaid(self) -> str:
        """Generate Mermaid diagram representation of the plan"""
        lines = ["graph TD"]
        
        for step in self.steps:
            label = f"{step.name}\\n({step.kind.value})"
            lines.append(f"    {step.id}[\"{label}\"]")
        
        for step in self.steps:
            for dep in step.dependencies:
                lines.append(f"    {dep} --> {step.id}")
        
        return "\n".join(lines)
    
    def to_json(self) -> str:
        """Convert plan to JSON string"""
        return self.model_dump_json(indent=2)
    
    @classmethod
    def from_json(cls, json_str: str) -> "Plan":
        """Create plan from JSON string"""
        return cls.model_validate_json(json_str)


class ExecutionResult(BaseModel):
    """Result of a single step execution"""
    
    step_id: str = Field(..., description="ID of the executed step")
    status: ExecutionStatus = Field(..., description="Execution status")
    output: Optional[Any] = Field(default=None, description="Step output data")
    error: Optional[str] = Field(default=None, description="Error message if failed")
    started_at: datetime = Field(default_factory=datetime.utcnow, description="Start timestamp")
    completed_at: Optional[datetime] = Field(default=None, description="Completion timestamp")
    duration: Optional[float] = Field(default=None, description="Execution duration in seconds")
    attempts: int = Field(default=1, ge=1, description="Number of execution attempts")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")
    
    @model_validator(mode="after")
    def calculate_duration(self) -> "ExecutionResult":
        """Calculate duration if both timestamps are present"""
        if self.completed_at and self.started_at:
            self.duration = (self.completed_at - self.started_at).total_seconds()
        return self
    
    def is_success(self) -> bool:
        """Check if execution was successful"""
        return self.status == ExecutionStatus.SUCCESS
    
    def is_terminal(self) -> bool:
        """Check if execution is in a terminal state"""
        return self.status in {
            ExecutionStatus.SUCCESS,
            ExecutionStatus.FAILED,
            ExecutionStatus.SKIPPED,
            ExecutionStatus.CANCELLED,
        }


class PlanValidationError(Exception):
    """Exception raised for plan validation errors"""
    
    def __init__(self, message: str, step_id: Optional[str] = None):
        self.message = message
        self.step_id = step_id
        super().__init__(self.message)


# Example usage
if __name__ == "__main__":
    # Create a sample plan
    plan = Plan(
        name="Document Processing Pipeline",
        description="Extract and analyze document content",
        steps=[
            Step(
                id="extract",
                name="Extract Text",
                kind=NodeKind.TOOL,
                params={"tool": "pdf_extractor"},
                timeout=10.0,
            ),
            Step(
                id="chunk",
                name="Chunk Text",
                kind=NodeKind.TOOL,
                params={"chunk_size": 512},
                dependencies=["extract"],
            ),
            Step(
                id="embed",
                name="Generate Embeddings",
                kind=NodeKind.RAG,
                params={"model": "text-embedding-ada-002"},
                dependencies=["chunk"],
            ),
            Step(
                id="analyze",
                name="Analyze Content",
                kind=NodeKind.LLM,
                params={"prompt": "Analyze the document"},
                dependencies=["chunk"],
            ),
            Step(
                id="summarize",
                name="Summarize Results",
                kind=NodeKind.AGENT,
                params={"agent": "summarizer"},
                dependencies=["embed", "analyze"],
                retry_policy=RetryPolicy(max_attempts=3),
            ),
        ],
    )
    
    print(f"Plan: {plan.name}")
    print(f"Steps: {len(plan.steps)}")
    print("\nExecution order:")
    for i, batch in enumerate(plan.get_execution_order(), 1):
        print(f"  Batch {i}: {[step.name for step in batch]}")
    print("\nMermaid diagram:")
    print(plan.to_mermaid())