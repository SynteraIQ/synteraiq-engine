"""
Test scenario for search_vectors functionality in Pinecone Vector Database.
This test focuses on testing various search scenarios including filtering and namespaces.
"""

import os
import asyncio
import time
from core_ai.vectordb.pinecone.pinecone import PineconeVectorDB
from core_ai.model.vectordb.vector_models import VectorDBConfig, Vector, VectorQuery


async def setup_test_data(vector_db: PineconeVectorDB):
    """Setup test data for search scenarios."""
    print("Setting up test data...")
    
    # Create diverse test vectors with different categories and metadata
    test_vectors = [
        # Document vectors
        Vector(
            id="doc_1",
            values=[0.1, 0.2, 0.3] + [0.1] * 1533,  # Similar to doc_2 for similarity testing
            metadata={
                "category": "document",
                "type": "pdf",
                "user_id": "user_123",
                "workspace_id": "workspace_a",
                "status": "active",
                "language": "en",
                "page_count": 10,
                "created_at": "2024-01-01",
                "tags": ["important", "technical"]
            }
        ),
        Vector(
            id="doc_2", 
            values=[0.12, 0.22, 0.32] + [0.1] * 1533,  # Similar to doc_1
            metadata={
                "category": "document",
                "type": "docx",
                "user_id": "user_123",
                "workspace_id": "workspace_a",
                "status": "active",
                "language": "en",
                "page_count": 5,
                "created_at": "2024-01-02",
                "tags": ["important"]
            }
        ),
        Vector(
            id="doc_3",
            values=[0.5, 0.6, 0.7] + [0.2] * 1533,  # Different from doc_1, doc_2
            metadata={
                "category": "document",
                "type": "txt",
                "user_id": "user_456",
                "workspace_id": "workspace_b",
                "status": "draft",
                "language": "es",
                "page_count": 15,
                "created_at": "2024-01-03",
                "tags": ["draft"]
            }
        ),
        
        # Image vectors
        Vector(
            id="img_1",
            values=[0.8, 0.9, 1.0] + [0.3] * 1533,
            metadata={
                "category": "image",
                "type": "jpg",
                "user_id": "user_789",
                "workspace_id": "workspace_a",
                "status": "active",
                "resolution": "1920x1080",
                "file_size": 2048000,
                "created_at": "2024-01-04",
                "tags": ["screenshot", "ui"]
            }
        ),
        Vector(
            id="img_2",
            values=[0.85, 0.95, 1.05] + [0.3] * 1533,  # Similar to img_1
            metadata={
                "category": "image",
                "type": "png",
                "user_id": "user_789",
                "workspace_id": "workspace_b",
                "status": "active",
                "resolution": "2560x1440",
                "file_size": 4096000,
                "created_at": "2024-01-05",
                "tags": ["diagram", "technical"]
            }
        ),
        
        # Video vectors
        Vector(
            id="vid_1",
            values=[1.1, 1.2, 1.3] + [0.4] * 1533,
            metadata={
                "category": "video",
                "type": "mp4",
                "user_id": "user_123",
                "workspace_id": "workspace_a",
                "status": "active",
                "duration": 120,
                "resolution": "1080p",
                "file_size": 50000000,
                "created_at": "2024-01-06",
                "tags": ["tutorial", "educational"]
            }
        )
    ]
    
    # Insert test vectors
    insert_result = await vector_db.insert_vectors(test_vectors)
    if insert_result.success:
        print(f"✅ Inserted {insert_result.vectors_affected} test vectors")
    else:
        print(f"❌ Failed to insert test vectors: {insert_result.error}")
        return False
    
    # Insert vectors in different namespaces
    namespace_vectors = [
        Vector(
            id="ns_doc_1",
            values=[0.3, 0.4, 0.5] + [0.15] * 1533,
            metadata={
                "category": "document",
                "user_id": "ns_user_1",
                "workspace_id": "namespace_workspace",
                "status": "active"
            }
        ),
        Vector(
            id="ns_img_1", 
            values=[0.9, 1.0, 1.1] + [0.35] * 1533,
            metadata={
                "category": "image",
                "user_id": "ns_user_1",
                "workspace_id": "namespace_workspace",
                "status": "active"
            }
        )
    ]
    
    # Insert in namespace
    ns_insert_result = await vector_db.insert_vectors(namespace_vectors, namespace="test_namespace")
    if ns_insert_result.success:
        print(f"✅ Inserted {ns_insert_result.vectors_affected} vectors in namespace")
    else:
        print(f"❌ Failed to insert namespace vectors: {ns_insert_result.error}")
        return False
    
    return True


