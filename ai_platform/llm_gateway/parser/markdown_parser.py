"""
Markdown Parser for LLM Outputs
"""

import re
from typing import Any, Dict, List, Optional
from .base import ParseResult, OutputFormat


class MarkdownParser:
    """Parser for Markdown formatted content"""
    
    def parse_table(self, text: str) -> ParseResult:
        """Parse markdown table from text"""
        lines = text.strip().split("\n")
        
        # Find table lines (contain |)
        table_lines = [l for l in lines if "|" in l]
        
        if len(table_lines) < 3:  # Need header, separator, and at least one row
            return ParseResult(
                success=False,
                error="No valid markdown table found (need at least header, separator, and one data row)",
                raw_text=text,
                confidence=0.0,
                format=OutputFormat.MARKDOWN_TABLE
            )
        
        # Parse header
        header_line = table_lines[0]
        headers = [h.strip() for h in header_line.split("|") if h.strip()]
        
        # Verify separator line
        separator_line = table_lines[1]
        if not re.match(r'^[\s\|:\-]+$', separator_line):
            return ParseResult(
                success=False,
                error="Invalid table separator line",
                raw_text=text,
                confidence=0.0,
                format=OutputFormat.MARKDOWN_TABLE
            )
        
        # Parse alignment from separator
        alignments = self._parse_alignment(separator_line)
        
        # Parse rows
        rows = []
        for line in table_lines[2:]:
            if not line.strip():
                continue
            
            cells = [c.strip() for c in line.split("|")]
            # Remove empty first/last cells from | at line edges
            if cells and not cells[0]:
                cells = cells[1:]
            if cells and not cells[-1]:
                cells = cells[:-1]
            
            if len(cells) == len(headers):
                row_dict = dict(zip(headers, cells))
                rows.append(row_dict)
            elif len(cells) > 0:
                # Handle mismatched columns
                row_dict = {}
                for i, header in enumerate(headers):
                    if i < len(cells):
                        row_dict[header] = cells[i]
                    else:
                        row_dict[header] = ""
                rows.append(row_dict)
        
        if not rows:
            return ParseResult(
                success=False,
                error="No data rows found in table",
                raw_text=text,
                confidence=0.0,
                format=OutputFormat.MARKDOWN_TABLE
            )
        
        return ParseResult(
            success=True,
            data={
                "headers": headers,
                "rows": rows,
                "alignments": alignments,
                "row_count": len(rows),
                "column_count": len(headers)
            },
            raw_text=text,
            confidence=1.0,
            format=OutputFormat.MARKDOWN_TABLE
        )
    
    def _parse_alignment(self, separator_line: str) -> List[str]:
        """Parse column alignment from separator line"""
        parts = separator_line.split("|")
        alignments = []
        
        for part in parts:
            part = part.strip()
            if not part or not re.match(r'^:?-+:?$', part):
                continue
            
            if part.startswith(":") and part.endswith(":"):
                alignments.append("center")
            elif part.endswith(":"):
                alignments.append("right")
            else:
                alignments.append("left")
        
        return alignments
    
    def parse_list(self, text: str) -> ParseResult:
        """Parse markdown list (ordered or unordered)"""
        lines = text.strip().split("\n")
        
        # Pattern for different list styles
        list_patterns = [
            (r'^(\d+)\.\s+(.+)', "ordered"),      # 1. item
            (r'^-\s+(.+)', "unordered"),          # - item
            (r'^\*\s+(.+)', "unordered"),         # * item
            (r'^\+\s+(.+)', "unordered"),         # + item
        ]
        
        items = []
        list_type = None
        current_indent = 0
        
        for line in lines:
            if not line.strip():
                continue
            
            # Calculate indentation
            indent = len(line) - len(line.lstrip())
            
            # Try each pattern
            for pattern, ltype in list_patterns:
                match = re.match(pattern, line.strip())
                if match:
                    if list_type is None:
                        list_type = ltype
                    
                    if ltype == "ordered":
                        item_text = match.group(2)
                        item_number = int(match.group(1))
                        items.append({
                            "text": item_text,
                            "number": item_number,
                            "indent": indent // 2,  # Convert spaces to indent level
                            "type": "ordered"
                        })
                    else:
                        item_text = match.group(1)
                        items.append({
                            "text": item_text,
                            "indent": indent // 2,
                            "type": "unordered"
                        })
                    break
        
        if not items:
            return ParseResult(
                success=False,
                error="No list items found",
                raw_text=text,
                confidence=0.0,
                format=OutputFormat.LIST
            )
        
        # Build hierarchical structure if needed
        if any(item["indent"] > 0 for item in items):
            structured_items = self._build_hierarchy(items)
        else:
            structured_items = [item["text"] for item in items]
        
        return ParseResult(
            success=True,
            data={
                "items": structured_items,
                "type": list_type,
                "count": len(items)
            },
            raw_text=text,
            confidence=1.0,
            format=OutputFormat.LIST
        )
    
    def _build_hierarchy(self, items: List[Dict]) -> List[Any]:
        """Build hierarchical structure from indented items"""
        result = []
        stack = [(result, -1)]  # (container, indent_level)
        
        for item in items:
            indent = item["indent"]
            
            # Pop stack until we find parent level
            while stack and stack[-1][1] >= indent:
                stack.pop()
            
            # Add item to current level
            if indent == 0:
                result.append(item["text"])
                stack = [(result, -1)]
            else:
                # Create nested structure
                parent_list = stack[-1][0]
                if isinstance(parent_list[-1], str):
                    # Convert last item to dict with children
                    parent_text = parent_list[-1]
                    parent_list[-1] = {
                        "text": parent_text,
                        "children": [item["text"]]
                    }
                    stack.append((parent_list[-1]["children"], indent))
                else:
                    parent_list.append(item["text"])
        
        return result
    
    def parse_headers(self, text: str) -> ParseResult:
        """Parse markdown headers and create document structure"""
        lines = text.strip().split("\n")
        headers = []
        
        for line in lines:
            # Match markdown headers
            match = re.match(r'^(#{1,6})\s+(.+)', line)
            if match:
                level = len(match.group(1))
                title = match.group(2).strip()
                headers.append({
                    "level": level,
                    "title": title,
                    "line": line
                })
        
        if not headers:
            return ParseResult(
                success=False,
                error="No headers found",
                raw_text=text,
                confidence=0.0
            )
        
        # Build document structure
        structure = self._build_document_structure(headers)
        
        return ParseResult(
            success=True,
            data={
                "headers": headers,
                "structure": structure,
                "header_count": len(headers)
            },
            raw_text=text,
            confidence=1.0
        )
    
    def _build_document_structure(self, headers: List[Dict]) -> Dict:
        """Build hierarchical document structure from headers"""
        root = {"title": "Document", "level": 0, "sections": []}
        stack = [root]
        
        for header in headers:
            level = header["level"]
            
            # Pop stack until we find parent level
            while len(stack) > level:
                stack.pop()
            
            # Create new section
            section = {
                "title": header["title"],
                "level": level,
                "sections": []
            }
            
            # Add to parent
            stack[-1]["sections"].append(section)
            stack.append(section)
        
        return root