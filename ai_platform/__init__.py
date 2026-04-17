"""
SynteraIQ AI Platform (handover build)

Provides simple chat LLM access and CapEx autofill; heavy agent/tool stacks were removed.

Main components:
- llm_gateway: SimpleLLMClient, ChatSimpleGateway, providers, prompts
- autofill: AutofillAgent and field extraction
- core: autofill document parsing (autofill_documents)

Usage:
    from ai_platform.llm_gateway import ChatSimpleGateway, create_chat_llm_client
    from ai_platform.autofill import AutofillAgent
"""

__version__ = "0.1.0"
__author__ = "SynteraIQ AI Platform Team"

__all__: list[str] = []
