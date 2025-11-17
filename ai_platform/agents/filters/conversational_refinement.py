"""
Conversational Filter Refinement

Enables natural filter adjustments through conversation:
- "now show only X" → adds filter
- "remove X filter" → removes filter
- "show all" → clears filters
- "only active ones" → adds status=active
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, Optional

from .filter_schemas import get_filter_schema

logger = logging.getLogger(__name__)


class ConversationalRefinement:
    """Detect and apply conversational filter refinements."""

    @staticmethod
    def detect_refinement(message: str, entity_type: str) -> Optional[Dict[str, Any]]:
        """
        Detect if message is a filter refinement request.

        Returns:
            - {"action": "add", "filters": {...}} for additions
            - {"action": "remove", "keys": [...]} for removals
            - {"action": "clear"} for clear all
            - None if not a refinement
        """
        lower = message.lower().strip()

        # Clear all patterns
        if ConversationalRefinement._is_clear_all(lower):
            return {"action": "clear"}

        # Remove specific filter patterns
        removal = ConversationalRefinement._detect_removal(lower, entity_type)
        if removal:
            return {"action": "remove", "keys": removal}

        # Add/modify filter patterns
        addition = ConversationalRefinement._detect_addition(lower, entity_type)
        if addition:
            return {"action": "add", "filters": addition}

        return None

    @staticmethod
    def _is_clear_all(message: str) -> bool:
        """Check if message requests clearing all filters."""
        clear_patterns = [
            r"\bshow all\b",
            r"\bclear (?:all )?filters?\b",
            r"\bremove (?:all )?filters?\b",
            r"\breset filters?\b",
            r"\bno filters?\b",
            r"\bwithout (?:any )?filters?\b",
        ]
        return any(re.search(pattern, message) for pattern in clear_patterns)

    @staticmethod
    def _detect_removal(message: str, entity_type: str) -> Optional[list[str]]:
        """Detect filter removal requests and return filter keys to remove."""
        schema = get_filter_schema(entity_type)
        if not schema:
            return None

        # Pattern: "remove X filter" or "remove X"
        remove_patterns = [
            r"remove (?:the )?(\w+(?: \w+)?) filter",
            r"remove (?:the )?(\w+(?: \w+)?)",
            r"clear (?:the )?(\w+(?: \w+)?) filter",
            r"without (?:the )?(\w+(?: \w+)?)",
        ]

        for pattern in remove_patterns:
            match = re.search(pattern, message)
            if match:
                target = match.group(1).strip()
                # Map friendly names to filter keys
                for filter_key, filter_schema in schema.items():
                    if target in [filter_key.replace("_", " "), filter_schema.description.lower()]:
                        return [filter_schema.key]
                    if filter_schema.aliases:
                        for alias in filter_schema.aliases:
                            if target in alias.lower():
                                return [filter_schema.key]

        return None

    @staticmethod
    def _detect_addition(message: str, entity_type: str) -> Optional[Dict[str, Any]]:
        """Detect filter addition/modification requests."""
        schema = get_filter_schema(entity_type)
        if not schema:
            return None

        additions = {}

        # Pattern: "now show only X" / "only X" / "just X"
        only_patterns = [
            r"(?:now )?(?:show )?only (\w+(?: \w+)?)",
            r"(?:now )?(?:show )?just (\w+(?: \w+)?)",
        ]

        for pattern in only_patterns:
            match = re.search(pattern, message)
            if match:
                value = match.group(1).strip()

                # Try to match to filter values
                for filter_key, filter_schema in schema.items():
                    if filter_schema.values:
                        for schema_value in filter_schema.values:
                            if value.lower() == schema_value.lower():
                                additions[filter_schema.key] = schema_value
                                break

        # Pattern: "add X" / "include X" / "with X"
        add_patterns = [
            r"(?:add|include|with) (?:the )?(\w+(?: \w+)?)",
        ]

        for pattern in add_patterns:
            match = re.search(pattern, message)
            if match:
                value = match.group(1).strip()

                # Try to match to filter values
                for filter_key, filter_schema in schema.items():
                    if filter_schema.values:
                        for schema_value in filter_schema.values:
                            if value.lower() in schema_value.lower():
                                additions[filter_schema.key] = schema_value
                                break

        return additions if additions else None

    @staticmethod
    def apply_refinement(
        current_filters: Dict[str, Any],
        refinement: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Apply refinement to current filters.

        Args:
            current_filters: Currently applied filters
            refinement: Refinement action from detect_refinement()

        Returns:
            Updated filters dict
        """
        action = refinement.get("action")

        if action == "clear":
            return {}

        if action == "remove":
            keys_to_remove = refinement.get("keys", [])
            return {k: v for k, v in current_filters.items() if k not in keys_to_remove}

        if action == "add":
            new_filters = refinement.get("filters", {})
            return {**current_filters, **new_filters}

        return current_filters


def detect_and_apply_refinement(
    message: str,
    entity_type: str,
    current_filters: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    """
    Convenience function to detect and apply refinement in one call.

    Returns:
        Updated filters if refinement detected, None otherwise
    """
    refinement = ConversationalRefinement.detect_refinement(message, entity_type)
    if not refinement:
        return None

    logger.info(
        f"Detected filter refinement: {refinement['action']}",
        extra={
            "entity_type": entity_type,
            "refinement": refinement,
            "current_filters": current_filters,
        }
    )

    updated_filters = ConversationalRefinement.apply_refinement(current_filters, refinement)

    logger.info(
        f"Applied refinement: {current_filters} → {updated_filters}",
        extra={"entity_type": entity_type, "updated_filters": updated_filters}
    )

    return updated_filters

