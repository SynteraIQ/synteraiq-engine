"""
AI Task Orchestrator Module

A production-ready orchestration system for coordinating AI agents, RAG operations,
LLM calls, and external tools with advanced execution patterns.
"""

from .plan import (
    NodeKind,
    Step,
    Plan,
    ExecutionResult,
    ExecutionStatus,
    RetryPolicy,
    ExecutionMode,
    PlanValidationError,
)
from .runner import (
    PlanRunner,
    ExecutionContext,
    ExecutionHook,
    ProgressCallback,
    RunnerConfig,
)
from .executors import (
    BaseExecutor,
    AgentExecutor,
    RAGExecutor,
    LLMExecutor,
    ToolExecutor,
    ExecutorRegistry,
)

__all__ = [
    # Plan components
    "NodeKind",
    "Step",
    "Plan",
    "ExecutionResult",
    "ExecutionStatus",
    "RetryPolicy",
    "ExecutionMode",
    "PlanValidationError",
    # Runner components
    "PlanRunner",
    "ExecutionContext",
    "ExecutionHook",
    "ProgressCallback",
    "RunnerConfig",
    # Executors
    "BaseExecutor",
    "AgentExecutor",
    "RAGExecutor",
    "LLMExecutor",
    "ToolExecutor",
    "ExecutorRegistry",
]

__version__ = "1.0.0"