async def test_basic_search(vector_db: PineconeVectorDB):
    """Test basic similarity search without filters."""
    print("\n=== Test 1: Basic Similarity Search ===")
    
    # Query similar to documents (should find doc_1, doc_2)
    query_vector = [0.11, 0.21, 0.31] + [0.1] * 1533
    
    query = VectorQuery(
        vector=query_vector,
        top_k=5,
        include_metadata=True,
        include_values=False
    )
    
    start_time = time.time()
    results = await vector_db.search_vectors(query)
    end_time = time.time()
    
    print(f"Search completed in {end_time - start_time:.4f} seconds")
    print(f"Found {len(results)} similar vectors:")
    
    for i, result in enumerate(results, 1):
        print(f"  {i}. ID: {result.id}, Score: {result.score:.4f}")
        if result.metadata:
            print(f"     Category: {result.metadata.get('category')}, Type: {result.metadata.get('type')}")
            print(f"     User: {result.metadata.get('user_id')}, Workspace: {result.metadata.get('workspace_id')}")


async def test_category_filtering(vector_db: PineconeVectorDB):
    """Test search with category filtering."""
    print("\n=== Test 2: Category Filtering ===")
    
    query_vector = [0.5, 0.6, 0.7] + [0.2] * 1533
    
    # Search only for documents
    query = VectorQuery(
        vector=query_vector,
        top_k=10,
        filter={"category": "document"},
        include_metadata=True
    )
    
    results = await vector_db.search_vectors(query)
    print(f"Found {len(results)} documents:")
    
    for result in results:
        print(f"  ID: {result.id}, Score: {result.score:.4f}")
        if result.metadata:
            print(f"    Type: {result.metadata.get('type')}, Status: {result.metadata.get('status')}")
    
    # Search only for images
    query = VectorQuery(
        vector=query_vector,
        top_k=10,
        filter={"category": "image"},
        include_metadata=True
    )
    
    results = await vector_db.search_vectors(query)
    print(f"\nFound {len(results)} images:")
    
    for result in results:
        print(f"  ID: {result.id}, Score: {result.score:.4f}")
        if result.metadata:
            print(f"    Type: {result.metadata.get('type')}, Resolution: {result.metadata.get('resolution')}")


async def test_user_workspace_filtering(vector_db: PineconeVectorDB):
    """Test search with user and workspace filtering."""
    print("\n=== Test 3: User & Workspace Filtering ===")
    
    query_vector = [0.2, 0.3, 0.4] + [0.15] * 1533
    
    # Search for user_123's content
    query = VectorQuery(
        vector=query_vector,
        top_k=10,
        filter={"user_id": "user_123"},
        include_metadata=True
    )
    
    results = await vector_db.search_vectors(query)
    print(f"Found {len(results)} items from user_123:")
    
    for result in results:
        print(f"  ID: {result.id}, Score: {result.score:.4f}")
        if result.metadata:
            print(f"    Category: {result.metadata.get('category')}, Workspace: {result.metadata.get('workspace_id')}")
    
    # Search in specific workspace
    query = VectorQuery(
        vector=query_vector,
        top_k=10,
        filter={"workspace_id": "workspace_a"},
        include_metadata=True
    )
    
    results = await vector_db.search_vectors(query)
    print(f"\nFound {len(results)} items in workspace_a:")
    
    for result in results:
        print(f"  ID: {result.id}, Score: {result.score:.4f}")
        if result.metadata:
            print(f"    Category: {result.metadata.get('category')}, User: {result.metadata.get('user_id')}")


async def test_complex_filtering(vector_db: PineconeVectorDB):
    """Test complex filtering with multiple conditions."""
    print("\n=== Test 4: Complex Filtering ===")
    
    query_vector = [0.3, 0.4, 0.5] + [0.2] * 1533
    
    # Search for active documents from user_123
    query = VectorQuery(
        vector=query_vector,
        top_k=10,
        filter={
            "$and": [
                {"category": "document"},
                {"user_id": "user_123"},
                {"status": "active"}
            ]
        },
        include_metadata=True
    )
    
    results = await vector_db.search_vectors(query)
    print(f"Found {len(results)} active documents from user_123:")
    
    for result in results:
        print(f"  ID: {result.id}, Score: {result.score:.4f}")
        if result.metadata:
            print(f"    Type: {result.metadata.get('type')}, Language: {result.metadata.get('language')}")
    
    # Search for images with specific resolution
    query = VectorQuery(
        vector=query_vector,
        top_k=10,
        filter={
            "$and": [
                {"category": "image"},
                {"resolution": {"$in": ["1920x1080", "2560x1440"]}}
            ]
        },
        include_metadata=True
    )
    
    results = await vector_db.search_vectors(query)
    print(f"\nFound {len(results)} images with HD resolution:")
    
    for result in results:
        print(f"  ID: {result.id}, Score: {result.score:.4f}")
        if result.metadata:
            print(f"    Resolution: {result.metadata.get('resolution')}, Size: {result.metadata.get('file_size')}")


