# orchestrator/executors/agent_exec.py
from __future__ import annotations

"""
Agent Executor - Executes domain-specific AI agents.

Features
--------
- Dynamic agent loading:
  * registry: agents.core.registry.resolve("capex.cost_estimator")
  * dotted path: "agents.common.cost_estimator.CostEstimatorAgent"
  * fallback map via `aliases` in config
- Agent state management with TTL (conversation + memory)
- Input mapping from context (params.input_map)
- Dependency injection (params.inject)
- Step-level out_key to store outputs in context
- Works with BaseAgent.process(AgentRequest) or legacy call styles
"""

import asyncio
import importlib
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Type, Callable

from .base_executor import BaseExecutor, ExecutorConfig
from ..plan import Step

logger = logging.getLogger(__name__)


@dataclass
class AgentConfig(ExecutorConfig):
    name: str = "agent_executor"
    agent_timeout: float = 60.0
    max_agent_instances: int = 16
    agent_state_ttl: int = 3600  # seconds
    aliases: Dict[str, str] = field(default_factory=dict)  # logical_name -> dotted_path
    prefer_registry: bool = True  # try agents.core.registry first


class AgentState:
    """Per-agent instance state (lightweight)."""

    __slots__ = ("agent_id", "memory", "conversation", "metadata", "created", "touched")

    def __init__(self, agent_id: str):
        self.agent_id = agent_id
        self.memory: Dict[str, Any] = {}
        self.conversation: List[Dict[str, Any]] = []
        self.metadata: Dict[str, Any] = {}
        self.created = time.monotonic()
        self.touched = self.created

    def touch(self):
        self.touched = time.monotonic()

    def add_conv(self, role: str, content: str):
        self.conversation.append({"role": role, "content": content, "ts": time.monotonic()})
        self.touch()

    def expired(self, ttl: int) -> bool:
        return (time.monotonic() - self.touched) > ttl


def _dig(d: Dict[str, Any], dotted: str) -> Any:
    """Dot-path lookup in dict context."""
    cur: Any = d
    for part in (dotted or "").split("."):
        if not part:
            continue
        if isinstance(cur, dict):
            cur = cur.get(part)
        else:
            return None
    return cur


def _import_dotted(path: str) -> Type:
    """Import a class from dotted path 'pkg.mod.Class'."""
    mod, _, cls = path.rpartition(".")
    if not mod or not cls:
        raise ImportError(f"Invalid dotted path: {path}")
    module = importlib.import_module(mod)
    return getattr(module, cls)


