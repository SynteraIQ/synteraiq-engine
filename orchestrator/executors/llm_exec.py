# orchestrator/executors/llm_exec.py
from __future__ import annotations

"""
LLM Executor — Thin adapter over llm.client.EnhancedLLMClient + Router.

Features
--------
- Uses the central Router (fallbacks, CB, JSON repair, caching)
- Prompt templating (prompt_spec or simple template+vars)
- Structured output (JSON) with optional schema
- Puts parsed result into context via out_key
- Progress-safe, idempotent (BaseExecutor provides cache/retry/timeout)
"""

import logging
from dataclasses import dataclass
from typing import Any, Dict, Optional

from .base_executor import BaseExecutor, ExecutorConfig
from ..plan import Step

logger = logging.getLogger(__name__)


@dataclass
class LLMConfig(ExecutorConfig):
    name: str = "llm_executor"
    # Optional default behaviors
    default_task_type: str = "generation"     # router task type if none provided
    default_output: str = "json"              # "json" | "text"
    # Cache key will include only these context keys (see BaseExecutor.config.cache_context_keys)
    cache_context_keys: tuple = ("deps.llm", "user.id", "conversation.id")


class LLMExecutor(BaseExecutor):
    name = "llm"

    def __init__(self, config: Optional[LLMConfig] = None):
        super().__init__(config or LLMConfig())
        self.config: LLMConfig
        self._client = None  # lazy; can also be injected via context["deps"]["llm"]

    # ---------------------------------------------------------------- lifecycle

    async def _initialize(self):
        # no heavy work; prefer using a shared client injected via context deps
        return

    # -------------------------------------------------------------- core execute

    async def _execute_impl(self, step: Step, context: Dict[str, Any], *, input_data: Dict[str, Any]) -> Any:
        """
        Step params (supported)
        ----------------------
        - prompt: str                       # direct prompt
        - template: str                     # simple template id (from llm.prompts or internal)
        - template_vars: dict               # vars for template
        - prompt_spec: str                  # registry key for advanced PromptSpec
        - system: str                       # optional system prompt (if your client uses it)
        - task_type: str                    # router task type override
        - output_format: "json"|"text"      # structured output
        - schema: dict                      # optional JSON schema for validation
        - conversation_id: str              # keep chat history
        - user_id: str
        - max_cost: float
        - max_latency_ms: int
        - stream: bool                      # aggregate streamed text (MVP)
        - out_key: str                      # where to place output in context
        """
        p = step.params or {}

        client = await self._get_client(context)

        # -------- build prompt (prompt_spec > template > prompt)
        system, prompt = None, p.get("prompt")
        try:
            if p.get("prompt_spec"):
                # Use your advanced prompt registry if present
                from llm.prompts import render, get_prompt_spec  # type: ignore
                spec = get_prompt_spec(p["prompt_spec"])
                sys_msg, msgs = render(spec, **(p.get("template_vars") or {}))
                system = sys_msg
                # collapse user turns into one prompt string (client will handle system + memory)
                prompt = "\n\n".join(m.get("content", "") for m in msgs if m.get("role") == "user")
            elif p.get("template"):
                # lightweight template path (optional)
                from llm.prompts import FinOpsPrompts  # type: ignore
                tmpl = FinOpsPrompts.get_template(p["template"])
                prompt = tmpl.format(**(p.get("template_vars") or {}))
        except Exception as e:
            # fall back to provided prompt if registry not present
            logger.debug(f"LLMExecutor: prompt registry not available ({e}); using raw prompt")

        if not prompt:
            raise ValueError("LLMExecutor requires 'prompt', 'template', or 'prompt_spec'")

        # -------- output format & schema
        output_fmt = (p.get("output_format") or self.config.default_output).lower()
        schema = p.get("schema")

        # -------- assemble request to central client
        req_kwargs = {
            "task_type": p.get("task_type", self.config.default_task_type),
            "prompt": prompt,
            "template_name": None,           # we rendered already if needed
            "template_vars": None,
            "conversation_id": p.get("conversation_id"),
            "user_id": p.get("user_id"),
            "max_cost": p.get("max_cost"),
            "max_latency_ms": p.get("max_latency_ms"),
            "cache_enabled": True,
            "schema": schema,
        }

        # Map OutputFormat safely
        try:
            from llm.parser import OutputFormat  # type: ignore
            req_kwargs["output_format"] = OutputFormat.JSON if output_fmt == "json" else OutputFormat.TEXT
        except Exception:
            req_kwargs["output_format"] = None  # client will treat as text

        # Execute with context awareness if ContextAwareLLMClient is available
        if hasattr(client, 'execute_with_context'):
            # Use context-aware execution
            conversation_id = req_kwargs.get("conversation_id")
            logger.info(f"🤖 LLMExecutor: Using context-aware execution")
            logger.info(f"   💬 Conversation ID: {conversation_id}")
            logger.info(f"   🔄 Include context: {bool(conversation_id)}")
            logger.info(f"   📝 Prompt: {(req_kwargs.get('prompt', ''))[:100]}{'...' if len(req_kwargs.get('prompt', '')) > 100 else ''}")
            
            result = await client.execute_with_context(
                request=type("LLMExecutorRequest", (), req_kwargs)(),
                conversation_id=conversation_id,
                system_prompt=p.get("system"),
                include_context=bool(conversation_id)  # Enable context if conversation_id is provided
            )
        else:
            # Fallback to regular execution
            result = await client.execute(type("LLMExecutorRequest", (), req_kwargs)())

        if not result.get("success"):
            raise RuntimeError(result.get("error") or "LLM call failed")

        # -------- store in context if requested
        out_key = p.get("out_key")
        if out_key:
            _assign(context, out_key, result.get("parsed") or result.get("content"))

        # Return a normalized payload the runner (and other steps) can use
        return {
            "output": result.get("parsed") or result.get("content"),
            "provider": result.get("provider"),
            "model": result.get("model"),
            "usage": result.get("tokens"),
            "cost": result.get("cost"),
            "latency_ms": result.get("latency_ms"),
            "cached": result.get("cached", False),
        }

    # --------------------------------------------------------------- client DI

    async def _get_client(self, context: Dict[str, Any]):
        """
        Prefer a shared ContextAwareLLMClient from context['deps']['llm'] or ['llm_client'].
        Fall back to a local instance (created once).
        """
        # Dependency injection path
        deps = context.get("deps") if isinstance(context, dict) else None
        if isinstance(deps, dict):
            for key in ("llm", "llm_client", "context_aware_llm"):
                cand = deps.get(key)
                if cand is not None:
                    return cand

        # Lazy local - use ContextAwareLLMClient for better performance and context awareness
        if self._client is None:
            try:
                from llm.enhanced_client import create_context_aware_client  # type: ignore
                self._client = await create_context_aware_client()
                logger.info("LLMExecutor: Using ContextAwareLLMClient with Redis caching")
            except Exception as e:
                # Fallback to original client if Redis not available
                logger.warning(f"ContextAwareLLMClient not available ({e}), falling back to EnhancedLLMClient")
                try:
                    from llm.client import EnhancedLLMClient  # type: ignore
                    self._client = EnhancedLLMClient({})
                except Exception as e2:
                    raise RuntimeError(f"No LLM client available: {e2}")
        return self._client


# ----------------------------- small helpers -----------------------------

def _assign(ctx: Dict[str, Any], dotted: str, value: Any):
    """Write value into a nested dictionary path (creates missing maps)."""
    cur = ctx
    parts = [p for p in dotted.split(".") if p]
    for i, p in enumerate(parts):
        if i == parts.__len__() - 1:
            cur[p] = value
        else:
            nxt = cur.get(p)
            if not isinstance(nxt, dict):
                nxt = {}
                cur[p] = nxt
            cur = nxt