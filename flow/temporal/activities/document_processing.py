"""
Document Processing Activities for Temporal Workflows.

These activities handle the individual steps of document processing:
- File upload to S3
- Document parsing (PDF, Word, etc.)
- Text chunking
- Embedding generation
- Vector database indexing
- Status updates
"""

import asyncio
import base64
import logging
import tempfile
import os
from typing import Dict, Any, List, Optional
from uuid import UUID
from datetime import datetime

from temporalio import activity
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from core_platform.services.knowledge.knowledge_iq import KnowledgeIQ
from core_platform.services.iq_framework.core.ingest_iq import IngestIQ
from core_platform.services.iq_framework.base.iq_service_protocols import IngestInput, IQContext
from core_platform.repositories.knowledge.knowledge_item_repository import KnowledgeItemRepository
from core_platform.entities.enums import KnowledgeItemStatus

logger = logging.getLogger(__name__)


@activity.defn
async def upload_file_to_s3_activity(input_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Upload file to S3 storage.
    
    Args:
        input_data: Dictionary containing:
            - doc_id: Document ID
            - file_content: Base64 encoded file content
            - filename: Original filename
            - metadata: Document metadata
            - workspace_id: Workspace ID
            
    Returns:
        Dictionary with upload result and S3 URL
    """
    doc_id = input_data["doc_id"]
    activity.logger.info(f"Starting S3 upload for document {doc_id}")
    
    try:
        # Decode file content
        file_content = base64.b64decode(input_data["file_content"])
        filename = input_data["filename"]
        metadata = input_data["metadata"]
        workspace_id = UUID(input_data["workspace_id"])
        
        # Get database session
        async for session in get_async_session():
            try:
                # Create KnowledgeIQ service for storage access
                knowledge_iq = KnowledgeIQ(
                    session=session,
                    current_user_id=UUID(metadata.get("created_by", "00000000-0000-0000-0000-000000000000")),
                    request_id=f"temporal_upload_{doc_id}",
                    workspace_id=workspace_id
                )
                
                # Get storage instance
                storage = await knowledge_iq._get_storage_instance()
                if not storage:
                    return {"success": False, "error": "Storage service not available"}
                
                # Upload file to S3
                storage_result = await storage.store_file(
                    file_content=file_content,
                    filename=filename,
                    workspace_id=workspace_id,
                    knowledge_item_id=UUID(doc_id),
                    metadata=metadata
                )
                
                if not storage_result.success:
                    return {"success": False, "error": storage_result.error}
                
                # Update knowledge item with S3 URL and file hash
                knowledge_item_repo = KnowledgeItemRepository(session)
                knowledge_item = await knowledge_item_repo.get_by_id(UUID(doc_id))
                
                if knowledge_item:
                    knowledge_item.source_uri = storage_result.file_url
                    knowledge_item.file_hash = storage_result.file_hash
                    
                    # Ensure the changes are committed to the database
                    session.add(knowledge_item)
                    await session.commit()
                    await session.refresh(knowledge_item)
                    
                    activity.logger.info(f"File uploaded successfully to S3: {storage_result.file_url}")
                    activity.logger.info(f"Updated document {doc_id} with source_uri: {knowledge_item.source_uri}")
                    
                    return {
                        "success": True,
                        "s3_url": storage_result.file_url,
                        "file_hash": storage_result.file_hash,
                        "file_size": len(file_content)
                    }
                else:
                    return {"success": False, "error": f"Document {doc_id} not found"}
                    
            except Exception as e:
                activity.logger.error(f"Database error in S3 upload for document {doc_id}: {e}")
                return {"success": False, "error": str(e)}
                
    except Exception as e:
        activity.logger.error(f"S3 upload failed for document {doc_id}: {e}")
        return {"success": False, "error": str(e)}


@activity.defn
async def parse_document_activity(input_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Parse document content from S3.
    
    Args:
        input_data: Dictionary containing:
            - doc_id: Document ID
            - s3_url: S3 URL of the file
            - filename: Original filename
            - workspace_id: Workspace ID
            
    Returns:
        Dictionary with extracted text and metadata
    """
    doc_id = input_data["doc_id"]
    s3_url = input_data["s3_url"]
    filename = input_data["filename"]
    workspace_id = UUID(input_data["workspace_id"])
    
    activity.logger.info(f"Starting document parsing for {doc_id}")
    
    try:
        # Get database session
        async for session in get_async_session():
            try:
                # Create KnowledgeIQ service
                knowledge_iq = KnowledgeIQ(
                    session=session,
                    current_user_id=UUID("00000000-0000-0000-0000-000000000000"),  # System user
                    request_id=f"temporal_parse_{doc_id}",
                    workspace_id=workspace_id
                )
                
                # Get storage instance and download file
                storage = await knowledge_iq._get_storage_instance()
                if not storage:
                    return {"success": False, "error": "Storage service not available"}
                
                # Download file from S3
                # Extract S3 key from URL for retrieve_file method
                s3_key = s3_url.replace("s3://", "").split("/", 1)[1] if "/" in s3_url.replace("s3://", "") else ""
                download_result = await storage.retrieve_file(s3_key, workspace_id)
                if not download_result.success:
                    return {"success": False, "error": f"Failed to download file: {download_result.error}"}
                
                # Get file content from storage result metadata
                file_content = download_result.metadata.get("file_content")
                
                # Parse document based on file type
                from core_platform.services.iq_framework.components.parsing import ParserFactory
                from core_platform.entities.knowledge.content_blob import ContentBlob
                from core_platform.entities.enums import ContentBlobKind
                
                # Extract file extension from filename for parser selection
                file_extension = filename.split('.')[-1].lower() if '.' in filename else 'txt'
                
                # Create ContentBlob object
                content_blob = ContentBlob()
                content_blob.kind = ContentBlobKind.RAW.value
                content_blob.mime_type = f"application/{file_extension}" if '.' in filename else "text/plain"
                content_blob.bytes_size = len(file_content)
                # Set attributes expected by parsers
                content_blob.content_type = f"application/{file_extension}" if '.' in filename else "text/plain"
                content_blob.size_bytes = len(file_content)
                content_blob.content_data = file_content
                parser = ParserFactory.create_parser(file_extension)
                
                if not parser:
                    return {"success": False, "error": f"No parser available for file type: {file_extension}"}
                
                parse_result = await parser.parse(content_blob)
                
                if not parse_result.success:
                    return {"success": False, "error": parse_result.error}
                
                activity.logger.info(f"Document parsed successfully, extracted {len(parse_result.content.text)} characters")
                
                # Convert any datetime objects in metadata to ISO strings for JSON serialization
                serializable_metadata = {}
                for key, value in parse_result.content.metadata.items():
                    if hasattr(value, 'isoformat'):  # datetime object
                        serializable_metadata[key] = value.isoformat()
                    else:
                        serializable_metadata[key] = value
                
                return {
                    "success": True,
                    "text": parse_result.content.text,
                    "metadata": serializable_metadata,
                    "temp_files": getattr(parse_result, 'temp_files', [])
                }
                
            except Exception as e:
                activity.logger.error(f"Database error in document parsing for {doc_id}: {e}")
                return {"success": False, "error": str(e)}
                
    except Exception as e:
        activity.logger.error(f"Document parsing failed for {doc_id}: {e}")
        return {"success": False, "error": str(e)}


@activity.defn
async def chunk_document_activity(input_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Chunk document text into semantic segments.
    
    Args:
        input_data: Dictionary containing:
            - doc_id: Document ID
            - text: Extracted text content
            - metadata: Document metadata
            - workspace_id: Workspace ID
            
    Returns:
        Dictionary with chunks and metadata
    """
    doc_id = input_data["doc_id"]
    text = input_data["text"]
    metadata = input_data["metadata"]
    workspace_id = UUID(input_data["workspace_id"])
    
    activity.logger.info(f"Starting text chunking for document {doc_id}")
    
    try:
        # Get database session
        async for session in get_async_session():
            try:
                # Create IngestIQ service for chunking
                ingest_iq = IngestIQ(
                    session=session,
                    current_user_id=UUID("00000000-0000-0000-0000-000000000000"),  # System user
                    request_id=f"temporal_chunk_{doc_id}",
                    session_id=doc_id
                )
                
                # Create chunking context
                context = IQContext(
                    user_id=UUID("00000000-0000-0000-0000-000000000000"),
                    workspace_id=workspace_id,
                    request_id=f"temporal_chunk_{doc_id}",
                    session_id=doc_id,
                    session=session
                )
                
                # Chunk the text using IQ Framework components
                from core_platform.services.iq_framework.components.chunking import ChunkerFactory
                from core_platform.services.iq_framework.components.chunking.base_chunker import ChunkingOptions
                
                # Get or create a knowledge item for chunking
                from core_platform.repositories.knowledge.knowledge_item_repository import KnowledgeItemRepository
                knowledge_item_repo = KnowledgeItemRepository(session)
                knowledge_item = await knowledge_item_repo.get_by_id(UUID(doc_id))
                
                if not knowledge_item:
                    return {"success": False, "error": f"Knowledge item {doc_id} not found"}
                
                # Create chunking options
                chunking_options = ChunkingOptions(
                    chunk_size=512,
                    chunk_overlap=50,
                    include_metadata=True
                )
                
                chunker = ChunkerFactory.create_chunker("semantic")
                chunk_result = await chunker.chunk(
                    knowledge_item=knowledge_item,
                    text_content=text,
                    options=chunking_options
                )
                
                if not chunk_result.success:
                    return {"success": False, "error": chunk_result.error}
                
                chunks = chunk_result.chunks
                activity.logger.info(f"Text chunked successfully into {len(chunks)} chunks")
                
                # Convert Chunk objects to serializable dictionaries
                serializable_chunks = []
                for chunk in chunks:
                    chunk_dict = {
                        "chunk_index": chunk.chunk_index,
                        "text": chunk.text,
                        "tokens": getattr(chunk, 'tokens', None),
                        "page": getattr(chunk, 'page', None),
                        "section": getattr(chunk, 'section', None),
                        "chunk_metadata": getattr(chunk, 'chunk_metadata', {})
                    }
                    # Convert any datetime objects in chunk_metadata to ISO strings
                    if chunk_dict["chunk_metadata"]:
                        for key, value in chunk_dict["chunk_metadata"].items():
                            if hasattr(value, 'isoformat'):  # datetime object
                                chunk_dict["chunk_metadata"][key] = value.isoformat()
                    
                    serializable_chunks.append(chunk_dict)
                
                return {
                    "success": True,
                    "chunks": serializable_chunks,
                    "chunk_count": len(serializable_chunks)
                }
                
            except Exception as e:
                activity.logger.error(f"Database error in text chunking for document {doc_id}: {e}")
                return {"success": False, "error": str(e)}
                
    except Exception as e:
        activity.logger.error(f"Text chunking failed for document {doc_id}: {e}")
        return {"success": False, "error": str(e)}


@activity.defn
async def generate_embeddings_activity(input_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Generate vector embeddings for document chunks.
    
    Args:
        input_data: Dictionary containing:
            - doc_id: Document ID
            - chunks: List of text chunks
            - workspace_id: Workspace ID
            
    Returns:
        Dictionary with embeddings and metadata
    """
    doc_id = input_data["doc_id"]
    chunks = input_data["chunks"]
    workspace_id = UUID(input_data["workspace_id"])
    
    activity.logger.info(f"Starting embedding generation for document {doc_id}")
    
    try:
        # Get database session
        async for session in get_async_session():
            try:
                # Create IngestIQ service for embedding generation
                ingest_iq = IngestIQ(
                    session=session,
                    current_user_id=UUID("00000000-0000-0000-0000-000000000000"),  # System user
                    request_id=f"temporal_embed_{doc_id}",
                    session_id=doc_id
                )
                
                # Generate embeddings using IQ Framework components
                from core_platform.services.iq_framework.components.embedding import EmbedderFactory
                
                embedder = EmbedderFactory.create_embedder("openai")
                
                # Extract text content from chunks for embedding
                chunk_texts = [chunk["text"] for chunk in chunks]
                
                embedding_result = await embedder.embed_batch(
                    texts=chunk_texts
                )
                
                if not embedding_result.success:
                    return {"success": False, "error": embedding_result.error}
                
                embeddings = embedding_result.embeddings
                activity.logger.info(f"Embeddings generated successfully for {len(embeddings)} chunks")
                
                return {
                    "success": True,
                    "embeddings": embeddings,
                    "embedding_count": len(embeddings),
                    "embedding_dimension": getattr(embedding_result, 'dimension', 1536)
                }
                
            except Exception as e:
                activity.logger.error(f"Database error in embedding generation for document {doc_id}: {e}")
                return {"success": False, "error": str(e)}
                
    except Exception as e:
        activity.logger.error(f"Embedding generation failed for document {doc_id}: {e}")
        return {"success": False, "error": str(e)}


@activity.defn
async def index_document_activity(input_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Index document chunks and embeddings in vector database.
    
    Args:
        input_data: Dictionary containing:
            - doc_id: Document ID
            - chunks: List of text chunks
            - embeddings: List of vector embeddings
            - metadata: Document metadata
            - workspace_id: Workspace ID
            
    Returns:
        Dictionary with indexing results
    """
    doc_id = input_data["doc_id"]
    chunks = input_data["chunks"]
    embeddings = input_data["embeddings"]
    metadata = input_data["metadata"]
    workspace_id = UUID(input_data["workspace_id"])
    
    activity.logger.info(f"Starting vector indexing for document {doc_id}")
    
    try:
        start_time = datetime.now()
        
        # Get database session
        async for session in get_async_session():
            try:
                # Create IngestIQ service for indexing
                ingest_iq = IngestIQ(
                    session=session,
                    current_user_id=UUID("00000000-0000-0000-0000-000000000000"),  # System user
                    request_id=f"temporal_index_{doc_id}",
                    session_id=doc_id
                )
                
                # Index in vector database using IQ Framework components
                from core_platform.services.iq_framework.components.indexing import IndexerFactory
                
                # Configure indexer with database session
                indexer_config = {
                    "db_session": session,
                    "embedding_dimension": 384,  # Default embedding dimension
                    "batch_size": 50
                }
                indexer = IndexerFactory.create_indexer("vector", indexer_config)
                
                # Convert chunk dictionaries back to Chunk objects for indexing
                # Note: The indexer expects actual Chunk entities, not dictionaries
                from core_platform.entities.knowledge.chunk import Chunk
                chunk_objects = []
                for i, chunk_dict in enumerate(chunks):
                    chunk_obj = Chunk(
                        knowledge_item_id=UUID(doc_id),
                        chunk_index=chunk_dict["chunk_index"],
                        text=chunk_dict["text"],
                        page=chunk_dict.get("page"),
                        section=chunk_dict.get("section"),
                        chunk_metadata=chunk_dict.get("chunk_metadata", {})
                    )
                    # Set embeddings if available (use embedding_vector attribute)
                    if i < len(embeddings):
                        chunk_obj.embedding_vector = embeddings[i]
                    
                    # Add missing attributes expected by BaseIndexer
                    chunk_obj.title = chunk_dict.get("title", "")  # Default empty title
                    chunk_obj.page_number = chunk_dict.get("page")  # Map page to page_number
                    chunk_obj.workspace_id = UUID(input_data["workspace_id"])  # Set workspace_id
                    
                    chunk_objects.append(chunk_obj)
                
                index_result = await indexer.index_chunks(
                    chunks=chunk_objects
                )
                
                if not index_result.success:
                    return {"success": False, "error": index_result.error}
                
                end_time = datetime.now()
                processing_time_ms = int((end_time - start_time).total_seconds() * 1000)
                
                activity.logger.info(f"Document indexed successfully in vector database")
                
                return {
                    "success": True,
                    "indexed_count": getattr(index_result, 'indexed_count', len(chunks)),
                    "vector_ids": getattr(index_result, 'vector_ids', []),
                    "total_time_ms": processing_time_ms
                }
                
            except Exception as e:
                activity.logger.error(f"Database error in vector indexing for document {doc_id}: {e}")
                return {"success": False, "error": str(e)}
                
    except Exception as e:
        activity.logger.error(f"Vector indexing failed for document {doc_id}: {e}")
        return {"success": False, "error": str(e)}


@activity.defn
async def update_document_status_activity(input_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Update document status in database.
    
    Args:
        input_data: Dictionary containing:
            - doc_id: Document ID
            - status: New status
            - message: Status message (optional)
            
    Returns:
        Dictionary with update result
    """
    doc_id = input_data["doc_id"]
    status = input_data["status"]
    message = input_data.get("message", "")
    
    activity.logger.info(f"Updating document {doc_id} status to: {status}")
    
    try:
        # Get database session
        async for session in get_async_session():
            try:
                # Update document status
                knowledge_item_repo = KnowledgeItemRepository(session)
                knowledge_item = await knowledge_item_repo.get_by_id(UUID(doc_id))
                
                if knowledge_item:
                    # Map status strings to enum values - use more specific statuses
                    status_mapping = {
                        "uploading": KnowledgeItemStatus.UPLOADING,
                        "parsing": KnowledgeItemStatus.PARSED,  # Use PARSED for parsing phase
                        "chunking": KnowledgeItemStatus.CHUNKED,  # Use CHUNKED for chunking phase
                        "embedding": KnowledgeItemStatus.EMBEDDING,  # Use EMBEDDING for embedding phase
                        "indexing": KnowledgeItemStatus.EMBEDDING,  # Use EMBEDDING for indexing phase
                        "finished": KnowledgeItemStatus.FINISHED,
                        "failed": KnowledgeItemStatus.FAILED
                    }
                    
                    old_status = knowledge_item.status
                    if status in status_mapping:
                        knowledge_item.status = status_mapping[status].value
                    else:
                        knowledge_item.status = status
                    
                    # Update attributes with detailed status information
                    if not knowledge_item.attributes:
                        knowledge_item.attributes = {}
                    
                    # Store the current processing step and message
                    knowledge_item.attributes["processing_step"] = status
                    if message:
                        knowledge_item.attributes["status_message"] = message
                    knowledge_item.attributes["last_updated"] = datetime.now().isoformat()
                    
                    # Mark the attributes field as modified for SQLAlchemy
                    from sqlalchemy.orm import attributes
                    attributes.flag_modified(knowledge_item, 'attributes')
                    
                    # Ensure the changes are committed by explicitly calling session methods
                    session.add(knowledge_item)
                    await session.commit()
                    await session.refresh(knowledge_item)
                    
                    activity.logger.info(f"Document {doc_id} status updated from '{old_status}' to '{knowledge_item.status}' (requested: {status})")
                    
                    return {"success": True, "status": knowledge_item.status, "message": message}
                else:
                    return {"success": False, "error": f"Document {doc_id} not found"}
                    
            except Exception as e:
                activity.logger.error(f"Database error in status update for document {doc_id}: {e}")
                return {"success": False, "error": str(e)}
                
    except Exception as e:
        activity.logger.error(f"Status update failed for document {doc_id}: {e}")
        return {"success": False, "error": str(e)}


@activity.defn
async def cleanup_temp_files_activity(input_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Clean up temporary files created during processing.
    
    Args:
        input_data: Dictionary containing:
            - doc_id: Document ID
            - temp_files: List of temporary file paths
            
    Returns:
        Dictionary with cleanup result
    """
    doc_id = input_data["doc_id"]
    temp_files = input_data.get("temp_files", [])
    
    activity.logger.info(f"Cleaning up {len(temp_files)} temporary files for document {doc_id}")
    
    cleaned_count = 0
    errors = []
    
    for temp_file in temp_files:
        try:
            if os.path.exists(temp_file):
                os.unlink(temp_file)
                cleaned_count += 1
                activity.logger.debug(f"Cleaned up temporary file: {temp_file}")
        except Exception as e:
            errors.append(f"Failed to clean {temp_file}: {str(e)}")
            activity.logger.warning(f"Failed to clean up temporary file {temp_file}: {e}")
    
    activity.logger.info(f"Cleanup completed: {cleaned_count} files cleaned, {len(errors)} errors")
    
    return {
        "success": True,
        "cleaned_count": cleaned_count,
        "errors": errors
    }
