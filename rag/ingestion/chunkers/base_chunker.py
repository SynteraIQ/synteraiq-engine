# rag/ingestion/chunkers/base_chunker.py
"""
Base chunker classes and utilities for document chunking.

Provides common interfaces and utilities for all chunking strategies.
"""

from __future__ import annotations
import hashlib
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Union
from datetime import datetime

# Import ParsedBlock from parsers
from ..parsers.base.pdf_parser import ParsedBlock, BlockType


@dataclass
class ChunkMetadata:
    """Metadata for a document chunk"""
    doc_id: str
    chunk_id: str
    chunk_index: int
    source: str
    block_type: BlockType
    confidence: float = 1.0
    page_numbers: List[int] = field(default_factory=list)
    is_financial: bool = False
    contains_table: bool = False
    contains_formula: bool = False
    parent_doc_type: Optional[str] = None
    extraction_timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    
    # Chunk relationship tracking
    prev_chunk_id: Optional[str] = None
    next_chunk_id: Optional[str] = None
    overlaps_with: List[str] = field(default_factory=list)


@dataclass
class Chunk:
    """
    Represents a chunk of text ready for embedding.
    
    Unified chunk class used by all chunkers.
    """
    text: str
    metadata: ChunkMetadata
    token_count: Optional[int] = None
    char_count: Optional[int] = None
    word_count: Optional[int] = None
    
    def __post_init__(self):
        """Calculate counts if not provided"""
        if self.char_count is None:
            self.char_count = len(self.text)
        if self.word_count is None:
            self.word_count = len(self.text.split())
        if self.token_count is None:
            # Rough approximation: 1 token ≈ 4 characters
            self.token_count = self.char_count // 4
    
    @property
    def chunk_hash(self) -> str:
        """Generate unique hash for deduplication"""
        return hashlib.md5(self.text.encode()).hexdigest()[:16]
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            'text': self.text,
            'metadata': self.metadata.__dict__,
            'token_count': self.token_count,
            'char_count': self.char_count,
            'word_count': self.word_count,
            'chunk_hash': self.chunk_hash
        }


@dataclass
class ChunkerConfig:
    """Base configuration for chunkers"""
    # Size limits
    max_tokens: int = 512
    min_tokens: int = 100
    max_chars: int = 2000
    min_chars: int = 200
    
    # Overlap settings
    overlap_tokens: int = 50
    overlap_chars: int = 200
    
    # Behavior flags
    preserve_tables: bool = True
    preserve_lists: bool = True
    respect_boundaries: bool = True
    
    # Token counting method
    use_tiktoken: bool = False  # Use OpenAI's tiktoken if available
    tokenizer_model: str = "cl100k_base"  # For tiktoken
    
    # Financial document settings
    preserve_financial_blocks: bool = True
    group_related_tables: bool = True


