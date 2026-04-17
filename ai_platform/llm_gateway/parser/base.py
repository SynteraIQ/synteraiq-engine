"""
Minimal parser types for the slim LLM gateway (simple chat + autofill).
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Optional


class OutputFormat(Enum):
    """Supported output formats (subset retained for JSON structured responses)."""

    JSON = "json"
    XML = "xml"
    MARKDOWN_TABLE = "markdown_table"
    KEY_VALUE = "key_value"
    LIST = "list"
    TEXT = "text"
    YAML = "yaml"
    CSV = "csv"


@dataclass
class ParseResult:
    """Result of parsing operation."""

    success: bool
    data: Optional[Any] = None
    error: Optional[str] = None
    raw_text: Optional[str] = None
    confidence: float = 1.0
    format: Optional[OutputFormat] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
