"""
Base Embedder - Abstract base class for embedding generation.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Union
from uuid import UUID
from datetime import datetime, timezone
import logging
import hashlib

logger = logging.getLogger(__name__)

class EmbeddingResult:
    """Result of embedding generation operation."""
    
    def __init__(
        self,
        success: bool,
        embeddings: Optional[List[List[float]]] = None,
        error: Optional[str] = None,
        processing_time_ms: Optional[float] = None,
        metadata: Optional[Dict[str, Any]] = None
    ):
        self.success = success
        self.embeddings = embeddings or []
        self.error = error
        self.processing_time_ms = processing_time_ms or 0.0
        self.metadata = metadata or {}

class EmbeddingCache:
    """Simple in-memory cache for embeddings."""
    
    def __init__(self, max_size: int = 10000):
        self.cache: Dict[str, List[float]] = {}
        self.max_size = max_size
        self.access_times: Dict[str, datetime] = {}
    
    def _generate_key(self, text: str, model_name: str) -> str:
        """Generate cache key for text and model."""
        content = f"{model_name}:{text}"
        return hashlib.md5(content.encode()).hexdigest()
    
    def get(self, text: str, model_name: str) -> Optional[List[float]]:
        """Get embedding from cache."""
        key = self._generate_key(text, model_name)
        if key in self.cache:
            self.access_times[key] = datetime.now(timezone.utc)
            return self.cache[key]
        return None
    
    def set(self, text: str, model_name: str, embedding: List[float]) -> None:
        """Store embedding in cache."""
        key = self._generate_key(text, model_name)
        
        # Evict oldest entries if cache is full
        if len(self.cache) >= self.max_size:
            self._evict_oldest()
        
        self.cache[key] = embedding
        self.access_times[key] = datetime.now(timezone.utc)
    
    def _evict_oldest(self) -> None:
        """Evict the oldest cache entry."""
        if not self.access_times:
            return
        
        oldest_key = min(self.access_times.keys(), key=lambda k: self.access_times[k])
        del self.cache[oldest_key]
        del self.access_times[oldest_key]
    
    def clear(self) -> None:
        """Clear the cache."""
        self.cache.clear()
        self.access_times.clear()
    
    def size(self) -> int:
        """Get cache size."""
        return len(self.cache)

class BaseEmbedder(ABC):
    """Abstract base class for embedding generation."""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self.logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}")
        
        # Embedding settings
        self.model_name = self.config.get("model_name", "default")
        self.model_version = self.config.get("model_version", "1.0")
        self.embedding_dimension = self.config.get("embedding_dimension", 384)
        self.batch_size = self.config.get("batch_size", 100)
        self.max_text_length = self.config.get("max_text_length", 8192)
        
        # Performance settings
        self.timeout_seconds = self.config.get("timeout_seconds", 30)
        self.retry_attempts = self.config.get("retry_attempts", 3)
        
        # Caching
        self.use_cache = self.config.get("use_cache", True)
        self.cache = EmbeddingCache() if self.use_cache else None
    
    @abstractmethod
    async def embed_text(
        self,
        text: str,
        options: Optional[Dict[str, Any]] = None
    ) -> EmbeddingResult:
        """
        Generate embedding for a single text.
        
        Args:
            text: Text to embed
            options: Embedding options
            
        Returns:
            EmbeddingResult with embedding or error
        """
        pass
    
    @abstractmethod
    async def embed_batch(
        self,
        texts: List[str],
        options: Optional[Dict[str, Any]] = None
    ) -> EmbeddingResult:
        """
        Generate embeddings for multiple texts.
        
        Args:
            texts: List of texts to embed
            options: Embedding options
            
        Returns:
            EmbeddingResult with embeddings or error
        """
        pass
    
    @abstractmethod
    def get_model_info(self) -> Dict[str, Any]:
        """Get information about the embedding model."""
        pass
    
    def validate_text(self, text: str) -> bool:
        """Validate text for embedding."""
        if not text or not text.strip():
            self.logger.warning("Empty or whitespace-only text")
            return False
        
        if len(text) > self.max_text_length:
            self.logger.warning(f"Text too long: {len(text)} characters")
            return False
        
        return True
    
    def validate_texts(self, texts: List[str]) -> List[str]:
        """Validate and filter texts for embedding."""
        if not texts:
            return []
        
        valid_texts = []
        for text in texts:
            if self.validate_text(text):
                valid_texts.append(text)
            else:
                self.logger.warning(f"Skipping invalid text: {text[:50]}...")
        
        return valid_texts
    
    async def _get_cached_embedding(self, text: str) -> Optional[List[float]]:
        """Get embedding from cache if available."""
        if not self.cache:
            return None
        
        return self.cache.get(text, self.model_name)
    
    async def _cache_embedding(self, text: str, embedding: List[float]) -> None:
        """Cache embedding for future use."""
        if not self.cache:
            return
        
        self.cache.set(text, self.model_name, embedding)
    
    def _preprocess_text(self, text: str) -> str:
        """Preprocess text before embedding."""
        if not text:
            return text
        
        # Basic text cleaning
        text = text.strip()
        
        # Remove excessive whitespace
        import re
        text = re.sub(r'\s+', ' ', text)
        
        # Truncate if too long
        if len(text) > self.max_text_length:
            text = text[:self.max_text_length]
            self.logger.warning(f"Text truncated to {self.max_text_length} characters")
        
        return text
    
    def _calculate_similarity(self, embedding1: List[float], embedding2: List[float]) -> float:
        """Calculate cosine similarity between two embeddings."""
        try:
            import numpy as np
            
            # Convert to numpy arrays
            vec1 = np.array(embedding1)
            vec2 = np.array(embedding2)
            
            # Calculate cosine similarity
            dot_product = np.dot(vec1, vec2)
            norm1 = np.linalg.norm(vec1)
            norm2 = np.linalg.norm(vec2)
            
            if norm1 == 0 or norm2 == 0:
                return 0.0
            
            similarity = dot_product / (norm1 * norm2)
            return float(similarity)
            
        except Exception as e:
            self.logger.error(f"Failed to calculate similarity: {e}")
            return 0.0
    
    def _batch_texts(self, texts: List[str]) -> List[List[str]]:
        """Split texts into batches for processing."""
        batches = []
        for i in range(0, len(texts), self.batch_size):
            batch = texts[i:i + self.batch_size]
            batches.append(batch)
        return batches
    
    def get_embedder_info(self) -> Dict[str, Any]:
        """Get embedder information and capabilities."""
        return {
            "embedder_class": self.__class__.__name__,
            "model_name": self.model_name,
            "model_version": self.model_version,
            "embedding_dimension": self.embedding_dimension,
            "batch_size": self.batch_size,
            "max_text_length": self.max_text_length,
            "use_cache": self.use_cache,
            "cache_size": self.cache.size() if self.cache else 0,
            "config": self.config
        }

