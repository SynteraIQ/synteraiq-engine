"""
Workflow hooks and event handling.

Minimal implementation for workflow lifecycle hooks.
"""
from typing import Dict, Any, List, Optional, Callable
from dataclasses import dataclass
from enum import Enum
import asyncio
import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


class HookType(str, Enum):
    """Types of workflow hooks."""
    ON_START = "on_start"
    ON_COMPLETE = "on_complete"
    ON_ERROR = "on_error"
    ON_STEP_START = "on_step_start"
    ON_STEP_COMPLETE = "on_step_complete"
    ON_STEP_ERROR = "on_step_error"
    ON_APPROVAL = "on_approval"
    ON_REJECTION = "on_rejection"


@dataclass
class HookConfig:
    """Configuration for a workflow hook."""
    type: str  # "notification", "audit_log", "webhook", etc.
    config: Dict[str, Any]
    async_execution: bool = True
    timeout_ms: int = 5000
    
    async def execute(self, context: Dict[str, Any]) -> bool:
        """Execute the hook."""
        logger.info(f"[MOCK] Executing hook: {self.type}")
        
        if self.type == "notification":
            await self._send_notification(context)
        elif self.type == "audit_log":
            await self._write_audit_log(context)
        elif self.type == "webhook":
            await self._call_webhook(context)
        else:
            logger.warning(f"Unknown hook type: {self.type}")
        
        return True
    
    async def _send_notification(self, context: Dict):
        """Send notification (mock)."""
        template = self.config.get("template", "default")
        recipients = self.config.get("recipients", [])
        logger.info(f"  Sending {template} notification to {recipients}")
        await asyncio.sleep(0.1)  # Simulate work
    
    async def _write_audit_log(self, context: Dict):
        """Write audit log (mock)."""
        level = self.config.get("level", "info")
        logger.info(f"  Writing audit log at level {level}")
        await asyncio.sleep(0.05)  # Simulate work
    
    async def _call_webhook(self, context: Dict):
        """Call webhook (mock)."""
        url = self.config.get("url", "")
        logger.info(f"  Calling webhook: {url}")
        await asyncio.sleep(0.2)  # Simulate work


class HookManager:
    """Manages workflow hooks execution."""
    
    def __init__(self, hooks_config: Dict[str, List[Dict]] = None):
        self.hooks: Dict[HookType, List[HookConfig]] = {}
        self.execution_history: List[Dict] = []
        
        if hooks_config:
            self._parse_hooks(hooks_config)
    
    def _parse_hooks(self, hooks_config: Dict[str, List[Dict]]):
        """Parse hooks configuration."""
        for hook_type_str, hook_list in hooks_config.items():
            try:
                hook_type = HookType(hook_type_str)
                self.hooks[hook_type] = [
                    HookConfig(
                        type=hook["type"],
                        config=hook.get("config", {}),
                        async_execution=hook.get("async", True),
                        timeout_ms=hook.get("timeout_ms", 5000)
                    )
                    for hook in hook_list
                ]
            except ValueError:
                logger.warning(f"Unknown hook type: {hook_type_str}")
    
    async def trigger(self, hook_type: HookType, context: Dict[str, Any]):
        """
        Trigger hooks for a specific event.
        
        Args:
            hook_type: Type of hook to trigger
            context: Context data for the hook
        """
        hooks = self.hooks.get(hook_type, [])
        
        if not hooks:
            return
        
        logger.info(f"Triggering {len(hooks)} hooks for {hook_type.value}")
        
        for hook in hooks:
            try:
                start_time = datetime.now(timezone.utc)
                
                if hook.async_execution:
                    # Fire and forget
                    asyncio.create_task(self._execute_hook(hook, context))
                else:
                    # Wait for completion
                    await self._execute_hook(hook, context)
                
                self.execution_history.append({
                    "hook_type": hook_type.value,
                    "hook_config": hook.type,
                    "timestamp": start_time.isoformat(),
                    "success": True
                })
                
            except Exception as e:
                logger.error(f"Hook execution failed: {str(e)}")
                self.execution_history.append({
                    "hook_type": hook_type.value,
                    "hook_config": hook.type,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "success": False,
                    "error": str(e)
                })
    
    async def _execute_hook(self, hook: HookConfig, context: Dict[str, Any]):
        """Execute a single hook with timeout."""
        try:
            await asyncio.wait_for(
                hook.execute(context),
                timeout=hook.timeout_ms / 1000.0
            )
        except asyncio.TimeoutError:
            logger.warning(f"Hook {hook.type} timed out after {hook.timeout_ms}ms")
            raise
    
    def get_execution_history(self) -> List[Dict]:
        """Get hook execution history."""
        return self.execution_history


