"""
Document Processing Workflow for KnowledgeIQ.

This workflow orchestrates the complete document upload and ingestion process:
1. Upload file to S3
2. Parse document content
3. Chunk text into semantic segments
4. Generate embeddings
5. Index in vector database

The workflow provides visibility into each step and can be monitored via Temporal Web UI.
"""

import asyncio
from datetime import timedelta
from typing import Dict, Any, Optional
from uuid import UUID

from temporalio import workflow
from temporalio.common import RetryPolicy

# Note: We don't import activities directly to avoid sandbox issues
# Activities are referenced by string name in execute_activity calls


@workflow.defn
class DocumentProcessingWorkflow:
    """
    Temporal workflow for processing document uploads in KnowledgeIQ.
    
    This workflow handles the complete document processing pipeline:
    - File upload to S3
    - Document parsing (PDF, Word, etc.)
    - Text chunking
    - Embedding generation
    - Vector database indexing
    - Status updates
    
    Each step is implemented as a separate Temporal activity for:
    - Individual step monitoring
    - Retry capabilities
    - Error isolation
    - Progress tracking
    """

    @workflow.run
    async def run(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute the document processing workflow.
        
        Args:
            input_data: Dictionary containing:
                - doc_id: UUID of the document
                - file_content: Base64 encoded file content
                - filename: Original filename
                - metadata: Document metadata
                - workspace_id: Workspace UUID
                - user_id: User UUID
                
        Returns:
            Dictionary with processing results and status
        """
        doc_id = input_data["doc_id"]
        workflow.logger.info(f"Starting document processing workflow for doc_id: {doc_id}")
        
        # Configure retry policy for activities
        retry_policy = RetryPolicy(
            initial_interval=timedelta(seconds=1),
            maximum_interval=timedelta(seconds=60),
            maximum_attempts=3,
            backoff_coefficient=2.0
        )
        
        try:
            # Step 1: Upload file to S3
            workflow.logger.info(f"Step 1: Uploading file to S3 for doc_id: {doc_id}")
            await workflow.execute_activity(
                "update_document_status_activity",
                {"doc_id": doc_id, "status": "uploading", "message": "Uploading file to S3..."},
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=retry_policy
            )
            
            upload_result = await workflow.execute_activity(
                "upload_file_to_s3_activity",
                {
                    "doc_id": doc_id,
                    "file_content": input_data["file_content"],
                    "filename": input_data["filename"],
                    "metadata": input_data["metadata"],
                    "workspace_id": input_data["workspace_id"]
                },
                start_to_close_timeout=timedelta(minutes=10),  # Increased for large files
                retry_policy=retry_policy
            )
            
            if not upload_result["success"]:
                await self._handle_failure(doc_id, "upload", upload_result["error"])
                return {"success": False, "error": upload_result["error"], "step": "upload"}
            
            s3_url = upload_result["s3_url"]
            workflow.logger.info(f"File uploaded successfully to: {s3_url}")
            
            # Step 2: Parse document content
            workflow.logger.info(f"Step 2: Parsing document for doc_id: {doc_id}")
            await workflow.execute_activity(
                "update_document_status_activity",
                {"doc_id": doc_id, "status": "parsing", "message": "Extracting text from document..."},
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=retry_policy
            )
            
            parse_result = await workflow.execute_activity(
                "parse_document_activity",
                {
                    "doc_id": doc_id,
                    "s3_url": s3_url,
                    "filename": input_data["filename"],
                    "workspace_id": input_data["workspace_id"]
                },
                start_to_close_timeout=timedelta(minutes=20),  # Increased for large files like 9.9MB PDFs
                retry_policy=retry_policy
            )
            
            if not parse_result["success"]:
                await self._handle_failure(doc_id, "parsing", parse_result["error"])
                return {"success": False, "error": parse_result["error"], "step": "parsing"}
            
            extracted_text = parse_result["text"]
            workflow.logger.info(f"Document parsed successfully, extracted {len(extracted_text)} characters")
            
            # Step 3: Chunk document text
            workflow.logger.info(f"Step 3: Chunking document for doc_id: {doc_id}")
            await workflow.execute_activity(
                "update_document_status_activity",
                {"doc_id": doc_id, "status": "chunking", "message": "Splitting text into semantic chunks..."},
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=retry_policy
            )
            
            chunk_result = await workflow.execute_activity(
                "chunk_document_activity",
                {
                    "doc_id": doc_id,
                    "text": extracted_text,
                    "metadata": input_data["metadata"],
                    "workspace_id": input_data["workspace_id"]
                },
                start_to_close_timeout=timedelta(minutes=10),  # Increased for large documents
                retry_policy=retry_policy
            )
            
            if not chunk_result["success"]:
                await self._handle_failure(doc_id, "chunking", chunk_result["error"])
                return {"success": False, "error": chunk_result["error"], "step": "chunking"}
            
            chunks = chunk_result["chunks"]
            workflow.logger.info(f"Document chunked successfully into {len(chunks)} chunks")
            
            # Step 4: Generate embeddings
            workflow.logger.info(f"Step 4: Generating embeddings for doc_id: {doc_id}")
            await workflow.execute_activity(
                "update_document_status_activity",
                {"doc_id": doc_id, "status": "embedding", "message": "Generating vector embeddings..."},
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=retry_policy
            )
            
            embedding_result = await workflow.execute_activity(
                "generate_embeddings_activity",
                {
                    "doc_id": doc_id,
                    "chunks": chunks,
                    "workspace_id": input_data["workspace_id"]
                },
                start_to_close_timeout=timedelta(minutes=20),  # Increased for large number of chunks
                retry_policy=retry_policy
            )
            
            if not embedding_result["success"]:
                await self._handle_failure(doc_id, "embedding", embedding_result["error"])
                return {"success": False, "error": embedding_result["error"], "step": "embedding"}
            
            embeddings = embedding_result["embeddings"]
            workflow.logger.info(f"Embeddings generated successfully for {len(embeddings)} chunks")
            
            # Step 5: Index in vector database
            workflow.logger.info(f"Step 5: Indexing document for doc_id: {doc_id}")
            await workflow.execute_activity(
                "update_document_status_activity",
                {"doc_id": doc_id, "status": "indexing", "message": "Adding to search index..."},
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=retry_policy
            )
            
            index_result = await workflow.execute_activity(
                "index_document_activity",
                {
                    "doc_id": doc_id,
                    "chunks": chunks,
                    "embeddings": embeddings,
                    "metadata": input_data["metadata"],
                    "workspace_id": input_data["workspace_id"]
                },
                start_to_close_timeout=timedelta(minutes=15),  # Increased for large number of vectors
                retry_policy=retry_policy
            )
            
            if not index_result["success"]:
                await self._handle_failure(doc_id, "indexing", index_result["error"])
                return {"success": False, "error": index_result["error"], "step": "indexing"}
            
            workflow.logger.info(f"Document indexed successfully in vector database")
            
            # Step 6: Mark as completed
            workflow.logger.info(f"Step 6: Marking document as completed for doc_id: {doc_id}")
            await workflow.execute_activity(
                "update_document_status_activity",
                {"doc_id": doc_id, "status": "finished", "message": "Document processing completed successfully"},
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=retry_policy
            )
            
            # Step 7: Cleanup temporary files
            try:
                await workflow.execute_activity(
                    "cleanup_temp_files_activity",
                    {"doc_id": doc_id, "temp_files": parse_result.get("temp_files", [])},
                    start_to_close_timeout=timedelta(minutes=2),
                    retry_policy=RetryPolicy(maximum_attempts=1)  # Don't retry cleanup failures
                )
            except Exception as e:
                workflow.logger.warning(f"Cleanup failed for doc_id {doc_id}: {e}")
                # Don't fail the workflow for cleanup issues
            
            workflow.logger.info(f"Document processing workflow completed successfully for doc_id: {doc_id}")
            
            return {
                "success": True,
                "doc_id": doc_id,
                "s3_url": s3_url,
                "chunks_count": len(chunks),
                "embeddings_count": len(embeddings),
                "indexed_vectors": index_result.get("indexed_count", len(chunks)),
                "processing_time_ms": index_result.get("total_time_ms", 0),
                "status": "finished"
            }
            
        except Exception as e:
            workflow.logger.error(f"Document processing workflow failed for doc_id {doc_id}: {e}")
            await self._handle_failure(doc_id, "workflow", str(e))
            return {"success": False, "error": str(e), "step": "workflow"}
    
    async def _handle_failure(self, doc_id: str, step: str, error: str) -> None:
        """
        Handle workflow failure by updating document status.
        
        Args:
            doc_id: Document ID
            step: Failed step name
            error: Error message
        """
        try:
            await workflow.execute_activity(
                "update_document_status_activity",
                {
                    "doc_id": doc_id, 
                    "status": "failed", 
                    "message": f"Failed at {step}: {error}"
                },
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=RetryPolicy(maximum_attempts=1)
            )
        except Exception as update_error:
            workflow.logger.error(f"Failed to update status for doc_id {doc_id}: {update_error}")


# Input/Output type definitions for better type safety
class DocumentProcessingInput:
    """Input data for document processing workflow."""
    
    def __init__(
        self,
        doc_id: str,
        file_content: str,  # Base64 encoded
        filename: str,
        metadata: Dict[str, Any],
        workspace_id: str,
        user_id: str
    ):
        self.doc_id = doc_id
        self.file_content = file_content
        self.filename = filename
        self.metadata = metadata
        self.workspace_id = workspace_id
        self.user_id = user_id
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for workflow input."""
        return {
            "doc_id": self.doc_id,
            "file_content": self.file_content,
            "filename": self.filename,
            "metadata": self.metadata,
            "workspace_id": self.workspace_id,
            "user_id": self.user_id
        }


class DocumentProcessingResult:
    """Result data from document processing workflow."""
    
    def __init__(self, data: Dict[str, Any]):
        self.success = data.get("success", False)
        self.doc_id = data.get("doc_id")
        self.s3_url = data.get("s3_url")
        self.chunks_count = data.get("chunks_count", 0)
        self.embeddings_count = data.get("embeddings_count", 0)
        self.indexed_vectors = data.get("indexed_vectors", 0)
        self.processing_time_ms = data.get("processing_time_ms", 0)
        self.status = data.get("status")
        self.error = data.get("error")
        self.failed_step = data.get("step")
