"""
Filter Extractor

Uses LLM to parse natural language queries into structured filters.
"""

import json
import logging
import re
from typing import Any, Dict, Optional
from datetime import datetime, timedelta

from .filter_schemas import get_filter_schema, get_filter_descriptions, FilterType

logger = logging.getLogger(__name__)


class FilterExtractor:
    """Extract structured filters from natural language queries."""
    
    def __init__(self, llm_client=None):
        """Initialize with optional LLM client."""
        self._llm_client = llm_client
    
    async def extract(
        self,
        message: str,
        entity_type: str,
        conversation_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Extract filters from natural language message.
        
        Args:
            message: User's natural language query
            entity_type: Entity type (users, proposals, etc.)
            conversation_context: Optional context for refinement
        
        Returns:
            Dictionary of extracted filters
        """
        # Get filter schema for this entity
        schema = get_filter_schema(entity_type)
        if not schema:
            logger.warning(f"No filter schema found for entity type: {entity_type}")
            return {}
        
        # Start with rule-based extraction (fast, deterministic)
        filters = self._extract_with_rules(message, schema, entity_type)
        
        # If LLM client available and message is complex, use LLM for validation/enhancement
        if self._llm_client and self._is_complex_query(message):
            llm_filters = await self._extract_with_llm(message, entity_type, schema)
            # Merge LLM results, preferring LLM for ambiguous cases
            filters = {**filters, **llm_filters}
        
        # Apply conversation context (refinements)
        if conversation_context and conversation_context.get("active_filters"):
            previous_filters = conversation_context["active_filters"].get("filters", {})
            filters = self._merge_with_context(filters, previous_filters, message)
        
        # Validate and normalize
        filters = self._validate_filters(filters, schema)
        
        logger.info(
            f"Extracted filters for {entity_type}",
            extra={"entity_type": entity_type, "filters": filters, "message_length": len(message)}
        )
        
        return filters
    
    def _extract_with_rules(
        self,
        message: str,
        schema: Dict[str, Any],
        entity_type: str,
    ) -> Dict[str, Any]:
        """Extract filters using pattern matching rules."""
        filters = {}
        lower_message = message.lower()
        
        # Status filters
        if "status" in schema:
            status_schema = schema["status"]
            if status_schema.values:
                for status_value in status_schema.values:
                    if status_value.lower() in lower_message:
                        filters[status_schema.key] = status_value
                        break
        
        # Department filters
        if "department" in schema or "department_name" in [s.key for s in schema.values()]:
            dept_patterns = [
                r"(?:in|from|for)\s+(\w+(?:\s+\w+)?)\s+(?:department|dept)",
                r"department\s+(?:is\s+)?(\w+(?:\s+\w+)?)",
            ]
            for pattern in dept_patterns:
                match = re.search(pattern, lower_message, re.IGNORECASE)
                if match:
                    dept_name = match.group(1).strip().title()
                    # Find the right key for department
                    for filter_key, filter_schema in schema.items():
                        if "department" in filter_key.lower() or (filter_schema.aliases and any("department" in alias for alias in filter_schema.aliases)):
                            filters[filter_schema.key] = dept_name
                            break
                    break
        
        # "My" filters (created_by_me, my_approvals)
        if any("my" in alias.lower() for f in schema.values() if f.aliases for alias in f.aliases):
            if re.search(r"\b(my|mine|created by me|assigned to me)\b", lower_message):
                for filter_key, filter_schema in schema.items():
                    if filter_schema.type == FilterType.BOOLEAN and filter_schema.aliases:
                        if any("my" in alias.lower() for alias in filter_schema.aliases):
                            filters[filter_schema.key] = True
                            break
        
        # Date filters (today, this week, etc.)
        if "date" in schema or "start_date" in [s.key for s in schema.values()]:
            date_mappings = {
                "today": "today",
                "yesterday": "yesterday",
                "this week": "7_days_ago",
                "last week": "7_days_ago",
                "this month": "30_days_ago",
                "last month": "30_days_ago",
            }
            for phrase, value in date_mappings.items():
                if phrase in lower_message:
                    for filter_key, filter_schema in schema.items():
                        if filter_schema.type == FilterType.DATE:
                            filters[filter_schema.key] = value
                            break
                    break
        
        # Priority filters
        if "priority" in schema:
            priority_schema = schema["priority"]
            if priority_schema.values:
                for priority_value in priority_schema.values:
                    if priority_value.lower() in lower_message:
                        filters[priority_schema.key] = priority_value
                        break
        
        # Role filters
        if "role" in schema or "role_name" in [s.key for s in schema.values()]:
            role_patterns = [
                r"(?:with role|role is|has role)\s+(\w+(?:\s+\w+)?)",
                r"(\w+)\s+role",
            ]
            for pattern in role_patterns:
                match = re.search(pattern, lower_message, re.IGNORECASE)
                if match:
                    role_name = match.group(1).strip().title()
                    for filter_key, filter_schema in schema.items():
                        if "role" in filter_key.lower() or (filter_schema.aliases and any("role" in alias for alias in filter_schema.aliases)):
                            filters[filter_schema.key] = role_name
                            break
                    break
        
        # Search term (fallback for any unmatched text)
        if "search" in schema or "search_term" in [s.key for s in schema.values()]:
            # Extract potential search terms (names, quotes)
            quoted_match = re.search(r'"([^"]+)"', message)
            if quoted_match:
                for filter_key, filter_schema in schema.items():
                    if filter_schema.type == FilterType.STRING and "search" in filter_key.lower():
                        filters[filter_schema.key] = quoted_match.group(1)
                        break
        
        return filters
    
    async def _extract_with_llm(
        self,
        message: str,
        entity_type: str,
        schema: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Extract filters using LLM (for complex queries)."""
        # TODO: Implement LLM-based extraction for ambiguous cases
        # For now, return empty dict (rule-based extraction is primary)
        return {}
    
    def _is_complex_query(self, message: str) -> bool:
        """Determine if query is complex enough to warrant LLM extraction."""
        # Simple heuristic: complex if > 10 words or has multiple filters
        word_count = len(message.split())
        has_multiple_conditions = len(re.findall(r"\b(and|or|but|with|without)\b", message.lower())) > 0
        return word_count > 10 or has_multiple_conditions
    
    def _merge_with_context(
        self,
        new_filters: Dict[str, Any],
        previous_filters: Dict[str, Any],
        message: str,
    ) -> Dict[str, Any]:
        """Merge new filters with previous context for conversational refinement."""
        lower_message = message.lower()
        
        # If message says "remove" or "clear", remove specific filters
        if "remove" in lower_message or "clear" in lower_message:
            # Keep previous filters except those mentioned
            for key in list(previous_filters.keys()):
                if key.lower() in lower_message or key.replace("_", " ").lower() in lower_message:
                    previous_filters.pop(key, None)
            return {**previous_filters, **new_filters}
        
        # If message says "show all", clear related filters
        if "show all" in lower_message or "all" in lower_message:
            # Clear filters that seem to be negated
            for key in list(previous_filters.keys()):
                if key.lower() in lower_message:
                    previous_filters.pop(key, None)
            return {**previous_filters, **new_filters}
        
        # Default: merge (new filters override previous)
        return {**previous_filters, **new_filters}
    
    def _validate_filters(
        self,
        filters: Dict[str, Any],
        schema: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Validate and normalize filter values."""
        validated = {}
        
        for key, value in filters.items():
            # Find schema for this key
            filter_schema = None
            for schema_key, schema_obj in schema.items():
                if schema_obj.key == key:
                    filter_schema = schema_obj
                    break
            
            if not filter_schema:
                # Unknown filter, skip
                logger.warning(f"Unknown filter key: {key}")
                continue
            
            # Validate based on type
            if filter_schema.type == FilterType.ENUM:
                if filter_schema.values and value.lower() in [v.lower() for v in filter_schema.values]:
                    # Normalize to schema value
                    for schema_value in filter_schema.values:
                        if schema_value.lower() == value.lower():
                            validated[key] = schema_value
                            break
            elif filter_schema.type == FilterType.BOOLEAN:
                validated[key] = bool(value)
            elif filter_schema.type == FilterType.NUMBER:
                try:
                    validated[key] = int(value) if isinstance(value, str) else value
                except (ValueError, TypeError):
                    logger.warning(f"Invalid number for {key}: {value}")
            else:
                # String, UUID, Date - pass through
                validated[key] = value
        
        return validated


# Convenience function
async def extract_filters(
    message: str,
    entity_type: str,
    conversation_context: Optional[Dict[str, Any]] = None,
    llm_client=None,
) -> Dict[str, Any]:
    """
    Extract filters from a natural language message.
    
    Args:
        message: User's query
        entity_type: Entity type (users, proposals, etc.)
        conversation_context: Optional conversation context
        llm_client: Optional LLM client for complex queries
    
    Returns:
        Dictionary of extracted filters
    """
    extractor = FilterExtractor(llm_client)
    return await extractor.extract(message, entity_type, conversation_context)

