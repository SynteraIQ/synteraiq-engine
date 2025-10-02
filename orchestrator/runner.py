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
from typing import Any, Callable, Dict, List, Optional, Set, Tuple, Union, Protocol, runtime_checkable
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
    OnFailure,
    PlanValidationError,
)
from .observability import get_metrics_collector, StepMetrics, _safe_size

# Hook Protocols using runtime_checkable for proper type checking

@runtime_checkable
class StepHook(Protocol):
    """Hook that receives a Step during execution"""
    def __call__(self, step: Step, ctx: Dict[str, Any]) -> None: ...

@runtime_checkable
class PlanHook(Protocol):
    """Hook that receives a Plan during execution"""
    def __call__(self, plan: Plan, ctx: Dict[str, Any]) -> None: ...

@runtime_checkable
class AsyncStepHook(Protocol):
    """Async hook that receives a Step during execution"""
    async def __call__(self, step: Step, ctx: Dict[str, Any]) -> None: ...

@runtime_checkable
class AsyncPlanHook(Protocol):
    """Async hook that receives a Plan during execution"""
    async def __call__(self, plan: Plan, ctx: Dict[str, Any]) -> None: ...

# Union types for flexibility
ExecutionHook = Union[StepHook, PlanHook]
AsyncExecutionHook = Union[AsyncStepHook, AsyncPlanHook]

