# orchestrator/executors/tool_exec.py
from __future__ import annotations

"""
Tool Executor - Executes external tools and utilities

Features
--------
- Safe calculator via AST (no eval)
- Input mapping from context (params.input_map)
- Output placement into context (params.out_key)
- Registry DI via context["deps"]["tool_registry"]
- Optional tool chaining (params.chain)
- Lightweight schema/type checking
"""

import asyncio
import base64
import hashlib
import json
import logging
import math
import re
import statistics
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional, Union
from urllib.parse import urlparse

from .base_executor import BaseExecutor, ExecutorConfig

logger = logging.getLogger(__name__)


# --------------------------- config ---------------------------

@dataclass
class ToolConfig(ExecutorConfig):
    name: str = "tool_executor"
    enable_unsafe_tools: bool = False   # allow HTTP/file/etc.
    api_timeout: float = 10.0
    max_api_retries: int = 3
    enable_tool_chaining: bool = True
    validate_tool_outputs: bool = True
    tool_registry_path: Optional[str] = None
    allowed_url_schemes: tuple = ("http", "https")


# --------------------------- registry ---------------------------

class ToolRegistry:
    """Registry for managing available tools."""

    def __init__(self):
        self._tools: Dict[str, Callable] = {}
        self._tool_metadata: Dict[str, Dict[str, Any]] = {}

    def register(
        self,
        name: str,
        func: Callable,
        description: str = "",
        input_schema: Optional[Dict[str, Any]] = None,
        output_schema: Optional[Dict[str, Any]] = None,
        category: str = "general",
        safe: bool = True,
    ):
        self._tools[name] = func
        self._tool_metadata[name] = {
            "description": description,
            "input_schema": input_schema or {},
            "output_schema": output_schema or {},
            "category": category,
            "safe": safe,
            "async": asyncio.iscoroutinefunction(func),
        }

    def get(self, name: str) -> Optional[Callable]:
        return self._tools.get(name)

    def get_metadata(self, name: str) -> Optional[Dict[str, Any]]:
        return self._tool_metadata.get(name)

    def list_tools(self, category: Optional[str] = None, safe_only: bool = True) -> List[str]:
        tools = []
        for name, md in self._tool_metadata.items():
            if category and md["category"] != category:
                continue
            if safe_only and not md["safe"]:
                continue
            tools.append(name)
        return tools

    def get_categories(self) -> List[str]:
        return list({md["category"] for md in self._tool_metadata.values()})


# --------------------------- executor ---------------------------

