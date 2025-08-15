"""
Workflow Execution Hooks System

Provides a flexible hook system for monitoring and extending workflow execution.
Supports both synchronous and asynchronous hooks with proper type checking.
"""

import asyncio
import logging
from typing import Protocol, runtime_checkable, Union, Dict, Any, List, Optional, Callable, Set
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from collections import defaultdict
import inspect
import traceback

from flow.core.models import Step, Plan, WorkflowRun, StepRun

logger = logging.getLogger(__name__)


# Hook Protocols
@runtime_checkable
class StepHook(Protocol):
    """Protocol for step execution hooks"""
    def __call__(self, step: Step, ctx: Dict[str, Any]) -> None: ...


@runtime_checkable
class PlanHook(Protocol):
    """Protocol for plan execution hooks"""
    def __call__(self, plan: Plan, ctx: Dict[str, Any]) -> None: ...


@runtime_checkable
class AsyncStepHook(Protocol):
    """Protocol for async step execution hooks"""
    async def __call__(self, step: Step, ctx: Dict[str, Any]) -> None: ...


@runtime_checkable
class AsyncPlanHook(Protocol):
    """Protocol for async plan execution hooks"""
    async def __call__(self, plan: Plan, ctx: Dict[str, Any]) -> None: ...


# Union types for flexibility
ExecutionHook = Union[StepHook, PlanHook]
AsyncExecutionHook = Union[AsyncStepHook, AsyncPlanHook]
AnyHook = Union[ExecutionHook, AsyncExecutionHook]


class HookEvent(Enum):
    """Events that trigger hooks"""
    # Step events
    STEP_BEFORE_EXECUTE = "step_before_execute"
    STEP_AFTER_EXECUTE = "step_after_execute"
    STEP_ON_ERROR = "step_on_error"
    STEP_ON_RETRY = "step_on_retry"
    STEP_ON_SKIP = "step_on_skip"
    STEP_ON_TIMEOUT = "step_on_timeout"
    
    # Plan events
    PLAN_BEFORE_EXECUTE = "plan_before_execute"
    PLAN_AFTER_EXECUTE = "plan_after_execute"
    PLAN_ON_ERROR = "plan_on_error"
    PLAN_ON_COMPLETE = "plan_on_complete"
    PLAN_ON_ROLLBACK = "plan_on_rollback"
    
    # Workflow events
    WORKFLOW_START = "workflow_start"
    WORKFLOW_END = "workflow_end"
    WORKFLOW_PAUSE = "workflow_pause"
    WORKFLOW_RESUME = "workflow_resume"
    WORKFLOW_CANCEL = "workflow_cancel"
    
    # State events
    STATE_CHANGE = "state_change"
    CHECKPOINT_SAVE = "checkpoint_save"
    CHECKPOINT_RESTORE = "checkpoint_restore"


@dataclass
class HookContext:
    """Context passed to hooks"""
    event: HookEvent
    timestamp: datetime = field(default_factory=datetime.utcnow)
    workflow_run_id: Optional[str] = None
    step_run_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    error: Optional[Exception] = None
    result: Optional[Any] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            "event": self.event.value,
            "timestamp": self.timestamp.isoformat(),
            "workflow_run_id": self.workflow_run_id,
            "step_run_id": self.step_run_id,
            "metadata": self.metadata,
            "error": str(self.error) if self.error else None,
            "result": self.result
        }


@dataclass
class HookResult:
    """Result from hook execution"""
    success: bool
    hook_name: str
    event: HookEvent
    duration_ms: float
    error: Optional[str] = None
    modified_context: bool = False


class HookPriority(Enum):
    """Hook execution priority"""
    CRITICAL = 0  # Execute first, can block execution
    HIGH = 1
    NORMAL = 2
    LOW = 3
    MONITOR = 4  # Execute last, never blocks


@dataclass
class RegisteredHook:
    """Registered hook with metadata"""
    name: str
    hook: AnyHook
    events: Set[HookEvent]
    priority: HookPriority = HookPriority.NORMAL
    is_async: bool = False
    enabled: bool = True
    filter_fn: Optional[Callable[[HookContext], bool]] = None
    error_handler: Optional[Callable[[Exception, HookContext], None]] = None
    timeout_seconds: Optional[float] = None
    max_retries: int = 0
    
    def should_execute(self, ctx: HookContext) -> bool:
        """Check if hook should execute for given context"""
        if not self.enabled:
            return False
        if ctx.event not in self.events:
            return False
        if self.filter_fn and not self.filter_fn(ctx):
            return False
        return True


