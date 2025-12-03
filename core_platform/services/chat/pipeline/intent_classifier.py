"""
Intent classification component for chat messages.

Classifies user intent as conversational or tool-needed using pattern matching.
"""

from __future__ import annotations

from typing import Dict, Any


class IntentClassifier:
    """
    Classifies user message intent using keyword pattern matching.

    Returns:
        "conversational" - Simple question, no tools needed
        "tool_needed" - Data query that requires tools
        "unclear" - Ambiguous, let LLM decide
    """

    # Conversational keywords
    CONVERSATIONAL_KEYWORDS = [
        "what is", "what are", "what does", "how does", "how do",
        "explain", "describe", "tell me about", "difference between",
        "help me understand", "can you explain"
    ]

    # Tool-needed keywords (data queries)
    TOOL_KEYWORDS = [
        "show", "show me", "display", "view", "list", "get", "fetch",
        "find", "search", "retrieve", "give me", "how much", "how many",
        "status", "pending", "calculate", "compare", "total", "sum"
    ]

    # Entity keywords that likely need tools
    ENTITY_KEYWORDS = [
        "budget", "project", "proposal", "approval", "department",
        "fiscal year", "fy", "aop", "capex"
    ]

    def classify(self, message: str, entities: Dict[str, Any]) -> str:
        """
        Classify message intent.

        Args:
            message: User's message
            entities: Extracted entities from EntityExtractor

        Returns:
            Intent classification: "conversational", "tool_needed", or "unclear"
        """
        message_lower = message.lower().strip()

        # Check for conversational patterns
        if any(pattern in message_lower for pattern in self.CONVERSATIONAL_KEYWORDS):
            # But if entities are present, might still need tools
            if not entities.get("fiscal_years") and not entities.get("amounts"):
                return "conversational"

        # Check for tool keywords
        if any(keyword in message_lower for keyword in self.TOOL_KEYWORDS):
            return "tool_needed"

        # Check for entity keywords
        if any(keyword in message_lower for keyword in self.ENTITY_KEYWORDS):
            return "tool_needed"

        # If entities were extracted, likely needs tools
        if entities.get("fiscal_years") or entities.get("entity_types"):
            return "tool_needed"

        # Default to unclear - let LLM decide
        return "unclear"