# Legacy type aliases for backward compatibility
StepExecutionHook = Union[StepHook, AsyncStepHook]
PlanExecutionHook = Union[PlanHook, AsyncPlanHook]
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
        hooks: Optional[Dict[str, List[StepExecutionHook]]] = None,
    ) -> ExecutionResult:
        """Execute a single step with retry logic"""
        
        # Initialize metrics
        mc = get_metrics_collector()
        step_metrics = StepMetrics(
            step_id=step.id,
            step_name=step.name,
            executor_type=step.kind.value,
            start_time=time.time(),
            input_size=_safe_size(step.params)
        )

        result = ExecutionResult(
            step_id=step.id,
            status=ExecutionStatus.PENDING,
            started_at=datetime.utcnow(),
        )

        # Check condition
        if step.condition and not context.evaluate_condition(step.condition):
            result.status = ExecutionStatus.SKIPPED
            result.completed_at = datetime.utcnow()
            # Record skip metrics
            step_metrics.status = "skipped"
            step_metrics.end_time = time.time()
            step_metrics.duration_ms = (step_metrics.end_time - step_metrics.start_time) * 1000
            mc.record_step(context.run_id, step_metrics)
            logger.info("step.skipped", extra={
                "run_id": context.run_id,
                "plan_id": context.plan_id,
                "step_id": step.id,
                "condition": step.condition
            })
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
                    logger.error("hook.error", extra={
                        "hook_type": "before_step",
                        "step_id": step.id,
                        "error": str(e),
                        "run_id": context.run_id
                    })

        # Log step start
        logger.info("step.start", extra={
            "run_id": context.run_id,
            "plan_id": context.plan_id,
            "step_id": step.id,
            "kind": step.kind.value
        })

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
                
                # Fill metrics
                step_metrics.retry_count = attempt - 1
                step_metrics.status = "success"
                step_metrics.end_time = time.time()
                step_metrics.duration_ms = (step_metrics.end_time - step_metrics.start_time) * 1000
                step_metrics.output_size = _safe_size(output)
                # Lightweight cache detection
                try:
                    if isinstance(output, dict) and (output.get("cached") or output.get("metadata", {}).get("cached")):
                        step_metrics.cache_hit = True
                except Exception:
                    pass
                mc.record_step(context.run_id, step_metrics)

                # Record execution time
                self._execution_times[step.id].append(
                    (result.completed_at - result.started_at).total_seconds()
                )

                break  # Success, exit retry loop

            except asyncio.TimeoutError:
                last_error = f"Step timed out after {step.timeout} seconds"
                logger.warning("step.timeout", extra={
                    "run_id": context.run_id,
                    "step_id": step.id,
                    "attempt": attempt,
                    "timeout": step.timeout
                })

            except Exception as e:
                last_error = str(e)
                logger.error("step.error", extra={
                    "run_id": context.run_id,
                    "step_id": step.id,
                    "attempt": attempt,
                    "error": str(e)
                })
                logger.debug(traceback.format_exc())

            # Handle retry
            if attempt < max_attempts:
                if retry_policy:
                    delay = retry_policy.calculate_delay(attempt)
                    logger.info("step.retry", extra={
                        "run_id": context.run_id,
                        "step_id": step.id,
                        "attempt": attempt,
                        "delay": delay
                    })
                    await asyncio.sleep(delay)
                result.status = ExecutionStatus.RETRY
            else:
                result.status = ExecutionStatus.FAILED
                result.error = last_error
                result.completed_at = datetime.utcnow()
                
                # Finalize failure metrics
                step_metrics.retry_count = max(0, (result.attempts or 1) - 1)
                step_metrics.status = "failed"
                step_metrics.end_time = time.time()
                step_metrics.duration_ms = (step_metrics.end_time - step_metrics.start_time) * 1000
                step_metrics.error = last_error
                mc.record_step(context.run_id, step_metrics)

        # Execute post-hooks
        if hooks and "after_step" in hooks:
            for hook in hooks["after_step"]:
                try:
                    if asyncio.iscoroutinefunction(hook):
                        await hook(step, context.variables)
                    else:
                        hook(step, context.variables)
                except Exception as e:
                    logger.error("hook.error", extra={
                        "hook_type": "after_step",
                        "step_id": step.id,
                        "error": str(e),
                        "run_id": context.run_id
                    })

        # Log step completion
        if result.is_success():
            logger.info("step.done", extra={
                "run_id": context.run_id,
                "plan_id": context.plan_id,
                "step_id": step.id,
                "status": result.status.value,
                "attempts": result.attempts
            })
        else:
            logger.info("step.fail", extra={
                "run_id": context.run_id,
                "plan_id": context.plan_id,
                "step_id": step.id,
                "status": result.status.value,
                "error": result.error,
                "attempts": result.attempts
            })

        return result

    async def _execute_node(self, step: Step, context: ExecutionContext) -> Any:
        """Execute node based on its kind"""

        # Get executor for node kind
        executor = self.executor_registry.get(step.kind)
        if not executor:
            raise ValueError(f"No executor registered for kind: {step.kind}")


        # Enrich input with execution metadata (non-invasive for executors)
        input_data = {
            **(step.params or {}),
            "__step_id": step.id,
            "__step_name": step.name,
            "__node_kind": step.kind.value,
            "__run_id": context.run_id,
            "__plan_id": context.plan_id,
        }

        # Executors expect: execute(input_data: Dict[str, Any], context: Any)
        if asyncio.iscoroutinefunction(executor.execute):
            return await executor.execute(input_data, context)
        return executor.execute(input_data, context)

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
        # Properly typed hook storage
        self._step_hooks: Dict[str, List[StepExecutionHook]] = defaultdict(list)
        self._plan_hooks: Dict[str, List[PlanExecutionHook]] = defaultdict(list)
        self._progress_callbacks: List[ProgressCallback] = []
        self._result_cache: Dict[str, Dict[str, ExecutionResult]] = {}
        self._step_cache: Dict[str, Any] = {}  # signature -> output for step caching

        # Configure structured logging
        self._log = logging.getLogger("orchestrator.runner")
        self._log.setLevel(getattr(logging, self.config.log_level))
        logging.basicConfig(level=getattr(logging, self.config.log_level))
        # Keep legacy logger for compatibility
        self.logger = self._log

    def register_hook(self, event: str, hook: Union[StepExecutionHook, PlanExecutionHook]):
        """Register an execution hook with proper type checking"""
        step_events = {"before_step", "after_step"}
        plan_events = {"before_plan", "after_plan"}
        valid_events = step_events | plan_events
        
        if event not in valid_events:
            raise ValueError(f"Invalid event: {event}. Must be one of {valid_events}")
        
        # Type check and store in appropriate collection
        if event in step_events:
            # Verify hook signature matches StepHook or AsyncStepHook
            if not isinstance(hook, (StepHook, AsyncStepHook)):
                # If not using Protocol, at least check it's callable
                if not callable(hook):
                    raise TypeError(f"Step hook must be callable")
            self._step_hooks[event].append(hook)
        else:  # plan_events
            # Verify hook signature matches PlanHook or AsyncPlanHook
            if not isinstance(hook, (PlanHook, AsyncPlanHook)):
                # If not using Protocol, at least check it's callable
                if not callable(hook):
                    raise TypeError(f"Plan hook must be callable")
            self._plan_hooks[event].append(hook)

    def register_progress_callback(self, callback: ProgressCallback):
        """Register a progress callback"""
        self._progress_callbacks.append(callback)
    
    def _step_cache_key(self, plan: Plan, step: Step, context: ExecutionContext) -> str:
        """Generate cache key for a step based on its inputs and dependencies"""
        # Include dependencies' successful outputs to make cache content-aware
        import hashlib, json
        deps = {d: context.get_step_output(d) for d in (step.dependencies or [])}
        payload = {
            "plan": plan.id,
            "step": step.id,
            "kind": step.kind.value,
            "params": step.params,
            "deps": deps,
        }
        return hashlib.blake2b(
            json.dumps(payload, sort_keys=True, default=str).encode(), 
            digest_size=16
        ).hexdigest()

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
        
        # Start plan metrics
        mc = get_metrics_collector()
        mc.start_plan(
            plan.id, 
            plan.name, 
            context.run_id, 
            metadata={
                "execution_mode": plan.execution_mode.value,
                "requested_max_parallel": self.config.max_parallel
            }
        )

        self._log.info("plan.start", extra={
            "run_id": context.run_id, 
            "plan_id": plan.id, 
            "plan_name": plan.name
        })

        # Execute before_plan hooks
        for hook in self._plan_hooks.get("before_plan", []):
            try:
                if asyncio.iscoroutinefunction(hook):
                    await hook(plan, context.variables)
                else:
                    hook(plan, context.variables)
            except Exception as e:
                self._log.error("hook.error", extra={
                    "hook_type": "before_plan",
                    "error": str(e),
                    "run_id": context.run_id
                })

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
            self._log.error("plan.timeout", extra={
                "run_id": context.run_id,
                "plan_id": plan.id,
                "timeout_seconds": timeout
            })
            # Mark remaining steps as cancelled
            for step in plan.steps:
                if step.id not in context.results:
                    context.results[step.id] = ExecutionResult(
                        step_id=step.id,
                        status=ExecutionStatus.CANCELLED,
                        error="Plan timeout",
                    )
        except Exception as e:
            self._log.error("plan.fail", extra={
                "run_id": context.run_id,
                "plan_id": plan.id,
                "error": str(e)
            })
            raise
        finally:
            # Complete plan metrics
            if any(r.status in [ExecutionStatus.FAILED, ExecutionStatus.CANCELLED] for r in context.results.values()):
                mc.complete_plan(context.run_id, status="failed")
            else:
                mc.complete_plan(context.run_id, status="completed")
            
            # Execute after_plan hooks
            for hook in self._plan_hooks.get("after_plan", []):
                try:
                    if asyncio.iscoroutinefunction(hook):
                        await hook(plan, context.variables)
                    else:
                        hook(plan, context.variables)
                except Exception as e:
                    self._log.error("hook.error", extra={
                        "hook_type": "after_plan",
                        "error": str(e),
                        "run_id": context.run_id
                    })

        # Cache results if enabled
        if self.config.enable_caching:
            self._result_cache[context.run_id] = context.results

        self._log.info("plan.done", extra={
            "run_id": context.run_id,
            "plan_id": plan.id,
            "plan_name": plan.name,
            "total_steps": len(context.results)
        })
        return context

    async def _execute_plan(self, plan: Plan, context: ExecutionContext):
        """Execute the plan based on its execution mode"""

        if self.config.dry_run:
            self._log.info("plan.dry_run", extra={
                "run_id": context.run_id,
                "plan_id": plan.id
            })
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

            # Check cache BEFORE calling execute_step
            cache_key = None
            if self.config.enable_caching:
                cache_key = self._step_cache_key(plan, step, context)
                if cache_key in self._step_cache:
                    cached = ExecutionResult(
                        step_id=step.id,
                        status=ExecutionStatus.SUCCESS,
                        output=self._step_cache[cache_key],
                        started_at=datetime.utcnow(),
                        completed_at=datetime.utcnow(),
                        metadata={"cached": True},
                    )
                    context.results[step.id] = cached
                    self._notify_progress(step.id, cached)
                    self._log.debug("cache.hit", extra={
                        "run_id": context.run_id,
                        "step_id": step.id,
                        "cache_key": cache_key[:8]  # First 8 chars for brevity
                    })
                    continue

            # Execute step
            result = await self.step_executor.execute_step(step, context, self._step_hooks)
            context.results[step.id] = result

            # Notify progress
            self._notify_progress(step.id, result)

            # Store in cache AFTER successful execution
            if self.config.enable_caching and cache_key and result.is_success():
                self._step_cache[cache_key] = result.output
                self._log.debug("cache.store", extra={
                    "run_id": context.run_id,
                    "step_id": step.id,
                    "cache_key": cache_key[:8]
                })

            # Handle failure
            if not result.is_success() and step.on_failure == OnFailure.FAIL:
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
                    # Check cache first
                    cache_key = None
                    if self.config.enable_caching:
                        cache_key = self._step_cache_key(plan, step, context)
                        if cache_key in self._step_cache:
                            cached = ExecutionResult(
                                step_id=step.id,
                                status=ExecutionStatus.SUCCESS,
                                output=self._step_cache[cache_key],
                                started_at=datetime.utcnow(),
                                completed_at=datetime.utcnow(),
                                metadata={"cached": True},
                            )
                            context.results[step.id] = cached
                            self._notify_progress(step.id, cached)
                            self._log.debug("cache.hit", extra={
                        "run_id": context.run_id,
                        "step_id": step.id,
                        "cache_key": cache_key[:8]  # First 8 chars for brevity
                    })
                            continue
                    
                    # Create task with cache key stored
                    task = asyncio.create_task(
                        self.step_executor.execute_step(step, context, self._step_hooks)
                    )
                    tasks.append((step, task, cache_key))

            # Wait for batch to complete
            for step, task, cache_key in tasks:
                result = await task
                context.results[step.id] = result
                self._notify_progress(step.id, result)

                # Store in cache on success
                if self.config.enable_caching and cache_key and result.is_success():
                    self._step_cache[cache_key] = result.output
                    self._log.debug("cache.store", extra={
                    "run_id": context.run_id,
                    "step_id": step.id,
                    "cache_key": cache_key[:8]
                })

                # Handle failure
                if not result.is_success() and step.on_failure == OnFailure.FAIL:
                    if self.config.fail_fast:
                        # Cancel remaining tasks
                        for s, t, _ in tasks:
                            if not t.done():
                                t.cancel()
                        # Mark anything not started yet as cancelled
                        for pending_step in batch:
                            if pending_step.id not in context.results:
                                context.results[pending_step.id] = ExecutionResult(
                                    step_id=pending_step.id,
                                    status=ExecutionStatus.CANCELLED,
                                    error="Cancelled due to fail_fast",
                                )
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
                # Check cache first
                cache_key = None
                if self.config.enable_caching:
                    cache_key = self._step_cache_key(plan, step, context)
                    if cache_key in self._step_cache:
                        cached = ExecutionResult(
                            step_id=step.id,
                            status=ExecutionStatus.SUCCESS,
                            output=self._step_cache[cache_key],
                            started_at=datetime.utcnow(),
                            completed_at=datetime.utcnow(),
                            metadata={"cached": True},
                        )
                        context.results[step.id] = cached
                        completed.add(step.id)
                        del pending[step.id]
                        self._notify_progress(step.id, cached)
                        self._log.debug("cache.hit", extra={
                        "run_id": context.run_id,
                        "step_id": step.id,
                        "cache_key": cache_key[:8]  # First 8 chars for brevity
                    })
                        continue
                
                task = asyncio.create_task(
                    self.step_executor.execute_step(step, context, self._step_hooks)
                )
                running[step.id] = (step, task, cache_key)
                del pending[step.id]
                self._log.debug("step.queued", extra={
                    "run_id": context.run_id,
                    "step_id": step.id,
                    "running_count": len(running)
                })

            # Wait for at least one task to complete
            if running:
                done, _ = await asyncio.wait(
                    [task for _, (_, task, _) in running.items()],
                    return_when=asyncio.FIRST_COMPLETED
                )

                # Process completed tasks
                for task in done:
                    # Find corresponding step
                    for step_id, (step, t, cache_key) in list(running.items()):
                        if t == task:
                            result = await task
                            context.results[step_id] = result
                            completed.add(step_id)
                            del running[step_id]

                            self._notify_progress(step_id, result)
                            self._log.debug("step.completed", extra={
                                "run_id": context.run_id,
                                "step_id": step_id,
                                "status": result.status.value
                            })

                            # Store in cache on success
                            if self.config.enable_caching and cache_key and result.is_success():
                                self._step_cache[cache_key] = result.output
                                self.logger.debug(f"Step {step_id} result cached")

                            # Handle failure
                            if not result.is_success() and step.on_failure == OnFailure.FAIL:
                                if self.config.fail_fast:
                                    # Cancel all running tasks
                                    for _, (_, t, _) in running.items():
                                        t.cancel()
                                    # Mark remaining pending as cancelled
                                    for pending_id, pending_step in pending.items():
                                        context.results[pending_id] = ExecutionResult(
                                            step_id=pending_id,
                                            status=ExecutionStatus.CANCELLED,
                                            error="Cancelled due to fail_fast",
                                        )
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
                self._log.error("callback.error", extra={
                    "callback_type": "progress",
                    "step_id": step_id,
                    "error": str(e)
                })

    def get_cached_results(self, run_id: str) -> Optional[Dict[str, ExecutionResult]]:
        """Get cached results for a run"""
        return self._result_cache.get(run_id)

    def clear_cache(self):
        """Clear all caches (results and steps)"""
        self._result_cache.clear()
        self._step_cache.clear()
        self._log.info("cache.cleared", extra={
            "result_cache_size": len(self._result_cache),
            "step_cache_size": len(self._step_cache)
        })
    
    def clear_step_cache(self):
        """Clear only the step cache"""
        self._step_cache.clear()
        self._log.info("step_cache.cleared", extra={
            "cache_size": len(self._step_cache)
        })

    def get_metrics(self) -> Dict[str, Any]:
        """Get execution metrics"""
        return {
            "executor_metrics": self.step_executor.get_metrics(),
            "result_cache_size": len(self._result_cache),
            "step_cache_size": len(self._step_cache),
            "step_hooks_registered": {k: len(v) for k, v in self._step_hooks.items()},
            "plan_hooks_registered": {k: len(v) for k, v in self._plan_hooks.items()},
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
