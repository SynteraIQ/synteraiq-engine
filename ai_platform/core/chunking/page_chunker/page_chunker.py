"""
Page Chunker - Text chunker that respects page boundaries.
"""

from typing import List, Optional, Union
import logging
import re

from ai_platform.core.chunking.base_chunker import BaseChunker
from ai_platform.core.model.chunker.chunker_config import PageChunkerConfig
from ai_platform.core.model.chunker.chunk_result import ChunkResult, Chunk


class PageChunker(BaseChunker):
    """Text chunker that respects page, paragraph, and sentence boundaries."""
    
    def __init__(self, config: Optional[PageChunkerConfig] = None):
        """
        Initialize the page chunker.
        
        Args:
            config: Configuration for the chunker
        """
        # Use provided config or create default
        if config is None:
            self.config = PageChunkerConfig()
        else:
            self.config = config
        
        # Initialize base class with the config
        super().__init__(self.config)
    
    def _get_config_class(self):
        """Get the page chunker config class."""
        return PageChunkerConfig
    
    def chunk_text(self, text: Union[str, List[str]]) -> ChunkResult:
        """
        Chunk the given text respecting page boundaries.
        
        Args:
            text: Text to chunk (can be string or list of strings for pages)
            
        Returns:
            ChunkResult with chunks or error
        """
        import time
        start_time = time.time()
        
        try:
            # Handle different input types
            if isinstance(text, list):
                # Input is a list of pages
                pages = self._process_page_list(text)
            else:
                # Input is a single string
                if not self._validate_text(text):
                    return self._get_chunking_result(
                        chunks=[],
                        success=False,
                        error="Invalid text input"
                    )
                
                # Split text into pages respecting boundaries
                pages = self._split_into_pages(text)
            
            # Convert pages to chunks
            chunks = []
            for i, (page_text, start_char, end_char) in enumerate(pages):
                chunk = self._create_chunk(
                    text=page_text,
                    chunk_index=i,
                    start_char=start_char,
                    end_char=end_char,
                    metadata={"page_number": i + 1}
                )
                chunks.append(chunk)
            
            # Filter out chunks that are too small
            if self.config.min_chunk_size > 0:
                chunks = [
                    chunk for chunk in chunks 
                    if chunk.char_count >= self.config.min_chunk_size
                ]
            
            processing_time = time.time() - start_time
            
            return self._get_chunking_result(
                chunks=chunks,
                success=True,
                processing_time=processing_time
            )
            
        except Exception as e:
            self.logger.error(f"Page chunking failed: {e}")
            processing_time = time.time() - start_time
            
            return self._get_chunking_result(
                chunks=[],
                success=False,
                error=f"Page chunking failed: {str(e)}",
                processing_time=processing_time
            )
    
    def _split_into_pages(self, text: str) -> List[tuple]:
        """
        Split text into pages respecting boundaries.
        
        Args:
            text: Text to split
            
        Returns:
            List of tuples (page_text, start_char, end_char)
        """
        pages = []
        text_length = len(text)
        start = 0
        
        while start < text_length:
            # Calculate potential end position
            end = min(start + self.config.page_size, text_length)
            
            # If we're at the end of text, take remaining text
            if end >= text_length:
                page_text = text[start:end]
                pages.append((page_text, start, end))
                break
            
            # Try to find a good breaking point
            page_text = text[start:end]
            
            if self.config.respect_paragraphs:
                # Look for paragraph breaks
                para_break = page_text.rfind('\n\n')
                if para_break > self.config.page_size // 2:  # Don't break too early
                    end = start + para_break + 2
                    page_text = text[start:end]
            elif self.config.respect_sentences:
                # Look for sentence endings
                sentence_endings = ['.', '!', '?']
                best_break = -1
                
                for ending in sentence_endings:
                    break_pos = page_text.rfind(ending)
                    if break_pos > self.config.page_size // 2:  # Don't break too early
                        best_break = max(best_break, break_pos + 1)
                
                if best_break > 0:
                    end = start + best_break
                    page_text = text[start:end]
            
            pages.append((page_text, start, end))
            
            # Move to next page with overlap
            start = end - self.config.page_overlap
            if start >= text_length:
                break
        
        return pages
    
    def _process_page_list(self, page_list: List[str]) -> List[tuple]:
        """
        Process a list of page texts.
        
        Args:
            page_list: List of page texts
            
        Returns:
            List of tuples (page_text, start_char, end_char)
        """
        pages = []
        current_char = 0
        
        for i, page_text in enumerate(page_list):
            if not page_text or not isinstance(page_text, str):
                continue
            
            # Strip whitespace if configured
            if self.config.strip_whitespace:
                page_text = page_text.strip()
            
            if not page_text:  # Skip empty pages
                continue
            
            # Calculate character positions
            start_char = current_char
            end_char = current_char + len(page_text)
            
            # If page is too long, split it further
            if len(page_text) > self.config.page_size:
                # Split the page into smaller chunks
                sub_pages = self._split_into_pages(page_text)
                for j, (sub_page_text, sub_start, sub_end) in enumerate(sub_pages):
                    adjusted_start = start_char + sub_start
                    adjusted_end = start_char + sub_end
                    pages.append((sub_page_text, adjusted_start, adjusted_end))
            else:
                # Page is within size limit
                pages.append((page_text, start_char, end_char))
            
            # Update current character position
            current_char = end_char
        
        return pages
