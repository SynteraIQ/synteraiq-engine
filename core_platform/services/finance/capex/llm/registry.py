"""CapEx-specific prompt and chain registries for the LLM gateway."""

from __future__ import annotations

import inspect
from typing import Any, Dict, Optional

from ai_platform.llm_gateway.prompts import (
    PromptRegistry,
    ChainRegistry,
    DefaultPromptRegistry,
    MappedChainRegistry,
)
from ai_platform.llm_gateway.prompts.finops_adapter import (
    CapExTemplates,
    CapExApprovalChain,
    AOPTemplates,
)


def _collect_prompt_templates() -> Dict[str, str]:
    """Collect prompt templates from legacy template factories."""

    templates: Dict[str, str] = {}
    template_factories = [CapExTemplates, AOPTemplates]

    for factory_cls in template_factories:
        for name, member in inspect.getmembers(factory_cls):
            if name.startswith("_"):
                continue
            if not callable(member):
                continue
            try:
                signature = inspect.signature(member)
            except (TypeError, ValueError):
                continue
            if signature.parameters:
                continue
            try:
                template = member()
            except Exception:
                continue
            if hasattr(template, "template"):
                template_name = getattr(template, "name", name)
                templates[template_name] = template.template
    return templates


def _build_capex_approval_chain() -> Any:
    return CapExApprovalChain.create_approval_chain()


class CapExPromptRegistry(DefaultPromptRegistry):
    """Prompt registry backed by legacy FinOps CapEx templates."""

    def __init__(self):
        super().__init__(templates=_collect_prompt_templates())

    def get_system_prompt(self, task_type: str) -> Optional[str]:
        return super().get_system_prompt(task_type)


class CapExChainRegistry(MappedChainRegistry):
    """Chain registry exposing CapEx-specific prompt chains."""

    def __init__(self):
        super().__init__()
        self.register_chain("capex_approval", _build_capex_approval_chain())


__all__ = [
    "CapExPromptRegistry",
    "CapExChainRegistry",
]
