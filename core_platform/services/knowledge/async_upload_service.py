"""
Async Upload Service - Handles asynchronous file upload and ingestion.
"""

import asyncio
import logging
from typing import Dict, Any, Optional
from uuid import UUID
from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.knowledge.knowledge_iq import KnowledgeIQ
from core_platform.entities.enums import KnowledgeItemStatus
from core_platform.repositories.knowledge.knowledge_item_repository import KnowledgeItemRepository
from core_platform.db.async_session import get_async_session

logger = logging.getLogger(__name__)


class AsyncUploadService:
    """Service for handling asynchronous file uploads and ingestion."""
    
    def __init__(
        self,
        session,
        current_user_id: UUID,
        workspace_id: Optional[UUID],
        account_id: UUID,
    ):
        self.session = session
        self.current_user_id = current_user_id
        self.workspace_id = workspace_id
        self.account_id = account_id
        self.knowledge_item_repo = KnowledgeItemRepository(session)
    
    async def async_upload_to_s3(
        self,
        doc_id: UUID,
        file: UploadFile,
        file_content: bytes,
        metadata: Dict[str, Any]
    ) -> None:
        """
        Asynchronously upload file to S3 and update status.
        
        Args:
            doc_id: Document ID
            file: Upload file object
            file_content: File content as bytes
            metadata: Document metadata
        """
        # Create a new database session for async operations
        async for async_session in get_async_session():
            knowledge_item_repo = None
            try:
                logger.info(f"Starting async S3 upload for document {doc_id}")
                
                # Create new repository with fresh session
                knowledge_item_repo = KnowledgeItemRepository(async_session)
                
                # Update status to uploading
                await self._update_document_status_with_session(doc_id, KnowledgeItemStatus.UPLOADING, async_session, knowledge_item_repo)
                
                # Get storage instance for S3 upload
                knowledge_iq = KnowledgeIQ(
                    session=async_session,
                    current_user_id=self.current_user_id,
                    request_id=f"async_upload_{doc_id}",
                    workspace_id=self.workspace_id,
                    account_id=self.account_id,
                )
                
                storage = await knowledge_iq._get_storage_instance()
                if not storage:
                    logger.error(f"Failed to get storage instance for document {doc_id}")
                    await self._update_document_status_with_session(doc_id, KnowledgeItemStatus.FAILED, async_session, knowledge_item_repo)
                    return
                
                # Upload file to S3 directly
                logger.info(f"Uploading file to S3 for document {doc_id}")
                
                # Use the correct filename from metadata if available (for converted files)
                upload_filename = metadata.get("upload_filename", file.filename) or f"document_{doc_id}"
                logger.info(f"Using filename for S3 upload: {upload_filename}")
                
                storage_result = await storage.store_file(
                    file_content=file_content,
                    filename=upload_filename,
                    workspace_id=self.workspace_id,
                    knowledge_item_id=doc_id,
                    metadata=metadata
                )
                
                if not storage_result.success:
                    logger.error(f"S3 upload failed for document {doc_id}: {storage_result.error}")
                    await self._update_document_status_with_session(doc_id, KnowledgeItemStatus.FAILED, async_session, knowledge_item_repo)
                    return
                
                logger.info(f"S3 upload completed for document {doc_id}")
                
                # Update knowledge item with S3 URL and file hash
                knowledge_item = await knowledge_item_repo.get_by_id(doc_id)
                if knowledge_item:
                    knowledge_item.source_uri = storage_result.file_url
                    knowledge_item.file_hash = storage_result.file_hash
                    await async_session.commit()
                    logger.info(f"Updated knowledge item {doc_id} with S3 URL: {knowledge_item.source_uri}")
                else:
                    logger.error(f"Knowledge item {doc_id} not found for S3 URL update")
                    await self._update_document_status_with_session(doc_id, KnowledgeItemStatus.FAILED, async_session, knowledge_item_repo)
                    return
                
                # Start ingestion process
                await self.async_start_ingestion_with_session(doc_id, file_content, metadata, async_session, knowledge_item_repo)
                
            except Exception as e:
                logger.error(f"Async S3 upload failed for document {doc_id}: {e}")
                if knowledge_item_repo:
                    try:
                        await self._update_document_status_with_session(doc_id, KnowledgeItemStatus.FAILED, async_session, knowledge_item_repo)
                    except Exception as update_error:
                        logger.error(f"Failed to update status to failed: {update_error}")
            break  # Exit the async generator
    
    async def async_start_ingestion_with_session(
        self,
        doc_id: UUID,
        file_content: bytes,
        metadata: Dict[str, Any],
        async_session: AsyncSession,
        knowledge_item_repo: KnowledgeItemRepository
    ) -> None:
        """
        Asynchronously start the ingestion process (chunking + embedding + vectordb).
        
        Args:
            doc_id: Document ID
            file_content: File content as bytes
            metadata: Document metadata
            async_session: Database session
            knowledge_item_repo: Repository instance
        """
        try:
            logger.info(f"Starting async ingestion for document {doc_id}")
            
            # Update status to embedding
            await self._update_document_status_with_session(doc_id, KnowledgeItemStatus.EMBEDDING, async_session, knowledge_item_repo)
            
            # Get the knowledge item to get the S3 URL
            knowledge_item = await knowledge_item_repo.get_by_id(doc_id)
            if not knowledge_item or not knowledge_item.source_uri:
                logger.error(f"Knowledge item {doc_id} not found or no S3 URL")
                await self._update_document_status_with_session(doc_id, KnowledgeItemStatus.FAILED, async_session, knowledge_item_repo)
                return
            
            # Create IngestIQ service for processing
            from core_platform.services.iq_framework.core.ingest_iq import IngestIQ
            from core_platform.services.iq_framework.base.iq_service_protocols import IngestInput, IQContext
            
            ingest_iq = IngestIQ(
                session=async_session,
                current_user_id=self.current_user_id,
                request_id=f"async_ingestion_{doc_id}",
                session_id=str(doc_id)
            )
            
            # Create ingestion input
            ingest_input = IngestInput(
                source_uri=knowledge_item.source_uri,
                metadata=metadata,
                content_type="application/octet-stream"  # Default content type
            )
            
            # Create IQ context
            context = IQContext(
                user_id=self.current_user_id,
                workspace_id=self.workspace_id,
                account_id=self.account_id,
                request_id=f"async_ingestion_{doc_id}",
                session_id=str(doc_id),
                session=async_session
            )
            
            # Process ingestion pipeline
            ingestion_result = await ingest_iq.process(ingest_input, context)
            
            if not ingestion_result.success:
                logger.error(f"Ingestion failed for document {doc_id}: {ingestion_result.message}")
                await self._update_document_status_with_session(doc_id, KnowledgeItemStatus.FAILED, async_session, knowledge_item_repo)
                return
            
            logger.info(f"Ingestion completed for document {doc_id}")
            
            # Update status to finished
            await self._update_document_status_with_session(doc_id, KnowledgeItemStatus.FINISHED, async_session, knowledge_item_repo)
            
        except Exception as e:
            logger.error(f"Async ingestion failed for document {doc_id}: {e}")
            await self._update_document_status_with_session(doc_id, KnowledgeItemStatus.FAILED, async_session, knowledge_item_repo)
    
    async def _update_document_status_with_session(
        self,
        doc_id: UUID,
        status: KnowledgeItemStatus,
        async_session: AsyncSession,
        knowledge_item_repo: KnowledgeItemRepository
    ) -> None:
        """
        Update document status in database using provided session.
        
        Args:
            doc_id: Document ID
            status: New status
            async_session: Database session
            knowledge_item_repo: Repository instance
        """
        try:
            knowledge_item = await knowledge_item_repo.get_by_id(doc_id)
            if knowledge_item:
                knowledge_item.status = status.value
                await async_session.commit()
                logger.info(f"Updated document {doc_id} status to {status.value}")
            else:
                logger.error(f"Document {doc_id} not found for status update")
        except Exception as e:
            logger.error(f"Failed to update document {doc_id} status: {e}")
            try:
                await async_session.rollback()
            except Exception as rollback_error:
                logger.error(f"Failed to rollback session: {rollback_error}")
    
    async def _update_document_status(
        self,
        doc_id: UUID,
        status: KnowledgeItemStatus
    ) -> None:
        """
        Update document status in database (legacy method for backward compatibility).
        
        Args:
            doc_id: Document ID
            status: New status
        """
        try:
            knowledge_item = await self.knowledge_item_repo.get_by_id(doc_id)
            if knowledge_item:
                knowledge_item.status = status.value
                await self.session.commit()
                logger.info(f"Updated document {doc_id} status to {status.value}")
            else:
                logger.error(f"Document {doc_id} not found for status update")
        except Exception as e:
            logger.error(f"Failed to update document {doc_id} status: {e}")
    
    def trigger_async_upload(
        self,
        doc_id: UUID,
        file: UploadFile,
        file_content: bytes,
        metadata: Dict[str, Any]
    ) -> None:
        """
        Trigger async upload process (non-blocking).
        
        Args:
            doc_id: Document ID
            file: Upload file object
            file_content: File content as bytes
            metadata: Document metadata
        """
        # Create task and don't await it - this makes it truly async
        asyncio.create_task(
            self.async_upload_to_s3(doc_id, file, file_content, metadata)
        )
        logger.info(f"Triggered async upload for document {doc_id}")
