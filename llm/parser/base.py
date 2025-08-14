"""
Base Parser Classes and Types
"""

from dataclasses import dataclass
from typing import Any, Dict, Optional
from enum import Enum


class OutputFormat(Enum):
    """Supported output formats"""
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
    """Result of parsing operation"""
    success: bool
    data: Optional[Any] = None
    error: Optional[str] = None
    raw_text: Optional[str] = None
    confidence: float = 1.0
    format: Optional[OutputFormat] = None
    metadata: Dict[str, Any] = None
    
    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


class OutputParser:
    """Main parser that delegates to specialized parsers"""
    
    def __init__(self):
        # Import here to avoid circular imports
        from .json_parser import JSONParser
        from .xml_parser import XMLParser
        from .markdown_parser import MarkdownParser
        from .text_parser import TextParser
        
        self.parsers = {
            OutputFormat.JSON: JSONParser(),
            OutputFormat.XML: XMLParser(),
            OutputFormat.MARKDOWN_TABLE: MarkdownParser(),
            OutputFormat.KEY_VALUE: TextParser(),
            OutputFormat.LIST: TextParser(),
            OutputFormat.TEXT: TextParser(),
        }
    
    def parse(
        self,
        text: str,
        format: OutputFormat,
        schema: Optional[Dict[str, Any]] = None,
        strict: bool = True
    ) -> ParseResult:
        """
        Parse text based on specified format
        
        Args:
            text: Raw text from LLM
            format: Expected output format
            schema: Optional schema for validation
            strict: Whether to fail on validation errors
            
        Returns:
            ParseResult with parsed data or error
        """
        parser = self.parsers.get(format)
        
        if not parser:
            return ParseResult(
                success=False,
                error=f"No parser available for format: {format}",
                raw_text=text,
                confidence=0.0
            )
        
        try:
            if format == OutputFormat.JSON:
                return parser.parse(text, schema, strict)
            elif format == OutputFormat.XML:
                return parser.parse(text)
            elif format == OutputFormat.MARKDOWN_TABLE:
                return parser.parse_table(text)
            elif format == OutputFormat.KEY_VALUE:
                return parser.parse_key_value(text)
            elif format == OutputFormat.LIST:
                return parser.parse_list(text)
            else:  # TEXT
                return ParseResult(
                    success=True,
                    data=text,
                    raw_text=text,
                    format=format
                )
                
        except Exception as e:
            return ParseResult(
                success=False,
                error=str(e),
                raw_text=text,
                confidence=0.0,
                format=format
            )
    
    def auto_detect(self, text: str) -> ParseResult:
        """Auto-detect format and parse accordingly"""
        # Try formats in order of likelihood
        formats_to_try = [
            OutputFormat.JSON,
            OutputFormat.XML,
            OutputFormat.MARKDOWN_TABLE,
            OutputFormat.KEY_VALUE,
            OutputFormat.LIST,
        ]
        
        for format in formats_to_try:
            result = self.parse(text, format, strict=False)
            if result.success and result.confidence > 0.7:
                result.metadata["auto_detected"] = True
                result.metadata["detected_format"] = format.value
                return result
        
        # Default to text
        return ParseResult(
            success=True,
            data=text,
            raw_text=text,
            format=OutputFormat.TEXT,
            metadata={"auto_detected": True, "detected_format": "text"}
        )