class HookManager:
    """
    Manages execution hooks for workflow system
    
    Features:
    - Registration and deregistration of hooks
    - Priority-based execution
    - Error isolation
    - Async/sync hook support
    - Hook filtering and conditions
    - Performance monitoring
    """
    
    def __init__(self):
        self._hooks: Dict[str, RegisteredHook] = {}
        self._event_hooks: Dict[HookEvent, List[RegisteredHook]] = defaultdict(list)
        self._execution_stats: Dict[str, Dict[str, Any]] = defaultdict(lambda: {
            'executions': 0,
            'failures': 0,
            'total_duration_ms': 0,
            'last_execution': None
        })
        self._global_enabled = True
        self.logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}")
    
    def register(
        self,
        name: str,
        hook: AnyHook,
        events: Union[HookEvent, List[HookEvent], Set[HookEvent]],
        priority: HookPriority = HookPriority.NORMAL,
        filter_fn: Optional[Callable[[HookContext], bool]] = None,
        error_handler: Optional[Callable[[Exception, HookContext], None]] = None,
        timeout_seconds: Optional[float] = None,
        max_retries: int = 0
    ) -> None:
        """
        Register a hook
        
        Args:
            name: Unique name for the hook
            hook: The hook callable
            events: Event(s) to trigger on
            priority: Execution priority
            filter_fn: Optional filter function
            error_handler: Optional error handler
            timeout_seconds: Optional timeout
            max_retries: Max retry attempts on failure
        """
        if name in self._hooks:
            raise ValueError(f"Hook '{name}' already registered")
        
        # Normalize events to set
        if isinstance(events, HookEvent):
            events = {events}
        elif isinstance(events, list):
            events = set(events)
        
        # Check if async
        is_async = asyncio.iscoroutinefunction(hook)
        
        # Create registered hook
        registered = RegisteredHook(
            name=name,
            hook=hook,
            events=events,
            priority=priority,
            is_async=is_async,
            filter_fn=filter_fn,
            error_handler=error_handler,
            timeout_seconds=timeout_seconds,
            max_retries=max_retries
        )
        
        # Store hook
        self._hooks[name] = registered
        
        # Index by event
        for event in events:
            self._event_hooks[event].append(registered)
            # Sort by priority
            self._event_hooks[event].sort(key=lambda h: h.priority.value)
        
        self.logger.info(f"Registered {'async' if is_async else 'sync'} hook '{name}' for events: {[e.value for e in events]}")
    
    def deregister(self, name: str) -> bool:
        """
        Deregister a hook
        
        Args:
            name: Name of hook to remove
            
        Returns:
            True if hook was removed, False if not found
        """
        if name not in self._hooks:
            return False
        
        hook = self._hooks[name]
        
        # Remove from event index
        for event in hook.events:
            self._event_hooks[event] = [
                h for h in self._event_hooks[event] if h.name != name
            ]
        
        # Remove from registry
        del self._hooks[name]
        
        self.logger.info(f"Deregistered hook '{name}'")
        return True
    
    def enable(self, name: Optional[str] = None) -> None:
        """Enable hook(s)"""
        if name:
            if name in self._hooks:
                self._hooks[name].enabled = True
                self.logger.info(f"Enabled hook '{name}'")
        else:
            self._global_enabled = True
            self.logger.info("Enabled all hooks globally")
    
    def disable(self, name: Optional[str] = None) -> None:
        """Disable hook(s)"""
        if name:
            if name in self._hooks:
                self._hooks[name].enabled = False
                self.logger.info(f"Disabled hook '{name}'")
        else:
            self._global_enabled = False
            self.logger.info("Disabled all hooks globally")
    
    async def execute_hooks(
        self,
        event: HookEvent,
        target: Union[Step, Plan],
        context: Dict[str, Any],
        workflow_run_id: Optional[str] = None,
        step_run_id: Optional[str] = None
    ) -> List[HookResult]:
        """
        Execute all hooks for an event
        
        Args:
            event: The event that occurred
            target: The Step or Plan being executed
            context: Execution context
            workflow_run_id: Optional workflow run ID
            step_run_id: Optional step run ID
            
        Returns:
            List of hook execution results
        """
        if not self._global_enabled:
            return []
        
        # Create hook context
        hook_ctx = HookContext(
            event=event,
            workflow_run_id=workflow_run_id,
            step_run_id=step_run_id,
            metadata=context.copy()
        )
        
        # Get applicable hooks
        hooks = self._event_hooks.get(event, [])
        results = []
        
        for hook in hooks:
            if not hook.should_execute(hook_ctx):
                continue
            
            result = await self._execute_single_hook(
                hook, target, hook_ctx
            )
            results.append(result)
            
            # Stop on critical failure
            if not result.success and hook.priority == HookPriority.CRITICAL:
                self.logger.error(f"Critical hook '{hook.name}' failed, stopping execution")
                break
        
        return results
    
    async def _execute_single_hook(
        self,
        hook: RegisteredHook,
        target: Union[Step, Plan],
        ctx: HookContext,
        retry_count: int = 0
    ) -> HookResult:
        """Execute a single hook with error handling and retries"""
        start_time = asyncio.get_event_loop().time()
        
        try:
            # Prepare context dict
            ctx_dict = ctx.to_dict()
            
            # Execute with timeout if specified
            if hook.timeout_seconds:
                if hook.is_async:
                    await asyncio.wait_for(
                        hook.hook(target, ctx_dict),
                        timeout=hook.timeout_seconds
                    )
                else:
                    # Run sync hook in executor with timeout
                    loop = asyncio.get_event_loop()
                    await asyncio.wait_for(
                        loop.run_in_executor(None, hook.hook, target, ctx_dict),
                        timeout=hook.timeout_seconds
                    )
            else:
                # Execute without timeout
                if hook.is_async:
                    await hook.hook(target, ctx_dict)
                else:
                    # Run sync hook in executor
                    loop = asyncio.get_event_loop()
                    await loop.run_in_executor(None, hook.hook, target, ctx_dict)
            
            # Calculate duration
            duration_ms = (asyncio.get_event_loop().time() - start_time) * 1000
            
            # Update stats
            self._update_stats(hook.name, True, duration_ms)
            
            return HookResult(
                success=True,
                hook_name=hook.name,
                event=ctx.event,
                duration_ms=duration_ms
            )
            
        except asyncio.TimeoutError as e:
            error_msg = f"Hook '{hook.name}' timed out after {hook.timeout_seconds}s"
            self.logger.error(error_msg)
            
            # Retry if allowed
            if retry_count < hook.max_retries:
                self.logger.info(f"Retrying hook '{hook.name}' (attempt {retry_count + 1}/{hook.max_retries})")
                return await self._execute_single_hook(hook, target, ctx, retry_count + 1)
            
            # Update stats
            duration_ms = (asyncio.get_event_loop().time() - start_time) * 1000
            self._update_stats(hook.name, False, duration_ms)
            
            return HookResult(
                success=False,
                hook_name=hook.name,
                event=ctx.event,
                duration_ms=duration_ms,
                error=error_msg
            )
            
        except Exception as e:
            error_msg = f"Hook '{hook.name}' failed: {str(e)}"
            self.logger.error(error_msg, exc_info=True)
            
            # Call error handler if provided
            if hook.error_handler:
                try:
                    hook.error_handler(e, ctx)
                except Exception as handler_error:
                    self.logger.error(f"Error handler for hook '{hook.name}' failed: {handler_error}")
            
            # Retry if allowed
            if retry_count < hook.max_retries:
                self.logger.info(f"Retrying hook '{hook.name}' (attempt {retry_count + 1}/{hook.max_retries})")
                return await self._execute_single_hook(hook, target, ctx, retry_count + 1)
            
            # Update stats
            duration_ms = (asyncio.get_event_loop().time() - start_time) * 1000
            self._update_stats(hook.name, False, duration_ms)
            
            return HookResult(
                success=False,
                hook_name=hook.name,
                event=ctx.event,
                duration_ms=duration_ms,
                error=error_msg
            )
    
    def _update_stats(self, hook_name: str, success: bool, duration_ms: float):
        """Update execution statistics"""
        stats = self._execution_stats[hook_name]
        stats['executions'] += 1
        if not success:
            stats['failures'] += 1
        stats['total_duration_ms'] += duration_ms
        stats['last_execution'] = datetime.utcnow()
    
    def get_stats(self, hook_name: Optional[str] = None) -> Dict[str, Any]:
        """Get execution statistics"""
        if hook_name:
            return dict(self._execution_stats.get(hook_name, {}))
        return dict(self._execution_stats)
    
    def list_hooks(self, event: Optional[HookEvent] = None) -> List[Dict[str, Any]]:
        """List registered hooks"""
        hooks = []
        
        if event:
            # List hooks for specific event
            for hook in self._event_hooks.get(event, []):
                hooks.append({
                    'name': hook.name,
                    'priority': hook.priority.value,
                    'is_async': hook.is_async,
                    'enabled': hook.enabled,
                    'events': [e.value for e in hook.events]
                })
        else:
            # List all hooks
            for hook in self._hooks.values():
                hooks.append({
                    'name': hook.name,
                    'priority': hook.priority.value,
                    'is_async': hook.is_async,
                    'enabled': hook.enabled,
                    'events': [e.value for e in hook.events]
                })
        
        return hooks


