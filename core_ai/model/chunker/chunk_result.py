"""
Chunk Result Models - Pydantic models for chunk results.
"""

from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from datetime import datetime


class Chunk(BaseModel):
    """Individual chunk model."""
    
    text: str = Field(description="The text content of the chunk")
    chunk_index: int = Field(description="Index of the chunk in the document")
    start_char: int = Field(description="Starting character position in the original text")
    end_char: int = Field(description="Ending character position in the original text")
    char_count: int = Field(description="Number of characters in the chunk")
    word_count: int = Field(description="Number of words in the chunk")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata for the chunk")
    created_at: datetime = Field(default_factory=datetime.now, description="When the chunk was created")


class ChunkResult(BaseModel):
    """Result of chunking operation."""
    
    success: bool = Field(description="Whether the chunking operation was successful")
    chunks: List[Chunk] = Field(default_factory=list, description="List of chunks created")
    total_chunks: int = Field(default=0, description="Total number of chunks created")
    total_characters: int = Field(default=0, description="Total number of characters processed")
    chunker_type: str = Field(description="Type of chunker used")
    config: Dict[str, Any] = Field(default_factory=dict, description="Configuration used for chunking")
    error: Optional[str] = Field(default=None, description="Error message if chunking failed")
    processing_time: Optional[float] = Field(default=None, description="Time taken to process in seconds")
    
    def __init__(self, **data):
        super().__init__(**data)
        # Auto-calculate derived fields
        if self.chunks:
            self.total_chunks = len(self.chunks)
            self.total_characters = sum(chunk.char_count for chunk in self.chunks)