class BaseChunker(ABC):
    """
    Abstract base class for all chunking strategies.
    
    Provides common functionality and enforces interface.
    """
    
    def __init__(self, config: Optional[ChunkerConfig] = None):
        """
        Initialize chunker with configuration.
        
        Args:
            config: Chunker configuration
        """
        self.config = config or ChunkerConfig()
        self._tokenizer = None
        
        # Try to initialize tokenizer if requested
        if self.config.use_tiktoken:
            try:
                import tiktoken
                self._tokenizer = tiktoken.get_encoding(self.config.tokenizer_model)
            except ImportError:
                print("Warning: tiktoken not available, falling back to character-based estimation")
    
    @abstractmethod
    def chunk(self, blocks: List[ParsedBlock]) -> List[Chunk]:
        """
        Split blocks into chunks.
        
        Args:
            blocks: List of ParsedBlock objects from parsers
            
        Returns:
            List of Chunk objects ready for embedding
        """
        pass
    
    def count_tokens(self, text: str) -> int:
        """
        Count tokens in text.
        
        Uses tiktoken if available, otherwise estimates.
        """
        if self._tokenizer:
            return len(self._tokenizer.encode(text))
        else:
            # Rough approximation
            return len(text) // 4
    
    def split_text_by_tokens(self, text: str, max_tokens: int, 
                            overlap_tokens: int = 0) -> List[str]:
        """
        Split text into chunks by token count.
        
        Args:
            text: Text to split
            max_tokens: Maximum tokens per chunk
            overlap_tokens: Number of overlapping tokens
            
        Returns:
            List of text chunks
        """
        if self._tokenizer:
            # Use actual tokenizer
            tokens = self._tokenizer.encode(text)
            chunks = []
            
            i = 0
            while i < len(tokens):
                chunk_tokens = tokens[i:i + max_tokens]
                chunks.append(self._tokenizer.decode(chunk_tokens))
                
                # Move forward with overlap
                i += max_tokens - overlap_tokens if overlap_tokens < max_tokens else max_tokens
            
            return chunks
        else:
            # Character-based approximation
            return self.split_text_by_chars(
                text,
                max_tokens * 4,  # Approximate chars
                overlap_tokens * 4
            )
    
    def split_text_by_chars(self, text: str, max_chars: int, 
                           overlap_chars: int = 0) -> List[str]:
        """
        Split text into chunks by character count.
        
        Tries to respect sentence boundaries.
        """
        chunks = []
        
        # Split by sentences first
        sentences = self._split_into_sentences(text)
        
        current_chunk = []
        current_length = 0
        
        for sentence in sentences:
            sentence_length = len(sentence)
            
            if current_length + sentence_length > max_chars and current_chunk:
                # Save current chunk
                chunks.append(' '.join(current_chunk))
                
                # Start new chunk with overlap
                if overlap_chars > 0:
                    # Take last few sentences for overlap
                    overlap_text = ' '.join(current_chunk)
                    if len(overlap_text) > overlap_chars:
                        overlap_text = overlap_text[-overlap_chars:]
                    current_chunk = [overlap_text, sentence]
                    current_length = len(overlap_text) + sentence_length
                else:
                    current_chunk = [sentence]
                    current_length = sentence_length
            else:
                current_chunk.append(sentence)
                current_length += sentence_length
        
        # Don't forget the last chunk
        if current_chunk:
            chunks.append(' '.join(current_chunk))
        
        return chunks
    
    def _split_into_sentences(self, text: str) -> List[str]:
        """Split text into sentences"""
        # Simple sentence splitting (can be improved with spaCy/NLTK)
        sentences = re.split(r'(?<=[.!?])\s+', text)
        return [s.strip() for s in sentences if s.strip()]
    
    def create_chunk_metadata(self, 
                            block: ParsedBlock,
                            chunk_index: int,
                            doc_id: str) -> ChunkMetadata:
        """
        Create metadata for a chunk from a ParsedBlock.
        
        Args:
            block: Source ParsedBlock
            chunk_index: Index of this chunk
            doc_id: Document ID
            
        Returns:
            ChunkMetadata object
        """
        # Generate chunk ID
        chunk_id = f"{doc_id}_chunk_{chunk_index:04d}"
        
        # Extract relevant metadata
        metadata = ChunkMetadata(
            doc_id=doc_id,
            chunk_id=chunk_id,
            chunk_index=chunk_index,
            source=block.metadata.get('source', ''),
            block_type=block.type,
            confidence=block.confidence if hasattr(block, 'confidence') else 1.0,
            page_numbers=[block.page_number] if block.page_number else [],
            is_financial=block.metadata.get('is_financial', False),
            contains_table=block.type in [BlockType.TABLE, BlockType.FINANCIAL_TABLE],
            contains_formula=block.metadata.get('has_formulas', False),
            parent_doc_type=block.metadata.get('document_type')
        )
        
        return metadata
    
    def merge_small_chunks(self, chunks: List[Chunk], 
                          min_tokens: Optional[int] = None) -> List[Chunk]:
        """
        Merge chunks that are too small.
        
        Args:
            chunks: List of chunks
            min_tokens: Minimum tokens per chunk
            
        Returns:
            List of merged chunks
        """
        if not chunks:
            return chunks
        
        min_tokens = min_tokens or self.config.min_tokens
        merged = []
        current = None
        
        for chunk in chunks:
            if current is None:
                current = chunk
            elif current.token_count < min_tokens:
                # Merge with next chunk
                current.text += '\n\n' + chunk.text
                current.token_count = self.count_tokens(current.text)
                current.char_count = len(current.text)
                current.word_count = len(current.text.split())
                
                # Update metadata
                if chunk.metadata.page_numbers:
                    current.metadata.page_numbers.extend(chunk.metadata.page_numbers)
                current.metadata.next_chunk_id = chunk.metadata.next_chunk_id
            else:
                merged.append(current)
                current = chunk
        
        if current:
            merged.append(current)
        
        return merged
    
    def add_chunk_relationships(self, chunks: List[Chunk]) -> List[Chunk]:
        """
        Add relationship information between chunks.
        
        Updates prev_chunk_id and next_chunk_id in metadata.
        """
        for i, chunk in enumerate(chunks):
            if i > 0:
                chunk.metadata.prev_chunk_id = chunks[i-1].metadata.chunk_id
            if i < len(chunks) - 1:
                chunk.metadata.next_chunk_id = chunks[i+1].metadata.chunk_id
        
        return chunks