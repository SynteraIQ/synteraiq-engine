"""
Context building component for chat messages.

Manages context budget and builds message context for LLM calls.
"""

from __future__ import annotations

from typing import List, Dict, Any, Optional


class ContextBuilder:
    """
    Builds conversation context with token budget management.

    Manages how much context to include based on token limits.
    """

    def __init__(
        self,
        max_total_tokens: int = 6000,
        response_reserve: int = 2000
    ):
        """
        Initialize context builder.

        Args:
            max_total_tokens: Maximum tokens for entire context
            response_reserve: Tokens reserved for response
        """
        self.max_total_tokens = max_total_tokens
        self.response_reserve = response_reserve
        self.available_tokens = max_total_tokens - response_reserve

    def build_context(
        self,
        system_prompt: str,
        current_message: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        additional_context: Optional[str] = None
    ) -> List[Dict[str, str]]:
        """
        Build context messages with budget management.

        Args:
            system_prompt: System instructions
            current_message: Current user message
            conversation_history: Previous messages
            additional_context: Extra context to include

        Returns:
            List of messages for LLM API
        """
        messages = []

        # Estimate tokens (rough: 1 token ≈ 4 characters)
        def estimate_tokens(text: str) -> int:
            return len(text) // 4

        tokens_used = 0

        # Add system prompt (critical)
        system_tokens = estimate_tokens(system_prompt)
        messages.append({"role": "system", "content": system_prompt})
        tokens_used += system_tokens

        # Add conversation history (if space available)
        if conversation_history and tokens_used < self.available_tokens:
            remaining = self.available_tokens - tokens_used
            
            # Add recent messages that fit in budget
            for msg in reversed(conversation_history):
                msg_tokens = estimate_tokens(msg.get("content", ""))
                if tokens_used + msg_tokens > self.available_tokens:
                    break
                messages.insert(1, msg)  # Insert after system prompt
                tokens_used += msg_tokens

        # Add additional context (if provided and space available)
        if additional_context and tokens_used < self.available_tokens:
            context_tokens = estimate_tokens(additional_context)
            if tokens_used + context_tokens <= self.available_tokens:
                messages.append({"role": "system", "content": additional_context})
                tokens_used += context_tokens

        # Add current message (always included)
        messages.append({"role": "user", "content": current_message})
        tokens_used += estimate_tokens(current_message)

        return messages

    def estimate_tokens(self, text: str) -> int:
        """
        Estimate token count for text.

        Args:
            text: Text to estimate

        Returns:
            Estimated token count (rough approximation)
        """
        return len(text) // 4
