"""
Base Chunker Class - Abstract base class for all chunkers.
"""

from abc import ABC, abstractmethod
from typing import List, Optional, Union
import logging
import time

from ai_platform.core.model.chunker.chunker_config import BaseChunkerConfig
from ai_platform.core.model.chunker.chunk_result import ChunkResult, Chunk


class BaseChunker(ABC):
    """Abstract base class for all chunkers."""
    
    def __init__(self, config: Optional[BaseChunkerConfig] = None):
        """
        Initialize the chunker.
        
        Args:
            config: Configuration object for the chunker
        """
        # Use provided config or create default
        if config is None:
            self.config = self._get_config_class()()
        else:
            self.config = config
        
        self.logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}")
    
    def _get_config_class(self):
        """Get the appropriate config class for this chunker."""
        return BaseChunkerConfig
    
    @abstractmethod
    def chunk_text(self, text: Union[str, List[str]]) -> ChunkResult:
        """
        Chunk the given text.
        
        Args:
            text: Text to chunk
            
        Returns:
            ChunkResult with chunks or error
        """
        pass
    
    def _create_chunk(
        self, 
        text: str, 
        chunk_index: int, 
        start_char: int, 
        end_char: int,
        metadata: Optional[dict] = None
    ) -> Chunk:
        """
        Create a chunk object.
        
        Args:
            text: Text content of the chunk
            chunk_index: Index of the chunk
            start_char: Starting character position
            end_char: Ending character position
            metadata: Additional metadata
            
        Returns:
            Chunk object
        """
        # Strip whitespace if configured
        if self.config.strip_whitespace:
            text = text.strip()
        
        # Count words
        word_count = len(text.split()) if text else 0
        
        # Create metadata
        chunk_metadata = {
            "chunker_type": self.__class__.__name__,
            "chunk_size": self.config.chunk_size,
            "chunk_overlap": self.config.chunk_overlap,
            **(metadata or {})
        }
        
        return Chunk(
            text=text,
            chunk_index=chunk_index,
            start_char=start_char,
            end_char=end_char,
            char_count=len(text),
            word_count=word_count,
            metadata=chunk_metadata
        )
    
    def _validate_text(self, text: str) -> bool:
        """
        Validate text for chunking.
        
        Args:
            text: Text to validate
            
        Returns:
            True if text is valid, False otherwise
        """
        if not text or not isinstance(text, str):
            return False
        
        if len(text.strip()) == 0:
            return False
        
        return True
    
    def _get_chunking_result(
        self, 
        chunks: List[Chunk], 
        success: bool = True, 
        error: Optional[str] = None,
        processing_time: Optional[float] = None
    ) -> ChunkResult:
        """
        Create a chunking result.
        
        Args:
            chunks: List of chunks
            success: Whether chunking was successful
            error: Error message if failed
            processing_time: Time taken to process
            
        Returns:
            ChunkResult object
        """
        return ChunkResult(
            success=success,
            chunks=chunks,
            chunker_type=self.__class__.__name__,
            config=self.config.model_dump(),
            error=error,
            processing_time=processing_time
        )