class ToolExecutor(BaseExecutor):
    """
    Executor for external tools and utilities.

    Step params
    -----------
    tool: str                                      # tool name
    args: dict                                     # explicit args to tool
    input_map: {"arg":"context.path"}              # pull values from context
    out_key: "ctx.something"                       # store result back to context
    chain: [ {"tool":"t1","args":...}, {...} ]     # optional multi-step tool chain
    """

    def __init__(self, config: Optional[ToolConfig] = None):
        super().__init__(config or ToolConfig())
        self.config: ToolConfig
        self.registry = ToolRegistry()

    async def _initialize(self):
        # built-ins
        await self._register_builtin_tools()

        # external registry (optional)
        await self._load_external_tools()

        self.logger.info(
            "tool_executor.init",
            extra={"count": len(self.registry._tools), "unsafe": self.config.enable_unsafe_tools},
        )

    # -------------------- DI helpers --------------------

    def _get_registry(self, context: Dict[str, Any]) -> ToolRegistry:
        """Use DI registry if present, else internal."""
        deps = context.get("deps") or {}
        reg = deps.get("tool_registry")
        return reg or self.registry

    # -------------------- validation --------------------

    def _validate_input(self, input_data: Dict[str, Any]):
        super()._validate_input(input_data)

        # chaining shortcut: if chain present, defer validation
        if self.config.enable_tool_chaining and "chain" in input_data:
            if not isinstance(input_data["chain"], list) or not input_data["chain"]:
                raise ValueError("'chain' must be a non-empty list")
            return

        if "tool" not in input_data:
            raise ValueError("Missing 'tool' parameter")

    # -------------------- execute --------------------

    async def _execute_impl(self, step: Any, context: Dict[str, Any], *, input_data: Dict[str, Any]) -> Any:
        reg = self._get_registry(context)

        # Tool chaining
        if self.config.enable_tool_chaining and "chain" in input_data:
            results = []
            current_ctx = {}
            for i, spec in enumerate(input_data["chain"]):
                if not isinstance(spec, dict) or "tool" not in spec:
                    raise ValueError(f"Invalid chain spec at index {i}")
                tool_name = spec["tool"]
                args = dict(spec.get("args", {}))
                # simple pipe: allow referencing previous result as ${prev}
                for k, v in list(args.items()):
                    if v == "${prev}" and results:
                        args[k] = results[-1]["result"]
                res = await self._invoke_tool(tool_name, args, reg)
                results.append(res)
            out = {"success": True, "chain_results": results}
            if ok := step.params.get("out_key"):
                _assign(context, ok, out)
            return out

        # Single tool execution
        tool_name = input_data.get("tool")
        args = dict(input_data.get("args", {}))

        # Pull mapped inputs from context
        for k, path in (step.params or {}).get("input_map", {}).items():
            args[k] = _dig(context, path)

        # Run and place result
        result = await self._invoke_tool(tool_name, args, reg)
        if ok := (step.params or {}).get("out_key"):
            _assign(context, ok, result)
        return result

    # -------------------- core invocation --------------------

    async def _invoke_tool(self, tool_name: str, args: Dict[str, Any], registry: ToolRegistry) -> Dict[str, Any]:
        tool_func = registry.get(tool_name)
        md = registry.get_metadata(tool_name)
        if tool_func is None or md is None:
            raise ValueError(f"Unknown tool: {tool_name}")

        if not md["safe"] and not self.config.enable_unsafe_tools:
            raise ValueError(f"Unsafe tool '{tool_name}' is not enabled")

        # input schema check
        _check_schema(args, md.get("input_schema") or {}, where=f"tool:{tool_name}:input")

        try:
            if md["async"]:
                raw = await tool_func(**args)
            else:
                raw = tool_func(**args)
        except Exception as e:
            self.logger.error("tool.exec.error", extra={"tool": tool_name, "error": str(e)})
            return {"success": False, "tool": tool_name, "error": str(e)}

        # output schema check
        if self.config.validate_tool_outputs and isinstance(raw, dict):
            _check_schema(raw, md.get("output_schema") or {}, where=f"tool:{tool_name}:output", soft=True)

        return {"success": True, "tool": tool_name, "result": raw}

    # -------------------- registry loaders --------------------

    async def _load_external_tools(self):
        # Placeholder: load external tools from file/db if path configured.
        # Keep no-op for now to avoid I/O at import time.
        return

    async def _register_builtin_tools(self):
        # ---------- math ----------
        self.registry.register(
            "calculator",
            self._tool_calculator_ast,
            description="Safe mathematical calculations (+, -, *, /, %, **, parentheses)",
            input_schema={"expression": "string"},
            output_schema={"result": "number"},
            category="math",
        )
        self.registry.register(
            "statistics",
            self._tool_statistics,
            description="Stat measures over a list",
            input_schema={"values": "array", "operation": "string", "q": "optional"},
            output_schema={"result": "number"},
            category="math",
        )

        # ---------- validation ----------
        self.registry.register(
            "validate_email",
            self._tool_validate_email,
            description="Validate email address format",
            input_schema={"email": "string"},
            output_schema={"valid": "boolean", "reason": "string"},
            category="validation",
        )
        self.registry.register(
            "validate_url",
            self._tool_validate_url,
            description="Validate URL format and scheme",
            input_schema={"url": "string"},
            output_schema={"valid": "boolean", "parsed": "object"},
            category="validation",
        )
        self.registry.register(
            "validate_json",
            self._tool_validate_json,
            description="Validate and parse JSON",
            input_schema={"json_string": "string"},
            output_schema={"valid": "boolean", "parsed": "object", "error": "string"},
            category="validation",
        )

        # ---------- text ----------
        self.registry.register(
            "text_summary",
            self._tool_text_summary,
            description="Count words/sentences/characters/lines",
            input_schema={"text": "string"},
            output_schema={"words": "number", "sentences": "number", "characters": "number", "lines": "number"},
            category="text",
        )
        self.registry.register(
            "extract_numbers",
            self._tool_extract_numbers,
            description="Extract numbers (int/float/scientific) from text",
            input_schema={"text": "string"},
            output_schema={"numbers": "array"},
            category="text",
        )
        self.registry.register(
            "extract_emails",
            self._tool_extract_emails,
            description="Extract emails from text",
            input_schema={"text": "string"},
            output_schema={"emails": "array"},
            category="text",
        )
        self.registry.register(
            "regex_extract",
            self._tool_regex_extract,
            description="Extract regex groups from text",
            input_schema={"text": "string", "pattern": "string", "flags": "optional"},
            output_schema={"matches": "array"},
            category="text",
        )

        # ---------- datetime ----------
        self.registry.register(
            "date_calculator",
            self._tool_date_calculator,
            description="Date diff/add (ISO-8601)",
            input_schema={"operation": "string", "date1": "optional", "date2": "optional", "days": "optional"},
            output_schema={"result": "string"},
            category="datetime",
        )
        self.registry.register(
            "timestamp",
            self._tool_timestamp,
            description="Current timestamp",
            input_schema={},
            output_schema={"timestamp": "number", "iso": "string", "unix": "number"},
            category="datetime",
        )

        # ---------- encoding ----------
        self.registry.register(
            "base64_encode",
            self._tool_base64_encode,
            description="Base64 encode",
            input_schema={"text": "string"},
            output_schema={"encoded": "string"},
            category="encoding",
        )
        self.registry.register(
            "base64_decode",
            self._tool_base64_decode,
            description="Base64 decode",
            input_schema={"encoded": "string"},
            output_schema={"decoded": "string"},
            category="encoding",
        )
        self.registry.register(
            "hash",
            self._tool_hash,
            description="Hash text",
            input_schema={"text": "string", "algorithm": "optional"},
            output_schema={"hash": "string"},
            category="encoding",
        )
        self.registry.register(
            "uuid",
            self._tool_uuid,
            description="Generate a UUID4",
            input_schema={},
            output_schema={"uuid": "string"},
            category="encoding",
        )

        # ---------- API (unsafe) ----------
        if self.config.enable_unsafe_tools:
            self.registry.register(
                "api_call",
                self._tool_api_call,
                description="HTTP API call (mock/dev)",
                input_schema={"url": "string", "method": "optional", "headers": "optional", "body": "optional"},
                output_schema={"status": "number", "body": "object"},
                category="api",
                safe=False,
            )

    # -------------------- built-in tool impls --------------------

    # Safer calculator using AST
    def _tool_calculator_ast(self, expression: str) -> Dict[str, float]:
        import ast
        allowed = {
            ast.Expression, ast.BinOp, ast.UnaryOp, ast.Num, ast.Constant,
            ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.Pow,
            ast.USub, ast.UAdd, ast.Load, ast.FloorDiv,  # // allowed? omit if you wish
            ast.Call, ast.Name  # allow limited math fn calls below
        }
        math_funcs = {"sqrt": math.sqrt, "log": math.log, "ln": math.log, "exp": math.exp, "abs": abs}
        node = ast.parse(expression, mode="eval")

        def _check(n):
            if type(n) not in allowed:
                raise ValueError(f"Unsupported expression element: {type(n).__name__}")
            for child in ast.iter_child_nodes(n):
                _check(child)
        _check(node)

        def _eval(n):
            if isinstance(n, ast.Expression):
                return _eval(n.body)
            if isinstance(n, ast.Constant):
                if isinstance(n.value, (int, float)):
                    return float(n.value)
                raise ValueError("Only numeric constants are allowed")
            if isinstance(n, ast.Num):  # <py3.8 compat>
                return float(n.n)
            if isinstance(n, ast.UnaryOp):
                v = _eval(n.operand)
                return -v if isinstance(n.op, ast.USub) else v
            if isinstance(n, ast.BinOp):
                a, b = _eval(n.left), _eval(n.right)
                if isinstance(n.op, ast.Add):
                    return a + b
                if isinstance(n.op, ast.Sub):
                    return a - b
                if isinstance(n.op, ast.Mult):
                    return a * b
                if isinstance(n.op, ast.Div):
                    return a / b
                if isinstance(n.op, ast.FloorDiv):
                    return a // b
                if isinstance(n.op, ast.Mod):
                    return a % b
                if isinstance(n.op, ast.Pow):
                    return a ** b
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in math_funcs:
                vals = [_eval(arg) for arg in n.args]
                return float(math_funcs[n.func.id](*vals))
            raise ValueError("Invalid expression")
        return {"result": float(_eval(node))}

    def _tool_statistics(self, values: List[float], operation: str, q: Optional[float] = None) -> Dict[str, float]:
        if not isinstance(values, list) or not values:
            raise ValueError("values must be a non-empty list")
        ops = operation.lower()
        if ops == "mean":
            res = statistics.fmean(values)
        elif ops == "median":
            res = statistics.median(values)
        elif ops == "mode":
            try:
                res = statistics.mode(values)
            except statistics.StatisticsError:
                modes = statistics.multimode(values)
                res = modes[0] if modes else float("nan")
        elif ops == "stdev":
            res = statistics.stdev(values) if len(values) > 1 else 0.0
        elif ops == "variance":
            res = statistics.variance(values) if len(values) > 1 else 0.0
        elif ops == "sum":
            res = float(sum(values))
        elif ops == "min":
            res = float(min(values))
        elif ops == "max":
            res = float(max(values))
        elif ops in ("quantile", "percentile"):
            if q is None:
                raise ValueError("q required for quantile/percentile")
            qv = float(q) / (100.0 if ops == "percentile" else 1.0)
            res = float(statistics.quantiles(values, n=1000)[int(qv * 1000) - 1]) if 0 < qv < 1 else float("nan")
        else:
            raise ValueError(f"Unknown operation: {operation}")
        return {"result": float(res)}

    def _tool_validate_email(self, email: str) -> Dict[str, Any]:
        pattern = r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$"
        ok = bool(re.match(pattern, email or ""))
        if ok:
            return {"valid": True, "reason": "valid"}
        reason = "missing @" if "@" not in (email or "") else "invalid format"
        return {"valid": False, "reason": reason}

    def _tool_validate_url(self, url: str) -> Dict[str, Any]:
        try:
            u = urlparse(url)
            valid = bool(u.scheme and u.netloc and u.scheme in self.config.allowed_url_schemes)
            return {
                "valid": valid,
                "parsed": {
                    "scheme": u.scheme, "netloc": u.netloc, "path": u.path,
                    "params": u.params, "query": u.query, "fragment": u.fragment,
                },
            }
        except Exception as e:
            return {"valid": False, "error": str(e)}

    def _tool_validate_json(self, json_string: str) -> Dict[str, Any]:
        try:
            parsed = json.loads(json_string)
            return {"valid": True, "parsed": parsed}
        except json.JSONDecodeError as e:
            return {"valid": False, "error": f"{e.msg} at pos {e.pos}"}

    def _tool_text_summary(self, text: str) -> Dict[str, int]:
        words = len(re.findall(r"\b\w+\b", text or ""))
        sentences = len([s for s in re.split(r"[.!?]+", text or "") if s.strip()])
        chars = len(text or "")
        lines = len((text or "").splitlines())
        return {"words": words, "sentences": sentences, "characters": chars, "lines": lines}

    def _tool_extract_numbers(self, text: str) -> Dict[str, List[float]]:
        pattern = r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?"
        nums = []
        for m in re.findall(pattern, text or ""):
            try:
                nums.append(float(m))
            except Exception:
                pass
        return {"numbers": nums}

    def _tool_extract_emails(self, text: str) -> Dict[str, List[str]]:
        pattern = r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"
        return {"emails": re.findall(pattern, text or "")}

    def _tool_regex_extract(self, text: str, pattern: str, flags: Optional[str] = None) -> Dict[str, Any]:
        f = 0
        if flags:
            if "i" in flags.lower():
                f |= re.IGNORECASE
            if "m" in flags.lower():
                f |= re.MULTILINE
            if "s" in flags.lower():
                f |= re.DOTALL
        matches = [m.groups() or (m.group(0),) for m in re.finditer(pattern, text or "", flags=f)]
        return {"matches": [list(g) for g in matches]}

    def _tool_date_calculator(
        self, operation: str, date1: Optional[str] = None, date2: Optional[str] = None, days: Optional[int] = None
    ) -> Dict[str, Any]:
        if operation == "diff":
            if not date1 or not date2:
                raise ValueError("date1 and date2 required for diff")
            d1 = datetime.fromisoformat(date1)
            d2 = datetime.fromisoformat(date2)
            return {"result": f"{(d2 - d1).days} days"}
        if operation == "add":
            if not date1 or days is None:
                raise ValueError("date1 and days required for add")
            d = datetime.fromisoformat(date1)
            return {"result": (d + timedelta(days=int(days))).isoformat()}
        raise ValueError(f"Unknown operation: {operation}")

    def _tool_timestamp(self) -> Dict[str, Any]:
        now = datetime.utcnow()
        return {"timestamp": now.timestamp(), "iso": now.isoformat(), "unix": int(now.timestamp())}

    def _tool_base64_encode(self, text: str) -> Dict[str, str]:
        return {"encoded": base64.b64encode((text or "").encode()).decode()}

    def _tool_base64_decode(self, encoded: str) -> Dict[str, str]:
        return {"decoded": base64.b64decode((encoded or "").encode()).decode()}

    def _tool_hash(self, text: str, algorithm: str = "sha256") -> Dict[str, str]:
        algos = {"md5": hashlib.md5, "sha1": hashlib.sha1, "sha256": hashlib.sha256, "sha512": hashlib.sha512}
        if algorithm not in algos:
            raise ValueError(f"Unknown algorithm: {algorithm}")
        return {"hash": algos[algorithm]((text or "").encode()).hexdigest()}

    def _tool_uuid(self) -> Dict[str, str]:
        return {"uuid": str(uuid.uuid4())}

    async def _tool_api_call(
        self,
        url: str,
        method: str = "GET",
        headers: Optional[Dict[str, str]] = None,
        body: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        # Mock implementation; in prod use httpx/aiohttp with timeouts/retries
        await asyncio.sleep(0.1)
        return {
            "status": 200,
            "body": {"mock": True, "url": url, "method": method, "body": body or {}},
            "headers": {"content-type": "application/json"},
        }

    # -------------------- API --------------------

    def register_custom_tool(self, name: str, func: Callable, **metadata):
        self.registry.register(name, func, **metadata)
        self.logger.info("tool.register.custom", extra={"tool": name})

    def list_tools(self, category: Optional[str] = None) -> List[Dict[str, Any]]:
        reg = self.registry
        names = reg.list_tools(category, safe_only=not self.config.enable_unsafe_tools)
        out = []
        for n in names:
            md = reg.get_metadata(n) or {}
            out.append({"name": n, "description": md.get("description", ""), "category": md.get("category", ""), "safe": md.get("safe", True)})
        return out

    async def health_check(self) -> Dict[str, Any]:
        base = await super().health_check()
        reg = self.registry
        cats = reg.get_categories()
        by_cat = {c: len(reg.list_tools(c, safe_only=False)) for c in cats}
        base.update({
            "tools": {
                "total": len(reg._tools),
                "categories": cats,
                "by_category": by_cat,
                "unsafe_enabled": self.config.enable_unsafe_tools,
            }
        })
        return base


# --------------------------- helpers ---------------------------

def _dig(context: Dict[str, Any], dotted: str) -> Any:
    cur: Any = context
    for part in (dotted or "").split("."):
        if not part:
            continue
        if isinstance(cur, dict):
            cur = cur.get(part)
        else:
            return None
    return cur

def _assign(ctx: Dict[str, Any], dotted: str, value: Any):
    cur = ctx
    parts = [p for p in dotted.split(".") if p]
    for i, p in enumerate(parts):
        if i == len(parts) - 1:
            cur[p] = value
        else:
            nxt = cur.get(p)
            if not isinstance(nxt, dict):
                nxt = {}
                cur[p] = nxt
            cur = nxt

_TYPE_MAP = {
    "string": str, "number": (int, float), "integer": int, "boolean": bool, "array": list, "object": dict, "optional": object
}

def _check_schema(obj: Dict[str, Any], schema: Dict[str, Any], *, where: str, soft: bool = False):
    """Very small type checker; if soft=True, log warnings instead of raising."""
    for k, t in schema.items():
        if t == "optional" and k not in obj:
            continue
        if k not in obj:
            msg = f"{where}: missing key '{k}'"
            if soft:
                logger.warning(msg); continue
            raise ValueError(msg)
        py = _TYPE_MAP.get(t, object)
        if py is object:
            continue
        if not isinstance(obj[k], py):
            msg = f"{where}: key '{k}' expected {t}, got {type(obj[k]).__name__}"
            if soft:
                logger.warning(msg); continue
            raise ValueError(msg)
