"""
KnowledgeIQ Usage Examples

This file demonstrates how to use the KnowledgeIQ service layer
for document ingestion and processing.
"""

import asyncio
from uuid import UUID
from typing import Dict, Any

# Example usage of KnowledgeIQ service
async def example_document_ingestion():
    """Example of how to use KnowledgeIQ for document ingestion."""
    
    # Import the KnowledgeIQ service
    from core_platform.services.knowledge.knowledge_iq import KnowledgeIQ
    
    # Create KnowledgeIQ service instance
    knowledge_iq = KnowledgeIQ(
        session=None,  # Database session
        current_user_id=UUID("12345678-1234-1234-1234-123456789012"),
        request_id="req_123",
        workspace_id=UUID("87654321-4321-4321-4321-210987654321")
    )
    
    # Example 1: Ingest a document
    print("=== Document Ingestion Example ===")
    
    result = await knowledge_iq.ingest_document(
        source_uri="/storage/knowledge/workspace_123/doc_456/document.pdf",
        content_type="application/pdf",
        metadata={
            "title": "SOP Document",
            "tags": ["AGL", "SOP"],
            "attributes": {
                "document_type": "SOP",
                "sop_no": "P&E/AGL/SOP/202"
            }
        }
    )
    
    if result.success:
        print(f"✅ Document ingested successfully!")
        print(f"   - Item ID: {result.data.get('item_id')}")
        print(f"   - Chunks created: {result.data.get('chunks_created')}")
        print(f"   - Processing time: {result.data.get('processing_time_ms')}ms")
    else:
        print(f"❌ Document ingestion failed: {result.message}")
    
    # Example 2: Ask a question
    print("\n=== Question Answering Example ===")
    
    answer_result = await knowledge_iq.ask_question(
        query="What are the procedures for stop bar lighting?",
        context={"workspace_id": "87654321-4321-4321-4321-210987654321"},
        max_results=3
    )
    
    if answer_result.success:
        print(f"✅ Question answered successfully!")
        print(f"   - Answer: {answer_result.data.get('answer', '')[:100]}...")
        print(f"   - Sources: {len(answer_result.data.get('sources', []))}")
    else:
        print(f"❌ Question answering failed: {answer_result.message}")
    
    # Example 3: Search content
    print("\n=== Content Search Example ===")
    
    search_result = await knowledge_iq.search_content(
        query="lighting procedures",
        filters={"document_type": "SOP"},
        limit=5
    )
    
    if search_result.success:
        print(f"✅ Search completed successfully!")
        print(f"   - Results: {len(search_result.data.get('results', []))}")
        print(f"   - Total count: {search_result.data.get('total_count')}")
    else:
        print(f"❌ Search failed: {search_result.message}")

# Example of the complete IngestIQ workflow
async def example_ingest_workflow():
    """Example showing the complete IngestIQ workflow."""
    
    print("\n=== Complete IngestIQ Workflow ===")
    
    # Step 1: File Upload (handled by API endpoint)
    print("1. 📁 File uploaded to storage")
    file_url = "/storage/knowledge/workspace_123/doc_456/document.pdf"
    
    # Step 2: Document Creation (handled by KnowledgeIQ)
    print("2. 📄 KnowledgeItem created in database")
    
    # Step 3: IngestIQ Processing Pipeline
    print("3. 🔄 Starting IngestIQ processing pipeline...")
    
    from core_platform.services.knowledge.knowledge_iq import KnowledgeIQ
    
    knowledge_iq = KnowledgeIQ(
        current_user_id=UUID("12345678-1234-1234-1234-123456789012"),
        workspace_id=UUID("87654321-4321-4321-4321-210987654321")
    )
    
    # The ingest_document method handles the complete pipeline:
    # Parse → Chunk → Embed → Index
    result = await knowledge_iq.ingest_document(
        source_uri=file_url,
        content_type="application/pdf",
        metadata={
            "title": "Stop Bar Lighting Procedures",
            "tags": ["AGL", "Lighting", "Procedures"],
            "attributes": {
                "document_type": "SOP",
                "sop_no": "P&E/AGL/SOP/202",
                "domain": "AGL"
            }
        }
    )
    
    if result.success:
        print("✅ IngestIQ pipeline completed successfully!")
        print(f"   - Document ID: {result.data.get('item_id')}")
        print(f"   - Status: {result.data.get('status')}")
        print(f"   - Chunks created: {result.data.get('chunks_created')}")
        print(f"   - Processing time: {result.data.get('processing_time_ms')}ms")
        
        # Step 4: Document is now searchable
        print("4. 🔍 Document is now searchable and ready for queries!")
        
    else:
        print(f"❌ IngestIQ pipeline failed: {result.message}")

# Example of using individual IQ services
async def example_individual_iq_services():
    """Example of using individual IQ services directly."""
    
    print("\n=== Individual IQ Services Example ===")
    
    from core_platform.services.iq_framework.core.ingest_iq import IngestIQ
    from core_platform.services.iq_framework.core.ask_iq import AskIQ
    from core_platform.services.iq_framework.core.search_iq import SearchIQ
    
    # Create individual services
    ingest_iq = IngestIQ(
        chunking_strategy="semantic",
        embedding_model="text-embedding-ada-002"
    )
    
    ask_iq = AskIQ()
    search_iq = SearchIQ()
    
    print("✅ Individual IQ services created successfully!")
    print(f"   - IngestIQ: {ingest_iq._get_capabilities()}")
    print(f"   - AskIQ: {ask_iq._get_capabilities()}")
    print(f"   - SearchIQ: {search_iq._get_capabilities()}")

if __name__ == "__main__":
    # Run examples
    asyncio.run(example_document_ingestion())
    asyncio.run(example_ingest_workflow())
    asyncio.run(example_individual_iq_services())
