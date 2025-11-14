"""
XML Parser for LLM Outputs
"""

import re
import xml.etree.ElementTree as ET
from typing import Any, Dict, Optional
from .base import ParseResult, OutputFormat


class XMLParser:
    """Specialized XML parser"""
    
    def parse(self, text: str) -> ParseResult:
        """Parse XML from text"""
        # Extract XML block
        xml_text = self._extract_xml(text)
        
        if not xml_text:
            return ParseResult(
                success=False,
                error="No XML found in text",
                raw_text=text,
                confidence=0.0,
                format=OutputFormat.XML
            )
        
        try:
            # Try to fix common XML issues
            xml_text = self._fix_xml_errors(xml_text)
            
            root = ET.fromstring(xml_text)
            # Convert to dictionary for easier use
            data = self._xml_to_dict(root)
            
            return ParseResult(
                success=True,
                data=data,
                raw_text=text,
                confidence=1.0,
                format=OutputFormat.XML,
                metadata={"root_tag": root.tag}
            )
            
        except ET.ParseError as e:
            return ParseResult(
                success=False,
                error=f"XML parse error: {e}",
                raw_text=text,
                confidence=0.0,
                format=OutputFormat.XML
            )
    
    def _extract_xml(self, text: str) -> Optional[str]:
        """Extract XML from text"""
        # Look for XML between code blocks
        code_block_pattern = r"```(?:xml)?\s*\n(.*?)\n```"
        match = re.search(code_block_pattern, text, re.DOTALL)
        if match:
            return match.group(1).strip()
        
        # Look for XML declaration
        if "<?xml" in text:
            start = text.index("<?xml")
            text = text[start:]
        
        # Look for root element
        root_pattern = r"(<[^?>][^>]*>.*</[^>]+>)"
        match = re.search(root_pattern, text, re.DOTALL)
        if match:
            return match.group(1)
        
        return None
    
    def _fix_xml_errors(self, xml_text: str) -> str:
        """Try to fix common XML errors"""
        # Ensure XML declaration if missing
        if not xml_text.startswith("<?xml"):
            xml_text = '<?xml version="1.0" encoding="UTF-8"?>\n' + xml_text
        
        # Fix unescaped ampersands
        xml_text = re.sub(r'&(?![a-zA-Z]+;)', '&amp;', xml_text)
        
        # Fix unescaped less-than signs in text content
        # This is tricky - we want to preserve actual tags
        # Simple approach: look for < not followed by tag name or /
        xml_text = re.sub(r'<(?![/?a-zA-Z])', '&lt;', xml_text)
        
        # Fix unescaped greater-than signs in attributes
        xml_text = re.sub(r'(?<==")([^"]*>)([^"]*")', r'\1&gt;\2', xml_text)
        
        return xml_text
    
    def _xml_to_dict(self, element) -> Dict[str, Any]:
        """Convert XML element to dictionary"""
        result = {}
        
        # Add attributes with @ prefix
        if element.attrib:
            result["@attributes"] = element.attrib
        
        # Add text content
        if element.text and element.text.strip():
            text = element.text.strip()
            # If there are no children and no attributes, return just the text
            if not element.attrib and len(element) == 0:
                return text
            result["#text"] = text
        
        # Add children
        children = {}
        for child in element:
            child_data = self._xml_to_dict(child)
            
            # Handle tail text (text after child element)
            if child.tail and child.tail.strip():
                if "#text" not in result:
                    result["#text"] = ""
                result["#text"] += child.tail.strip()
            
            if child.tag in children:
                # Convert to list if multiple children with same tag
                if not isinstance(children[child.tag], list):
                    children[child.tag] = [children[child.tag]]
                children[child.tag].append(child_data)
            else:
                children[child.tag] = child_data
        
        if children:
            result.update(children)
        
        # If only text content, return it directly
        if len(result) == 1 and "#text" in result:
            return result["#text"]
        
        return result if result else None
    
    def to_xml(self, data: Dict[str, Any], root_name: str = "root") -> str:
        """Convert dictionary back to XML"""
        root = self._dict_to_xml(data, root_name)
        return ET.tostring(root, encoding="unicode", method="xml")
    
    def _dict_to_xml(self, data: Any, tag: str) -> ET.Element:
        """Convert dictionary to XML element"""
        elem = ET.Element(tag)
        
        if isinstance(data, dict):
            # Handle attributes
            if "@attributes" in data:
                for key, value in data["@attributes"].items():
                    elem.set(key, str(value))
            
            # Handle text content
            if "#text" in data:
                elem.text = str(data["#text"])
            
            # Handle child elements
            for key, value in data.items():
                if key not in ["@attributes", "#text"]:
                    if isinstance(value, list):
                        for item in value:
                            child = self._dict_to_xml(item, key)
                            elem.append(child)
                    else:
                        child = self._dict_to_xml(value, key)
                        elem.append(child)
        else:
            # Simple value
            elem.text = str(data)
        
        return elem