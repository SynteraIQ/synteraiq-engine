"""
Base Chunker - Abstract base class for text chunking strategies.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID
from datetime import datetime, timezone
import logging

from core_platform.entities.knowledge.chunk import Chunk
from core_platform.entities.knowledge.knowledge_item import KnowledgeItem

logger = logging.getLogger(__name__)

class ChunkingResult:
    """Result of chunking operation."""
    
    def __init__(
        self,
        success: bool,
        chunks: Optional[List[Chunk]] = None,
        error: Optional[str] = None,
        processing_time_ms: Optional[float] = None,
        metadata: Optional[Dict[str, Any]] = None
    ):
        self.success = success
        self.chunks = chunks or []
        self.error = error
        self.processing_time_ms = processing_time_ms or 0.0
        self.metadata = metadata or {}

class ChunkingOptions:
    """Options for chunking operations."""
    
    def __init__(
        self,
        chunk_size: int = 512,
        chunk_overlap: int = 50,
        min_chunk_size: int = 100,
        max_chunk_size: int = 1024,
        preserve_sentences: bool = True,
        preserve_paragraphs: bool = False,
        include_metadata: bool = True,
        custom_separators: Optional[List[str]] = None
    ):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.min_chunk_size = min_chunk_size
        self.max_chunk_size = max_chunk_size
        self.preserve_sentences = preserve_sentences
        self.preserve_paragraphs = preserve_paragraphs
        self.include_metadata = include_metadata
        self.custom_separators = custom_separators or []

class BaseChunker(ABC):
    """Abstract base class for text chunking strategies."""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self.logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}")
        
        # Default chunking settings
        self.default_chunk_size = self.config.get("default_chunk_size", 512)
        self.default_chunk_overlap = self.config.get("default_chunk_overlap", 50)
        self.default_min_chunk_size = self.config.get("default_min_chunk_size", 100)
        self.default_max_chunk_size = self.config.get("default_max_chunk_size", 1024)
        
        # Performance settings
        self.max_text_length = self.config.get("max_text_length", 1000000)  # 1M characters
        self.batch_size = self.config.get("batch_size", 100)
    
    @abstractmethod
    async def chunk(
        self,
        knowledge_item: KnowledgeItem,
        text_content: str,
        options: Optional[ChunkingOptions] = None
    ) -> ChunkingResult:
        """
        Chunk text content into segments.
        
        Args:
            knowledge_item: Knowledge item being chunked
            text_content: Text content to chunk
            options: Chunking options
            
        Returns:
            ChunkingResult with chunks or error
        """
        pass
    
    @abstractmethod
    def get_chunking_strategy(self) -> str:
        """Get the name of the chunking strategy."""
        pass
    
    @abstractmethod
    def get_supported_features(self) -> List[str]:
        """Get list of supported chunking features."""
        pass
    
    def validate_options(self, options: Optional[ChunkingOptions]) -> ChunkingOptions:
        """
        Validate and normalize chunking options.
        
        Args:
            options: Raw chunking options
            
        Returns:
            Validated chunking options
        """
        if not options:
            return ChunkingOptions(
                chunk_size=self.default_chunk_size,
                chunk_overlap=self.default_chunk_overlap,
                min_chunk_size=self.default_min_chunk_size,
                max_chunk_size=self.default_max_chunk_size
            )
        
        # Validate chunk size
        if options.chunk_size <= 0:
            options.chunk_size = self.default_chunk_size
        
        if options.chunk_size > self.default_max_chunk_size:
            options.chunk_size = self.default_max_chunk_size
        
        # Validate overlap
        if options.chunk_overlap < 0:
            options.chunk_overlap = 0
        elif options.chunk_overlap >= options.chunk_size:
            options.chunk_overlap = options.chunk_size // 4
        
        # Validate min/max sizes
        if options.min_chunk_size <= 0:
            options.min_chunk_size = self.default_min_chunk_size
        
        if options.max_chunk_size <= options.min_chunk_size:
            options.max_chunk_size = options.min_chunk_size * 2
        
        return options
    
    def validate_text_content(self, text_content: str) -> bool:
        """
        Validate text content for chunking.
        
        Args:
            text_content: Text content to validate
            
        Returns:
            True if content is valid for chunking
        """
        if not text_content or not text_content.strip():
            self.logger.warning("Empty or whitespace-only text content")
            return False
        
        if len(text_content) > self.max_text_length:
            self.logger.warning(f"Text content too long: {len(text_content)} characters")
            return False
        
        return True
    
    def create_chunk(
        self,
        knowledge_item: KnowledgeItem,
        text: str,
        chunk_index: int,
        start_pos: int,
        end_pos: int,
        page_number: Optional[int] = None,
        section: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Chunk:
        """
        Create a chunk entity.
        
        Args:
            knowledge_item: Parent knowledge item
            text: Chunk text content
            chunk_index: Index of chunk in sequence
            start_pos: Start position in original text
            end_pos: End position in original text
            page_number: Page number (if applicable)
            section: Section name (if applicable)
            metadata: Additional chunk metadata
            
        Returns:
            Chunk entity
        """
        # Create chunk metadata
        chunk_metadata = {
            "chunk_index": chunk_index,
            "start_position": start_pos,
            "end_position": end_pos,
            "text_length": len(text),
            "chunking_strategy": self.get_chunking_strategy(),
            "created_at": datetime.now(timezone.utc).isoformat()
        }
        
        # Add custom metadata
        if metadata:
            chunk_metadata.update(metadata)
        
        # Create chunk entity
        chunk = Chunk(
            knowledge_item_id=knowledge_item.id,
            chunk_index=chunk_index,
            text=text,
            title=self._generate_chunk_title(text),
            page_number=page_number,
            section=section,
            chunk_metadata=chunk_metadata,
            created_by=knowledge_item.created_by,
            workspace_id=knowledge_item.workspace_id
        )
        
        return chunk
    
    def _generate_chunk_title(self, text: str) -> Optional[str]:
        """Generate a title for a chunk based on its content."""
        if not text:
            return None
        
        # Take first sentence or first 50 characters
        first_sentence = text.split('.')[0].strip()
        if len(first_sentence) <= 50:
            return first_sentence
        else:
            return text[:50].strip() + "..."
    
    def _split_text_by_sentences(self, text: str) -> List[str]:
        """Split text into sentences."""
        import re
        
        # Simple sentence splitting (can be improved with NLP libraries)
        sentences = re.split(r'[.!?]+', text)
        return [s.strip() for s in sentences if s.strip()]
    
    def _split_text_by_paragraphs(self, text: str) -> List[str]:
        """Split text into paragraphs."""
        paragraphs = text.split('\n\n')
        return [p.strip() for p in paragraphs if p.strip()]
    
    def _split_text_by_custom_separators(self, text: str, separators: List[str]) -> List[str]:
        """Split text by custom separators."""
        import re
        
        # Create regex pattern from separators
        pattern = '|'.join(re.escape(sep) for sep in separators)
        parts = re.split(pattern, text)
        return [p.strip() for p in parts if p.strip()]
    
    def _merge_small_chunks(self, chunks: List[str], min_size: int) -> List[str]:
        """Merge chunks that are too small."""
        if not chunks:
            return chunks
        
        merged_chunks = []
        current_chunk = ""
        
        for chunk in chunks:
            if len(current_chunk) + len(chunk) <= min_size:
                current_chunk += " " + chunk if current_chunk else chunk
            else:
                if current_chunk:
                    merged_chunks.append(current_chunk)
                current_chunk = chunk
        
        if current_chunk:
            merged_chunks.append(current_chunk)
        
        return merged_chunks
    
    def _split_large_chunks(self, chunks: List[str], max_size: int) -> List[str]:
        """Split chunks that are too large."""
        if not chunks:
            return chunks
        
        split_chunks = []
        
        for chunk in chunks:
            if len(chunk) <= max_size:
                split_chunks.append(chunk)
            else:
                # Split large chunk by sentences
                sentences = self._split_text_by_sentences(chunk)
                current_chunk = ""
                
                for sentence in sentences:
                    if len(current_chunk) + len(sentence) <= max_size:
                        current_chunk += " " + sentence if current_chunk else sentence
                    else:
                        if current_chunk:
                            split_chunks.append(current_chunk)
                        current_chunk = sentence
                
                if current_chunk:
                    split_chunks.append(current_chunk)
        
        return split_chunks
    
    def _add_overlap(self, chunks: List[str], overlap_size: int) -> List[str]:
        """Add overlap between chunks."""
        if overlap_size <= 0 or len(chunks) <= 1:
            return chunks
        
        overlapped_chunks = []
        
        for i, chunk in enumerate(chunks):
            if i == 0:
                # First chunk - no previous overlap
                overlapped_chunks.append(chunk)
            else:
                # Add overlap from previous chunk
                prev_chunk = chunks[i - 1]
                overlap_text = prev_chunk[-overlap_size:] if len(prev_chunk) > overlap_size else prev_chunk
                overlapped_chunks.append(overlap_text + " " + chunk)
        
        return overlapped_chunks
    
    def get_chunker_info(self) -> Dict[str, Any]:
        """Get chunker information and capabilities."""
        return {
            "chunker_class": self.__class__.__name__,
            "strategy": self.get_chunking_strategy(),
            "supported_features": self.get_supported_features(),
            "default_chunk_size": self.default_chunk_size,
            "default_chunk_overlap": self.default_chunk_overlap,
            "max_text_length": self.max_text_length,
            "config": self.config
        }
