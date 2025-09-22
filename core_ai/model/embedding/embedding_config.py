"""
Embedding Configuration Models - Pydantic models for embedding configuration.
"""

from pydantic import BaseModel, Field
from typing import Optional, Dict, Any


class BaseEmbeddingConfig(BaseModel):
    """Base configuration for all embedding providers."""
    
    # Common settings
    model_name: str = Field(default="default", description="Name of the embedding model")
    dimensions: int = Field(default=384, ge=1, description="Embedding dimensions")
    batch_size: int = Field(default=100, ge=1, le=1000, description="Batch size for processing")
    max_text_length: int = Field(default=8192, ge=1, description="Maximum text length for embedding")
    
    # Performance settings
    timeout: int = Field(default=30, ge=1, le=300, description="Timeout in seconds")
    retry_attempts: int = Field(default=3, ge=0, le=10, description="Number of retry attempts")
    
    # Optional provider-specific settings
    provider_config: Optional[Dict[str, Any]] = Field(default=None, description="Provider-specific configuration")
    
    class Config:
        extra = "allow"  # Allow additional fields for provider-specific configs


class OpenAIEmbeddingConfig(BaseEmbeddingConfig):
    """Configuration for OpenAI embedding provider."""
    
    model_name: str = Field(default="text-embedding-3-small", description="OpenAI model name")
    dimensions: int = Field(default=1536, description="OpenAI embedding dimensions")
    api_key: Optional[str] = Field(default=None, description="OpenAI API key")
    organization: Optional[str] = Field(default=None, description="OpenAI organization ID")
    base_url: str = Field(default="https://api.openai.com/v1", description="OpenAI API base URL")
    
    # Rate limiting
    requests_per_minute: int = Field(default=60, ge=1, description="Requests per minute limit")
    tokens_per_minute: int = Field(default=150000, ge=1, description="Tokens per minute limit")


class SentenceTransformersConfig(BaseEmbeddingConfig):
    """Configuration for Sentence Transformers embedding provider."""
    
    model_name: str = Field(default="all-MiniLM-L6-v2", description="Sentence Transformers model name")
    dimensions: int = Field(default=384, description="Sentence Transformers embedding dimensions")
    model_path: Optional[str] = Field(default=None, description="Local path to model")
    device: str = Field(default="cpu", description="Device to run model on (cpu/cuda)")
    batch_size: int = Field(default=32, ge=1, le=128, description="Batch size for model inference")


class BedrockEmbeddingConfig(BaseEmbeddingConfig):
    """Configuration for AWS Bedrock embedding provider."""
    
    model_id: str = Field(default="amazon.titan-embed-text-v1", description="Bedrock model ID")
    dimensions: int = Field(default=1536, description="Bedrock embedding dimensions")
    region_name: str = Field(default="us-east-1", description="AWS region name")
    aws_access_key_id: Optional[str] = Field(default=None, description="AWS access key ID")
    aws_secret_access_key: Optional[str] = Field(default=None, description="AWS secret access key")
    aws_session_token: Optional[str] = Field(default=None, description="AWS session token")
    
    # Bedrock-specific batch settings
    max_batch_size: int = Field(default=25, ge=1, le=100, description="Maximum batch size for single API request")
    max_concurrent_requests: int = Field(default=5, ge=1, le=20, description="Maximum concurrent API requests")