"""
Layout Chunker - Chunk text based on document layout and structure.
"""

from typing import Any, Dict, List, Optional
from datetime import datetime, timezone
import logging

from .base_chunker import BaseChunker, ChunkingResult, ChunkingOptions

logger = logging.getLogger(__name__)

class LayoutChunker(BaseChunker):
    """Chunker that respects document layout and structure."""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        
        # Layout chunking settings
        self.respect_paragraphs = self.config.get("respect_paragraphs", True)
        self.respect_sections = self.config.get("respect_sections", True)
        self.respect_pages = self.config.get("respect_pages", True)
        self.respect_headers = self.config.get("respect_headers", True)
        
        # Structure detection
        self.detect_headers = self.config.get("detect_headers", True)
        self.detect_lists = self.config.get("detect_lists", True)
        self.detect_tables = self.config.get("detect_tables", True)
        
        # Chunking behavior
        self.merge_small_paragraphs = self.config.get("merge_small_paragraphs", True)
        self.split_large_paragraphs = self.config.get("split_large_paragraphs", True)
        self.preserve_context = self.config.get("preserve_context", True)
    
    async def chunk(
        self,
        knowledge_item,
        text_content: str,
        options: Optional[ChunkingOptions] = None
    ) -> ChunkingResult:
        """
        Chunk text based on document layout and structure.
        
        Args:
            knowledge_item: Knowledge item being chunked
            text_content: Text content to chunk
            options: Chunking options
            
        Returns:
            ChunkingResult with layout-aware chunks
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            # Validate input
            if not self.validate_text_content(text_content):
                return ChunkingResult(
                    success=False,
                    error="Invalid text content for chunking"
                )
            
            # Validate options
            validated_options = self.validate_options(options)
            
            # Parse document structure
            document_structure = self._parse_document_structure(text_content)
            
            # Create chunks based on structure
            chunks = await self._create_layout_chunks(
                text_content, document_structure, validated_options
            )
            
            # Create chunk entities
            chunk_entities = []
            for i, chunk_data in enumerate(chunks):
                chunk_entity = self.create_chunk(
                    knowledge_item=knowledge_item,
                    text=chunk_data["text"],
                    chunk_index=i,
                    start_pos=chunk_data["start_pos"],
                    end_pos=chunk_data["end_pos"],
                    page_number=chunk_data.get("page_number"),
                    section=chunk_data.get("section"),
                    metadata={
                        "chunking_method": "layout",
                        "structure_type": chunk_data.get("structure_type", "paragraph"),
                        "context": chunk_data.get("context", {}),
                        "layout_metadata": chunk_data.get("layout_metadata", {})
                    }
                )
                chunk_entities.append(chunk_entity)
            
            # Create metadata
            metadata = {
                "document_structure": document_structure,
                "chunk_count": len(chunk_entities),
                "chunking_method": "layout",
                "structure_types": list(set(chunk.get("structure_type", "paragraph") for chunk in chunks))
            }
            
            return ChunkingResult(
                success=True,
                chunks=chunk_entities,
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                metadata=metadata
            )
            
        except Exception as e:
            logger.error(f"Layout chunking failed: {e}", exc_info=True)
            return ChunkingResult(
                success=False,
                error=f"Layout chunking failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    def _parse_document_structure(self, text_content: str) -> Dict[str, Any]:
        """Parse document structure from text content."""
        structure = {
            "pages": [],
            "sections": [],
            "paragraphs": [],
            "headers": [],
            "lists": [],
            "tables": []
        }
        
        lines = text_content.split('\n')
        current_page = 1
        current_section = None
        current_paragraph = []
        
        for line_num, line in enumerate(lines):
            line = line.strip()
            if not line:
                # Empty line - end of paragraph
                if current_paragraph:
                    paragraph_text = '\n'.join(current_paragraph)
                    structure["paragraphs"].append({
                        "text": paragraph_text,
                        "line_start": line_num - len(current_paragraph) + 1,
                        "line_end": line_num,
                        "page": current_page,
                        "section": current_section
                    })
                    current_paragraph = []
                continue
            
            # Check for page breaks
            if self._is_page_break(line):
                current_page += 1
                continue
            
            # Check for headers
            if self.detect_headers and self._is_header(line):
                header_info = {
                    "text": line,
                    "line_number": line_num + 1,
                    "page": current_page,
                    "level": self._get_header_level(line)
                }
                structure["headers"].append(header_info)
                current_section = line
                continue
            
            # Check for lists
            if self.detect_lists and self._is_list_item(line):
                list_info = {
                    "text": line,
                    "line_number": line_num + 1,
                    "page": current_page,
                    "section": current_section,
                    "list_type": self._get_list_type(line)
                }
                structure["lists"].append(list_info)
                continue
            
            # Regular text line
            current_paragraph.append(line)
        
        # Add final paragraph if exists
        if current_paragraph:
            paragraph_text = '\n'.join(current_paragraph)
            structure["paragraphs"].append({
                "text": paragraph_text,
                "line_start": len(lines) - len(current_paragraph) + 1,
                "line_end": len(lines),
                "page": current_page,
                "section": current_section
            })
        
        return structure
    
    def _is_page_break(self, line: str) -> bool:
        """Check if line indicates a page break."""
        page_break_indicators = [
            r'^---+\s*$',  # Horizontal line
            r'^===+\s*$',  # Double line
            r'^\*\*\*+\s*$',  # Asterisks
            r'^Page \d+',  # Page number
            r'^\d+\s*$'  # Just a number (could be page number)
        ]
        
        import re
        for pattern in page_break_indicators:
            if re.match(pattern, line):
                return True
        
        return False
    
    def _is_header(self, line: str) -> bool:
        """Check if line is a header."""
        # Short lines that might be headers
        if len(line) > 100:
            return False
        
        # All caps
        if line.isupper() and len(line) > 5:
            return True
        
        # Ends with colon
        if line.endswith(':'):
            return True
        
        # Contains header keywords
        header_keywords = ['chapter', 'section', 'part', 'chapter', 'appendix']
        if any(keyword in line.lower() for keyword in header_keywords):
            return True
        
        # Markdown-style headers
        if line.startswith('#'):
            return True
        
        return False
    
    def _get_header_level(self, line: str) -> int:
        """Get header level."""
        if line.startswith('#'):
            return len(line) - len(line.lstrip('#'))
        
        if line.isupper():
            return 1
        
        if line.endswith(':'):
            return 2
        
        return 3
    
    def _is_list_item(self, line: str) -> bool:
        """Check if line is a list item."""
        import re
        
        # Bullet lists
        if re.match(r'^[\*\-\+]\s+', line):
            return True
        
        # Numbered lists
        if re.match(r'^\d+\.\s+', line):
            return True
        
        # Letter lists
        if re.match(r'^[a-zA-Z]\.\s+', line):
            return True
        
        return False
    
    def _get_list_type(self, line: str) -> str:
        """Get list type."""
        import re
        
        if re.match(r'^[\*\-\+]\s+', line):
            return "bullet"
        elif re.match(r'^\d+\.\s+', line):
            return "numbered"
        elif re.match(r'^[a-zA-Z]\.\s+', line):
            return "lettered"
        else:
            return "unknown"
    
    async def _create_layout_chunks(
        self,
        text_content: str,
        document_structure: Dict[str, Any],
        options: ChunkingOptions
    ) -> List[Dict[str, Any]]:
        """Create chunks based on document layout."""
        chunks = []
        
        # Process paragraphs first
        for paragraph in document_structure["paragraphs"]:
            paragraph_text = paragraph["text"]
            
            # Check if paragraph needs to be split
            if len(paragraph_text) > options.max_chunk_size and self.split_large_paragraphs:
                # Split large paragraph
                sub_chunks = self._split_paragraph(paragraph_text, options)
                for i, sub_chunk in enumerate(sub_chunks):
                    chunks.append({
                        "text": sub_chunk,
                        "start_pos": text_content.find(sub_chunk),
                        "end_pos": text_content.find(sub_chunk) + len(sub_chunk),
                        "page_number": paragraph["page"],
                        "section": paragraph["section"],
                        "structure_type": "paragraph_fragment",
                        "context": {
                            "original_paragraph": paragraph_text[:100] + "...",
                            "fragment_index": i
                        },
                        "layout_metadata": {
                            "line_start": paragraph["line_start"],
                            "line_end": paragraph["line_end"]
                        }
                    })
            else:
                # Use paragraph as-is
                chunks.append({
                    "text": paragraph_text,
                    "start_pos": text_content.find(paragraph_text),
                    "end_pos": text_content.find(paragraph_text) + len(paragraph_text),
                    "page_number": paragraph["page"],
                    "section": paragraph["section"],
                    "structure_type": "paragraph",
                    "context": {
                        "section": paragraph["section"]
                    },
                    "layout_metadata": {
                        "line_start": paragraph["line_start"],
                        "line_end": paragraph["line_end"]
                    }
                })
        
        # Process lists as separate chunks
        for list_item in document_structure["lists"]:
            chunks.append({
                "text": list_item["text"],
                "start_pos": text_content.find(list_item["text"]),
                "end_pos": text_content.find(list_item["text"]) + len(list_item["text"]),
                "page_number": list_item["page"],
                "section": list_item["section"],
                "structure_type": "list_item",
                "context": {
                    "list_type": list_item["list_type"],
                    "section": list_item["section"]
                },
                "layout_metadata": {
                    "line_number": list_item["line_number"]
                }
            })
        
        # Merge small chunks if requested
        if self.merge_small_paragraphs:
            chunks = self._merge_small_chunks(chunks, options.min_chunk_size)
        
        return chunks
    
    def _split_paragraph(self, paragraph_text: str, options: ChunkingOptions) -> List[str]:
        """Split a large paragraph into smaller chunks."""
        sentences = self._split_text_by_sentences(paragraph_text)
        chunks = []
        current_chunk = ""
        
        for sentence in sentences:
            if len(current_chunk) + len(sentence) <= options.max_chunk_size:
                current_chunk += " " + sentence if current_chunk else sentence
            else:
                if current_chunk:
                    chunks.append(current_chunk)
                current_chunk = sentence
        
        if current_chunk:
            chunks.append(current_chunk)
        
        return chunks
    
    def _merge_small_chunks(
        self,
        chunks: List[Dict[str, Any]],
        min_size: int
    ) -> List[Dict[str, Any]]:
        """Merge small chunks together."""
        if not chunks:
            return chunks
        
        merged_chunks = []
        current_chunk = None
        
        for chunk in chunks:
            if current_chunk is None:
                current_chunk = chunk.copy()
            elif len(current_chunk["text"]) + len(chunk["text"]) <= min_size:
                # Merge with current chunk
                current_chunk["text"] += " " + chunk["text"]
                current_chunk["end_pos"] = chunk["end_pos"]
                current_chunk["structure_type"] = "merged"
            else:
                # Add current chunk and start new one
                merged_chunks.append(current_chunk)
                current_chunk = chunk.copy()
        
        if current_chunk:
            merged_chunks.append(current_chunk)
        
        return merged_chunks
    
    def get_chunking_strategy(self) -> str:
        """Get the name of the chunking strategy."""
        return "layout"
    
    def get_supported_features(self) -> List[str]:
        """Get list of supported chunking features."""
        features = [
            "layout_awareness",
            "structure_preservation",
            "context_preservation"
        ]
        
        if self.detect_headers:
            features.append("header_detection")
        
        if self.detect_lists:
            features.append("list_detection")
        
        if self.detect_tables:
            features.append("table_detection")
        
        if self.merge_small_paragraphs:
            features.append("small_chunk_merging")
        
        if self.split_large_paragraphs:
            features.append("large_paragraph_splitting")
        
        return features