class AgentExecutor(BaseExecutor):
    """
    Executor for running domain-specific AI agents
    
    Features:
    - Dynamic agent loading from registry or dotted paths
    - Agent state management with TTL
    - Input/output mapping from/to context
    - Dependency injection support
    - Multiple agent call styles (process, execute, __call__)
    """

    def __init__(self, config: Optional[AgentConfig] = None):
        super().__init__(config or AgentConfig())
        self.config: AgentConfig = self.config  # type hint
        self._instances: Dict[str, Any] = {}  # agent_name -> instance
        self._states: Dict[str, AgentState] = {}
        self._load_registry: Optional[Callable[[str], Type]] = None

    # ------------------------------------------------------------------ lifecycle

    async def _initialize(self):
        """Initialize agent executor - attach to registry if available"""
        # Try to attach to a central registry if present
        if self.config.prefer_registry:
            try:
                from agents.core.registry import resolve as registry_resolve  # type: ignore
                self._load_registry = registry_resolve
                logger.info("Agent registry detected: agents.core.registry.resolve")
            except Exception:
                # Try old location for backward compatibility
                try:
                    from agents.framework.registry import resolve as registry_resolve  # type: ignore
                    self._load_registry = registry_resolve
                    logger.info("Agent registry detected: agents.framework.registry.resolve")
                except Exception:
                    self._load_registry = None
        # No heavy work required here; instances are lazy

    # --------------------------------------------------------------- core execute

    async def _execute_impl(self, step: Step, context: Dict[str, Any], *, input_data: Dict[str, Any]) -> Any:
        """
        Execute an agent step.
        
        Step params (examples)
        ----------------------
        agent: "capex.cost_estimator" | "agents.common.cost_estimator.CostEstimatorAgent"
        task:  "estimate"
        input_map: {"files":"ingest.files","budget":"payload.budget"}   # copy from context
        inject: {"llm":"deps.llm", "router":"deps.llm_router"}          # DI via agent.inject()
        out_key: "costs.estimate"                                        # store result in context
        agent_id: "session-123"                                          # optional, else derived from agent
        agent_timeout: 30.0                                              # override default timeout
        """
        p = step.params or {}

        # 1) Build execution payload from context mapping
        payload = dict(input_data)  # start with step.params
        input_map = p.get("input_map", {})
        if input_map:
            for k, v in input_map.items():
                mapped_value = _dig(context, v)
                if mapped_value is not None:
                    payload[k] = mapped_value

        # 2) Resolve & get agent instance
        agent_name = p.get("agent")
        if not agent_name:
            raise ValueError("AgentExecutor requires 'agent' in step.params")

        agent_cls = await self._resolve_agent_class(agent_name)
        agent = await self._get_or_make_instance(agent_name, agent_cls)

        # 3) Optional dependency injection
        inject_map = p.get("inject", {})
        if inject_map and hasattr(agent, "inject"):
            for dep_name, dep_path in inject_map.items():
                try:
                    dep_val = _dig(context, dep_path) if isinstance(dep_path, str) else dep_path
                    if dep_val is not None:
                        agent.inject(dep_name, dep_val)
                except Exception as e:
                    logger.debug(f"DI failed for {dep_name}: {e}")
                    # DI is best-effort, don't fail the execution

        # 4) Get or create agent state
        agent_id = p.get("agent_id") or f"{agent_name}::default"
        state = self._get_or_create_state(agent_id)
        
        # Add state to payload for agents that want it
        payload["_state"] = {
            "memory": state.memory, 
            "metadata": state.metadata,
            "conversation": state.conversation[-10:]  # Last 10 messages
        }

        # 5) Execute with timeout across supported styles
        timeout = float(p.get("agent_timeout", self.config.agent_timeout))
        result: Any

        try:
            if hasattr(agent, "process"):
                # Preferred: BaseAgent.process(AgentRequest)
                req = await self._make_agent_request(payload, p)
                result = await asyncio.wait_for(agent.process(req), timeout=timeout)
                # Normalize if AgentResponse-like
                result = self._normalize_agent_result(result)
            elif hasattr(agent, "execute"):
                # Legacy: execute method
                result = await asyncio.wait_for(agent.execute(payload), timeout=timeout)
            elif callable(agent):
                # Simplest: callable agent
                result = await asyncio.wait_for(agent(payload), timeout=timeout)
            else:
                raise TypeError(f"Agent {agent_name} is not executable (needs process/execute/__call__)")
        except asyncio.TimeoutError:
            raise TimeoutError(f"Agent {agent_name} timed out after {timeout}s")

        # 6) Update state & conversation history
        self._update_state_from_result(state, payload, result)

        # 7) Store in context if requested
        out_key = p.get("out_key")
        if out_key:
            _assign(context, out_key, result)

        return result

    # -------------------------------------------------------------- agent utils

    async def _resolve_agent_class(self, name_or_path: str) -> Type:
        """Resolve agent class from name or dotted path"""
        # 1) Try registry (logical name)
        if self._load_registry:
            try:
                return self._load_registry(name_or_path)  # type: ignore
            except Exception:
                pass

        # 2) Check alias map
        dotted = self.config.aliases.get(name_or_path)
        if dotted:
            return _import_dotted(dotted)

        # 3) If it's already a dotted path, import directly
        if "." in name_or_path:
            return _import_dotted(name_or_path)

        # 4) Last resort: try conventional paths
        guesses = [
            f"agents.common.{name_or_path}",
            f"agents.common.{name_or_path}.{_camel(name_or_path)}Agent",
            f"agents.{name_or_path}.{_camel(name_or_path)}Agent",
            f"agents.core.{name_or_path}.{_camel(name_or_path)}Agent",
        ]
        
        for guess in guesses:
            try:
                return _import_dotted(guess)
            except Exception:
                continue
                
        raise ImportError(f"Cannot resolve agent class for '{name_or_path}'")

    async def _get_or_make_instance(self, key: str, cls: Type) -> Any:
        """Get cached agent instance or create new one"""
        inst = self._instances.get(key)
        if inst is None:
            inst = cls()
            # Optional async initialization
            if hasattr(inst, "initialize"):
                init_result = inst.initialize()
                if asyncio.iscoroutine(init_result):
                    await init_result
            
            # LRU cache management
            if len(self._instances) >= self.config.max_agent_instances:
                # Remove oldest instance
                oldest = next(iter(self._instances.keys()))
                self._instances.pop(oldest, None)
                logger.debug(f"Evicted agent instance: {oldest}")
            
            self._instances[key] = inst
            logger.debug(f"Created agent instance: {key}")
            
        return inst

    async def _make_agent_request(self, payload: Dict[str, Any], params: Dict[str, Any]):
        """Create AgentRequest object for agents that use it"""
        # Try to import AgentRequest from known locations
        AgentRequest = None
        for path in (
            "agents.core.base_agent.AgentRequest",
            "agents.framework.base_agent.AgentRequest",  # backward compat
        ):
            try:
                AgentRequest = _import_dotted(path)
                break
            except Exception:
                continue
                
        if AgentRequest is None:
            raise ImportError("AgentRequest type not found (agents.core/base_agent.py)")

        # Build request
        return AgentRequest(
            context=payload.get("context", payload),
            task_type=params.get("task", "default"),
            parameters=payload,
            metadata={
                "executor": self.config.name,
                "agent": params.get("agent"),
                "agent_id": params.get("agent_id"),
            },
        )

    def _normalize_agent_result(self, res: Any) -> Dict[str, Any]:
        """Normalize agent response to dict format"""
        # If it's an AgentResponse-like object
        if hasattr(res, "__dict__"):
            attrs = getattr(res, "__dict__", {})
            if "result" in attrs or "confidence" in attrs:
                return {
                    "result": getattr(res, "result", None),
                    "confidence": getattr(res, "confidence", None),
                    "reasoning": getattr(res, "reasoning", None),
                    "metadata": getattr(res, "metadata", None),
                    "processing_time": getattr(res, "processing_time", None),
                    "error": getattr(res, "error", None),
                    "warnings": getattr(res, "warnings", None),
                }
        
        # Already a dict
        if isinstance(res, dict):
            return res
            
        # Wrap primitive result
        return {"result": res}

    def _get_or_create_state(self, agent_id: str) -> AgentState:
        """Get or create agent state, pruning expired states"""
        # Prune expired states
        ttl = self.config.agent_state_ttl
        expired = [k for k, st in self._states.items() if st.expired(ttl)]
        for k in expired:
            self._states.pop(k, None)
            logger.debug(f"Pruned expired state: {k}")
        
        # Get or create state
        state = self._states.get(agent_id)
        if state is None:
            state = AgentState(agent_id)
            self._states[agent_id] = state
            logger.debug(f"Created agent state: {agent_id}")
        
        state.touch()
        return state

    def _update_state_from_result(self, state: AgentState, payload: Dict[str, Any], result: Any):
        """Update agent state from execution result"""
        # Track conversation
        user_msg = (
            payload.get("prompt") or 
            payload.get("question") or 
            payload.get("query") or
            payload.get("description", "")
        )
        if isinstance(user_msg, str) and user_msg.strip():
            state.add_conv("user", user_msg)
        
        if isinstance(result, dict):
            # Track assistant response
            assistant_msg = (
                result.get("response") or 
                result.get("result") or
                result.get("answer", "")
            )
            if isinstance(assistant_msg, str) and assistant_msg.strip():
                state.add_conv("assistant", assistant_msg)
            
            # Collect state updates
            updates = result.pop("_state_updates", None) or result.pop("state_updates", None)
            if isinstance(updates, dict):
                state.memory.update(updates)
                state.touch()

    # --------------------------------------------------------------- discovery API

    def list_agents(self) -> List[str]:
        """List available agents"""
        names: List[str] = list(self._instances.keys())
        names.extend(self.config.aliases.keys())
        
        # Try to get more from registry
        try:
            if self._load_registry:
                from agents.core.registry import list_agents as reg_list  # type: ignore
                registry_agents = reg_list()
                names.extend(registry_agents)
        except Exception:
            pass
        
        return sorted(set(names))

    def get_agent_info(self, agent_name: str) -> Dict[str, Any]:
        """Get information about an agent"""
        info: Dict[str, Any] = {"name": agent_name}
        
        try:
            # Try to resolve the class
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # In async context, can't use run_until_complete
                # Fall back to sync resolution
                if "." in agent_name:
                    cls = _import_dotted(agent_name)
                elif agent_name in self.config.aliases:
                    cls = _import_dotted(self.config.aliases[agent_name])
                else:
                    raise ImportError(f"Cannot resolve {agent_name} synchronously")
            else:
                cls = loop.run_until_complete(self._resolve_agent_class(agent_name))
                
            info["class"] = cls.__name__
            info["module"] = cls.__module__
            info["cached_instance"] = agent_name in self._instances
            
            # Add docstring if available
            if cls.__doc__:
                info["description"] = cls.__doc__.strip()
            
            # Check available methods
            methods = []
            for method in ("process", "execute", "__call__"):
                if hasattr(cls, method):
                    methods.append(method)
            info["methods"] = methods
            
        except Exception as e:
            info["error"] = str(e)
            
        return info

    def clear_agent_states(self):
        """Clear all agent states"""
        self._states.clear()
        logger.info("Cleared all agent states")

    async def health_check(self) -> Dict[str, Any]:
        """Perform health check"""
        base = await super().health_check()
        base.update({
            "agents": {
                "cached_instances": len(self._instances),
                "active_states": len(self._states),
                "available": self.list_agents()[:10],  # First 10 to avoid huge response
                "registry_enabled": self._load_registry is not None,
            }
        })
        return base


# ----------------------------- helpers -----------------------------

def _camel(s: str) -> str:
    """Convert snake_case or kebab-case to CamelCase"""
    return "".join(part.capitalize() for part in s.replace("-", "_").split("_"))


def _assign(ctx: Dict[str, Any], dotted: str, value: Any):
    """Assign value to nested dict using dot notation"""
    cur = ctx
    parts = [p for p in dotted.split(".") if p]
    
    for i, part in enumerate(parts):
        if i == len(parts) - 1:
            # Last part - assign value
            cur[part] = value
        else:
            # Intermediate part - ensure dict exists
            if part not in cur or not isinstance(cur[part], dict):
                cur[part] = {}
            cur = cur[part]