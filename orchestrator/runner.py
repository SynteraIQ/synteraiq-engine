"""
PlanRunner - Async execution engine for orchestration plans

This module implements the core execution engine that runs orchestration plans
with support for parallel execution, retries, timeouts, and hooks.
"""

import asyncio
import logging
import time
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Set, Tuple, Union
from dataclasses import dataclass, field
import json
import traceback

from .plan import (
    Plan,
    Step,
    ExecutionResult,
    ExecutionStatus,
    ExecutionMode,
    NodeKind,
    PlanValidationError,
)

# Type aliases
ExecutionHook = Callable[[Step, Dict[str, Any]], None]
AsyncExecutionHook = Callable[[Step, Dict[str, Any]], asyncio.Future]
ProgressCallback = Callable[[str, ExecutionResult], None]

logger = logging.getLogger(__name__)


@dataclass
class RunnerConfig:
    """Configuration for PlanRunner"""
    
    max_parallel: int = 10
    global_timeout: float = 3600.0  # 1 hour default
    enable_caching: bool = True
    enable_metrics: bool = True
    log_level: str = "INFO"
    retry_on_timeout: bool = True
    fail_fast: bool = False  # Stop on first failure
    dry_run: bool = False  # Simulate execution without running
    

@dataclass
class ExecutionContext:
    """Context passed between steps during execution"""
    
    plan_id: str
    run_id: str
    variables: Dict[str, Any] = field(default_factory=dict)
    results: Dict[str, ExecutionResult] = field(default_factory=dict)
    cache: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
    start_time: float = field(default_factory=time.time)
    
    def get_step_output(self, step_id: str) -> Optional[Any]:
        """Get output from a previous step"""
        result = self.results.get(step_id)
        return result.output if result and result.is_success() else None
    
    def set_variable(self, key: str, value: Any):
        """Set a context variable"""
        self.variables[key] = value
    
    def get_variable(self, key: str, default: Any = None) -> Any:
        """Get a context variable"""
        return self.variables.get(key, default)
    
    def evaluate_condition(self, condition: str) -> bool:
        """Evaluate a condition expression"""
        if not condition:
            return True
        
        try:
            # Create safe evaluation context
            eval_context = {
                "variables": self.variables,
                "results": {k: v.output for k, v in self.results.items()},
                "success": lambda step_id: self.results.get(step_id, ExecutionResult(
                    step_id=step_id, status=ExecutionStatus.PENDING
                )).is_success(),
            }
            
            # Safe evaluation with restricted builtins
            return eval(condition, {"__builtins__": {}}, eval_context)
        except Exception as e:
            logger.warning(f"Failed to evaluate condition '{condition}': {e}")
            return False


