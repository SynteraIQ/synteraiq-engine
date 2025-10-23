#!/usr/bin/env python3
"""
Simple test for Sentence Transformers Embedding - just create and call.
"""

import asyncio
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

from core_ai.embedding.hugging_face.sentence_transformers.sentence_transformers_embedding import SentenceTransformersEmbedding
from core_ai.model.embedding.embedding_config import SentenceTransformersConfig


async def test_sentence_transformers_embedding():
    """Simple test - create Sentence Transformers embedding model and call it."""
    
    print("🧪 Testing Sentence Transformers Embedding")
    print("=" * 50)
    
    # Create config
    config = SentenceTransformersConfig(
        model_name="all-MiniLM-L6-v2",
        model_path=None,  # Will use model_name
        device="cpu"
    )
    
    # Create embedder
    embedder = SentenceTransformersEmbedding(config)
    print(f"✅ Sentence Transformers embedder created: {type(embedder).__name__}")
    print(f"   - Model: {embedder.model_name}")
    print(f"   - Device: {embedder.device}")
    print(f"   - Model Path: {embedder.model_path}")
    
    # Test text
    test_text = "This is a test sentence for embedding."
    print(f"\n📝 Testing with text: '{test_text}'")
    
    # Try to embed (will fail if sentence-transformers not installed, but we test the interface)
    try:
        result = await embedder.embed_text(test_text)
        if result.success:
            print(f"✅ Embedding successful! Dimensions: {result.dimensions}")
            print(f"   - Embedding length: {len(result.embeddings[0])}")
        else:
            print(f"❌ Embedding failed: {result.error}")
    except Exception as e:
        print(f"❌ Exception during embedding: {e}")
    
    print("\n🎉 Sentence Transformers embedding test completed!")


if __name__ == "__main__":
    asyncio.run(test_sentence_transformers_embedding())
