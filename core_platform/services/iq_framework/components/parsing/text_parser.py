"""
Text Parser - Plain text and markdown parsing.
"""

from typing import Any, Dict, List, Optional
from datetime import datetime, timezone
import logging
import re

from .base_parser import BaseParser, ParseResult, ParsedContent

logger = logging.getLogger(__name__)

class TextParser(BaseParser):
    """Parser for plain text and markdown documents."""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        
        # Text processing settings
        self.detect_sections = self.config.get("detect_sections", True)
        self.detect_lists = self.config.get("detect_lists", True)
        self.detect_code_blocks = self.config.get("detect_code_blocks", True)
        self.preserve_formatting = self.config.get("preserve_formatting", False)
        
        # Markdown settings
        self.parse_markdown = self.config.get("parse_markdown", True)
        self.extract_links = self.config.get("extract_links", True)
        self.extract_images = self.config.get("extract_images", True)
    
    async def parse(
        self,
        content_blob,
        options: Optional[Dict[str, Any]] = None
    ) -> ParseResult:
        """
        Parse text document.
        
        Args:
            content_blob: Text content blob
            options: Parsing options
            
        Returns:
            ParseResult with parsed text content
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            # Validate input
            if not self.can_parse(content_blob):
                return ParseResult(
                    success=False,
                    error=f"Text parser cannot handle this content blob"
                )
            
            # Validate options
            validated_options = self.validate_options(options)
            
            # Preprocess
            processed_blob = await self.preprocess(content_blob)
            
            # Parse text content
            parsed_content = await self._parse_text_content(processed_blob, validated_options)
            
            # Postprocess
            parse_result = ParseResult(
                success=True,
                content=parsed_content,
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
            
            return await self.postprocess(parse_result)
            
        except Exception as e:
            logger.error(f"Text parsing failed: {e}", exc_info=True)
            return ParseResult(
                success=False,
                error=f"Text parsing failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    async def _parse_text_content(
        self,
        content_blob,
        options: Dict[str, Any]
    ) -> ParsedContent:
        """Parse text content."""
        # Get text content
        if hasattr(content_blob, 'content_data') and content_blob.content_data:
            text_content = content_blob.content_data.decode('utf-8', errors='ignore')
        else:
            text_content = ""
        
        # Determine if content is markdown
        is_markdown = self._is_markdown(text_content)
        
        # Parse based on content type
        if is_markdown and options.get("parse_markdown", self.parse_markdown):
            return await self._parse_markdown_content(text_content, options)
        else:
            return await self._parse_plain_text(text_content, options)
    
    async def _parse_markdown_content(
        self,
        text_content: str,
        options: Dict[str, Any]
    ) -> ParsedContent:
        """Parse markdown content."""
        try:
            # Try to use markdown library if available
            try:
                import markdown
                from markdown.extensions import codehilite, tables, toc
                
                # Configure markdown extensions
                extensions = ['codehilite', 'tables', 'toc']
                md = markdown.Markdown(extensions=extensions)
                
                # Parse markdown
                html_content = md.convert(text_content)
                
                # Extract structure from markdown
                sections = self._extract_markdown_sections(text_content)
                links = self._extract_markdown_links(text_content) if options.get("extract_links", self.extract_links) else []
                images = self._extract_markdown_images(text_content) if options.get("extract_images", self.extract_images) else []
                
                # Create metadata
                metadata = {
                    "parser": "markdown",
                    "content_type": "markdown",
                    "extensions_used": extensions,
                    "links_count": len(links),
                    "images_count": len(images)
                }
                
                return ParsedContent(
                    text=text_content,
                    metadata=metadata,
                    sections=sections,
                    structure={
                        "html_content": html_content,
                        "links": links,
                        "images": images,
                        "toc": md.toc if hasattr(md, 'toc') else None
                    }
                )
                
            except ImportError:
                logger.warning("markdown library not available, using basic parsing")
                return await self._parse_plain_text(text_content, options)
                
        except Exception as e:
            logger.error(f"Markdown parsing failed: {e}")
            # Fallback to plain text parsing
            return await self._parse_plain_text(text_content, options)
    
    async def _parse_plain_text(
        self,
        text_content: str,
        options: Dict[str, Any]
    ) -> ParsedContent:
        """Parse plain text content."""
        # Split into lines for analysis
        lines = text_content.split('\n')
        
        # Extract sections
        sections = []
        if options.get("detect_sections", self.detect_sections):
            sections = self._extract_text_sections(lines)
        
        # Extract lists
        lists = []
        if options.get("detect_lists", self.detect_lists):
            lists = self._extract_lists(lines)
        
        # Extract code blocks
        code_blocks = []
        if options.get("detect_code_blocks", self.detect_code_blocks):
            code_blocks = self._extract_code_blocks(lines)
        
        # Create pages (split by length or double newlines)
        pages = self._create_pages_from_text(text_content)
        
        # Create metadata
        metadata = {
            "parser": "plain_text",
            "content_type": "text/plain",
            "line_count": len(lines),
            "sections_count": len(sections),
            "lists_count": len(lists),
            "code_blocks_count": len(code_blocks)
        }
        
        return ParsedContent(
            text=text_content,
            metadata=metadata,
            pages=pages,
            sections=sections,
            structure={
                "lists": lists,
                "code_blocks": code_blocks
            }
        )
    
    def _is_markdown(self, text: str) -> bool:
        """Check if text appears to be markdown."""
        markdown_indicators = [
            r'^#{1,6}\s+',  # Headers
            r'^\*\s+',      # Bullet lists
            r'^\d+\.\s+',   # Numbered lists
            r'\[.*\]\(.*\)', # Links
            r'!\[.*\]\(.*\)', # Images
            r'```',         # Code blocks
            r'`[^`]+`',     # Inline code
            r'^\|.*\|',     # Tables
            r'^---+$',      # Horizontal rules
        ]
        
        for pattern in markdown_indicators:
            if re.search(pattern, text, re.MULTILINE):
                return True
        
        return False
    
    def _extract_markdown_sections(self, text: str) -> List[Dict[str, Any]]:
        """Extract sections from markdown text."""
        sections = []
        lines = text.split('\n')
        
        for i, line in enumerate(lines):
            # Check for headers
            header_match = re.match(r'^(#{1,6})\s+(.+)$', line.strip())
            if header_match:
                level = len(header_match.group(1))
                title = header_match.group(2).strip()
                
                sections.append({
                    "type": "header",
                    "level": level,
                    "title": title,
                    "line_number": i + 1,
                    "text": line
                })
        
        return sections
    
    def _extract_markdown_links(self, text: str) -> List[Dict[str, Any]]:
        """Extract links from markdown text."""
        links = []
        
        # Extract markdown links [text](url)
        link_pattern = r'\[([^\]]+)\]\(([^)]+)\)'
        for match in re.finditer(link_pattern, text):
            links.append({
                "text": match.group(1),
                "url": match.group(2),
                "type": "markdown_link"
            })
        
        # Extract reference links [text][ref]
        ref_pattern = r'\[([^\]]+)\]\[([^\]]*)\]'
        for match in re.finditer(ref_pattern, text):
            links.append({
                "text": match.group(1),
                "reference": match.group(2) or match.group(1),
                "type": "reference_link"
            })
        
        return links
    
    def _extract_markdown_images(self, text: str) -> List[Dict[str, Any]]:
        """Extract images from markdown text."""
        images = []
        
        # Extract markdown images ![alt](url)
        image_pattern = r'!\[([^\]]*)\]\(([^)]+)\)'
        for match in re.finditer(image_pattern, text):
            images.append({
                "alt_text": match.group(1),
                "url": match.group(2),
                "type": "markdown_image"
            })
        
        return images
    
    def _extract_text_sections(self, lines: List[str]) -> List[Dict[str, Any]]:
        """Extract sections from plain text."""
        sections = []
        
        for i, line in enumerate(lines):
            line = line.strip()
            if not line:
                continue
            
            # Detect potential headers (short lines, all caps, ending with colon)
            if (len(line) < 100 and 
                (line.isupper() or line.endswith(':') or 
                 any(keyword in line.lower() for keyword in ['chapter', 'section', 'part', 'chapter']))):
                
                sections.append({
                    "type": "header",
                    "title": line,
                    "line_number": i + 1,
                    "text": line
                })
        
        return sections
    
    def _extract_lists(self, lines: List[str]) -> List[Dict[str, Any]]:
        """Extract lists from text."""
        lists = []
        
        for i, line in enumerate(lines):
            line = line.strip()
            if not line:
                continue
            
            # Detect bullet lists
            if re.match(r'^[\*\-\+]\s+', line):
                lists.append({
                    "type": "bullet_list",
                    "item": line[2:].strip(),
                    "line_number": i + 1,
                    "marker": line[0]
                })
            
            # Detect numbered lists
            elif re.match(r'^\d+\.\s+', line):
                lists.append({
                    "type": "numbered_list",
                    "item": re.sub(r'^\d+\.\s+', '', line),
                    "line_number": i + 1,
                    "number": int(re.match(r'^(\d+)\.', line).group(1))
                })
        
        return lists
    
    def _extract_code_blocks(self, lines: List[str]) -> List[Dict[str, Any]]:
        """Extract code blocks from text."""
        code_blocks = []
        in_code_block = False
        current_block = []
        start_line = 0
        
        for i, line in enumerate(lines):
            # Check for code block markers
            if line.strip().startswith('```'):
                if in_code_block:
                    # End of code block
                    code_blocks.append({
                        "type": "code_block",
                        "content": '\n'.join(current_block),
                        "start_line": start_line + 1,
                        "end_line": i + 1,
                        "language": current_block[0] if current_block and current_block[0] else None
                    })
                    current_block = []
                    in_code_block = False
                else:
                    # Start of code block
                    in_code_block = True
                    start_line = i
            elif in_code_block:
                current_block.append(line)
        
        return code_blocks
    
    def _create_pages_from_text(self, text: str) -> List[Dict[str, Any]]:
        """Create pages from text content."""
        # Split by double newlines or by length
        if '\n\n' in text:
            chunks = text.split('\n\n')
        else:
            # Split by approximate page length (2000 characters)
            chunks = [text[i:i+2000] for i in range(0, len(text), 2000)]
        
        pages = []
        for i, chunk in enumerate(chunks):
            if chunk.strip():  # Skip empty chunks
                pages.append({
                    "page_number": i + 1,
                    "text": chunk.strip(),
                    "text_length": len(chunk.strip())
                })
        
        return pages
    
    def get_supported_formats(self) -> List[str]:
        """Get supported file formats."""
        return [
            "text/plain",
            "text/markdown",
            "text/x-markdown",
            "application/x-markdown",
            "txt",
            "md",
            "markdown"
        ]
    
    def get_supported_features(self) -> List[str]:
        """Get supported parsing features."""
        features = [
            "text_extraction",
            "section_detection",
            "list_detection"
        ]
        
        if self.parse_markdown:
            features.extend([
                "markdown_parsing",
                "link_extraction",
                "image_extraction",
                "code_block_detection"
            ])
        
        return features
