"""
Plan Validation and Safety Checks

Validates orchestration plans before execution to catch issues early
and prevent resource exhaustion or infinite loops.
"""

import logging
from typing import Dict, List, Set, Optional, Any
from dataclasses import dataclass
from collections import defaultdict

from .plan import Plan, Step, NodeKind

logger = logging.getLogger(__name__)


@dataclass
class ValidationResult:
    """Result of plan validation"""
    is_valid: bool
    errors: List[str]
    warnings: List[str]
    metadata: Dict[str, Any]
    
    def add_error(self, error: str):
        """Add an error"""
        self.errors.append(error)
        self.is_valid = False
    
    def add_warning(self, warning: str):
        """Add a warning"""
        self.warnings.append(warning)


class PlanValidator:
    """Validates orchestration plans"""
    
    def __init__(
        self,
        max_steps: int = 1000,
        max_depth: int = 50,
        max_parallel: int = 100,
        max_plan_duration: float = 3600,  # 1 hour
        allowed_executors: Optional[Set[str]] = None,
    ):
        self.max_steps = max_steps
        self.max_depth = max_depth
        self.max_parallel = max_parallel
        self.max_plan_duration = max_plan_duration
        self.allowed_executors = allowed_executors
    
    def validate(self, plan: Plan) -> ValidationResult:
        """Validate a plan comprehensively"""
        result = ValidationResult(
            is_valid=True,
            errors=[],
            warnings=[],
            metadata={
                "total_steps": len(plan.steps),
                "unique_ids": len(set(s.id for s in plan.steps)),
            }
        )
        
        # Run all validation checks
        self._check_step_limits(plan, result)
        self._check_unique_ids(plan, result)
        self._check_dependencies(plan, result)
        self._check_circular_dependencies(plan, result)
        self._check_execution_depth(plan, result)
        self._check_resource_usage(plan, result)
        self._check_timeout_settings(plan, result)
        self._check_executor_types(plan, result)
        self._check_required_params(plan, result)
        
        return result
    
    def _check_step_limits(self, plan: Plan, result: ValidationResult):
        """Check if plan has too many steps"""
        if len(plan.steps) > self.max_steps:
            result.add_error(f"Plan has {len(plan.steps)} steps, exceeds limit of {self.max_steps}")
        elif len(plan.steps) > self.max_steps * 0.8:
            result.add_warning(f"Plan has {len(plan.steps)} steps, approaching limit of {self.max_steps}")
    
    def _check_unique_ids(self, plan: Plan, result: ValidationResult):
        """Check for duplicate step IDs"""
        seen_ids = set()
        duplicates = set()
        
        for step in plan.steps:
            if step.id in seen_ids:
                duplicates.add(step.id)
            seen_ids.add(step.id)
        
        if duplicates:
            result.add_error(f"Duplicate step IDs found: {duplicates}")
    
    def _check_dependencies(self, plan: Plan, result: ValidationResult):
        """Check that all dependencies exist"""
        step_ids = {step.id for step in plan.steps}
        
        for step in plan.steps:
            missing = set(step.dependencies) - step_ids
            if missing:
                result.add_error(f"Step '{step.id}' has missing dependencies: {missing}")
    
    def _check_circular_dependencies(self, plan: Plan, result: ValidationResult):
        """Check for circular dependencies using DFS"""
        graph = {step.id: step.dependencies for step in plan.steps}
        
        def has_cycle(node: str, visiting: Set[str], visited: Set[str]) -> bool:
            if node in visiting:
                return True
            if node in visited:
                return False
            
            visiting.add(node)
            for dep in graph.get(node, []):
                if has_cycle(dep, visiting, visited):
                    return True
            visiting.remove(node)
            visited.add(node)
            return False
        
        visiting = set()
        visited = set()
        
        for step_id in graph:
            if step_id not in visited:
                if has_cycle(step_id, visiting, visited):
                    result.add_error(f"Circular dependency detected involving step '{step_id}'")
                    break
    
    def _check_execution_depth(self, plan: Plan, result: ValidationResult):
        """Check maximum execution depth"""
        graph = {step.id: step.dependencies for step in plan.steps}
        
        def get_depth(node: str, memo: Dict[str, int]) -> int:
            if node in memo:
                return memo[node]
            
            deps = graph.get(node, [])
            if not deps:
                depth = 0
            else:
                depth = 1 + max(get_depth(dep, memo) for dep in deps)
            
            memo[node] = depth
            return depth
        
        memo = {}
        max_depth = 0
        
        for step in plan.steps:
            depth = get_depth(step.id, memo)
            max_depth = max(max_depth, depth)
        
        result.metadata["max_depth"] = max_depth
        
        if max_depth > self.max_depth:
            result.add_error(f"Execution depth {max_depth} exceeds limit of {self.max_depth}")
        elif max_depth > self.max_depth * 0.8:
            result.add_warning(f"Execution depth {max_depth} approaching limit of {self.max_depth}")
    
    def _check_resource_usage(self, plan: Plan, result: ValidationResult):
        """Check for potential resource exhaustion"""
        # Count parallel steps
        parallel_groups = defaultdict(list)
        depths = {}
        
        def get_depth(step_id: str) -> int:
            if step_id in depths:
                return depths[step_id]
            
            step = next((s for s in plan.steps if s.id == step_id), None)
            if not step or not step.dependencies:
                depth = 0
            else:
                depth = 1 + max(get_depth(dep) for dep in step.dependencies)
            
            depths[step_id] = depth
            return depth
        
        for step in plan.steps:
            depth = get_depth(step.id)
            parallel_groups[depth].append(step.id)
        
        max_parallel = max(len(group) for group in parallel_groups.values()) if parallel_groups else 0
        result.metadata["max_parallel_steps"] = max_parallel
        
        if max_parallel > self.max_parallel:
            result.add_error(f"Max parallel steps {max_parallel} exceeds limit of {self.max_parallel}")
        elif max_parallel > self.max_parallel * 0.8:
            result.add_warning(f"Max parallel steps {max_parallel} approaching limit of {self.max_parallel}")
        
        # Check for expensive operations
        expensive_count = 0
        for step in plan.steps:
            if step.kind in [NodeKind.LLM, NodeKind.RAG]:
                expensive_count += 1
        
        if expensive_count > 50:
            result.add_warning(f"Plan has {expensive_count} expensive operations (LLM/RAG)")
    
    def _check_timeout_settings(self, plan: Plan, result: ValidationResult):
        """Check timeout configurations"""
        total_timeout = 0
        missing_timeouts = []
        
        for step in plan.steps:
            if step.timeout:
                total_timeout += step.timeout
            else:
                if step.kind in [NodeKind.LLM, NodeKind.RAG, NodeKind.AGENT]:
                    missing_timeouts.append(step.id)
        
        if missing_timeouts:
            result.add_warning(f"Steps without timeout: {missing_timeouts[:5]}{'...' if len(missing_timeouts) > 5 else ''}")
        
        if plan.global_timeout and total_timeout > plan.global_timeout:
            result.add_warning(f"Sum of step timeouts ({total_timeout}s) exceeds global timeout ({plan.global_timeout}s)")
        
        if total_timeout > self.max_plan_duration:
            result.add_error(f"Total timeout {total_timeout}s exceeds max duration {self.max_plan_duration}s")
    
    def _check_executor_types(self, plan: Plan, result: ValidationResult):
        """Check if all executor types are allowed"""
        if not self.allowed_executors:
            return
        
        for step in plan.steps:
            if step.kind.value not in self.allowed_executors:
                result.add_error(f"Step '{step.id}' uses disallowed executor type '{step.kind.value}'")
    
    def _check_required_params(self, plan: Plan, result: ValidationResult):
        """Check for required parameters based on step type"""
        for step in plan.steps:
            if step.kind == NodeKind.TOOL and "tool" not in step.params:
                result.add_error(f"Tool step '{step.id}' missing required 'tool' parameter")
            
            if step.kind == NodeKind.LLM:
                if not any(k in step.params for k in ["prompt", "template", "prompt_spec"]):
                    result.add_error(f"LLM step '{step.id}' missing prompt/template parameter")
            
            if step.kind == NodeKind.RAG:
                if not any(k in step.params for k in ["query", "queries"]):
                    result.add_error(f"RAG step '{step.id}' missing query parameter")
            
            if step.kind == NodeKind.AGENT and "agent" not in step.params:
                result.add_error(f"Agent step '{step.id}' missing required 'agent' parameter")


