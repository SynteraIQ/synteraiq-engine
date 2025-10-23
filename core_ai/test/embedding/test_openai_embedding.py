#!/usr/bin/env python3
"""
Simple test for OpenAI Embedding - just create and call.
"""

import asyncio
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

from core_ai.embedding.openai.openai_embedding import OpenAIEmbedding
from core_ai.model.embedding.embedding_config import OpenAIEmbeddingConfig


async def test_openai_embedding():
    """Simple test - create OpenAI embedding model and call it."""
    
    print("🧪 Testing OpenAI Embedding")
    print("=" * 40)
    
    # Create config
    config = OpenAIEmbeddingConfig(
        model_name="text-embedding-3-small",
        api_key="test-key",  # This will fail but we just want to test creation
        organization="test-org"
    )
    
    # Create embedder
    embedder = OpenAIEmbedding(config)
    print(f"✅ OpenAI embedder created: {type(embedder).__name__}")
    print(f"   - Model: {embedder.model_name}")
    print(f"   - API Key: {embedder.api_key[:10]}...")
    
    # Test text
    test_text = "This is a test sentence for embedding."
    print(f"\n📝 Testing with text: '{test_text}'")
    
    # Try to embed (will fail due to test API key, but we test the interface)
    try:
        result = await embedder.embed_text(test_text)
        if result.success:
            print(f"✅ Embedding successful! Dimensions: {result.dimensions}")
        else:
            print(f"❌ Embedding failed: {result.error}")
    except Exception as e:
        print(f"❌ Exception during embedding: {e}")
    
    print("\n🎉 OpenAI embedding test completed!")


if __name__ == "__main__":
    asyncio.run(test_openai_embedding())
