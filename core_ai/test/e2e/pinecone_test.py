import os
import asyncio
import time
from core_ai.vectordb.pinecone.pinecone import PineconeVectorDB
from core_ai.model.vectordb.vector_models import VectorDBConfig, Vector, VectorQuery


if __name__ == "__main__":

    # Configuration with namespace, searchable metadata support, and batch processing
    pinecone_vector_db = PineconeVectorDB(config=VectorDBConfig(
        dimension=1536,
        metric="cosine",
        index_type="flat",
        max_elements=1000000,
        ef_construction=200,
        m=16,
        ef=50,
        nlist=1000,
        nprobe=10,
        default_namespace="test-namespace",
        searchable_metadata_fields=["category", "user_id", "status", "workspace_id"],
        metadata_schema={
            "category": "string",
            "user_id": "string",
            "status": "string",
            "workspace_id": "string",
            "page": "number",
            "is_active": "boolean"
        },
        # Batch processing settings
        max_batch_size=25,  # Process max 25 vectors per API request
        max_concurrent_requests=3,  # Max 3 concurrent API requests
        metadata={
            "api_key": os.getenv("PINECONE_API_KEY"),
            "region": "us-east-1",
            "cloud": "aws",
            "index_name": "test"
        }
    ))
    res = asyncio.run(pinecone_vector_db.initialize())
    if res.success:
        print("Pinecone vector database initialized successfully")
    else:
        print(f"Failed to initialize Pinecone vector database: {res.message}")
        exit(1)

    # Create a vector with the correct dimension (must match config.dimension)
    vector = Vector(
        id="1",
        values=[0.1] * 1536,  # Must be exactly 1536 values to match the dimension
        metadata={"name": "test"}
    )
    
    # Insert the vector
    insert_result = asyncio.run(pinecone_vector_db.insert_vector(vector))
    if insert_result.success:
        print(f"Vector inserted successfully: {insert_result.message}")
    else:
        print(f"Failed to insert vector: {insert_result.error}")
    
    print("\n" + "="*50)
    print("SIMPLE PINECONE VECTOR DATABASE TESTS")
    print("="*50)
    
    async def run_simple_tests():
        """Run simple tests for Pinecone vector database."""
        
        # Test 1: Insert multiple vectors
        print("\n=== Test 1: Insert Multiple Vectors ===")
        
        test_vectors = [
            Vector(
                id="test_vector_1",
                values=[0.1] * 1536,
                metadata={
                    "category": "document",
                    "user_id": "user_123",
                    "status": "active"
                }
            ),
            Vector(
                id="test_vector_2",
                values=[0.2] * 1536,
                metadata={
                    "category": "image",
                    "user_id": "user_456",
                    "status": "draft"
                }
            )
        ]
        
        insert_result = await pinecone_vector_db.insert_vectors(test_vectors)
        if insert_result.success:
            print(f"✅ Inserted {insert_result.vectors_affected} vectors successfully")
        else:
            print(f"❌ Failed to insert vectors: {insert_result.error}")
            return
        
        # Test 2: Insert with namespace
        print("\n=== Test 2: Insert with Namespace ===")
        
        namespace_vector = Vector(
            id="namespace_test_1",
            values=[0.3] * 1536,
            metadata={
                "category": "document",
                "workspace": "test_workspace"
            }
        )
        
        namespace_result = await pinecone_vector_db.insert_vector(namespace_vector, namespace="test_namespace")
        if namespace_result.success:
            print(f"✅ Inserted vector in namespace: {namespace_result.message}")
        else:
            print(f"❌ Failed to insert vector in namespace: {namespace_result.error}")
        
        # Test 3: Stress Test - Insert 50 vectors
        print("\n=== Test 3: Stress Test - Insert 50 Vectors ===")
        
        # Generate 50 test vectors
        stress_vectors = []
        for i in range(50):
            vector = Vector(
                id=f"stress_test_{i+1}",
                values=[0.1 + (i * 0.01)] * 1536,  # Slightly different values for each vector
                metadata={
                    "category": "stress_test",
                    "user_id": f"user_{i+1}",
                    "status": "active",
                    "batch": "stress_batch",
                    "index": i+1
                }
            )
            stress_vectors.append(vector)
        
        print(f"Generated {len(stress_vectors)} vectors for stress test...")
        
        # Measure time for bulk insertion
        start_time = time.time()
        
        stress_result = await pinecone_vector_db.insert_vectors(stress_vectors)
        
        end_time = time.time()
        elapsed_time = end_time - start_time
        
        if stress_result.success:
            print(f"✅ Stress test completed successfully!")
            print(f"   Vectors inserted: {stress_result.vectors_affected}")
            print(f"   Time elapsed: {elapsed_time:.4f} seconds")
            print(f"   Average time per vector: {(elapsed_time / stress_result.vectors_affected):.4f} seconds")
            print(f"   Vectors per second: {(stress_result.vectors_affected / elapsed_time):.2f}")
        else:
            print(f"❌ Stress test failed: {stress_result.error}")
        
        print("\n" + "="*50)
        print("SIMPLE TESTS COMPLETED! 🎉")
        print("="*50)
    
    # Run the simple tests
    asyncio.run(run_simple_tests())
    