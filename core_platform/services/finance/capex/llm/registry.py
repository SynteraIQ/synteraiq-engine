"""CapEx-specific prompt and chain registries for the LLM gateway."""

from __future__ import annotations

from typing import Optional

from ai_platform.llm_gateway.prompts import PromptRegistry, ChainRegistry, DefaultPromptRegistry, MappedChainRegistry
from llm.prompts.finops import FinOpsPrompts, FinOpsChains


class CapExPromptRegistry(DefaultPromptRegistry):
    """Prompt registry backed by the FinOps CapEx templates."""

    def __init__(self):
        super().__init__(templates={})

    def get_template(self, name: str) -> str:
        return FinOpsPrompts.get_template(name)

    def get_system_prompt(self, task_type: str) -> Optional[str]:
        return super().get_system_prompt(task_type)


class CapExChainRegistry(MappedChainRegistry):
    """Chain registry exposing CapEx-specific prompt chains."""

    def __init__(self):
        super().__init__()
        self.register_chain("capex_approval", FinOpsChains.capex_approval_chain())
        self.register_chain("budget_planning", FinOpsChains.budget_planning_chain())


__all__ = [
    "CapExPromptRegistry",
    "CapExChainRegistry",
]
