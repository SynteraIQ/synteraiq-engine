"""
Text Parser for Various Text Formats
"""

import re
from typing import Any, Dict, List, Union
from .base import ParseResult, OutputFormat


class TextParser:
    """Parser for various text formats (key-value, lists, etc.)"""
    
    def parse_key_value(self, text: str) -> ParseResult:
        """Parse key-value pairs from text"""
        # Patterns for key-value extraction
        patterns = [
            (r"^([^:=\->]+):\s*(.+)$", ":"),      # key: value
            (r"^([^:=\->]+)\s*=\s*(.+)$", "="),   # key = value
            (r"^([^:=\->]+)\s*->\s*(.+)$", "->"), # key -> value
        ]
        
        data = {}
        lines = text.strip().split("\n")
        separator_used = None
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
                
            for pattern, separator in patterns:
                match = re.match(pattern, line)
                if match:
                    key, value = match.groups()
                    key = key.strip()
                    value = value.strip()
                    
                    # Try to parse value as appropriate type
                    parsed_value = self._parse_value(value)
                    data[key] = parsed_value
                    
                    if separator_used is None:
                        separator_used = separator
                    break
        
        if not data:
            return ParseResult(
                success=False,
                error="No key-value pairs found",
                raw_text=text,
                confidence=0.0,
                format=OutputFormat.KEY_VALUE
            )
        
        return ParseResult(
            success=True,
            data=data,
            raw_text=text,
            confidence=1.0,
            format=OutputFormat.KEY_VALUE,
            metadata={
                "separator": separator_used,
                "pair_count": len(data)
            }
        )
    
    def parse_list(self, text: str) -> ParseResult:
        """Parse list items from text"""
        # Patterns for list items
        patterns = [
            r"^\d+\.\s+(.+)",  # 1. item
            r"^-\s+(.+)",      # - item
            r"^\*\s+(.+)",     # * item
            r"^•\s+(.+)",      # • item
            r"^→\s+(.+)",      # → item
            r"^>\s+(.+)",      # > item
        ]
        
        items = []
        lines = text.strip().split("\n")
        list_style = None
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
                
            matched = False
            for i, pattern in enumerate(patterns):
                match = re.match(pattern, line)
                if match:
                    items.append(match.group(1).strip())
                    if list_style is None:
                        list_style = ["numbered", "dash", "asterisk", "bullet", "arrow", "quote"][i]
                    matched = True
                    break
            
            if not matched:
                # If no pattern matches but line is not empty and not a header
                if line and not line.startswith("#"):
                    # Check if it might be a plain list (each line is an item)
                    if len(lines) > 3 and all(l.strip() and not any(re.match(p, l.strip()) for p in patterns) for l in lines[:3]):
                        items.append(line)
                        if list_style is None:
                            list_style = "plain"
        
        if not items:
            return ParseResult(
                success=False,
                error="No list items found",
                raw_text=text,
                confidence=0.0,
                format=OutputFormat.LIST
            )
        
        return ParseResult(
            success=True,
            data=items,
            raw_text=text,
            confidence=1.0,
            format=OutputFormat.LIST,
            metadata={
                "style": list_style,
                "item_count": len(items)
            }
        )
    
    def parse_structured_text(self, text: str) -> ParseResult:
        """Parse semi-structured text with sections and content"""
        lines = text.strip().split("\n")
        sections = {}
        current_section = None
        current_content = []
        
        # Patterns for section headers
        section_patterns = [
            r"^([A-Z][A-Z\s]+):$",           # UPPERCASE HEADER:
            r"^#{1,3}\s+(.+)$",              # ### Markdown Header
            r"^([A-Za-z\s]+):\s*$",          # Regular Header:
            r"^\[([^\]]+)\]$",               # [Header]
            r"^=+\s*([^=]+)\s*=+$",          # === Header ===
        ]
        
        for line in lines:
            # Check if line is a section header
            is_header = False
            for pattern in section_patterns:
                match = re.match(pattern, line.strip())
                if match:
                    # Save previous section
                    if current_section:
                        sections[current_section] = "\n".join(current_content).strip()
                    
                    # Start new section
                    current_section = match.group(1).strip()
                    current_content = []
                    is_header = True
                    break
            
            if not is_header and line.strip():
                current_content.append(line)
        
        # Save last section
        if current_section:
            sections[current_section] = "\n".join(current_content).strip()
        
        if not sections:
            # No sections found, treat as plain text
            return ParseResult(
                success=True,
                data=text,
                raw_text=text,
                confidence=0.5,
                format=OutputFormat.TEXT
            )
        
        return ParseResult(
            success=True,
            data=sections,
            raw_text=text,
            confidence=1.0,
            format=OutputFormat.TEXT,
            metadata={
                "section_count": len(sections),
                "sections": list(sections.keys())
            }
        )
    
    def _parse_value(self, value: str) -> Union[str, int, float, bool, List]:
        """Parse string value to appropriate type"""
        # Check for None/null
        if value.lower() in ("none", "null", "nil"):
            return None
        
        # Try boolean
        if value.lower() in ("true", "yes", "on", "1"):
            return True
        if value.lower() in ("false", "no", "off", "0"):
            return False
        
        # Try number
        try:
            if "." in value or "e" in value.lower():
                return float(value)
            return int(value)
        except ValueError:
            pass
        
        # Check for list (comma-separated)
        if "," in value:
            items = [item.strip() for item in value.split(",")]
            # Parse each item
            return [self._parse_value(item) for item in items if item]
        
        # Check for JSON-like list
        if value.startswith("[") and value.endswith("]"):
            try:
                import json
                return json.loads(value)
            except:
                pass
        
        # Return as string, removing quotes if present
        if (value.startswith('"') and value.endswith('"')) or \
           (value.startswith("'") and value.endswith("'")):
            return value[1:-1]
        
        return value
    
    def parse_csv(self, text: str, delimiter: str = ",") -> ParseResult:
        """Parse CSV-like data"""
        lines = text.strip().split("\n")
        
        if len(lines) < 2:
            return ParseResult(
                success=False,
                error="Need at least header and one data row",
                raw_text=text,
                confidence=0.0
            )
        
        # Parse header
        headers = [h.strip() for h in lines[0].split(delimiter)]
        
        # Parse rows
        rows = []
        for line in lines[1:]:
            if not line.strip():
                continue
            
            values = [v.strip() for v in line.split(delimiter)]
            
            # Handle quoted values
            values = [self._unquote_csv_value(v) for v in values]
            
            if len(values) == len(headers):
                row_dict = dict(zip(headers, values))
                rows.append(row_dict)
        
        if not rows:
            return ParseResult(
                success=False,
                error="No data rows found",
                raw_text=text,
                confidence=0.0
            )
        
        return ParseResult(
            success=True,
            data={
                "headers": headers,
                "rows": rows,
                "row_count": len(rows),
                "column_count": len(headers)
            },
            raw_text=text,
            confidence=1.0,
            metadata={"delimiter": delimiter}
        )
    
    def _unquote_csv_value(self, value: str) -> str:
        """Remove quotes from CSV value if present"""
        if value.startswith('"') and value.endswith('"'):
            # Remove quotes and unescape internal quotes
            return value[1:-1].replace('""', '"')
        return value