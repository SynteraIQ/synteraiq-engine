#!/usr/bin/env python3
"""
Simple test for Embedding Factory - just create and call.
"""

import asyncio
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

from core_ai.embedding.embedding_factory import EmbeddingFactory
from core_ai.model.embedding.embedding_config import (
    BaseEmbeddingConfig,
    OpenAIEmbeddingConfig,
    SentenceTransformersConfig,
    BedrockEmbeddingConfig
)


async def test_embedding_factory():
    """Simple test - create embedding models using factory and call them."""
    
    print("🧪 Testing Embedding Factory")
    print("=" * 40)
    
    # Test 1: OpenAI via factory
    print("\n1. Testing OpenAI via factory...")
    openai_config = OpenAIEmbeddingConfig(
        model_name="text-embedding-3-small",
        api_key="test-key"
    )
    openai_embedder = EmbeddingFactory.create_embedding("openai", openai_config)
    if openai_embedder:
        print(f"✅ OpenAI embedder created: {type(openai_embedder).__name__}")
        print(f"   - Model: {openai_embedder.model_name}")
    else:
        print("❌ Failed to create OpenAI embedder")
    
    # Test 2: Sentence Transformers via factory
    print("\n2. Testing Sentence Transformers via factory...")
    st_config = SentenceTransformersConfig(
        model_name="all-MiniLM-L6-v2",
        device="cpu"
    )
    st_embedder = EmbeddingFactory.create_embedding("sentence-transformers", st_config)
    if st_embedder:
        print(f"✅ Sentence Transformers embedder created: {type(st_embedder).__name__}")
        print(f"   - Model: {st_embedder.model_name}")
    else:
        print("❌ Failed to create Sentence Transformers embedder")
    
    # Test 3: Bedrock via factory
    print("\n3. Testing Bedrock via factory...")
    bedrock_config = BedrockEmbeddingConfig(
        model_name="amazon.titan-embed-text-v1",
        region_name="us-east-1"
    )
    bedrock_embedder = EmbeddingFactory.create_embedding("bedrock", bedrock_config)
    if bedrock_embedder:
        print(f"✅ Bedrock embedder created: {type(bedrock_embedder).__name__}")
        print(f"   - Model: {bedrock_embedder.model_name}")
    else:
        print("❌ Failed to create Bedrock embedder")
    
    # Test 4: Model-based factory
    print("\n4. Testing model-based factory...")
    model_embedder = EmbeddingFactory.create_embedding_by_model(
        "text-embedding-3-small",
        BaseEmbeddingConfig()
    )
    if model_embedder:
        print(f"✅ Model-based embedder created: {type(model_embedder).__name__}")
        print(f"   - Model: {model_embedder.model_name}")
    else:
        print("❌ Failed to create model-based embedder")
    
    # Test 5: Available providers
    print("\n5. Available providers:")
    providers = EmbeddingFactory.get_available_providers()
    for provider in providers:
        print(f"   - {provider}")
    
    print("\n🎉 Embedding Factory test completed!")


if __name__ == "__main__":
    asyncio.run(test_embedding_factory())
