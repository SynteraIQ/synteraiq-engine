"""
Local Embedder - Local embedding model integration.
"""

from typing import Any, Dict, List, Optional
from datetime import datetime, timezone
import logging

from .base_embedder import BaseEmbedder, EmbeddingResult

logger = logging.getLogger(__name__)

class LocalEmbedder(BaseEmbedder):
    """Local embedding model integration using sentence-transformers."""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        
        # Local model settings
        self.model_name = self.config.get("model_name", "all-MiniLM-L6-v2")
        self.model_path = self.config.get("model_path")
        self.device = self.config.get("device", "cpu")
        self.batch_size = self.config.get("batch_size", 32)
        
        # Model-specific settings
        self.embedding_dimension = self._get_model_dimension(self.model_name)
        
        # Initialize model
        self._model = None
        self._tokenizer = None
        self._initialize_model()
    
    def _initialize_model(self):
        """Initialize the local embedding model."""
        try:
            from sentence_transformers import SentenceTransformer
            
            # Load model
            if self.model_path:
                self._model = SentenceTransformer(self.model_path, device=self.device)
            else:
                self._model = SentenceTransformer(self.model_name, device=self.device)
            
            logger.info(f"Initialized local embedding model: {self.model_name}")
            
        except ImportError:
            logger.error("sentence-transformers not available. Install with: pip install sentence-transformers")
            self._model = None
        except Exception as e:
            logger.error(f"Failed to initialize local embedding model: {e}")
            self._model = None
    
    def _get_model_dimension(self, model_name: str) -> int:
        """Get embedding dimension for model."""
        dimensions = {
            "all-MiniLM-L6-v2": 384,
            "all-MiniLM-L12-v2": 384,
            "all-mpnet-base-v2": 768,
            "all-distilroberta-v1": 768,
            "paraphrase-multilingual-MiniLM-L12-v2": 384,
            "paraphrase-multilingual-mpnet-base-v2": 768,
        }
        return dimensions.get(model_name, 384)
    
    async def embed_text(
        self,
        text: str,
        options: Optional[Dict[str, Any]] = None
    ) -> EmbeddingResult:
        """
        Generate embedding for a single text using local model.
        
        Args:
            text: Text to embed
            options: Embedding options
            
        Returns:
            EmbeddingResult with embedding or error
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            # Validate input
            if not self.validate_text(text):
                return EmbeddingResult(
                    success=False,
                    error="Invalid text for embedding"
                )
            
            if not self._model:
                return EmbeddingResult(
                    success=False,
                    error="Local embedding model not initialized"
                )
            
            # Check cache first
            cached_embedding = await self._get_cached_embedding(text)
            if cached_embedding:
                return EmbeddingResult(
                    success=True,
                    embeddings=[cached_embedding],
                    processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                    metadata={"cached": True, "model": self.model_name}
                )
            
            # Preprocess text
            processed_text = self._preprocess_text(text)
            
            # Generate embedding
            embedding = await self._generate_embedding(processed_text, options)
            
            # Cache result
            await self._cache_embedding(text, embedding)
            
            return EmbeddingResult(
                success=True,
                embeddings=[embedding],
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                metadata={"cached": False, "model": self.model_name}
            )
            
        except Exception as e:
            logger.error(f"Local embedding failed: {e}", exc_info=True)
            return EmbeddingResult(
                success=False,
                error=f"Local embedding failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    async def embed_batch(
        self,
        texts: List[str],
        options: Optional[Dict[str, Any]] = None
    ) -> EmbeddingResult:
        """
        Generate embeddings for multiple texts using local model.
        
        Args:
            texts: List of texts to embed
            options: Embedding options
            
        Returns:
            EmbeddingResult with embeddings or error
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            # Validate inputs
            valid_texts = self.validate_texts(texts)
            if not valid_texts:
                return EmbeddingResult(
                    success=False,
                    error="No valid texts for embedding"
                )
            
            if not self._model:
                return EmbeddingResult(
                    success=False,
                    error="Local embedding model not initialized"
                )
            
            # Check cache for all texts
            cached_embeddings = []
            uncached_texts = []
            uncached_indices = []
            
            for i, text in enumerate(valid_texts):
                cached_embedding = await self._get_cached_embedding(text)
                if cached_embedding:
                    cached_embeddings.append((i, cached_embedding))
                else:
                    uncached_texts.append(text)
                    uncached_indices.append(i)
            
            # Generate embeddings for uncached texts
            new_embeddings = []
            if uncached_texts:
                new_embeddings = await self._generate_batch_embeddings(uncached_texts, options)
                
                # Cache new embeddings
                for text, embedding in zip(uncached_texts, new_embeddings):
                    await self._cache_embedding(text, embedding)
            
            # Combine cached and new embeddings in correct order
            all_embeddings = [None] * len(valid_texts)
            
            # Add cached embeddings
            for i, embedding in cached_embeddings:
                all_embeddings[i] = embedding
            
            # Add new embeddings
            for i, embedding in zip(uncached_indices, new_embeddings):
                all_embeddings[i] = embedding
            
            # Calculate cache hit rate
            cache_hit_rate = len(cached_embeddings) / len(valid_texts) if valid_texts else 0
            
            return EmbeddingResult(
                success=True,
                embeddings=all_embeddings,
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                metadata={
                    "cached_count": len(cached_embeddings),
                    "new_count": len(new_embeddings),
                    "cache_hit_rate": cache_hit_rate,
                    "model": self.model_name
                }
            )
            
        except Exception as e:
            logger.error(f"Local batch embedding failed: {e}", exc_info=True)
            return EmbeddingResult(
                success=False,
                error=f"Local batch embedding failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    async def _generate_embedding(
        self,
        text: str,
        options: Optional[Dict[str, Any]]
    ) -> List[float]:
        """Generate embedding for a single text."""
        try:
            # Generate embedding
            embedding = self._model.encode(text, convert_to_tensor=False)
            
            # Convert to list if needed
            if hasattr(embedding, 'tolist'):
                embedding = embedding.tolist()
            
            return embedding
            
        except Exception as e:
            logger.error(f"Local model embedding failed: {e}")
            raise
    
    async def _generate_batch_embeddings(
        self,
        texts: List[str],
        options: Optional[Dict[str, Any]]
    ) -> List[List[float]]:
        """Generate embeddings for multiple texts."""
        try:
            # Generate embeddings in batches
            all_embeddings = []
            
            for i in range(0, len(texts), self.batch_size):
                batch_texts = texts[i:i + self.batch_size]
                
                # Generate embeddings for batch
                batch_embeddings = self._model.encode(
                    batch_texts,
                    convert_to_tensor=False,
                    show_progress_bar=False
                )
                
                # Convert to list if needed
                if hasattr(batch_embeddings, 'tolist'):
                    batch_embeddings = batch_embeddings.tolist()
                
                all_embeddings.extend(batch_embeddings)
            
            return all_embeddings
            
        except Exception as e:
            logger.error(f"Local model batch embedding failed: {e}")
            raise
    
    def get_model_info(self) -> Dict[str, Any]:
        """Get information about the local embedding model."""
        return {
            "provider": "local",
            "model_name": self.model_name,
            "model_path": self.model_path,
            "embedding_dimension": self.embedding_dimension,
            "device": self.device,
            "batch_size": self.batch_size,
            "model_initialized": self._model is not None
        }

