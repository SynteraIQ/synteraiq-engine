#!/usr/bin/env python3
"""
Simple test for all embedding models - just create and call.
"""

import asyncio
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

from core_ai.embedding.openai.openai_embedding import OpenAIEmbedding
from core_ai.embedding.hugging_face.sentence_transformers.sentence_transformers_embedding import SentenceTransformersEmbedding
from core_ai.embedding.bedrock.bedrock_embedding import BedrockEmbedding
from core_ai.embedding.embedding_factory import EmbeddingFactory
from core_ai.model.embedding.embedding_config import (
    OpenAIEmbeddingConfig,
    SentenceTransformersConfig,
    BedrockEmbeddingConfig,
    BaseEmbeddingConfig
)


async def test_all_embeddings():
    """Simple test - create all embedding models and call them."""
    
    print("🧪 Testing All Embedding Models")
    print("=" * 50)
    
    test_text = "This is a test sentence for embedding."
    
    # Test 1: OpenAI Embedding
    print("\n1. Testing OpenAI Embedding...")
    try:
        openai_config = OpenAIEmbeddingConfig(
            model_name="text-embedding-3-small",
            api_key="test-key"
        )
        openai_embedder = OpenAIEmbedding(openai_config)
        print(f"✅ OpenAI embedder created: {type(openai_embedder).__name__}")
        
        result = await openai_embedder.embed_text(test_text)
        if result.success:
            print(f"   ✅ Embedding successful! Dimensions: {result.dimensions}")
        else:
            print(f"   ❌ Embedding failed: {result.error}")
    except Exception as e:
        print(f"   ❌ Exception: {e}")
    
    # Test 2: Sentence Transformers Embedding
    print("\n2. Testing Sentence Transformers Embedding...")
    try:
        st_config = SentenceTransformersConfig(
            model_name="all-MiniLM-L6-v2",
            device="cpu"
        )
        st_embedder = SentenceTransformersEmbedding(st_config)
        print(f"✅ Sentence Transformers embedder created: {type(st_embedder).__name__}")
        
        result = await st_embedder.embed_text(test_text)
        if result.success:
            print(f"   ✅ Embedding successful! Dimensions: {result.dimensions}")
        else:
            print(f"   ❌ Embedding failed: {result.error}")
    except Exception as e:
        print(f"   ❌ Exception: {e}")
    
    # Test 3: Bedrock Embedding
    print("\n3. Testing AWS Bedrock Embedding...")
    try:
        bedrock_config = BedrockEmbeddingConfig(
            model_name="amazon.titan-embed-text-v1",
            region_name="us-east-1"
        )
        bedrock_embedder = BedrockEmbedding(bedrock_config)
        print(f"✅ Bedrock embedder created: {type(bedrock_embedder).__name__}")
        
        result = await bedrock_embedder.embed_text(test_text)
        if result.success:
            print(f"   ✅ Embedding successful! Dimensions: {result.dimensions}")
        else:
            print(f"   ❌ Embedding failed: {result.error}")
    except Exception as e:
        print(f"   ❌ Exception: {e}")
    
    # Test 4: Factory Test
    print("\n4. Testing Embedding Factory...")
    try:
        factory_embedder = EmbeddingFactory.create_embedding("openai", openai_config)
        if factory_embedder:
            print(f"✅ Factory embedder created: {type(factory_embedder).__name__}")
        else:
            print("❌ Factory failed to create embedder")
    except Exception as e:
        print(f"   ❌ Exception: {e}")
    
    print("\n" + "=" * 50)
    print("🎉 All embedding tests completed!")
    print("\nNote: Some tests may fail due to missing API keys or dependencies.")
    print("This is expected - we're just testing the interface and creation.")


if __name__ == "__main__":
    asyncio.run(test_all_embeddings())
