"""
Entity extraction component for chat messages.

Extracts key entities from user messages including fiscal years, amounts,
departments, and entity types.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List


class EntityExtractor:
    """
    Extracts structured entities from unstructured chat messages.

    Entities extracted:
    - fiscal_years: FY identifiers (e.g., ["FY2026", "FY2027"])
    - amounts: Budget amounts mentioned
    - departments: Department mentions
    - entity_types: Types of entities (project, proposal, budget, etc.)
    - date_ranges: Date range mentions
    """

    def extract(self, message: str) -> Dict[str, Any]:
        """
        Extract key entities from the message.

        Args:
            message: User's natural language message

        Returns:
            Dictionary with extracted entities
        """
        entities = {
            "fiscal_years": [],
            "amounts": [],
            "departments": [],
            "entity_types": [],
            "date_ranges": []
        }

        message_lower = message.lower()

        # Extract fiscal years
        entities["fiscal_years"] = self._extract_fiscal_years(message_lower)

        # Extract amounts
        entities["amounts"] = self._extract_amounts(message_lower)

        # Extract entity types
        entities["entity_types"] = self._extract_entity_types(message_lower)

        # Remove duplicates
        entities["fiscal_years"] = list(set(entities["fiscal_years"]))
        entities["amounts"] = list(set(entities["amounts"]))
        entities["entity_types"] = list(set(entities["entity_types"]))

        return entities

    def _extract_fiscal_years(self, message_lower: str) -> List[str]:
        """Extract fiscal year references from message."""
        fiscal_years = []

        # Patterns: FY2026, FY 2026, fiscal year 2026, 2026-27, FY26
        fy_patterns = [
            r'\bfy\s*(\d{4})\b',           # FY2026, FY 2026
            r'\bfiscal\s*year\s*(\d{4})\b', # fiscal year 2026
            r'\b(\d{4})-(\d{2,4})\b',      # 2026-27, 2026-2027
            r'\bfy(\d{2})\b'               # FY26
        ]

        for pattern in fy_patterns:
            matches = re.finditer(pattern, message_lower)
            for match in matches:
                if len(match.groups()) == 1:
                    year = match.group(1)
                    if len(year) == 2:
                        year = f"20{year}"
                    fiscal_years.append(f"FY{year}")
                elif len(match.groups()) == 2:
                    # Handle range: 2026-27
                    start_year = match.group(1)
                    end_year = match.group(2)
                    if len(end_year) == 2:
                        end_year = start_year[:2] + end_year
                    fiscal_years.extend([f"FY{start_year}", f"FY{end_year}"])

        return fiscal_years

    def _extract_amounts(self, message_lower: str) -> List[str]:
        """Extract budget amounts from message."""
        amounts = []

        # Patterns: $1M, 1 million, 1000000, 1.5M, etc.
        amount_patterns = [
            r'\$\s*(\d+(?:\.\d+)?)\s*([kmb]?)',           # $1M, $1.5M, $1000
            r'\b(\d+(?:\.\d+)?)\s*(million|lakh|crore)\b', # 1 million, 5 lakh
            r'\b(\d{1,3}(?:,\d{3})+(?:\.\d+)?)\b'         # 1,000,000
        ]

        for pattern in amount_patterns:
            matches = re.finditer(pattern, message_lower)
            for match in matches:
                amounts.append(match.group(0))

        return amounts

    def _extract_entity_types(self, message_lower: str) -> List[str]:
        """Extract entity type keywords from message."""
        entity_types = []

        entity_type_keywords = {
            "project": ["project", "projects"],
            "proposal": ["proposal", "proposals", "capex request"],
            "budget": ["budget", "budgets", "allocation", "allocations"],
            "department": ["department", "dept", "division"],
            "approval": ["approval", "approvals", "workflow"],
            "aop": ["aop", "annual operating plan"]
        }

        for entity_type, keywords in entity_type_keywords.items():
            if any(keyword in message_lower for keyword in keywords):
                entity_types.append(entity_type)

        return entity_types
