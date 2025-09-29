#!/usr/bin/env python3
"""
Quick test script for Temporal document processing workflow.
This helps verify the worker execution and document processing pipeline.
"""

import asyncio
import base64
import logging
import sys
from pathlib import Path
from uuid import uuid4

# Add the project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


async def test_temporal_workflow():
    """Test the Temporal document processing workflow."""
    
    try:
        # Import Temporal client and workflow
        from flow.temporal.client import get_temporal_client
        from flow.temporal.workflows.document_processing_workflow import DocumentProcessingWorkflow
        
        print("🔧 Connecting to Temporal...")
        client = await get_temporal_client()
        print("✅ Connected to Temporal")
        
        # Create test document
        test_content = """
# Test Document for Temporal Processing

This is a simple test document for the Temporal workflow.
It contains some basic text that will be processed through
the document processing pipeline.

## Features to Test
- File upload to S3
- Document parsing
- Text chunking
- Embedding generation
- Vector indexing

## Content
The document processing workflow uses Temporal to orchestrate each step,
providing visibility into the processing pipeline and allowing for
monitoring via the Temporal Web UI.

This should generate several chunks when processed and demonstrate
the complete pipeline from upload to indexing.
"""
        
        # Prepare workflow input
        doc_id = str(uuid4())
        workspace_id = str(uuid4())
        user_id = str(uuid4())
        
        workflow_input = {
            "doc_id": doc_id,
            "file_content": base64.b64encode(test_content.encode('utf-8')).decode('utf-8'),
            "filename": "test_document.md",
            "metadata": {
                "title": "Test Document for Temporal Processing",
                "tags": ["test", "temporal", "document-processing"],
                "created_by": user_id
            },
            "workspace_id": workspace_id,
            "user_id": user_id
        }
        
        print(f"📋 Test Document ID: {doc_id}")
        print(f"🏢 Workspace ID: {workspace_id}")
        
        # Start workflow
        workflow_id = f"test-document-processing-{doc_id}"
        print(f"🚀 Starting workflow: {workflow_id}")
        
        workflow_handle = await client.start_workflow(
            DocumentProcessingWorkflow.run,
            workflow_input,
            id=workflow_id,
            task_queue="workflow-queue"
        )
        
        print(f"✅ Workflow started: {workflow_handle.id}")
        print(f"🌐 Temporal Web UI: http://localhost:8233/namespaces/default/workflows/{workflow_handle.id}")
        
        # Monitor for a reasonable time
        print("\n📊 Monitoring workflow (60 seconds max)...")
        for i in range(12):  # 60 seconds / 5 second intervals
            try:
                workflow_info = await workflow_handle.describe()
                status = workflow_info.status.name
                print(f"⏱️  [{i*5:2d}s] Status: {status}")
                
                if status in ["COMPLETED", "FAILED", "CANCELED"]:
                    print(f"🏁 Workflow finished with status: {status}")
                    
                    if status == "COMPLETED":
                        try:
                            result = await workflow_handle.result()
                            print(f"\n📋 Workflow Results:")
                            print(f"   ✅ Success: {result.get('success', False)}")
                            print(f"   📄 Document ID: {result.get('doc_id')}")
                            print(f"   📊 Chunks created: {result.get('chunks_count', 0)}")
                            print(f"   🔢 Embeddings generated: {result.get('embeddings_count', 0)}")
                            print(f"   🗂️  Vectors indexed: {result.get('indexed_vectors', 0)}")
                            print(f"   ⏱️  Processing time: {result.get('processing_time_ms', 0)}ms")
                            
                            if result.get('s3_url'):
                                print(f"   🔗 S3 URL: {result.get('s3_url')}")
                                
                        except Exception as e:
                            print(f"⚠️  Could not get workflow result: {e}")
                    elif status == "FAILED":
                        print("❌ Workflow failed - check Temporal Web UI for details")
                        print("   Common issues:")
                        print("   - Worker not running")
                        print("   - Database connection issues")
                        print("   - Missing dependencies")
                    
                    break
                    
                await asyncio.sleep(5)
                
            except Exception as e:
                print(f"⚠️  Error checking status: {e}")
                await asyncio.sleep(5)
        
        else:
            print(f"\n⏰ Monitoring completed (workflow may still be running)")
            print("   The workflow may still be processing. Check the Temporal Web UI for updates.")
        
        print(f"\n💡 Check Temporal Web UI for full details:")
        print(f"   http://localhost:8233/namespaces/default/workflows/{workflow_handle.id}")
        
        return True
        
    except Exception as e:
        print(f"❌ Test failed: {e}")
        logger.exception("Test execution failed")
        return False


if __name__ == "__main__":
    print("🧪 Temporal Document Processing Test")
    print("=" * 50)
    print("Prerequisites:")
    print("✓ Temporal server running (docker compose up -d)")
    print("✓ Temporal worker running (task temporal:worker or task dev)")
    print("✓ Database accessible")
    print()
    
    success = asyncio.run(test_temporal_workflow())
    
    if success:
        print("\n🎉 Test completed!")
        print("Check the Temporal Web UI to see the workflow execution details.")
        print("\n💡 Next steps:")
        print("1. Check workflow execution in Temporal Web UI")
        print("2. Try uploading a document through the API")
        print("3. Monitor document processing status")
    else:
        print("\n💥 Test failed!")
        print("Check the logs above for error details.")
        print("\n🔧 Troubleshooting:")
        print("1. Ensure Temporal server is running: task temporal:status")
        print("2. Ensure worker is running: task temporal:worker")
        print("3. Check Temporal logs: task temporal:logs")
        sys.exit(1)