# Dynamic step resolution
class DynamicStepResolver:
    """Resolves dynamic step configuration at runtime."""
    
    @staticmethod
    async def resolve_step(step_definition: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Resolve dynamic step configuration.
        
        Args:
            step_definition: Step definition with potential resolvers
            context: Runtime context
            
        Returns:
            Resolved step definition
        """
        resolved = step_definition.copy()
        
        # Check for resolver
        if "resolver" in step_definition:
            resolver = step_definition["resolver"]
            resolver_type = resolver.get("type", "function")
            
            if resolver_type == "function":
                resolved_values = await DynamicStepResolver._resolve_function(
                    resolver.get("name"),
                    resolver.get("inputs", {}),
                    context
                )
                resolved.update(resolved_values)
            elif resolver_type == "template":
                resolved_values = await DynamicStepResolver._resolve_template(
                    resolver.get("template"),
                    context
                )
                resolved.update(resolved_values)
        
        # Resolve template variables in inputs
        if "inputs" in resolved:
            resolved["inputs"] = await DynamicStepResolver._resolve_variables(
                resolved["inputs"],
                context
            )
        
        return resolved
    
    @staticmethod
    async def _resolve_function(func_name: str, inputs: Dict, context: Dict) -> Dict:
        """Resolve using a function (mock)."""
        logger.info(f"[MOCK] Resolving with function: {func_name}")
        
        # Mock implementations
        if func_name == "get_approvers_by_amount":
            amount = inputs.get("amount", 0)
            if amount > 1000000:
                return {"approvers": ["cfo@example.com", "ceo@example.com"]}
            elif amount > 100000:
                return {"approvers": ["finance_director@example.com"]}
            else:
                return {"approvers": ["finance_manager@example.com"]}
        
        return {}
    
    @staticmethod
    async def _resolve_template(template: str, context: Dict) -> Dict:
        """Resolve using a template (mock)."""
        logger.info(f"[MOCK] Resolving with template: {template}")
        # In production, would fetch and apply template
        return {}
    
    @staticmethod
    async def _resolve_variables(data: Any, context: Dict) -> Any:
        """Resolve template variables in data."""
        if isinstance(data, str):
            # Simple variable replacement
            if data.startswith("{{") and data.endswith("}}"):
                var_path = data[2:-2].strip()
                return DynamicStepResolver._get_nested_value(context, var_path)
            return data
        elif isinstance(data, dict):
            return {
                k: await DynamicStepResolver._resolve_variables(v, context)
                for k, v in data.items()
            }
        elif isinstance(data, list):
            return [
                await DynamicStepResolver._resolve_variables(item, context)
                for item in data
            ]
        return data
    
    @staticmethod
    def _get_nested_value(data: Dict, path: str) -> Any:
        """Get nested value from dictionary using dot notation."""
        keys = path.split(".")
        value = data
        for key in keys:
            if isinstance(value, dict):
                value = value.get(key)
            else:
                return None
        return value


# Security context
@dataclass
class SecurityContext:
    """Security context for workflow execution."""
    user_id: str
    tenant_id: str
    permissions: List[str]
    data_classification: str = "internal"  # public, internal, confidential, restricted
    audit_required: bool = True
    encryption_required: bool = False
    
    def has_permission(self, permission: str) -> bool:
        """Check if user has specific permission."""
        return permission in self.permissions
    
    def validate_data_access(self, classification: str) -> bool:
        """Validate if user can access data of given classification."""
        levels = ["public", "internal", "confidential", "restricted"]
        user_level = levels.index(self.data_classification)
        required_level = levels.index(classification)
        return user_level >= required_level
    
    def to_dict(self) -> Dict:
        """Convert to dictionary."""
        return {
            "user_id": self.user_id,
            "tenant_id": self.tenant_id,
            "permissions": self.permissions,
            "data_classification": self.data_classification,
            "audit_required": self.audit_required,
            "encryption_required": self.encryption_required
        }