class StepExecutor:
    """Manages execution of individual steps"""
    
    def __init__(self, executor_registry: Optional[Dict[str, Any]] = None):
        self.executor_registry = executor_registry or {}
        self._execution_times: Dict[str, List[float]] = defaultdict(list)
    
    async def execute_step(
        self,
        step: Step,
        context: ExecutionContext,
        hooks: Optional[Dict[str, List[ExecutionHook]]] = None,
    ) -> ExecutionResult:
        """Execute a single step with retry logic"""
        
        result = ExecutionResult(
            step_id=step.id,
            status=ExecutionStatus.PENDING,
            started_at=datetime.utcnow(),
        )
        
        # Check condition
        if step.condition and not context.evaluate_condition(step.condition):
            result.status = ExecutionStatus.SKIPPED
            result.completed_at = datetime.utcnow()
            logger.info(f"Step {step.id} skipped due to condition: {step.condition}")
            return result
        
        # Execute pre-hooks
        if hooks and "before_step" in hooks:
            for hook in hooks["before_step"]:
                try:
                    if asyncio.iscoroutinefunction(hook):
                        await hook(step, context.variables)
                    else:
                        hook(step, context.variables)
                except Exception as e:
                    logger.error(f"Pre-hook failed for step {step.id}: {e}")
        
        # Get retry policy
        retry_policy = step.retry_policy
        max_attempts = retry_policy.max_attempts if retry_policy else 1
        
        last_error = None
        for attempt in range(1, max_attempts + 1):
            try:
                result.attempts = attempt
                result.status = ExecutionStatus.RUNNING
                
                # Execute with timeout
                if step.timeout:
                    output = await asyncio.wait_for(
                        self._execute_node(step, context),
                        timeout=step.timeout
                    )
                else:
                    output = await self._execute_node(step, context)
                
                result.output = output
                result.status = ExecutionStatus.SUCCESS
                result.completed_at = datetime.utcnow()
                
                # Record execution time
                self._execution_times[step.id].append(
                    (result.completed_at - result.started_at).total_seconds()
                )
                
                break  # Success, exit retry loop
                
            except asyncio.TimeoutError:
                last_error = f"Step timed out after {step.timeout} seconds"
                logger.warning(f"Step {step.id} timeout on attempt {attempt}")
                
            except Exception as e:
                last_error = str(e)
                logger.error(f"Step {step.id} failed on attempt {attempt}: {e}")
                logger.debug(traceback.format_exc())
            
            # Handle retry
            if attempt < max_attempts:
                if retry_policy:
                    delay = retry_policy.calculate_delay(attempt)
                    logger.info(f"Retrying step {step.id} in {delay:.2f} seconds")
                    await asyncio.sleep(delay)
                result.status = ExecutionStatus.RETRY
            else:
                result.status = ExecutionStatus.FAILED
                result.error = last_error
                result.completed_at = datetime.utcnow()
        
        # Execute post-hooks
        if hooks and "after_step" in hooks:
            for hook in hooks["after_step"]:
                try:
                    if asyncio.iscoroutinefunction(hook):
                        await hook(step, context.variables)
                    else:
                        hook(step, context.variables)
                except Exception as e:
                    logger.error(f"Post-hook failed for step {step.id}: {e}")
        
        return result
    
    async def _execute_node(self, step: Step, context: ExecutionContext) -> Any:
        """Execute node based on its kind"""
        
        # Get executor for node kind
        executor = self.executor_registry.get(step.kind)
        if not executor:
            raise ValueError(f"No executor registered for kind: {step.kind}")
        
        # Convert ExecutionContext to dict for executor
        context_dict = {
            "plan_id": context.plan_id,
            "run_id": context.run_id,
            "correlation_id": context.run_id,  # Add correlation_id
            "variables": context.variables,
            "step_outputs": {k: v.output for k, v in context.results.items()},
            "metadata": context.metadata,
            "start_time": context.start_time,
        }
        
        # Execute with new interface: executor.execute(step, context)
        if asyncio.iscoroutinefunction(executor.execute):
            return await executor.execute(step, context_dict)
        else:
            return executor.execute(step, context_dict)
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get execution metrics"""
        metrics = {}
        for step_id, times in self._execution_times.items():
            if times:
                metrics[step_id] = {
                    "count": len(times),
                    "avg": sum(times) / len(times),
                    "min": min(times),
                    "max": max(times),
                }
        return metrics


class PlanRunner:
    """Main orchestration runner that executes plans"""
    
    def __init__(
        self,
        config: Optional[RunnerConfig] = None,
        executor_registry: Optional[Dict[str, Any]] = None,
    ):
        self.config = config or RunnerConfig()
        self.step_executor = StepExecutor(executor_registry or {})
        self._hooks: Dict[str, List[ExecutionHook]] = defaultdict(list)
        self._progress_callbacks: List[ProgressCallback] = []
        self._result_cache: Dict[str, Dict[str, ExecutionResult]] = {}
        
        # Configure logging
        logging.basicConfig(level=getattr(logging, self.config.log_level))
        self.logger = logger
    
    def register_hook(self, event: str, hook: ExecutionHook):
        """Register an execution hook"""
        valid_events = {"before_step", "after_step", "before_plan", "after_plan"}
        if event not in valid_events:
            raise ValueError(f"Invalid event: {event}. Must be one of {valid_events}")
        self._hooks[event].append(hook)
    
    def register_progress_callback(self, callback: ProgressCallback):
        """Register a progress callback"""
        self._progress_callbacks.append(callback)
    
    async def run(
        self,
        plan: Plan,
        initial_context: Optional[Dict[str, Any]] = None,
        run_id: Optional[str] = None,
    ) -> ExecutionContext:
        """
        Execute a plan asynchronously
        
        Args:
            plan: The plan to execute
            initial_context: Initial variables for the context
            run_id: Optional run ID for tracking
            
        Returns:
            ExecutionContext with results
        """
        
        # Create execution context
        context = ExecutionContext(
            plan_id=plan.id,
            run_id=run_id or f"run_{int(time.time())}",
            variables=initial_context or {},
            metadata={"plan_name": plan.name},
        )
        
        self.logger.info(f"Starting plan execution: {plan.name} (run_id: {context.run_id})")
        
        # Execute before_plan hooks
        for hook in self._hooks.get("before_plan", []):
            try:
                if asyncio.iscoroutinefunction(hook):
                    await hook(plan, context.variables)
                else:
                    hook(plan, context.variables)
            except Exception as e:
                self.logger.error(f"Before-plan hook failed: {e}")
        
        try:
            # Set global timeout if configured
            if plan.global_timeout or self.config.global_timeout:
                timeout = plan.global_timeout or self.config.global_timeout
                await asyncio.wait_for(
                    self._execute_plan(plan, context),
                    timeout=timeout
                )
            else:
                await self._execute_plan(plan, context)
                
        except asyncio.TimeoutError:
            self.logger.error(f"Plan execution timed out after {timeout} seconds")
            # Mark remaining steps as cancelled
            for step in plan.steps:
                if step.id not in context.results:
                    context.results[step.id] = ExecutionResult(
                        step_id=step.id,
                        status=ExecutionStatus.CANCELLED,
                        error="Plan timeout",
                    )
        except Exception as e:
            self.logger.error(f"Plan execution failed: {e}")
            raise
        finally:
            # Execute after_plan hooks
            for hook in self._hooks.get("after_plan", []):
                try:
                    if asyncio.iscoroutinefunction(hook):
                        await hook(plan, context.variables)
                    else:
                        hook(plan, context.variables)
                except Exception as e:
                    self.logger.error(f"After-plan hook failed: {e}")
        
        # Cache results if enabled
        if self.config.enable_caching:
            self._result_cache[context.run_id] = context.results
        
        self.logger.info(f"Plan execution completed: {plan.name}")
        return context
    
    async def _execute_plan(self, plan: Plan, context: ExecutionContext):
        """Execute the plan based on its execution mode"""
        
        if self.config.dry_run:
            self.logger.info("Dry run mode - simulating execution")
            for step in plan.steps:
                context.results[step.id] = ExecutionResult(
                    step_id=step.id,
                    status=ExecutionStatus.SUCCESS,
                    output={"dry_run": True},
                )
            return
        
        if plan.execution_mode == ExecutionMode.SEQUENTIAL:
            await self._execute_sequential(plan, context)
        elif plan.execution_mode == ExecutionMode.PARALLEL:
            await self._execute_parallel_all(plan, context)
        else:  # ADAPTIVE
            await self._execute_adaptive(plan, context)
    
    async def _execute_sequential(self, plan: Plan, context: ExecutionContext):
        """Execute all steps sequentially"""
        for step in plan.steps:
            if self._should_stop(context):
                break
            
            # Check dependencies
            if not self._dependencies_met(step, context):
                context.results[step.id] = ExecutionResult(
                    step_id=step.id,
                    status=ExecutionStatus.SKIPPED,
                    error="Dependencies not met",
                )
                continue
            
            # Execute step
            result = await self.step_executor.execute_step(step, context, self._hooks)
            context.results[step.id] = result
            
            # Notify progress
            self._notify_progress(step.id, result)
            
            # Handle failure
            if not result.is_success() and step.on_failure == "fail":
                if self.config.fail_fast:
                    break
    
    async def _execute_parallel_all(self, plan: Plan, context: ExecutionContext):
        """Execute all independent steps in parallel"""
        execution_order = plan.get_execution_order()
        
        for batch in execution_order:
            if self._should_stop(context):
                break
            
            # Execute batch in parallel
            tasks = []
            for step in batch:
                if self._dependencies_met(step, context):
                    task = asyncio.create_task(
                        self.step_executor.execute_step(step, context, self._hooks)
                    )
                    tasks.append((step, task))
            
            # Wait for batch to complete
            for step, task in tasks:
                result = await task
                context.results[step.id] = result
                self._notify_progress(step.id, result)
                
                # Handle failure
                if not result.is_success() and step.on_failure == "fail":
                    if self.config.fail_fast:
                        # Cancel remaining tasks
                        for _, t in tasks:
                            if not t.done():
                                t.cancel()
                        break
    
    async def _execute_adaptive(self, plan: Plan, context: ExecutionContext):
        """Execute with adaptive parallelization based on dependencies"""
        completed = set()
        running = {}
        pending = {step.id: step for step in plan.steps}
        
        while pending or running:
            if self._should_stop(context):
                break
            
            # Start new tasks up to max_parallel limit
            ready_steps = [
                step for step_id, step in pending.items()
                if step.can_execute(completed)
            ]
            
            for step in ready_steps[:self.config.max_parallel - len(running)]:
                task = asyncio.create_task(
                    self.step_executor.execute_step(step, context, self._hooks)
                )
                running[step.id] = (step, task)
                del pending[step.id]
                self.logger.debug(f"Started step: {step.id}")
            
            # Wait for at least one task to complete
            if running:
                done, _ = await asyncio.wait(
                    [task for _, task in running.values()],
                    return_when=asyncio.FIRST_COMPLETED
                )
                
                # Process completed tasks
                for task in done:
                    # Find corresponding step
                    for step_id, (step, t) in list(running.items()):
                        if t == task:
                            result = await task
                            context.results[step_id] = result
                            completed.add(step_id)
                            del running[step_id]
                            
                            self._notify_progress(step_id, result)
                            self.logger.debug(f"Completed step: {step_id}")
                            
                            # Handle failure
                            if not result.is_success() and step.on_failure == "fail":
                                if self.config.fail_fast:
                                    # Cancel all running tasks
                                    for _, (_, t) in running.items():
                                        t.cancel()
                                    return
            
            # Small delay to prevent busy waiting
            if not ready_steps and running:
                await asyncio.sleep(0.1)
    
    def _dependencies_met(self, step: Step, context: ExecutionContext) -> bool:
        """Check if all dependencies are successfully completed"""
        for dep_id in step.dependencies:
            result = context.results.get(dep_id)
            if not result or not result.is_success():
                return False
        return True
    
    def _should_stop(self, context: ExecutionContext) -> bool:
        """Check if execution should stop"""
        if not self.config.fail_fast:
            return False
        
        # Check for any critical failures
        for result in context.results.values():
            if result.status == ExecutionStatus.FAILED:
                return True
        
        return False
    
    def _notify_progress(self, step_id: str, result: ExecutionResult):
        """Notify progress callbacks"""
        for callback in self._progress_callbacks:
            try:
                callback(step_id, result)
            except Exception as e:
                self.logger.error(f"Progress callback failed: {e}")
    
    def get_cached_results(self, run_id: str) -> Optional[Dict[str, ExecutionResult]]:
        """Get cached results for a run"""
        return self._result_cache.get(run_id)
    
    def clear_cache(self):
        """Clear result cache"""
        self._result_cache.clear()
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get execution metrics"""
        return {
            "executor_metrics": self.step_executor.get_metrics(),
            "cache_size": len(self._result_cache),
            "hooks_registered": {k: len(v) for k, v in self._hooks.items()},
        }


