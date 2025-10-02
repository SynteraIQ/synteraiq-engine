"""
Executor modules for different node types
"""

from .base_executor import BaseExecutor, ExecutorConfig, ExecutorMetrics
from .agent_exec import AgentExecutor
from .rag_exec import RAGExecutor, RetrievalStrategy
from .llm_exec import LLMExecutor
from .tool_exec import ToolExecutor, ToolRegistry
from .circuit_breaker import CircuitBreaker, CircuitBreakerConfig, CircuitBreakerRegistry

# Executor Registry for easy access
class ExecutorRegistry:
    """Registry for managing executors with circuit breaker support"""
    
    def __init__(self, enable_circuit_breakers: bool = True):
        self._executors = {}
        self.enable_circuit_breakers = enable_circuit_breakers
        self.circuit_breaker_registry = CircuitBreakerRegistry() if enable_circuit_breakers else None
    
    def register(self, kind: str, executor: BaseExecutor):
        """Register an executor for a node kind"""
        self._executors[kind] = executor
    
    def get(self, kind: str) -> BaseExecutor:
        """Get executor for a node kind with circuit breaker check"""
        executor = self._executors.get(kind)
        
        # Check circuit breaker if enabled
        if executor and self.circuit_breaker_registry:
            breaker = self.circuit_breaker_registry.get_or_create(kind)
            if not breaker.can_execute():
                raise RuntimeError(f"Circuit breaker OPEN for executor '{kind}' - too many failures")
        
        return executor
    
    def get_all(self) -> dict:
        """Get all registered executors"""
        return self._executors.copy()
    
    def record_success(self, kind: str):
        """Record successful execution for circuit breaker"""
        if self.circuit_breaker_registry:
            breaker = self.circuit_breaker_registry.get_or_create(kind)
            breaker.call_succeeded()
    
    def record_failure(self, kind: str):
        """Record failed execution for circuit breaker"""
        if self.circuit_breaker_registry:
            breaker = self.circuit_breaker_registry.get_or_create(kind)
            breaker.call_failed()
    
    def get_circuit_breaker_status(self) -> dict:
        """Get status of all circuit breakers"""
        if self.circuit_breaker_registry:
            return self.circuit_breaker_registry.get_all_status()
        return {}
    
    @classmethod
    def create_default(cls, enable_circuit_breakers: bool = True) -> "ExecutorRegistry":
        """Create registry with default executors"""
        registry = cls(enable_circuit_breakers=enable_circuit_breakers)
        
        # Register default executors
        from ..plan import NodeKind
        
        registry.register(NodeKind.AGENT, AgentExecutor())
        registry.register(NodeKind.RAG, RAGExecutor())
        registry.register(NodeKind.LLM, LLMExecutor())
        registry.register(NodeKind.TOOL, ToolExecutor())
        
        return registry


__all__ = [
    "BaseExecutor",
    "ExecutorConfig",
    "ExecutorMetrics",
    "AgentExecutor",
    "RAGExecutor",
    "RetrievalStrategy",
    "LLMExecutor",
    "ToolExecutor",
    "ToolRegistry",
    "ExecutorRegistry",
    "CircuitBreaker",
    "CircuitBreakerConfig",
    "CircuitBreakerRegistry",
]