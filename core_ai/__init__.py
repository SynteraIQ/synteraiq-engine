"""
Core AI Module
Provides a clean interface for AI capabilities using LangChain
"""

from .llm import BaseLLM, LLMRequest, LLMResponse, OpenAILLM, BedrockLLM, LiteLLM
from .prompt_manager import (
    BasePromptManager,
    PromptTemplate,
    PromptStatus,
    LocalStoragePromptManager,
    get_prompt_manager,
    create_prompt,
    format_prompt
)

__all__ = [
    "BaseLLM",
    "LLMRequest",
    "LLMResponse", 
    "OpenAILLM",
    "BedrockLLM",
    "LiteLLM",
    "BasePromptManager",
    "PromptTemplate",
    "PromptStatus", 
    "LocalStoragePromptManager",
    "get_prompt_manager",
    "create_prompt",
    "format_prompt"
]
