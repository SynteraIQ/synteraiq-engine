"""
Chunker Configuration Models - Pydantic models for chunker configurations.
"""

from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class BaseChunkerConfig(BaseModel):
    """Base configuration for all chunkers."""
    
    chunk_size: int = Field(default=1000, description="Maximum size of each chunk in characters")
    chunk_overlap: int = Field(default=200, description="Number of characters to overlap between chunks")
    min_chunk_size: int = Field(default=100, description="Minimum size of each chunk in characters")
    separators: List[str] = Field(default=["\n\n", "\n", " ", ""], description="Separators to use for splitting text")
    keep_separator: bool = Field(default=False, description="Whether to keep separators in chunks")
    strip_whitespace: bool = Field(default=True, description="Whether to strip whitespace from chunks")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata for chunks")


class VanillaChunkerConfig(BaseChunkerConfig):
    """Configuration for vanilla text chunker."""
    
    chunk_size: int = Field(default=1000, description="Maximum size of each chunk in characters")
    chunk_overlap: int = Field(default=200, description="Number of characters to overlap between chunks")


class SlidingChunkerConfig(BaseChunkerConfig):
    """Configuration for sliding window chunker."""
    
    chunk_size: int = Field(default=1000, description="Maximum size of each chunk in characters")
    chunk_overlap: int = Field(default=200, description="Number of characters to overlap between chunks")
    window_size: int = Field(default=500, description="Size of the sliding window")
    step_size: int = Field(default=250, description="Step size for the sliding window")


class PageChunkerConfig(BaseChunkerConfig):
    """Configuration for page-based chunker."""
    
    page_size: int = Field(default=2000, description="Maximum size of each page in characters")
    page_overlap: int = Field(default=400, description="Number of characters to overlap between pages")
    respect_sentences: bool = Field(default=True, description="Whether to respect sentence boundaries")
    respect_paragraphs: bool = Field(default=True, description="Whether to respect paragraph boundaries")


class SemanticChunkerConfig(BaseChunkerConfig):
    """Configuration for semantic chunker."""
    
    chunk_size: int = Field(default=1000, description="Maximum size of each chunk in characters")
    chunk_overlap: int = Field(default=200, description="Number of characters to overlap between chunks")
    similarity_threshold: float = Field(default=0.7, description="Similarity threshold for semantic grouping")
    embedding_model: str = Field(default="all-MiniLM-L6-v2", description="Embedding model for semantic analysis")
    max_chunks: int = Field(default=100, description="Maximum number of chunks to create")