# Example usage
if __name__ == "__main__":
    async def main():
        # Create a sample plan
        from .plan import Plan, Step, NodeKind, RetryPolicy
        
        plan = Plan(
            name="Sample Pipeline",
            steps=[
                Step(
                    id="step1",
                    name="Initialize",
                    kind=NodeKind.TOOL,
                    params={"action": "init"},
                ),
                Step(
                    id="step2",
                    name="Process",
                    kind=NodeKind.AGENT,
                    params={"agent": "processor"},
                    dependencies=["step1"],
                    retry_policy=RetryPolicy(max_attempts=2),
                ),
                Step(
                    id="step3",
                    name="Finalize",
                    kind=NodeKind.TOOL,
                    params={"action": "finalize"},
                    dependencies=["step2"],
                ),
            ],
        )
        
        # Create runner
        runner = PlanRunner(
            config=RunnerConfig(max_parallel=2),
        )
        
        # Register hooks
        def progress_callback(step_id: str, result: ExecutionResult):
            print(f"Step {step_id}: {result.status.value}")
        
        runner.register_progress_callback(progress_callback)
        
        # Run plan
        context = await runner.run(plan, initial_context={"user": "test"})
        
        # Print results
        print("\nExecution Results:")
        for step_id, result in context.results.items():
            print(f"  {step_id}: {result.status.value}")
    
    # Run example
    asyncio.run(main())