# Built-in hooks

class LoggingHook:
    """Built-in logging hook"""
    
    def __init__(self, log_level: str = "INFO"):
        self.logger = logging.getLogger(f"{__name__}.LoggingHook")
        self.log_level = getattr(logging, log_level.upper())
    
    def __call__(self, target: Union[Step, Plan], ctx: Dict[str, Any]) -> None:
        """Log execution events"""
        event = ctx.get('event', 'unknown')
        target_type = "Step" if isinstance(target, Step) else "Plan"
        target_id = getattr(target, 'id', 'unknown')
        
        self.logger.log(
            self.log_level,
            f"[{event}] {target_type} '{target_id}' - {ctx.get('metadata', {})}"
        )


class MetricsHook:
    """Built-in metrics collection hook"""
    
    def __init__(self):
        self.metrics: Dict[str, int] = defaultdict(int)
        self.timings: Dict[str, List[float]] = defaultdict(list)
    
    async def __call__(self, target: Union[Step, Plan], ctx: Dict[str, Any]) -> None:
        """Collect metrics"""
        event = ctx.get('event', 'unknown')
        self.metrics[event] += 1
        
        # Track timing for completion events
        if 'duration_ms' in ctx.get('metadata', {}):
            self.timings[event].append(ctx['metadata']['duration_ms'])
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get collected metrics"""
        return {
            'counts': dict(self.metrics),
            'timings': {
                event: {
                    'count': len(times),
                    'avg': sum(times) / len(times) if times else 0,
                    'min': min(times) if times else 0,
                    'max': max(times) if times else 0
                }
                for event, times in self.timings.items()
            }
        }


class ValidationHook:
    """Built-in validation hook"""
    
    def __init__(self, validators: Dict[str, Callable[[Any], bool]]):
        self.validators = validators
    
    def __call__(self, target: Union[Step, Plan], ctx: Dict[str, Any]) -> None:
        """Validate execution state"""
        event = ctx.get('event', 'unknown')
        
        # Run validators for this event
        for name, validator in self.validators.items():
            if not validator(ctx):
                raise ValueError(f"Validation '{name}' failed for event {event}")


class NotificationHook:
    """Built-in notification hook"""
    
    def __init__(self, channels: List[str]):
        self.channels = channels
        self.logger = logging.getLogger(f"{__name__}.NotificationHook")
    
    async def __call__(self, target: Union[Step, Plan], ctx: Dict[str, Any]) -> None:
        """Send notifications"""
        event = ctx.get('event', 'unknown')
        
        # Send notifications for important events
        if event in ['WORKFLOW_END', 'PLAN_ON_ERROR', 'STEP_ON_ERROR']:
            for channel in self.channels:
                await self._send_notification(channel, event, ctx)
    
    async def _send_notification(self, channel: str, event: str, ctx: Dict[str, Any]):
        """Send notification to channel"""
        # In production, implement actual notification logic
        self.logger.info(f"Notification to {channel}: {event} - {ctx}")


# Global hook manager instance
hook_manager = HookManager()


# Decorator for easy hook registration
def hook(
    events: Union[HookEvent, List[HookEvent]],
    name: Optional[str] = None,
    priority: HookPriority = HookPriority.NORMAL,
    **kwargs
):
    """
    Decorator to register a function as a hook
    
    Example:
        @hook(HookEvent.STEP_BEFORE_EXECUTE, priority=HookPriority.HIGH)
        def validate_step(step: Step, ctx: Dict[str, Any]) -> None:
            # Validation logic
            pass
    """
    def decorator(func):
        hook_name = name or func.__name__
        hook_manager.register(hook_name, func, events, priority, **kwargs)
        return func
    return decorator