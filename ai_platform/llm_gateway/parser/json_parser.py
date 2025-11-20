"""
JSON Parser for LLM Outputs
"""

import json
import re
from typing import Any, Dict, Optional
from .base import ParseResult, OutputFormat


class JSONParser:
    """Specialized JSON parser with error recovery"""

    def parse(
        self,
        text: str,
        schema: Optional[Dict[str, Any]] = None,
        strict: bool = True
    ) -> ParseResult:
        """Parse JSON from text with error recovery"""
        # Try to extract JSON from text
        json_text = self._extract_json(text)

        if not json_text:
            # Try to find JSON-like structure
            json_text = self._find_json_block(text)

        if not json_text:
            return ParseResult(
                success=False,
                error="No JSON found in text",
                raw_text=text,
                confidence=0.0,
                format=OutputFormat.JSON
            )

        try:
            data = json.loads(json_text)

            # Validate against schema if provided
            if schema:
                validation_result = self._validate_schema(data, schema, strict)
                if not validation_result["valid"]:
                    if strict:
                        return ParseResult(
                            success=False,
                            error=f"Schema validation failed: {validation_result['errors']}",
                            data=data,
                            raw_text=text,
                            confidence=0.5,
                            format=OutputFormat.JSON
                        )
                    else:
                        # Return with warnings
                        return ParseResult(
                            success=True,
                            data=data,
                            raw_text=text,
                            confidence=0.7,
                            format=OutputFormat.JSON,
                            metadata={"warnings": validation_result['errors']}
                        )

            return ParseResult(
                success=True,
                data=data,
                raw_text=text,
                confidence=1.0,
                format=OutputFormat.JSON
            )

        except json.JSONDecodeError as e:
            # Try to fix common JSON errors with multiple passes
            fixed = json_text
            max_attempts = 3

            for attempt in range(max_attempts):
                fixed = self._fix_json_errors(fixed)
                if fixed != json_text or attempt == 0:  # Always try at least once
                    try:
                        data = json.loads(fixed)
                        return ParseResult(
                            success=True,
                            data=data,
                            raw_text=text,
                            confidence=0.8 - (attempt * 0.1),  # Lower confidence for more fixes
                            format=OutputFormat.JSON,
                            metadata={"auto_fixed": True, "fix_attempts": attempt + 1}
                        )
                    except json.JSONDecodeError:
                        if attempt < max_attempts - 1:
                            continue  # Try again with more fixes
                        else:
                            # Last attempt failed, try one more aggressive fix
                            fixed = self._aggressive_json_fix(fixed)
                            try:
                                data = json.loads(fixed)
                                return ParseResult(
                                    success=True,
                                    data=data,
                                    raw_text=text,
                                    confidence=0.6,
                                    format=OutputFormat.JSON,
                                    metadata={"auto_fixed": True, "fix_attempts": max_attempts + 1, "aggressive": True}
                                )
                            except:
                                pass

            return ParseResult(
                success=False,
                error=f"JSON decode error: {e}",
                raw_text=text,
                confidence=0.0,
                format=OutputFormat.JSON
            )

    def _extract_json(self, text: str) -> Optional[str]:
        """Extract JSON from text"""
        # Look for JSON between code blocks
        code_block_pattern = r"```(?:json)?\s*\n(.*?)\n```"
        match = re.search(code_block_pattern, text, re.DOTALL)
        if match:
            return match.group(1).strip()

        # Look for JSON starting with { or [
        json_pattern = r"(\{.*?\}|\[.*?\])"
        match = re.search(json_pattern, text, re.DOTALL)
        if match:
            return match.group(1)

        return None

    def _find_json_block(self, text: str) -> Optional[str]:
        """Find JSON-like structure in text using brace matching"""
        start_idx = text.find("{")
        if start_idx == -1:
            start_idx = text.find("[")

        if start_idx == -1:
            return None

        # Find matching closing brace
        brace_count = 0
        in_string = False
        escape_next = False

        for i, char in enumerate(text[start_idx:], start_idx):
            if escape_next:
                escape_next = False
                continue

            if char == "\\":
                escape_next = True
                continue

            if char == '"' and not escape_next:
                in_string = not in_string
                continue

            if not in_string:
                if char in "{[":
                    brace_count += 1
                elif char in "}]":
                    brace_count -= 1
                    if brace_count == 0:
                        return text[start_idx:i+1]

        return None

    def _fix_json_errors(self, json_text: str) -> str:
        """Try to fix common JSON errors including unterminated strings and missing commas"""
        # More aggressive comma fixing - handle multiple patterns
        # Pattern 1: "value" followed by "key" (missing comma between properties)
        json_text = re.sub(r'"\s+"([^"]+)"\s*:', r'", "\1":', json_text)

        # Pattern 2: "value" followed by closing brace/bracket (missing comma before closing)
        json_text = re.sub(r'"\s+([}\]])', r'", \1', json_text)

        # Pattern 3: closing brace/bracket followed by "key" (missing comma after closing)
        json_text = re.sub(r'([}\]])\s+"([^"]+)"\s*:', r'\1, "\2":', json_text)

        # Pattern 4: number/null/true/false followed by "key" (missing comma)
        json_text = re.sub(r'(\d+|null|true|false)\s+"([^"]+)"\s*:', r'\1, "\2":', json_text)

        # Pattern 5: "value" followed by number/null/true/false (missing comma)
        json_text = re.sub(r'"\s+(\d+|null|true|false)(\s*[,\]}])', r'", \1\2', json_text)

        # Pattern 6: } or ] followed by "key" (missing comma after nested object/array)
        json_text = re.sub(r'([}\]])"([^"]+)"\s*:', r'\1, "\2":', json_text)

        # Pattern 7: More specific - "key": "value" "key2" (missing comma between properties)
        json_text = re.sub(r'(":\s*"[^"]*")\s+"([^"]+)"\s*:', r'\1, "\2":', json_text)

        # Pattern 8: "key": value "key2" (missing comma when value is not a string)
        json_text = re.sub(r'(":\s*[^",}\]]+)\s+"([^"]+)"\s*:', r'\1, "\2":', json_text)

        # Fix unterminated strings by closing them at the end of the line or before next quote
        # This handles cases where a string is not properly closed
        lines = json_text.split('\n')
        fixed_lines = []
        for i, line in enumerate(lines):
            # Count unescaped quotes
            quote_count = 0
            escape_next = False
            for char in line:
                if escape_next:
                    escape_next = False
                    continue
                if char == '\\':
                    escape_next = True
                    continue
                if char == '"':
                    quote_count += 1

            # If odd number of quotes, string might be unterminated
            # Try to close it at the end of the line if it looks like a string value
            if quote_count % 2 == 1:
                # Check if this looks like an unterminated string value
                # (not a key, which would have a colon after)
                if ':' in line and line.rstrip().endswith('"'):
                    # This might be a key, skip
                    fixed_lines.append(line)
                elif line.strip().startswith('"') or '":' in line:
                    # Try to close the string
                    if not line.rstrip().endswith('"'):
                        # Add closing quote if not already there
                        fixed_lines.append(line.rstrip() + '"')
                    else:
                        fixed_lines.append(line)
                else:
                    fixed_lines.append(line)
            else:
                fixed_lines.append(line)

        json_text = '\n'.join(fixed_lines)

        # Remove trailing commas
        json_text = re.sub(r",\s*([}\]])", r"\1", json_text)

        # Add missing quotes to keys (but preserve already quoted keys)
        # This regex is more careful to avoid double-quoting
        json_text = re.sub(r'(?<!")(\b\w+)\b(?!")(\s*):', r'"\1"\2:', json_text)

        # Fix single quotes (but preserve escaped quotes)
        # Only replace single quotes that are likely string delimiters
        json_text = re.sub(r"(?<=[:\[\{,]\s)'([^']*)'", r'"\1"', json_text)

        # Remove comments
        json_text = re.sub(r'//.*$', '', json_text, flags=re.MULTILINE)
        json_text = re.sub(r'/\*.*?\*/', '', json_text, flags=re.DOTALL)

        # Fix common typos
        json_text = json_text.replace("True", "true")
        json_text = json_text.replace("False", "false")
        json_text = json_text.replace("None", "null")

        return json_text

    def _aggressive_json_fix(self, json_text: str) -> str:
        """
        Aggressive JSON fixing as a last resort.
        This method attempts more aggressive fixes when standard fixes fail.
        """
        # Try to extract just the JSON object/array by finding matching braces
        start_idx = json_text.find('{')
        if start_idx == -1:
            start_idx = json_text.find('[')
        
        if start_idx != -1:
            # Find the matching closing brace/bracket more carefully
            brace_count = 0
            in_string = False
            escape_next = False
            
            for i, char in enumerate(json_text[start_idx:], start_idx):
                if escape_next:
                    escape_next = False
                    continue
                
                if char == '\\':
                    escape_next = True
                    continue
                
                if char == '"' and not escape_next:
                    in_string = not in_string
                    continue
                
                if not in_string:
                    if char in '{[':
                        brace_count += 1
                    elif char in '}]':
                        brace_count -= 1
                        if brace_count == 0:
                            json_text = json_text[start_idx:i+1]
                            break
            
            # If we didn't find a match, try to close it manually
            if brace_count > 0:
                # Try to close unclosed braces
                for _ in range(brace_count):
                    if json_text.rstrip().endswith('}'):
                        json_text += '}'
                    elif json_text.rstrip().endswith(']'):
                        json_text += ']'
                    else:
                        json_text += '}'
        
        # More aggressive string fixing - try to balance quotes
        # If odd number of quotes, try to close the last string
        quote_count = json_text.count('"') - json_text.count('\\"')
        if quote_count % 2 == 1:
            # Find the last quote and see if we need to close it
            last_quote_idx = json_text.rfind('"')
            if last_quote_idx != -1:
                # Check if it's likely an unclosed string
                remaining = json_text[last_quote_idx+1:].strip()
                if remaining and not remaining.startswith((':','}',']',',')):
                    # Might be an unclosed string, try to close it
                    json_text = json_text[:last_quote_idx+1] + '"' + json_text[last_quote_idx+1:]
        
        # Try to fix common structural issues
        # Remove any content before first { or [
        if '{' in json_text:
            json_text = json_text[json_text.find('{'):]
        elif '[' in json_text:
            json_text = json_text[json_text.find('['):]
        
        # Remove any content after last } or ]
        if '}' in json_text:
            last_brace = json_text.rfind('}')
            json_text = json_text[:last_brace+1]
        elif ']' in json_text:
            last_bracket = json_text.rfind(']')
            json_text = json_text[:last_bracket+1]
        
        # Final cleanup - remove any trailing garbage
        json_text = json_text.strip()
        
        return json_text

    def _validate_schema(
        self,
        data: Any,
        schema: Dict[str, Any],
        strict: bool
    ) -> Dict[str, Any]:
        """Validate data against schema"""
        errors = []

        # Simple validation - check required fields
        if "required" in schema:
            for field in schema["required"]:
                if isinstance(data, dict) and field not in data:
                    errors.append(f"Missing required field: {field}")

        # Check types if specified
        if "properties" in schema and isinstance(data, dict):
            for field, field_schema in schema["properties"].items():
                if field in data and "type" in field_schema:
                    expected_type = field_schema["type"]
                    actual_type = type(data[field]).__name__

                    # Simple type mapping
                    type_map = {
                        "string": "str",
                        "number": ("int", "float"),
                        "integer": "int",
                        "boolean": "bool",
                        "array": "list",
                        "object": "dict",
                        "null": "NoneType"
                    }

                    expected = type_map.get(expected_type, expected_type)
                    if isinstance(expected, tuple):
                        if actual_type not in expected:
                            errors.append(
                                f"Field '{field}' type mismatch: "
                                f"expected {expected_type}, got {actual_type}"
                            )
                    elif actual_type != expected:
                        errors.append(
                            f"Field '{field}' type mismatch: "
                            f"expected {expected_type}, got {actual_type}"
                        )

                # Check enum values
                if "enum" in field_schema and field in data:
                    if data[field] not in field_schema["enum"]:
                        errors.append(
                            f"Field '{field}' value not in allowed values: {field_schema['enum']}"
                        )

                # Check nested objects
                if "properties" in field_schema and field in data and isinstance(data[field], dict):
                    nested_result = self._validate_schema(data[field], field_schema, strict)
                    if not nested_result["valid"]:
                        errors.extend([f"{field}.{e}" for e in nested_result["errors"]])

        return {
            "valid": len(errors) == 0,
            "errors": errors
        }

    def parse_streaming(self, text_stream) -> ParseResult:
        """Parse JSON from a streaming response"""
        buffer = ""

        for chunk in text_stream:
            buffer += chunk
            # Try to parse when we might have complete JSON
            if buffer.count("{") == buffer.count("}") and buffer.count("[") == buffer.count("]"):
                result = self.parse(buffer)
                if result.success:
                    return result

        # Final attempt
        return self.parse(buffer)
