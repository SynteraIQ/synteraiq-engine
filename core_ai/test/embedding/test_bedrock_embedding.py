#!/usr/bin/env python3
"""
Simple test for AWS Bedrock Embedding - just create and call.
"""

import asyncio
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

from core_ai.embedding.bedrock.bedrock_embedding import BedrockEmbedding
from core_ai.model.embedding.embedding_config import BedrockEmbeddingConfig


async def test_bedrock_embedding():
    """Simple test - create AWS Bedrock embedding model and call it."""
    
    print("🧪 Testing AWS Bedrock Embedding")
    print("=" * 40)
    
    # Create config
    config = BedrockEmbeddingConfig(
        model_name="amazon.titan-embed-text-v1",
        region_name="us-east-1",
        model_id="amazon.titan-embed-text-v1",
        aws_access_key_id="test-key",
        aws_secret_access_key="test-secret"
    )
    
    # Create embedder
    embedder = BedrockEmbedding(config)
    print(f"✅ Bedrock embedder created: {type(embedder).__name__}")
    print(f"   - Model: {embedder.model_name}")
    print(f"   - Region: {embedder.region_name}")
    print(f"   - Model ID: {embedder.model_id}")
    
    # Test text
    test_text = "This is a test sentence for embedding."
    print(f"\n📝 Testing with text: '{test_text}'")
    
    # Try to embed (will fail due to test credentials, but we test the interface)
    try:
        result = await embedder.embed_text(test_text)
        if result.success:
            print(f"✅ Embedding successful! Dimensions: {result.dimensions}")
        else:
            print(f"❌ Embedding failed: {result.error}")
    except Exception as e:
        print(f"❌ Exception during embedding: {e}")
    
    print("\n🎉 AWS Bedrock embedding test completed!")


if __name__ == "__main__":
    asyncio.run(test_bedrock_embedding())
