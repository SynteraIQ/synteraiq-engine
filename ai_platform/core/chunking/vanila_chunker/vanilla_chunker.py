"""
Vanilla Chunker - Simple text chunker based on character count.
"""

from typing import List, Optional, Union
import logging

from ai_platform.core.chunking.base_chunker import BaseChunker
from ai_platform.core.model.chunker.chunker_config import VanillaChunkerConfig
from ai_platform.core.model.chunker.chunk_result import ChunkResult, Chunk


class VanillaChunker(BaseChunker):
    """Simple text chunker that splits text based on character count."""
    
    def __init__(self, config: Optional[VanillaChunkerConfig] = None):
        """
        Initialize the vanilla chunker.
        
        Args:
            config: Configuration for the chunker
        """
        # Use provided config or create default
        if config is None:
            self.config = VanillaChunkerConfig()
        else:
            self.config = config
        
        # Initialize base class with the config
        super().__init__(self.config)
    
    def _get_config_class(self):
        """Get the vanilla chunker config class."""
        return VanillaChunkerConfig
    
    def chunk_text(self, text: Union[str, List[str]]) -> ChunkResult:
        """
        Chunk the given text using simple character-based splitting.
        
        Args:
            text: Text to chunk
            
        Returns:
            ChunkResult with chunks or error
        """
        import time
        start_time = time.time()
        
        try:
            # Handle different input types
            if isinstance(text, list):
                # Convert list to single string
                text = " ".join(str(page) for page in text if page)
            
            # Validate input
            if not self._validate_text(text):
                return self._get_chunking_result(
                    chunks=[],
                    success=False,
                    error="Invalid text input"
                )
            
            chunks = []
            text_length = len(text)
            
            # If text is shorter than chunk size, return as single chunk
            if text_length <= self.config.chunk_size:
                chunk = self._create_chunk(
                    text=text,
                    chunk_index=0,
                    start_char=0,
                    end_char=text_length
                )
                chunks.append(chunk)
            else:
                # Split text into chunks
                start = 0
                chunk_index = 0
                
                while start < text_length:
                    # Calculate end position
                    end = min(start + self.config.chunk_size, text_length)
                    
                    # Extract chunk text
                    chunk_text = text[start:end]
                    
                    # Create chunk
                    chunk = self._create_chunk(
                        text=chunk_text,
                        chunk_index=chunk_index,
                        start_char=start,
                        end_char=end
                    )
                    chunks.append(chunk)
                    
                    # Move to next chunk with overlap
                    start = end - self.config.chunk_overlap
                    chunk_index += 1
                    
                    # Prevent infinite loop
                    if start >= text_length:
                        break
            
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
            self.logger.error(f"Vanilla chunking failed: {e}")
            processing_time = time.time() - start_time
            
            return self._get_chunking_result(
                chunks=[],
                success=False,
                error=f"Vanilla chunking failed: {str(e)}",
                processing_time=processing_time
            )
