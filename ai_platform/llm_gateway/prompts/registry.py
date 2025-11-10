"""Prompt and chain registry abstractions for the LLM gateway."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Dict, Optional, Any

DEFAULT_SYSTEM_PROMPTS: Dict[str, str] = {
    "extraction": "You are a data extraction specialist. Extract information accurately and concisely.",
    "analysis": "You are an expert analyst. Provide thorough analysis with supporting evidence.",
    "generation": "You are a creative content generator. Produce high-quality, relevant content.",
    "classification": "You are a classification expert. Categorize items accurately.",
    "summarization": "You are a summarization specialist. Create concise, informative summaries.",
    "validation": "You are a validation expert. Verify data accuracy and consistency.",
    "reasoning": "You are a reasoning specialist. Use step-by-step logic to solve problems.",
    "conversation": "You are a helpful assistant. Engage in natural, informative conversation.",
}

DEFAULT_TEMPERATURES: Dict[str, float] = {
    "extraction": 0.1,
    "classification": 0.1,
    "validation": 0.1,
    "analysis": 0.3,
    "summarization": 0.3,
    "reasoning": 0.5,
    "generation": 0.7,
    "conversation": 0.7,
}

DEFAULT_MAX_TOKENS: Dict[str, int] = {
    "extraction": 2000,
    "classification": 50,
    "validation": 200,
    "summarization": 500,
    "conversation": 500,
    "analysis": 1000,
    "generation": 1000,
    "reasoning": 1500,
}


class PromptRegistry(ABC):
    """Abstract registry interface for prompt templates and task defaults."""

    @abstractmethod
    def get_template(self, name: str) -> str:
        """Return a prompt template string for the given name."""

    def get_system_prompt(self, task_type: str) -> Optional[str]:
        return DEFAULT_SYSTEM_PROMPTS.get(task_type.lower())

    def get_temperature(self, task_type: str) -> float:
        return DEFAULT_TEMPERATURES.get(task_type.lower(), 0.5)

    def get_max_tokens(self, task_type: str) -> int:
        return DEFAULT_MAX_TOKENS.get(task_type.lower(), 500)


class DefaultPromptRegistry(PromptRegistry):
    """Registry with no domain-specific templates."""

    _templates: Dict[str, str]

    def __init__(self, templates: Optional[Dict[str, str]] = None):
        self._templates = templates or {}

    def register_template(self, name: str, template: str) -> None:
        self._templates[name] = template

    def get_template(self, name: str) -> str:
        if name not in self._templates:
            raise KeyError(f"Prompt template '{name}' is not registered")
        return self._templates[name]


class ChainRegistry(ABC):
    """Abstract registry interface for multi-step prompt chains."""

    @abstractmethod
    def get_chain(self, name: str):
        """Return a chain object for the given name."""


class EmptyChainRegistry(ChainRegistry):
    """Chain registry that contains no chains."""

    def get_chain(self, name: str):
        raise KeyError(f"Prompt chain '{name}' is not registered")


class MappedChainRegistry(ChainRegistry):
    """Lightweight registry backed by a dictionary."""

    def __init__(self, chains: Optional[Dict[str, Any]] = None):
        self._chains = chains or {}

    def register_chain(self, name: str, chain: Any) -> None:
        self._chains[name] = chain

    def get_chain(self, name: str):
        if name not in self._chains:
            raise KeyError(f"Prompt chain '{name}' is not registered")
        return self._chains[name]