async def test_namespace_search(vector_db: PineconeVectorDB):
    """Test search within specific namespaces."""
    print("\n=== Test 5: Namespace Search ===")
    
    query_vector = [0.4, 0.5, 0.6] + [0.25] * 1533
    
    # Search in default namespace
    query = VectorQuery(
        vector=query_vector,
        top_k=10,
        include_metadata=True
    )
    
    results = await vector_db.search_vectors(query)
    print(f"Found {len(results)} vectors in default namespace:")
    
    for result in results:
        print(f"  ID: {result.id}, Score: {result.score:.4f}")
        if result.metadata:
            print(f"    Category: {result.metadata.get('category')}")
    
    # Search in specific namespace
    query = VectorQuery(
        vector=query_vector,
        top_k=10,
        namespace="test_namespace",
        include_metadata=True
    )
    
    results = await vector_db.search_vectors(query)
    print(f"\nFound {len(results)} vectors in 'test_namespace':")
    
    for result in results:
        print(f"  ID: {result.id}, Score: {result.score:.4f}")
        if result.metadata:
            print(f"    Category: {result.metadata.get('category')}, Workspace: {result.metadata.get('workspace_id')}")


async def test_performance_search(vector_db: PineconeVectorDB):
    """Test search performance with multiple queries."""
    print("\n=== Test 6: Search Performance ===")
    
    # Test multiple searches and measure performance
    query_vectors = [
        [0.1, 0.2, 0.3] + [0.1] * 1533,  # Similar to documents
        [0.8, 0.9, 1.0] + [0.3] * 1533,  # Similar to images
        [1.1, 1.2, 1.3] + [0.4] * 1533,  # Similar to videos
    ]
    
    total_start_time = time.time()
    
    for i, query_vector in enumerate(query_vectors, 1):
        start_time = time.time()
        
        query = VectorQuery(
            vector=query_vector,
            top_k=5,
            include_metadata=True
        )
        
        results = await vector_db.search_vectors(query)
        
        end_time = time.time()
        elapsed = end_time - start_time
        
        print(f"Query {i}: Found {len(results)} results in {elapsed:.4f} seconds")
        if results:
            print(f"  Top result: {results[0].id} (score: {results[0].score:.4f})")
    
    total_end_time = time.time()
    total_elapsed = total_end_time - total_start_time
    
    print(f"\nTotal time for {len(query_vectors)} queries: {total_elapsed:.4f} seconds")
    print(f"Average time per query: {total_elapsed / len(query_vectors):.4f} seconds")


async def cleanup_test_data(vector_db: PineconeVectorDB):
    """Clean up test data."""
    print("\n=== Cleanup Test Data ===")
    
    # Delete vectors from default namespace
    default_vectors = ["doc_1", "doc_2", "doc_3", "img_1", "img_2", "vid_1"]
    delete_result = await vector_db.delete_vectors(default_vectors)
    
    if delete_result.success:
        print(f"✅ Deleted {delete_result.vectors_affected} vectors from default namespace")
    
    # Delete vectors from namespace
    namespace_vectors = ["ns_doc_1", "ns_img_1"]
    ns_delete_result = await vector_db.delete_vectors(namespace_vectors, namespace="test_namespace")
    
    if ns_delete_result.success:
        print(f"✅ Deleted {ns_delete_result.vectors_affected} vectors from namespace")


async def main():
    """Run comprehensive search tests."""
    print("Pinecone Vector Database - Search Vectors Test")
    print("=" * 60)
    
    # Initialize vector database
    vector_db = PineconeVectorDB(config=VectorDBConfig(
        dimension=1536,
        metric="cosine",
        index_type="flat",
        default_namespace="test-namespace",
        searchable_metadata_fields=[
            "category", "type", "user_id", "workspace_id", "status", 
            "language", "resolution", "created_at", "tags"
        ],
        metadata_schema={
            "category": "string",
            "type": "string",
            "user_id": "string",
            "workspace_id": "string",
            "status": "string",
            "language": "string",
            "resolution": "string",
            "created_at": "string",
            "page_count": "number",
            "file_size": "number",
            "duration": "number"
        },
        metadata={
            "api_key": os.getenv("PINECONE_API_KEY"),
            "index_name": "search-test"
        }
    ))
    
    # Initialize database
    init_result = await vector_db.initialize()
    if not init_result.success:
        print(f"❌ Failed to initialize: {init_result.error}")
        return
    
    print("✅ Vector database initialized successfully")
    
    # Setup test data
    if not await setup_test_data(vector_db):
        print("❌ Failed to setup test data")
        return
    
    # Run search tests
    await test_basic_search(vector_db)
    await test_category_filtering(vector_db)
    await test_user_workspace_filtering(vector_db)
    await test_complex_filtering(vector_db)
    await test_namespace_search(vector_db)
    await test_performance_search(vector_db)
    
    # Cleanup
    # await cleanup_test_data(vector_db)
    
    print("\n" + "=" * 60)
    print("SEARCH TESTS COMPLETED SUCCESSFULLY! 🎉")
    print("=" * 60)


if __name__ == "__main__":
    if not os.getenv("PINECONE_API_KEY"):
        print("❌ Please set PINECONE_API_KEY environment variable")
        exit(1)
    
    asyncio.run(main())
