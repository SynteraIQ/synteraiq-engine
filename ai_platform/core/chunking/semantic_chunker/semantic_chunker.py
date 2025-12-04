"""
Semantic Chunker - Text chunker using semantic similarity.
"""

from typing import List, Optional, Union
import logging

from ai_platform.core.chunking.base_chunker import BaseChunker
from ai_platform.core.model.chunker.chunker_config import SemanticChunkerConfig
from ai_platform.core.model.chunker.chunk_result import ChunkResult, Chunk


class SemanticChunker(BaseChunker):
    """Text chunker that groups text based on semantic similarity."""
    
    def __init__(self, config: Optional[SemanticChunkerConfig] = None):
        """
        Initialize the semantic chunker.
        
        Args:
            config: Configuration for the chunker
        """
        # Use provided config or create default
        if config is None:
            self.config = SemanticChunkerConfig()
        else:
            self.config = config
        
        # Initialize base class with the config
        super().__init__(self.config)
        
        # Initialize embedding model (lazy loading)
        self._embedding_model = None
    
    def _get_config_class(self):
        """Get the semantic chunker config class."""
        return SemanticChunkerConfig
    
    def _get_embedding_model(self):
        """Get or initialize the embedding model."""
        if self._embedding_model is None:
            try:
                from sentence_transformers import SentenceTransformer
                self._embedding_model = SentenceTransformer(self.config.embedding_model)
                self.logger.info(f"Initialized embedding model: {self.config.embedding_model}")
            except ImportError:
                self.logger.error("sentence-transformers not available. Install with: pip install sentence-transformers")
                self._embedding_model = None
            except Exception as e:
                self.logger.error(f"Failed to initialize embedding model: {e}")
                self._embedding_model = None
        
        return self._embedding_model
    
    def chunk_text(self, text: Union[str, List[str]]) -> ChunkResult:
        """
        Chunk the given text using semantic similarity.
        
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
            
            # Check if embedding model is available
            embedding_model = self._get_embedding_model()
            if embedding_model is None:
                return self._get_chunking_result(
                    chunks=[],
                    success=False,
                    error="Embedding model not available"
                )
            
            # First, create initial chunks using simple splitting
            initial_chunks = self._create_initial_chunks(text)
            
            # Then, group chunks based on semantic similarity
            semantic_chunks = self._group_by_similarity(initial_chunks, embedding_model)
            
            # Convert to Chunk objects
            chunks = []
            for i, (chunk_text, start_char, end_char) in enumerate(semantic_chunks):
                chunk = self._create_chunk(
                    text=chunk_text,
                    chunk_index=i,
                    start_char=start_char,
                    end_char=end_char,
                    metadata={"chunking_method": "semantic"}
                )
                chunks.append(chunk)
            
            # Filter out chunks that are too small
            if self.config.min_chunk_size > 0:
                chunks = [
                    chunk for chunk in chunks 
                    if chunk.char_count >= self.config.min_chunk_size
                ]
            
            # Limit number of chunks if configured
            if self.config.max_chunks > 0 and len(chunks) > self.config.max_chunks:
                chunks = chunks[:self.config.max_chunks]
            
            processing_time = time.time() - start_time
            
            return self._get_chunking_result(
                chunks=chunks,
                success=True,
                processing_time=processing_time
            )
            
        except Exception as e:
            self.logger.error(f"Semantic chunking failed: {e}")
            processing_time = time.time() - start_time
            
            return self._get_chunking_result(
                chunks=[],
                success=False,
                error=f"Semantic chunking failed: {str(e)}",
                processing_time=processing_time
            )
    
    def _create_initial_chunks(self, text: str) -> List[tuple]:
        """
        Create initial chunks using simple splitting.
        
        Args:
            text: Text to split
            
        Returns:
            List of tuples (chunk_text, start_char, end_char)
        """
        chunks = []
        text_length = len(text)
        start = 0
        
        while start < text_length:
            end = min(start + self.config.chunk_size, text_length)
            chunk_text = text[start:end]
            chunks.append((chunk_text, start, end))
            
            start = end - self.config.chunk_overlap
            if start >= text_length:
                break
        
        return chunks
    
    def _group_by_similarity(self, chunks: List[tuple], embedding_model) -> List[tuple]:
        """
        Group chunks based on semantic similarity.
        
        Args:
            chunks: List of initial chunks
            embedding_model: Sentence transformer model
            
        Returns:
            List of grouped chunks
        """
        if len(chunks) <= 1:
            return chunks
        
        try:
            # Extract text from chunks
            chunk_texts = [chunk[0] for chunk in chunks]
            
            # Get embeddings
            embeddings = embedding_model.encode(chunk_texts)
            
            # Group similar chunks
            grouped_chunks = []
            current_group = [chunks[0]]
            current_start = chunks[0][1]
            
            for i in range(1, len(chunks)):
                # Calculate similarity with previous chunk
                similarity = self._calculate_similarity(embeddings[i-1], embeddings[i])
                
                if similarity >= self.config.similarity_threshold:
                    # Add to current group
                    current_group.append(chunks[i])
                else:
                    # Start new group
                    if current_group:
                        # Combine current group
                        combined_text = " ".join([chunk[0] for chunk in current_group])
                        combined_start = current_group[0][1]
                        combined_end = current_group[-1][2]
                        grouped_chunks.append((combined_text, combined_start, combined_end))
                    
                    current_group = [chunks[i]]
                    current_start = chunks[i][1]
            
            # Add final group
            if current_group:
                combined_text = " ".join([chunk[0] for chunk in current_group])
                combined_start = current_group[0][1]
                combined_end = current_group[-1][2]
                grouped_chunks.append((combined_text, combined_start, combined_end))
            
            return grouped_chunks
            
        except Exception as e:
            self.logger.warning(f"Semantic grouping failed, using original chunks: {e}")
            return chunks
    
    def _calculate_similarity(self, embedding1, embedding2) -> float:
        """
        Calculate cosine similarity between two embeddings.
        
        Args:
            embedding1: First embedding
            embedding2: Second embedding
            
        Returns:
            Similarity score between 0 and 1
        """
        import numpy as np
        
        # Calculate cosine similarity
        dot_product = np.dot(embedding1, embedding2)
        norm1 = np.linalg.norm(embedding1)
        norm2 = np.linalg.norm(embedding2)
        
        if norm1 == 0 or norm2 == 0:
            return 0.0
        
        similarity = dot_product / (norm1 * norm2)
        return float(similarity)
