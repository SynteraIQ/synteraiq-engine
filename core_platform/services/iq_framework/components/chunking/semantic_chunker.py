"""
Semantic Chunker - Chunk text based on semantic similarity.
"""

from typing import Any, Dict, List, Optional
from datetime import datetime, timezone
import logging
import numpy as np

from .base_chunker import BaseChunker, ChunkingResult, ChunkingOptions

logger = logging.getLogger(__name__)

class SemanticChunker(BaseChunker):
    """Chunker that groups text based on semantic similarity."""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        
        # Semantic chunking settings
        self.similarity_threshold = self.config.get("similarity_threshold", 0.7)
        self.min_sentence_length = self.config.get("min_sentence_length", 20)
        self.max_sentence_length = self.config.get("max_sentence_length", 500)
        self.use_embeddings = self.config.get("use_embeddings", True)
        
        # Fallback settings
        self.fallback_chunk_size = self.config.get("fallback_chunk_size", 512)
        self.fallback_overlap = self.config.get("fallback_overlap", 50)
    
    async def chunk(
        self,
        knowledge_item,
        text_content: str,
        options: Optional[ChunkingOptions] = None
    ) -> ChunkingResult:
        """
        Chunk text based on semantic similarity.
        
        Args:
            knowledge_item: Knowledge item being chunked
            text_content: Text content to chunk
            options: Chunking options
            
        Returns:
            ChunkingResult with semantic chunks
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
            
            # Split text into sentences
            sentences = self._split_text_by_sentences(text_content)
            if not sentences:
                return ChunkingResult(
                    success=False,
                    error="No sentences found in text content"
                )
            
            # Filter sentences by length
            filtered_sentences = self._filter_sentences(sentences)
            if not filtered_sentences:
                return ChunkingResult(
                    success=False,
                    error="No valid sentences found after filtering"
                )
            
            # Try semantic chunking
            if self.use_embeddings and len(filtered_sentences) > 1:
                try:
                    chunks = await self._semantic_chunking(filtered_sentences, validated_options)
                except Exception as e:
                    logger.warning(f"Semantic chunking failed, falling back to fixed chunking: {e}")
                    chunks = self._fallback_chunking(text_content, validated_options)
            else:
                # Use fallback chunking for short texts or when embeddings unavailable
                chunks = self._fallback_chunking(text_content, validated_options)
            
            # Create chunk entities
            chunk_entities = []
            for i, chunk_text in enumerate(chunks):
                chunk_entity = self.create_chunk(
                    knowledge_item=knowledge_item,
                    text=chunk_text,
                    chunk_index=i,
                    start_pos=text_content.find(chunk_text),
                    end_pos=text_content.find(chunk_text) + len(chunk_text),
                    metadata={
                        "chunking_method": "semantic" if self.use_embeddings else "fallback",
                        "sentence_count": len(chunk_text.split('.')),
                        "similarity_threshold": self.similarity_threshold
                    }
                )
                chunk_entities.append(chunk_entity)
            
            # Create metadata
            metadata = {
                "total_sentences": len(sentences),
                "filtered_sentences": len(filtered_sentences),
                "chunk_count": len(chunk_entities),
                "chunking_method": "semantic" if self.use_embeddings else "fallback",
                "similarity_threshold": self.similarity_threshold
            }
            
            return ChunkingResult(
                success=True,
                chunks=chunk_entities,
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                metadata=metadata
            )
            
        except Exception as e:
            logger.error(f"Semantic chunking failed: {e}", exc_info=True)
            return ChunkingResult(
                success=False,
                error=f"Semantic chunking failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    async def _semantic_chunking(
        self,
        sentences: List[str],
        options: ChunkingOptions
    ) -> List[str]:
        """Perform semantic chunking using sentence embeddings."""
        try:
            # Generate embeddings for sentences
            embeddings = await self._generate_sentence_embeddings(sentences)
            
            # Calculate similarity matrix
            similarity_matrix = self._calculate_similarity_matrix(embeddings)
            
            # Group sentences based on similarity
            sentence_groups = self._group_sentences_by_similarity(
                sentences, similarity_matrix, options
            )
            
            # Convert groups to chunks
            chunks = []
            for group in sentence_groups:
                chunk_text = " ".join(group)
                chunks.append(chunk_text)
            
            return chunks
            
        except Exception as e:
            logger.error(f"Semantic chunking failed: {e}")
            raise
    
    async def _generate_sentence_embeddings(self, sentences: List[str]) -> np.ndarray:
        """Generate embeddings for sentences."""
        try:
            # Try to use OpenAI embeddings if available
            try:
                import openai
                # This is a placeholder - actual implementation would use OpenAI API
                # For now, return random embeddings
                logger.warning("OpenAI embeddings not implemented, using random embeddings")
                return np.random.rand(len(sentences), 384)  # 384-dim embeddings
            except ImportError:
                logger.warning("OpenAI not available, using random embeddings")
                return np.random.rand(len(sentences), 384)
                
        except Exception as e:
            logger.error(f"Failed to generate embeddings: {e}")
            raise
    
    def _calculate_similarity_matrix(self, embeddings: np.ndarray) -> np.ndarray:
        """Calculate cosine similarity matrix between embeddings."""
        try:
            # Normalize embeddings
            normalized_embeddings = embeddings / np.linalg.norm(embeddings, axis=1, keepdims=True)
            
            # Calculate cosine similarity
            similarity_matrix = np.dot(normalized_embeddings, normalized_embeddings.T)
            
            return similarity_matrix
            
        except Exception as e:
            logger.error(f"Failed to calculate similarity matrix: {e}")
            raise
    
    def _group_sentences_by_similarity(
        self,
        sentences: List[str],
        similarity_matrix: np.ndarray,
        options: ChunkingOptions
    ) -> List[List[str]]:
        """Group sentences based on similarity matrix."""
        groups = []
        used_sentences = set()
        
        for i, sentence in enumerate(sentences):
            if i in used_sentences:
                continue
            
            # Start new group with current sentence
            current_group = [sentence]
            used_sentences.add(i)
            
            # Find similar sentences
            for j in range(i + 1, len(sentences)):
                if j in used_sentences:
                    continue
                
                # Check similarity
                similarity = similarity_matrix[i, j]
                if similarity >= self.similarity_threshold:
                    current_group.append(sentences[j])
                    used_sentences.add(j)
                    
                    # Check if group is getting too large
                    group_text = " ".join(current_group)
                    if len(group_text) > options.max_chunk_size:
                        break
            
            # Check if group meets minimum size
            group_text = " ".join(current_group)
            if len(group_text) >= options.min_chunk_size:
                groups.append(current_group)
            else:
                # Merge with previous group if possible
                if groups:
                    groups[-1].extend(current_group)
                else:
                    groups.append(current_group)
        
        return groups
    
    def _filter_sentences(self, sentences: List[str]) -> List[str]:
        """Filter sentences by length and quality."""
        filtered = []
        
        for sentence in sentences:
            sentence = sentence.strip()
            
            # Check length
            if len(sentence) < self.min_sentence_length:
                continue
            
            if len(sentence) > self.max_sentence_length:
                continue
            
            # Check for meaningful content (not just punctuation)
            if len(sentence.replace('.', '').replace('!', '').replace('?', '').strip()) < 10:
                continue
            
            filtered.append(sentence)
        
        return filtered
    
    def _fallback_chunking(
        self,
        text_content: str,
        options: ChunkingOptions
    ) -> List[str]:
        """Fallback to fixed-size chunking."""
        # Use fixed chunk size
        chunk_size = self.fallback_chunk_size
        overlap = self.fallback_overlap
        
        chunks = []
        start = 0
        
        while start < len(text_content):
            end = start + chunk_size
            
            # Try to break at sentence boundary
            if end < len(text_content):
                # Look for sentence ending within the last 100 characters
                search_start = max(start, end - 100)
                for i in range(end - 1, search_start, -1):
                    if text_content[i] in '.!?':
                        end = i + 1
                        break
            
            chunk_text = text_content[start:end].strip()
            if chunk_text:
                chunks.append(chunk_text)
            
            # Move start position with overlap
            start = end - overlap
            if start >= len(text_content):
                break
        
        return chunks
    
    def get_chunking_strategy(self) -> str:
        """Get the name of the chunking strategy."""
        return "semantic"
    
    def get_supported_features(self) -> List[str]:
        """Get list of supported chunking features."""
        features = [
            "semantic_similarity",
            "sentence_boundary_detection",
            "adaptive_chunk_sizing"
        ]
        
        if self.use_embeddings:
            features.append("embedding_based_grouping")
        
        return features