class SafetyGuard:
    """Runtime safety checks during execution"""
    
    def __init__(
        self,
        max_memory_mb: float = 1024,
        max_context_size: int = 1_000_000,  # chars
        max_retry_total: int = 100,
    ):
        self.max_memory_mb = max_memory_mb
        self.max_context_size = max_context_size
        self.max_retry_total = max_retry_total
        self.retry_count = 0
    
    def check_memory(self) -> bool:
        """Check if memory usage is within limits"""
        try:
            import psutil
            process = psutil.Process()
            memory_mb = process.memory_info().rss / 1024 / 1024
            if memory_mb > self.max_memory_mb:
                logger.error(f"Memory usage {memory_mb:.2f}MB exceeds limit {self.max_memory_mb}MB")
                return False
        except ImportError:
            pass  # psutil not available
        return True
    
    def check_context_size(self, context: Dict[str, Any]) -> bool:
        """Check if context size is within limits"""
        import json
        context_str = json.dumps(context, default=str)
        if len(context_str) > self.max_context_size:
            logger.error(f"Context size {len(context_str)} exceeds limit {self.max_context_size}")
            return False
        return True
    
    def record_retry(self) -> bool:
        """Record a retry and check if within limits"""
        self.retry_count += 1
        if self.retry_count > self.max_retry_total:
            logger.error(f"Total retries {self.retry_count} exceeds limit {self.max_retry_total}")
            return False
        return True
    
    def reset(self):
        """Reset safety guard state"""
        self.retry_count = 0