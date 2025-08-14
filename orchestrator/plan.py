"""
Plan and Step definitions for orchestration

This module defines the core data structures for orchestration plans,
including steps, execution modes, and results.
"""

import uuid
import hashlib
import json
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Set
from pydantic import BaseModel, Field, field_validator, model_validator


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


class OnFailure(str, Enum):
    """Action to take when a step fails"""
    FAIL = "fail"          # Stop execution and fail the plan
    CONTINUE = "continue"  # Continue with next steps
    SKIP = "skip"          # Skip dependent steps but continue others


class RetryPolicy(BaseModel):
    """Retry configuration for step execution"""
    
    max_attempts: int = Field(default=3, ge=1, le=10, description="Maximum retry attempts")
    initial_delay: float = Field(default=1.0, ge=0, description="Initial delay in seconds")
    max_delay: float = Field(default=30.0, ge=0, description="Maximum delay between retries")
    exponential_base: float = Field(default=2.0, ge=1, description="Exponential backoff base")
    jitter: bool = Field(default=True, description="Add jitter to retry delays")
    
    @field_validator("max_delay")
    @classmethod
    def validate_max_delay(cls, v: float, info) -> float:
        """Ensure max_delay is greater than initial_delay"""
        initial = info.data.get("initial_delay", 1.0) if hasattr(info, 'data') else 1.0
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
    on_failure: OnFailure = Field(default=OnFailure.FAIL, description="Action on failure")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")
    
    @field_validator("dependencies")
    @classmethod
    def validate_dependencies(cls, v: List[str], info) -> List[str]:
        """Ensure no duplicate or self dependencies"""
        # Check for duplicates
        unique_deps = list(set(v))
        if len(unique_deps) != len(v):
            raise ValueError("Duplicate dependencies found")
        
        # Check for self-dependency
        if 'id' in info.data:
            step_id = info.data['id']
            if step_id in unique_deps:
                raise ValueError(f"Step cannot depend on itself: {step_id}")
        
        return unique_deps
    
    # on_failure validator removed - enum handles validation automatically
    
    @model_validator(mode="after")
    def validate_composite_kinds(self) -> "Step":
        """Validate that composite kinds (PARALLEL/SEQUENTIAL) have proper sub-steps"""
        if self.kind in [NodeKind.PARALLEL, NodeKind.SEQUENTIAL]:
            # Check if params contains sub-steps
            sub_steps = self.params.get("steps", [])
            if not sub_steps:
                raise ValueError(
                    f"Step with kind {self.kind.value} must have 'steps' in params"
                )
            
            # Validate sub-steps are properly formed
            if not isinstance(sub_steps, list):
                raise ValueError(
                    f"'steps' parameter for {self.kind.value} must be a list"
                )
            
            # Optional: Add warning in metadata if executor might not support it
            if "executor_support" not in self.metadata:
                self.metadata["executor_support"] = {
                    "warning": f"Ensure executor supports {self.kind.value} execution",
                    "required_capability": f"handle_{self.kind.value.lower()}_steps"
                }
        
        return self
    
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
        
        # Ensure max_parallel doesn't exceed step count
        if self.max_parallel > len(self.steps):
            self.max_parallel = len(self.steps)
        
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
    
    def roots(self) -> List[Step]:
        """Get steps with no dependencies (entry points)"""
        return [s for s in self.steps if not s.dependencies]
    
    def leaves(self) -> List[Step]:
        """Get steps that no other step depends on (exit points)"""
        dependents = {dep for s in self.steps for dep in s.dependencies}
        return [s for s in self.steps if s.id not in dependents]
    
    def steps_by_kind(self, kind: NodeKind) -> List[Step]:
        """Get all steps of a specific kind"""
        return [s for s in self.steps if s.kind == kind]
    
    def checksum(self) -> str:
        """Generate stable checksum of plan topology and params for caching/versioning"""
        # Sort to keep stable ordering
        serialized = [
            {
                "id": s.id,
                "name": s.name,
                "kind": s.kind.value,
                "deps": sorted(s.dependencies),
                "params": s.params,
                "on_failure": s.on_failure.value
            }
            for s in sorted(self.steps, key=lambda x: x.id)
        ]
        raw = json.dumps(serialized, separators=(",", ":"), sort_keys=True, default=str)
        return hashlib.blake2b(raw.encode(), digest_size=16).hexdigest()
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get useful statistics about the plan"""
        # Count steps by kind
        kind_counts = {}
        for kind in NodeKind:
            count = len(self.steps_by_kind(kind))
            if count > 0:
                kind_counts[kind.value] = count
        
        # Calculate dependency statistics
        dep_counts = [len(s.dependencies) for s in self.steps]
        max_deps = max(dep_counts) if dep_counts else 0
        avg_deps = sum(dep_counts) / len(dep_counts) if dep_counts else 0
        
        # Calculate parallelism potential
        execution_order = self.get_execution_order()
        max_parallelism = max(len(batch) for batch in execution_order) if execution_order else 0
        
        return {
            "total_steps": len(self.steps),
            "steps_by_kind": kind_counts,
            "root_steps": len(self.roots()),
            "leaf_steps": len(self.leaves()),
            "execution_levels": len(execution_order),
            "max_parallelism": max_parallelism,
            "max_dependencies": max_deps,
            "avg_dependencies": round(avg_deps, 2),
            "has_retry_policies": sum(1 for s in self.steps if s.retry_policy is not None),
            "has_conditions": sum(1 for s in self.steps if s.condition is not None),
            "checksum": self.checksum()
        }
    
    def validate_executability(self, available_executors: Optional[Set[str]] = None) -> Dict[str, Any]:
        """Check if plan can be executed with available executors"""
        issues = []
        warnings = []
        
        # Check for composite steps that might need special executor support
        composite_steps = [s for s in self.steps if s.kind in [NodeKind.PARALLEL, NodeKind.SEQUENTIAL]]
        if composite_steps:
            warnings.append(
                f"Plan contains {len(composite_steps)} composite steps ({', '.join(s.kind.value for s in composite_steps)}). "
                "Ensure executor supports these."
            )
        
        # Check if specific executors are required and available
        if available_executors is not None:
            required_kinds = set(s.kind for s in self.steps)
            for kind in required_kinds:
                if kind.value not in available_executors:
                    issues.append(f"No executor available for {kind.value} steps")
        
        # Check for very deep dependency chains
        execution_order = self.get_execution_order()
        if len(execution_order) > 10:
            warnings.append(f"Deep execution chain ({len(execution_order)} levels) may impact performance")
        
        # Check for steps with extremely high dependency counts
        for step in self.steps:
            if len(step.dependencies) > 5:
                warnings.append(f"Step '{step.name}' has {len(step.dependencies)} dependencies (complexity warning)")
        
        return {
            "can_execute": len(issues) == 0,
            "issues": issues,
            "warnings": warnings,
            "requires_kinds": list(set(s.kind.value for s in self.steps))
        }
    
    def get_critical_path(self) -> List[Step]:
        """Get the longest dependency chain (critical path) in the plan"""
        if not self.steps:
            return []
        
        # Build adjacency list
        graph = {step.id: step.dependencies for step in self.steps}
        
        # Memoization for DFS
        memo = {}
        
        def dfs(step_id: str) -> List[str]:
            if step_id in memo:
                return memo[step_id]
            
            step = self.get_step(step_id)
            if not step or not step.dependencies:
                path = [step_id]
            else:
                longest = []
                for dep in step.dependencies:
                    dep_path = dfs(dep)
                    if len(dep_path) > len(longest):
                        longest = dep_path
                path = longest + [step_id]
            
            memo[step_id] = path
            return path
        
        # Find longest path from any leaf
        longest_path = []
        for step in self.leaves():
            path = dfs(step.id)
            if len(path) > len(longest_path):
                longest_path = path
        
        # Convert IDs to Step objects
        return [self.get_step(sid) for sid in longest_path if self.get_step(sid)]
    
    def to_mermaid(self) -> str:
        """Generate Mermaid diagram representation of the plan with proper escaping"""
        def escape_mermaid(s: str) -> str:
            """Escape special characters for Mermaid"""
            return s.replace('"', '\\"').replace('\n', '\\n').replace('`', '\\`')
        
        lines = ["graph TD"]
        
        for step in self.steps:
            label = f"{escape_mermaid(step.name)}\\n({step.kind.value})"
            lines.append(f'    {step.id}["{label}"]')
        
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