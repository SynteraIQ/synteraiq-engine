"""
AWS Bedrock Embedding Provider - AWS Bedrock embedding model integration.
"""

import boto3
from typing import List, Dict, Any, Optional
import asyncio
import logging

from core_ai.embedding.base_embedding import BaseEmbedding
from core_ai.model.embedding.embedding_result import EmbeddingResult
from core_ai.model.embedding.embedding_config import BedrockEmbeddingConfig

logger = logging.getLogger(__name__)


class BedrockEmbedding(BaseEmbedding):
    """AWS Bedrock embedding model integration."""
    
    def __init__(self, config: Optional[BedrockEmbeddingConfig] = None):
        # Use provided config or create default
        if config is None:
            self.config = BedrockEmbeddingConfig()
        else:
            self.config = config
        
        # Initialize base class with the config
        super().__init__(self.config)
        
        # AWS Bedrock settings from Pydantic config
        self.region_name = self.config.region_name
        self.model_id = self.config.model_id
        self.aws_access_key_id = self.config.aws_access_key_id
        self.aws_secret_access_key = self.config.aws_secret_access_key
        self.aws_session_token = self.config.aws_session_token
        
        # Initialize Bedrock client
        self._client = None
        self._initialize_client()
    
    def _get_config_class(self):
        """Get the Bedrock-specific config class."""
        return BedrockEmbeddingConfig
    
    def _initialize_client(self):
        """Initialize AWS Bedrock client."""
        try:            
            # Create Bedrock client
            session_kwargs = {
                "region_name": self.region_name
            }
            
            if self.aws_access_key_id:
                session_kwargs["aws_access_key_id"] = self.aws_access_key_id
            if self.aws_secret_access_key:
                session_kwargs["aws_secret_access_key"] = self.aws_secret_access_key
            if self.aws_session_token:
                session_kwargs["aws_session_token"] = self.aws_session_token
            
            session = boto3.Session(**session_kwargs)
            self._client = session.client("bedrock-runtime")
            
            self.logger.info(f"Initialized AWS Bedrock client with model: {self.model_id}")
            
        except ImportError:
            self.logger.error("boto3 not available. Install with: pip install boto3")
            self._client = None
        except Exception as e:
            self.logger.error(f"Failed to initialize AWS Bedrock client: {e}")
            self._client = None
    
    def _get_model_dimensions(self, model_id: str) -> int:
        """Get embedding dimensions for the model."""
        dimension_map = {
            "amazon.titan-embed-text-v1": 1536,
            "amazon.titan-embed-text-v2": 1024,
            "cohere.embed-english-v3": 1024,
            "cohere.embed-multilingual-v3": 1024,
        }
        return dimension_map.get(model_id, 1536)
    
    def _get_model_payload(self, model_id: str, texts: List[str]) -> Dict[str, Any]:
        """Get the payload format for the specific model."""
        if model_id.startswith("amazon.titan"):
            return {
                "inputText": texts[0] if len(texts) == 1 else texts
            }
        elif model_id.startswith("cohere"):
            return {
                "texts": texts,
                "input_type": "search_document" if len(texts) > 1 else "search_query"
            }
        else:
            # Default format
            return {
                "inputText": texts[0] if len(texts) == 1 else texts
            }
    
    async def embed_text(self, text: str) -> EmbeddingResult:
        """
        Generate embedding for a single text.
        
        Args:
            text: Text to embed
            
        Returns:
            EmbeddingResult with embedding or error
        """
        if not self._client:
            return EmbeddingResult(
                success=False,
                error="AWS Bedrock client not initialized"
            )
        
        if not self.validate_text(text):
            return EmbeddingResult(
                success=False,
                error="Invalid text input"
            )
        
        try:
            # Truncate text if needed
            text = self.truncate_text(text)
            
            # Prepare payload
            payload = self._get_model_payload(self.model_id, [text])
            
            # Run in thread pool to avoid blocking
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                self._client.invoke_model,
                self.model_id,
                payload
            )
            
            # Parse response based on model
            if self.model_id.startswith("amazon.titan"):
                import json
                response_body = json.loads(response["body"].read())
                embedding = response_body["embedding"]
            elif self.model_id.startswith("cohere"):
                import json
                response_body = json.loads(response["body"].read())
                embedding = response_body["embeddings"][0]
            else:
                # Default parsing
                import json
                response_body = json.loads(response["body"].read())
                embedding = response_body.get("embedding", response_body.get("embeddings", [[]])[0])
            
            return EmbeddingResult(
                success=True,
                embeddings=[embedding],
                model_name=self.model_id,
                dimensions=len(embedding)
            )
            
        except Exception as e:
            self.logger.error(f"AWS Bedrock embedding failed: {e}")
            return EmbeddingResult(
                success=False,
                error=f"AWS Bedrock embedding failed: {str(e)}"
            )
    
    async def embed_batch(self, texts: List[str]) -> EmbeddingResult:
        """
        Generate embeddings for multiple texts.
        
        Args:
            texts: List of texts to embed
            
        Returns:
            EmbeddingResult with embeddings or error
        """
        if not self._client:
            return EmbeddingResult(
                success=False,
                error="AWS Bedrock client not initialized"
            )
        
        if not texts:
            return EmbeddingResult(
                success=False,
                error="No texts provided"
            )
        
        # Validate and truncate texts
        valid_texts = []
        for text in texts:
            if self.validate_text(text):
                valid_texts.append(self.truncate_text(text))
            else:
                self.logger.warning(f"Skipping invalid text: {text[:50]}...")
        
        if not valid_texts:
            return EmbeddingResult(
                success=False,
                error="No valid texts to embed"
            )
        
        try:
            # Prepare payload
            payload = self._get_model_payload(self.model_id, valid_texts)
            
            # Run in thread pool to avoid blocking
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                self._client.invoke_model,
                self.model_id,
                payload
            )
            
            # Parse response based on model
            if self.model_id.startswith("amazon.titan"):
                import json
                response_body = json.loads(response["body"].read())
                embeddings = response_body["embedding"] if isinstance(response_body["embedding"][0], list) else [response_body["embedding"]]
            elif self.model_id.startswith("cohere"):
                import json
                response_body = json.loads(response["body"].read())
                embeddings = response_body["embeddings"]
            else:
                # Default parsing
                import json
                response_body = json.loads(response["body"].read())
                embeddings = response_body.get("embeddings", [response_body.get("embedding", [])])
            
            return EmbeddingResult(
                success=True,
                embeddings=embeddings,
                model_name=self.model_id,
                dimensions=len(embeddings[0]) if embeddings else 0
            )
            
        except Exception as e:
            self.logger.error(f"AWS Bedrock batch embedding failed: {e}")
            return EmbeddingResult(
                success=False,
                error=f"AWS Bedrock batch embedding failed: {str(e)}"
            )
    
    def get_model_info(self) -> Dict[str, Any]:
        """
        Get information about the embedding model.
        
        Returns:
            Dictionary with model information
        """
        return {
            "provider": "bedrock",
            "model_id": self.model_id,
            "region_name": self.region_name,
            "dimensions": self.dimensions
        }
