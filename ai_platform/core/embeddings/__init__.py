from ai_platform.core.embeddings.base_embedding import BaseEmbedding
from ai_platform.core.embeddings.embedding_factory import EmbeddingFactory

try:
    from ai_platform.core.embeddings.openai_embedding import OpenAIEmbedding
except ImportError:
    OpenAIEmbedding = None

try:
    from ai_platform.core.embeddings.hugging_face.sentence_transformers.sentence_transformers_embedding import (
        SentenceTransformersEmbedding,
    )
except ImportError:
    SentenceTransformersEmbedding = None

try:
    from ai_platform.core.embeddings.bedrock.bedrock_embedding import BedrockEmbedding
except ImportError:
    BedrockEmbedding = None
from ai_platform.core.model.embedding.embedding_result import EmbeddingResult
from ai_platform.core.model.embedding.embedding_config import (
    BaseEmbeddingConfig,
    OpenAIEmbeddingConfig,
    SentenceTransformersConfig,
    BedrockEmbeddingConfig,
)

__all__ = [
    "BaseEmbedding",
    "EmbeddingFactory",
    "OpenAIEmbedding",
    "SentenceTransformersEmbedding",
    "BedrockEmbedding",
    "EmbeddingResult",
    "BaseEmbeddingConfig",
    "OpenAIEmbeddingConfig",
    "SentenceTransformersConfig",
    "BedrockEmbeddingConfig",
]
