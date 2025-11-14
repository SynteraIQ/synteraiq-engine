"""Legacy LLM package retained only for prompt assets.

All runtime code has moved to `ai_platform.llm_gateway`. This package now
exists solely so existing prompt modules (`llm.prompts.*`) remain importable
while we migrate them into the gateway.
"""

__all__ = ["prompts"]