"""
Sliding Chunker - Text chunker using sliding window approach.
"""

from typing import List, Optional, Union
import logging

from ai_platform.core.chunking.base_chunker import BaseChunker
from ai_platform.core.model.chunker.chunker_config import SlidingChunkerConfig
from ai_platform.core.model.chunker.chunk_result import ChunkResult, Chunk


class SlidingChunker(BaseChunker):
    """Text chunker that uses a sliding window approach."""
    
    def __init__(self, config: Optional[SlidingChunkerConfig] = None):
        """
        Initialize the sliding chunker.
        
        Args:
            config: Configuration for the chunker
        """
        # Use provided config or create default
        if config is None:
            self.config = SlidingChunkerConfig()
        else:
            self.config = config
        
        # Initialize base class with the config
        super().__init__(self.config)
    
    def _get_config_class(self):
        """Get the sliding chunker config class."""
        return SlidingChunkerConfig
    
    def chunk_text(self, text: Union[str, List[str]]) -> ChunkResult:
        """
        Chunk the given text using sliding window approach.
        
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
            
            # If text is shorter than window size, return as single chunk
            if text_length <= self.config.window_size:
                chunk = self._create_chunk(
                    text=text,
                    chunk_index=0,
                    start_char=0,
                    end_char=text_length
                )
                chunks.append(chunk)
            else:
                # Use sliding window approach
                start = 0
                chunk_index = 0
                
                while start < text_length:
                    # Calculate end position for this window
                    end = min(start + self.config.window_size, text_length)
                    
                    # Extract window text
                    window_text = text[start:end]
                    
                    # Create chunk
                    chunk = self._create_chunk(
                        text=window_text,
                        chunk_index=chunk_index,
                        start_char=start,
                        end_char=end
                    )
                    chunks.append(chunk)
                    
                    # Move window by step size
                    start += self.config.step_size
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
            self.logger.error(f"Sliding chunking failed: {e}")
            processing_time = time.time() - start_time
            
            return self._get_chunking_result(
                chunks=[],
                success=False,
                error=f"Sliding chunking failed: {str(e)}",
                processing_time=processing_time
            )
