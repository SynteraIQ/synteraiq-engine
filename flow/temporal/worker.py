"""
DocumentProcessing Temporal worker for KnowledgeIQ.

This worker handles document upload and processing workflows:
- Document upload to S3
- Document parsing (PDF, Word, etc.)
- Text chunking and embedding generation
- Vector database indexing
"""
import asyncio
import logging
from typing import Optional, List, Type
from concurrent.futures import ThreadPoolExecutor

from temporalio.client import Client
from temporalio.worker import Worker
from temporalio import workflow, activity

# Import workflows
from flow.temporal.workflows.document_processing_workflow import DocumentProcessingWorkflow

# Activities will be imported dynamically to avoid sandbox issues during workflow validation

logger = logging.getLogger(__name__)


class DocumentProcessingWorker:
    """
    Temporal worker for document processing workflows.
    
    Handles the complete document processing pipeline:
    - File upload and storage
    - Document parsing and text extraction
    - Semantic chunking and embedding generation
    - Vector database indexing
    """
    
    def __init__(
        self,
        client: Client,
        task_queue: str = "workflow-queue",
        max_concurrent_activities: int = 10,
        max_concurrent_workflows: int = 10
    ):
        """
        Initialize workflow worker.
        
        Args:
            client: Temporal client instance
            task_queue: Task queue name
            max_concurrent_activities: Max concurrent activity executions
            max_concurrent_workflows: Max concurrent workflow executions
        """
        self.client = client
        self.task_queue = task_queue
        self.max_concurrent_activities = max_concurrent_activities
        self.max_concurrent_workflows = max_concurrent_workflows
        self.worker: Optional[Worker] = None
        self.executor = ThreadPoolExecutor(max_workers=max_concurrent_activities)
    
    async def start(self):
        """Start the document processing worker."""
        logger.info(f"Starting DocumentProcessing worker on task queue: {self.task_queue}")
        
        # Import activities dynamically to avoid sandbox issues during workflow validation
        # This prevents importing modules with restricted functions during worker setup
        logger.info("Importing activities...")
        from flow.temporal.activities.document_processing import (
            upload_file_to_s3_activity,
            parse_document_activity,
            chunk_document_activity,
            generate_embeddings_activity,
            index_document_activity,
            update_document_status_activity,
            cleanup_temp_files_activity
        )
        logger.info("Activities imported successfully")
        
        # Create worker for document processing workflows and activities
        # Check if sandbox should be disabled
        import os
        disable_sandbox = os.getenv("TEMPORAL_WORKFLOW_SANDBOX", "true").lower() == "false"
        
        # Configure worker with separate executors to avoid sandbox issues
        worker_kwargs = {
            "workflows": [DocumentProcessingWorkflow],
            "activities": [
                upload_file_to_s3_activity,
                parse_document_activity,
                chunk_document_activity,
                generate_embeddings_activity,
                index_document_activity,
                update_document_status_activity,
                cleanup_temp_files_activity,
            ],
            "activity_executor": self.executor,
            "max_concurrent_activities": self.max_concurrent_activities,
            "max_concurrent_workflow_tasks": self.max_concurrent_workflows
        }
        
        # For development, use a separate workflow task executor to avoid sandbox restrictions
        if disable_sandbox:
            logger.info("⚠️  Using separate workflow executor for development")
            # Create a separate executor for workflow tasks to bypass sandbox
            workflow_executor = ThreadPoolExecutor(max_workers=self.max_concurrent_workflows)
            worker_kwargs["workflow_task_executor"] = workflow_executor
            logger.info("✅ Separate workflow executor configured")
        else:
            logger.info("Using default workflow execution")
        
        self.worker = Worker(self.client, task_queue=self.task_queue, **worker_kwargs)
        
        logger.info("DocumentProcessing worker started successfully")
        await self.worker.run()
    
    async def stop(self):
        """Stop the worker gracefully."""
        if self.worker:
            logger.info("Stopping Temporal worker...")
            await self.worker.shutdown()
            self.executor.shutdown(wait=True)
            logger.info("Worker stopped")
    
    def __enter__(self):
        """Context manager entry."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        asyncio.create_task(self.stop())


async def start_worker(
    temporal_host: str = "localhost:7233",
    namespace: str = "default",
    task_queue: str = "workflow-queue"
) -> None:
    """
    Start the DocumentProcessing worker process.
    
    This worker handles document upload and processing workflows:
    - Connects to Temporal server
    - Registers DocumentProcessingWorkflow and activities
    - Processes document upload, parsing, chunking, embedding, and indexing
    
    Args:
        temporal_host: Temporal server address
        namespace: Temporal namespace
        task_queue: Task queue for document processing
    """
    # Connect to Temporal
    client = await Client.connect(temporal_host, namespace=namespace)
    
    # Create and start document processing worker
    worker = DocumentProcessingWorker(
        client=client,
        task_queue=task_queue
    )
    
    try:
        await worker.start()
    except KeyboardInterrupt:
        logger.info("DocumentProcessing worker interrupted by user")
    finally:
        await worker.stop()
        logger.info("DocumentProcessing worker shutdown complete")


def run_worker():
    """Run DocumentProcessing worker from command line."""
    import os
    
    # Get configuration from environment
    temporal_host = os.getenv("TEMPORAL_HOST", "localhost:7233")
    namespace = os.getenv("TEMPORAL_NAMESPACE", "default")
    task_queue = os.getenv("TEMPORAL_TASK_QUEUE", "workflow-queue")
    
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
    
    # Run DocumentProcessing worker
    asyncio.run(start_worker(temporal_host, namespace, task_queue))


if __name__ == "__main__":
    run_worker()