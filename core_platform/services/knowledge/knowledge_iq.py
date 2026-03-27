"""
KnowledgeIQ - Composed Intelligence Service

KnowledgeIQ is composed of multiple base IQ services:
- IngestIQ: Document ingestion and processing
- AskIQ: Question answering and RAG
- SearchIQ: Hybrid search capabilities
- PublishIQ: Content publishing and approval
- TrainIQ: Model training and optimization

This demonstrates the IQ Framework composition pattern.
"""

from __future__ import annotations
from typing import Optional, Dict, Any, List, Union
from uuid import UUID
from datetime import datetime
import json
import os

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import UploadFile

from core_platform.services.base_authorized_service import BaseAuthorizedService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.services.iq_framework.base.base_iq_service import BaseIQService
from core_platform.services.iq_framework.base.iq_composition_mixin import IQCompositionMixin
from core_platform.services.iq_framework.base.iq_service_protocols import IQResult, IQContext
from core_platform.services.iq_framework.core.ingest_iq import IngestIQ
from core_platform.services.iq_framework.core.ask_iq import AskIQ
from core_platform.services.iq_framework.core.search_iq import SearchIQ
from core_platform.services.iq_framework.core.publish_iq import PublishIQ
from core_platform.services.iq_framework.core.train_iq import TrainIQ
from core_platform.repositories.knowledge import (
    KnowledgeItemRepository,
    ContentBlobRepository,
    ChunkRepository,
    CitationRepository,
    ReviewRepository,
    TelemetryRepository
)
from core_platform.repositories.knowledge.knowledge_item_repository import (
    knowledge_item_workspace_or_account_scope,
)
from core_platform.entities.knowledge.knowledge_item import KnowledgeItem
from core_platform.entities.core.workspace import Workspace
from core_platform.entities.core.memberships import AccountMembership
from core_platform.utils.logging import get_logger
from core_platform.knowledge_scope import pinecone_namespace_for_knowledge

logger = get_logger(__name__)


class KnowledgeIQ(BaseAuthorizedService, IQCompositionMixin):
    """
    KnowledgeIQ - Composed intelligence service for knowledge management.
    
    This service demonstrates how to compose multiple base IQ services
    into a complex, domain-specific intelligence workflow.
    
    Composition:
    - IngestIQ: Handles document ingestion and processing
    - AskIQ: Provides question answering capabilities
    - SearchIQ: Enables hybrid search functionality
    - PublishIQ: Manages content publishing workflows
    - TrainIQ: Handles model training and optimization
    """
    
    # Service-specific permissions
    PERMISSION_MAP = {
        "ingest_document": ["doc.create", "doc.ingest"],
        "start_ingestion": ["doc.create", "doc.ingest"],
        "ask_question": ["doc.read", "chat.ask"],
        "search_content": ["doc.read", "search.query"],
        "publish_content": ["doc.publish", "review.approve"],
        "train_models": ["admin.train", "model.manage"],
        "list_documents": ["doc.read"],  # Add permission for list_documents
        "get_document": ["doc.read"],  # Add permission for get_document
        "get_document_status": ["doc.read"],
        "get_document_file": ["doc.read"],  # Add permission for get_document_file
        "delete_document": ["doc.delete"],
        "upload_document": ["doc.create"]
    }
    
    RESOURCE_TYPE = "knowledge"
    
    # Disable authorization temporarily - permission system needs more setup
    # TODO: Enable after fixing BaseAuthorizedService permission checks
    ENFORCE_AUTHORIZATION = False
    
    def __init__(
        self,
        session: AsyncSession,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None,
    ):
        super().__init__(session, current_user_id, request_id)
        IQCompositionMixin.__init__(self)
        
        self.workspace_id = workspace_id
        self.account_id = account_id
        
        # Initialize repositories
        self._initialize_repositories()
        
        # Initialize and compose base IQ services
        self._initialize_iq_services()
    
    def _initialize_repositories(self):
        """Initialize knowledge repositories."""
        if not self.session:
            raise ValueError("Database session is required for KnowledgeIQ")
            
        self.knowledge_item_repo = KnowledgeItemRepository(self.session)
        self.content_blob_repo = ContentBlobRepository(self.session)
        self.chunk_repo = ChunkRepository(self.session)
        self.citation_repo = CitationRepository(self.session)
        self.review_repo = ReviewRepository(self.session)
        self.telemetry_repo = TelemetryRepository(self.session)
        
        logger.info("Initialized KnowledgeIQ repositories")
    
    def _initialize_iq_services(self):
        """Initialize and compose the base IQ services."""
        # Use a default UUID if current_user_id is None for services that require it
        from uuid import uuid4
        user_id = self.current_user_id or uuid4()
        
        # Create base IQ services
        ingest_iq = IngestIQ(
            session=self.session,
            current_user_id=self.current_user_id,
            request_id=self.request_id
        )
        
        ask_iq = AskIQ(
            session=self.session,
            current_user_id=self.current_user_id,
            request_id=self.request_id
        )
        
        search_iq = SearchIQ(
            session=self.session,
            current_user_id=user_id,
            request_id=self.request_id or "",
            workspace_id=self.workspace_id,
            account_id=self.account_id,
        )
        
        publish_iq = PublishIQ(
            session=self.session,
            current_user_id=user_id,
            request_id=self.request_id or "",
            workspace_id=self.workspace_id,
            account_id=self.account_id,
        )
        
        train_iq = TrainIQ(
            session=self.session,
            current_user_id=user_id,
            request_id=self.request_id or "",
            workspace_id=self.workspace_id,
            account_id=self.account_id,
        )
        
        # Add services to composition
        self.add_service(ingest_iq, position=0)   # First in pipeline
        self.add_service(ask_iq, position=1)      # Second in pipeline
        self.add_service(search_iq, position=2)   # Third in pipeline
        self.add_service(publish_iq, position=3)  # Fourth in pipeline
        self.add_service(train_iq, position=4)    # Fifth in pipeline
        
        logger.info(f"Initialized KnowledgeIQ with services: {self.get_pipeline()}")

    async def _item_accessible(self, item: Optional[KnowledgeItem]) -> bool:
        """Enforce workspace or account scope for a knowledge item."""
        if not item:
            return False
        if self.workspace_id is not None:
            return item.workspace_id == self.workspace_id
        if self.account_id is None:
            return False
        if item.workspace_id is not None:
            ws = await self.session.get(Workspace, item.workspace_id)
            return bool(ws and ws.account_id == self.account_id)
        stmt = select(AccountMembership).where(
            AccountMembership.account_id == self.account_id,
            AccountMembership.user_id == item.owner_id,
            AccountMembership.deleted_at.is_(None),
        ).limit(1)
        r = await self.session.execute(stmt)
        return r.scalar_one_or_none() is not None

    def _pinecone_scope_for_item(self, item: KnowledgeItem) -> str:
        """Pinecone namespace for a knowledge item (workspace or account-level)."""
        return pinecone_namespace_for_knowledge(item.workspace_id, self.account_id)
    
    async def ask_question(
        self,
        query: str,
        context: Optional[Dict[str, Any]] = None,
        max_results: int = 5
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Ask a question using AskIQ.
        
        Args:
            query: Question to ask
            context: Optional context for the question
            max_results: Maximum number of results to return
            
        Returns:
            ServiceResult with answer and citations
        """
        try:
            # # Check permissions
            # auth_result = await self.pre_call_authorization(
            #     "ask_question",
            #     self._create_auth_context("ask", workspace_id=self.workspace_id)
            # )
            # if not auth_result.success:
            #     return ServiceResult.error_result("Insufficient permissions to ask questions")
            
            # Create IQ context
            iq_context = IQContext(
                user_id=self.current_user_id,
                workspace_id=self.workspace_id,
                account_id=self.account_id,
                request_id=self.request_id,
                session=self.session
            )
            
            # Create ask input
            from core_platform.services.iq_framework.base.iq_service_protocols import AskInput
            ask_input = AskInput(
                query=query,
                context=context,
                max_results=max_results
            )
            
            # Get AskIQ service
            ask_service = self.get_service("AskIQ")
            if not ask_service:
                return ServiceResult.error_result("AskIQ service not available")
            
            # Execute question answering
            result = await ask_service._execute_with_monitoring(ask_input, iq_context)
            
            if result.success:
                logger.info(f"Successfully answered question: {query[:50]}...")
                
                # Convert AskOutput to dictionary for API compatibility
                ask_output = result.data
                meta = result.metadata or {}
                answer_data = {
                    "answer": ask_output.answer,
                    "citations": ask_output.citations,
                    "confidence": ask_output.confidence,
                    "follow_up_questions": ask_output.follow_up_questions or [],
                    "processing_time_ms": ask_output.processing_time_ms,
                    "context_chunks_used": len(ask_output.citations),
                    "total_chunks_retrieved": meta.get(
                        "retrieved_chunks", len(ask_output.citations)
                    ),
                    "retrieval_mode": meta.get("retrieval_mode", "vector"),
                    "retrieval_metadata": {
                        "retrieval_timing_ms": meta.get("retrieval_timing_ms"),
                        "graph_expansion": meta.get("graph_expansion"),
                    },
                }
                
                return ServiceResult.success_result(
                    message="Question answered successfully",
                    data=answer_data
                )
            else:
                logger.error(f"Failed to answer question: {result.message}")
                return ServiceResult.error_result(f"Question answering failed: {result.message}")
                
        except Exception as e:
            logger.error(f"Error in question answering: {e}")
            return ServiceResult.error_result("Question answering failed")
    
    async def ask_question_stream(
        self,
        query: str,
        context: Optional[Dict[str, Any]] = None,
        max_results: int = 5
    ):
        """
        Ask a question using AskIQ with streaming response.
        
        Args:
            query: Question to ask
            context: Optional context for the question
            max_results: Maximum number of results to return
            
        Yields:
            Dictionary chunks with type and content:
            - {"type": "token", "content": "..."}
            - {"type": "citations", "citations": [...]}
            - {"type": "metadata", "data": {...}}
            - {"type": "error", "message": "..."}
        """
        try:
            # Create IQ context
            iq_context = IQContext(
                user_id=self.current_user_id,
                workspace_id=self.workspace_id,
                account_id=self.account_id,
                request_id=self.request_id,
                session=self.session
            )
            
            # Create ask input
            from core_platform.services.iq_framework.base.iq_service_protocols import AskInput
            ask_input = AskInput(
                query=query,
                context=context,
                max_results=max_results
            )
            
            # Get AskIQ service
            ask_service = self.get_service("AskIQ")
            if not ask_service:
                yield {"type": "error", "message": "AskIQ service not available"}
                return
            
            # Stream question answering
            async for chunk in ask_service.process_stream(ask_input, iq_context):
                yield chunk
                
        except Exception as e:
            logger.error(f"Error in streaming question answering: {e}")
            yield {"type": "error", "message": f"Question answering failed: {str(e)}"}
    
    async def search_content(
        self,
        query: str,
        filters: Optional[Dict[str, Any]] = None,
        limit: int = 20
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Search content using SearchIQ.
        
        Args:
            query: Search query
            filters: Optional search filters
            limit: Maximum number of results
            
        Returns:
            ServiceResult with search results
        """
        try:
            # Skip permission check since ENFORCE_AUTHORIZATION is False
            # auth_result = await self.pre_call_authorization(
            #     "search_content",
            #     self._create_auth_context("search", workspace_id=self.workspace_id)
            # )
            # if not auth_result.success:
            #     return ServiceResult.error_result("Insufficient permissions to search content")
            
            # TODO: Implement SearchIQ when available
            # For now, return a placeholder
            return ServiceResult.success_result(
                message="Search functionality coming soon",
                data={"results": [], "total_count": 0}
            )
                
        except Exception as e:
            logger.error(f"Error in content search: {e}")
            return ServiceResult.error_result("Content search failed")
    
    async def publish_content(
        self,
        item_id: UUID,
        review_data: Optional[Dict[str, Any]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Publish content using PublishIQ.
        
        Args:
            item_id: ID of the item to publish
            review_data: Optional review data
            
        Returns:
            ServiceResult with publishing results
        """
        try:
            # Check permissions
            auth_result = await self.pre_call_authorization(
                "publish_content",
                self._create_auth_context("publish", resource_id=item_id, workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error_result("Insufficient permissions to publish content")
            
            # TODO: Implement PublishIQ when available
            # For now, return a placeholder
            return ServiceResult.success_result(
                message="Publishing functionality coming soon",
                data={"item_id": str(item_id), "status": "published"}
            )
                
        except Exception as e:
            logger.error(f"Error in content publishing: {e}")
            return ServiceResult.error_result("Content publishing failed")
    
    async def train_models(
        self,
        training_data: List[Dict[str, Any]],
        model_config: Optional[Dict[str, Any]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Train models using TrainIQ.
        
        Args:
            training_data: Training data
            model_config: Optional model configuration
            
        Returns:
            ServiceResult with training results
        """
        try:
            # Check permissions
            auth_result = await self.pre_call_authorization(
                "train_models",
                self._create_auth_context("train", workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error_result("Insufficient permissions to train models")
            
            # TODO: Implement TrainIQ when available
            # For now, return a placeholder
            return ServiceResult.success_result(
                message="Training functionality coming soon",
                data={"model_id": "placeholder", "accuracy": 0.0}
            )
                
        except Exception as e:
            logger.error(f"Error in model training: {e}")
            return ServiceResult.error_result("Model training failed")
    
    def get_service_name(self) -> str:
        """Get the service name for this IQ service."""
        return "KnowledgeIQ"
    
    def get_knowledge_iq_info(self) -> Dict[str, Any]:
        """
        Get information about the KnowledgeIQ composition.
        
        Returns:
            Dictionary with composition information
        """
        return {
            "service_name": "KnowledgeIQ",
            "service_type": "COMPOSED_IQ_SERVICE",
            "composition_info": self.get_composition_info(),
            "capabilities": [
                "document_ingestion",
                "question_answering",
                "content_search",
                "content_publishing",
                "model_training"
            ],
            "workspace_id": str(self.workspace_id) if self.workspace_id else None
        }
    
    def _create_auth_context(self, action: str, resource_id: Optional[UUID] = None, workspace_id: Optional[UUID] = None):
        """Create authorization context for this service."""
        from core_platform.services.base_authorized_service import AuthorizationContext
        
        return AuthorizationContext(
            user_id=self.current_user_id or UUID(),
            resource_type=self.RESOURCE_TYPE,
            resource_id=resource_id,
            action=action,
            workspace_id=workspace_id or self.workspace_id
        )
    
    async def _resolve_s3_account_id(self) -> str:
        """
        Tenant id used as first segment in S3 keys. Must match between upload and ingest.

        Workspace context: resolve from workspace row. Account-level (no workspace): use
        KnowledgeIQ.account_id — never \"default\" when account_id is set (avoids ingest mismatch).
        """
        if self.workspace_id and self.session:
            try:
                from core_platform.repositories.core.workspace import WorkspaceRepository
                workspace_repo = WorkspaceRepository(self.session)
                workspace = await workspace_repo.get_by_id(self.workspace_id)
                if workspace and workspace.account_id is not None:
                    aid = str(workspace.account_id)
                    logger.info(f"Using account_id from workspace: {aid}")
                    return aid
            except Exception as e:
                logger.warning(f"Could not get account_id from workspace: {e}")
        if self.account_id is not None:
            return str(self.account_id)
        return "default"

    async def _get_storage_instance(self):
        """Get storage instance with S3 preferred, filesystem fallback."""
        try:
            # Import storage components
            from core_platform.services.iq_framework.components import StorageFactory
            from core_platform.services.iq_framework.components.storage.s3_config import get_s3_config_from_env
            import os
            
            # Check if AWS credentials are available
            aws_access_key = os.environ.get("AWS_ACCESS_KEY_ID")
            aws_secret_key = os.environ.get("AWS_SECRET_ACCESS_KEY")
            
            if aws_access_key and aws_secret_key:
                logger.info("AWS credentials found, attempting S3 storage...")
                
                account_id = await self._resolve_s3_account_id()
                
                # Try S3 storage first
                try:
                    s3_config = get_s3_config_from_env(account_id)
                    storage_config = s3_config.get_storage_config()
                    storage = StorageFactory.create_storage("s3", storage_config)
                    
                    if storage:
                        logger.info(f"S3 storage instance created successfully for account: {account_id}")
                        return storage
                    else:
                        logger.warning("S3 storage creation failed, falling back to filesystem")
                except Exception as s3_error:
                    logger.warning(f"S3 storage failed: {s3_error}, falling back to filesystem")
            else:
                logger.info("AWS credentials not found, using filesystem storage")
            
            # Fallback to filesystem storage
            logger.info("Creating filesystem storage instance...")
            storage = StorageFactory.create_storage("filesystem", {})
            
            if not storage:
                logger.error("Both S3 and filesystem storage creation failed")
                return None
            
            logger.info("Filesystem storage instance created successfully")
            return storage
            
        except Exception as e:
            logger.error(f"Failed to create storage instance: {e}")
            return None
    
    def _error_result_with_status(self, message: str, status: ServiceResultStatus) -> ServiceResult:
        """Create error result with custom status."""
        return ServiceResult(
            success=False,
            status=status,
            message=message,
            errors=[message]
        )
    
    # ============================================================================
    # COMPREHENSIVE WORKFLOW METHODS
    # ============================================================================
    
    async def upload_document(
        self,
        file: UploadFile,
        metadata: Dict[str, Any],
        force_reprocess: bool = False,
        file_content: Optional[bytes] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Complete document upload workflow.
        
        Handles file storage and initial document creation.
        
        Args:
            file: Uploaded file
            metadata: Document metadata
            force_reprocess: Whether to force reprocessing
            
        Returns:
            ServiceResult with upload results
        """
        try:
            # Skip permission check since ENFORCE_AUTHORIZATION is False
            # auth_result = await self.pre_call_authorization(
            #     "upload_document",
            #     self._create_auth_context("create", workspace_id=self.workspace_id)
            # )
            # if not auth_result.success:
            #     return ServiceResult.error_result("Insufficient permissions to upload document")
            
            # Get storage instance
            storage = await self._get_storage_instance()

            logger.info(f"Storage instance: {storage}")
            if not storage:
                return ServiceResult.error_result("Failed to create storage instance")
            
            # Read file content (use provided content or read from file)
            if file_content is None:
                file_content = await file.read()
            
            # Validate file is not empty
            if not file_content or len(file_content) == 0:
                logger.warning(f"Empty file uploaded: {file.filename}")
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.BAD_REQUEST,
                    message="Cannot upload empty file. Please provide a file with content.",
                    errors=["Cannot upload empty file. Please provide a file with content."]
                )
            
            # Store file
            self.logger.info(f"About to store file: {file.filename}, size: {len(file_content)} bytes")
            storage_result = await storage.store_file(
                file_content=file_content,
                filename=file.filename or "",
                workspace_id=self.workspace_id,
                knowledge_item_id=None,  # Will be set after document creation
                metadata=metadata,
                service_type="knowledge"
            )
            self.logger.info(f"Storage operation completed, success: {storage_result.success}")
            
            if not storage_result.success:
                return ServiceResult.error_result(f"File storage failed: {storage_result.error}")
            
            self.logger.info(f"File stored successfully: {storage_result.file_url}")
            
            # Create KnowledgeItem using repository
            from core_platform.entities.enums import KnowledgeItemType, KnowledgeItemStatus, KnowledgeItemSource
            
            knowledge_item_data = {
                "workspace_id": self.workspace_id,
                "type": KnowledgeItemType.DOCUMENT,
                "title": metadata.get("title", file.filename),
                "summary": metadata.get("summary", ""),
                "status": KnowledgeItemStatus.DRAFT,
                "source": KnowledgeItemSource.MANUAL_UPLOAD,
                "source_uri": storage_result.file_url,  # This will be /storage/...
                "file_hash": storage_result.file_hash,
                "owner_id": self.current_user_id,
                "visibility": metadata.get("visibility", "workspace"),
                "tags": metadata.get("tags", []),
                "attributes": metadata.get("attributes", {})
            }
            
            # Create knowledge item using repository
            self.logger.info(f"About to create knowledge item with data: {knowledge_item_data}")
            knowledge_item = await self.knowledge_item_repo.create_from_dict(knowledge_item_data)
            self.logger.info(f"Successfully created knowledge item: {knowledge_item.id}")
            
            # Explicitly commit the session to ensure the transaction completes
            await self.session.commit()
            self.logger.info("Database transaction committed successfully")
            
            upload_data = {
                "doc_id": knowledge_item.id,
                "filename": file.filename,
                "file_url": storage_result.file_url,
                "file_size": len(file_content),
                "status": "uploaded",
                "created_at": knowledge_item.created_at.isoformat()
            }
            
            return ServiceResult.success_result(
                "Document uploaded successfully",
                data=upload_data
            )
            
        except Exception as e:
            logger.error(f"Error in document upload: {e}")
            return ServiceResult.error_result("Document upload failed")
    
    async def update_document_file(
        self,
        doc_id: UUID,
        file: UploadFile,
        file_content: Optional[bytes] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Update/replace the file for an existing document.
        
        This method will:
        1. Verify the document exists and user has permission
        2. Store the new file in S3 (enforced, no filesystem fallback)
        3. Update the document record with new file information
        4. Optionally trigger reprocessing
        
        Args:
            doc_id: Document ID to update
            file: New file to upload
            file_content: Optional file content (will read from file if not provided)
            
        Returns:
            ServiceResult with update results
        """
        try:
            # Check if document exists and user has permission
            knowledge_item = await self.knowledge_item_repo.get_by_id(doc_id)
            
            if not await self._item_accessible(knowledge_item):
                return ServiceResult.error_result("Document not found or access denied")
            
            # Read file content if not provided
            if file_content is None:
                file_content = await file.read()
            
            # Validate file is not empty
            if not file_content or len(file_content) == 0:
                return ServiceResult.error_result("Cannot upload empty file")
            
            # Get S3 storage instance (enforce S3, no filesystem fallback)
            storage = await self._get_s3_storage_instance()
            if not storage:
                return ServiceResult.error_result("S3 storage not available")
            
            # Store new file in S3
            storage_result = await storage.store_file(
                file_content=file_content,
                filename=file.filename or f"document_{doc_id}",
                workspace_id=self.workspace_id,
                knowledge_item_id=doc_id,
                metadata={
                    "doc_id": str(doc_id),
                    "updated_by": str(self.current_user_id),
                    "updated_at": datetime.now().isoformat(),
                    "content_type": file.content_type,
                    "original_filename": file.filename
                }
            )
            
            if not storage_result.success:
                return ServiceResult.error_result(f"File storage failed: {storage_result.error}")
            
            # Update knowledge item with new file information
            from core_platform.entities.enums import KnowledgeItemStatus
            
            update_data = {
                "source_uri": storage_result.file_url,
                "file_hash": storage_result.file_hash,
                "status": KnowledgeItemStatus.DRAFT,  # Reset to draft since file changed
                "updated_at": datetime.now(),
                "attributes": {
                    **(knowledge_item.attributes or {}),
                    "file_updated_at": datetime.now().isoformat(),
                    "file_size": len(file_content),
                    "content_type": file.content_type,
                    "storage_type": "s3"
                }
            }
            
            # Update the knowledge item
            updated_item = await self.knowledge_item_repo.update(doc_id, update_data)
            
            response_data = {
                "doc_id": str(doc_id),
                "filename": file.filename,
                "file_url": storage_result.file_url,
                "file_size": len(file_content),
                "file_hash": storage_result.file_hash,
                "storage_type": "s3",
                "status": "updated",
                "updated_at": updated_item.updated_at.isoformat() if updated_item.updated_at else None
            }
            
            return ServiceResult.success_result(
                "Document file updated successfully",
                data=response_data
            )
            
        except Exception as e:
            logger.error(f"Error updating document file: {e}", exc_info=True)
            return ServiceResult.error_result(f"Document file update failed: {str(e)}")
    
    async def _get_s3_storage_instance(self):
        """Get S3 storage instance with no filesystem fallback."""
        try:
            from core_platform.services.iq_framework.components import StorageFactory
            from core_platform.services.iq_framework.components.storage.s3_config import get_s3_config_from_env
            
            account_id = await self._resolve_s3_account_id()
            
            # Create S3 storage configuration
            s3_config = get_s3_config_from_env(account_id)
            storage_config = s3_config.get_storage_config()
            
            # Create S3 storage (no fallback)
            storage = StorageFactory.create_storage("s3", storage_config)
            
            if not storage:
                logger.error("S3 storage creation failed")
                return None
            
            logger.info(f"S3 storage instance created successfully for account: {account_id}")
            return storage
            
        except Exception as e:
            logger.error(f"Failed to create S3 storage instance: {e}")
            return None
    
    async def start_ingestion(
        self,
        doc_id: UUID,
        force_reprocess: bool = False
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Start document ingestion workflow.
        
        Args:
            doc_id: Document ID to ingest
            force_reprocess: Whether to force reprocessing
            
        Returns:
            ServiceResult with ingestion start results
        """
        try:
            # Check permissions
            auth_result = await self.pre_call_authorization(
                "start_ingestion",
                self._create_auth_context("ingest", resource_id=doc_id, workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error_result("Insufficient permissions to start ingestion")
            
            # Get document from database using repository
            knowledge_item = await self.knowledge_item_repo.get_by_id(doc_id)
            
            if not await self._item_accessible(knowledge_item):
                return self._error_result_with_status("Document not found", ServiceResultStatus.NOT_FOUND)
            
            pine_scope = self._pinecone_scope_for_item(knowledge_item)
            
            # Import necessary components
            from core_platform.services.iq_framework.components import (
                ParserFactory,
                ChunkerFactory,
                EmbedderFactory,
                StorageFactory
            )
            from core_platform.entities.enums import KnowledgeItemStatus
            
            # Step 0: Clean up existing embeddings and chunks if document is being re-ingested
            logger.info(f"Checking for existing chunks for document {doc_id}")
            existing_chunks = await self.chunk_repo.get_by_knowledge_item_id(doc_id)
            
            if existing_chunks:
                logger.info(f"Found {len(existing_chunks)} existing chunks for document {doc_id} - cleaning up before re-ingestion")
                
                # Delete from Pinecone vector database first
                try:
                    from core_platform.services.vector import PineconeVectorService
                    
                    pinecone_service = PineconeVectorService()
                    vector_delete_success = await pinecone_service.delete_by_knowledge_item(
                        workspace_id=pine_scope,
                        knowledge_item_id=str(doc_id)
                    )
                    
                    if vector_delete_success:
                        logger.info(f"✅ Successfully deleted vectors from Pinecone for document {doc_id}")
                    else:
                        logger.warning(f"⚠️ Failed to delete vectors from Pinecone for document {doc_id}")
                        
                except Exception as e:
                    logger.error(f"Error deleting vectors from Pinecone: {e}")
                    # Continue anyway - don't fail ingestion if vector deletion fails

                # Remove knowledge graph rows for this document before chunk cleanup
                try:
                    from core_platform.repositories.knowledge.graph_repository import (
                        KnowledgeGraphRepository,
                    )

                    await KnowledgeGraphRepository(self.session).delete_by_knowledge_item_id(
                        doc_id
                    )
                    logger.info(f"Removed kb_graph rows for document {doc_id} (re-ingest cleanup)")
                except Exception as graph_clean_err:
                    logger.warning(
                        f"Could not clear knowledge graph for {doc_id}: {graph_clean_err}"
                    )
                
                # Delete chunks from PostgreSQL database
                chunks_deleted = 0
                for chunk in existing_chunks:
                    try:
                        delete_success = await self.chunk_repo.delete_by_id(chunk.id, soft=False)
                        if delete_success:
                            chunks_deleted += 1
                    except Exception as e:
                        logger.error(f"Failed to delete chunk {chunk.id}: {e}")
                
                logger.info(f"✅ Deleted {chunks_deleted}/{len(existing_chunks)} chunks from PostgreSQL for document {doc_id}")
                
                # Delete content blobs for this document
                try:
                    from core_platform.entities.enums import ContentBlobKind
                    # Note: content_blob_repo might not have a method to get by knowledge_item_id
                    # We'll handle this gracefully
                    logger.info(f"Cleaned up existing data - ready for fresh ingestion")
                except Exception as e:
                    logger.warning(f"Could not clean up content blobs: {e}")
                
                # Commit the deletions
                try:
                    await self.session.commit()
                    logger.info(f"✅ Committed cleanup changes for document {doc_id}")
                except Exception as e:
                    logger.error(f"Failed to commit cleanup: {e}")
                    await self.session.rollback()
            else:
                logger.info(f"No existing chunks found for document {doc_id} - proceeding with fresh ingestion")
            
            try:
                # Step 1: Parse the document to extract text
                logger.info(f"Starting ingestion for document {doc_id}")
                
                # Get storage instance for file retrieval
                storage = await self._get_storage_instance()
                
                # Read file content using storage system
                file_path = knowledge_item.source_uri
                logger.info(f"Original source_uri: {file_path}")
                
                # Check if source_uri is available
                if not file_path:
                    logger.error(f"No source_uri found for knowledge item {doc_id}")
                    return ServiceResult.error_result(
                        "No file storage URL on this document. "
                        "If you just uploaded, wait for the file upload to finish, then try ingest again."
                    )
                
                # Handle different storage types
                if file_path.startswith("s3://"):
                    # S3 URL format: s3://bucket/key
                    # Extract key from S3 URL (everything after bucket name)
                    parts = file_path.replace("s3://", "").split("/", 1)
                    s3_key = parts[1] if len(parts) > 1 else ""
                    logger.info(f"Using S3 key for retrieval: {s3_key}")
                    storage_result = await storage.retrieve_file(s3_key, knowledge_item.workspace_id)
                elif file_path.startswith("/storage/"):
                    # Filesystem URL format: /storage/relative/path
                    relative_path = file_path[9:]  # Remove "/storage/" prefix
                    logger.info(f"Using relative path for storage: {relative_path}")
                    storage_result = await storage.retrieve_file(relative_path, knowledge_item.workspace_id)
                else:
                    # Direct path
                    logger.info(f"Using direct path for storage: {file_path}")
                    storage_result = await storage.retrieve_file(file_path, knowledge_item.workspace_id)
                
                if not storage_result.success:
                    logger.error(f"Failed to retrieve file from storage: {storage_result.error}")
                    return ServiceResult.error_result(f"File retrieval failed: {storage_result.error}")
                
                # Get file content from storage result
                file_content = storage_result.metadata.get("file_content")
                if not file_content:
                    logger.error(f"No file content in storage result for: {file_path}")
                    return ServiceResult.error_result("File content not found in storage")
                
                logger.info(f"Successfully retrieved file content from storage: {len(file_content)} bytes")
                
                # Validate file is not empty
                if not file_content or len(file_content) == 0:
                    logger.error(f"File is empty: {relative_path}")
                    # Update document status to failed using repository
                    update_data = {
                        "status": KnowledgeItemStatus.FAILED,
                        "attributes": {
                            **(knowledge_item.attributes or {}),
                            "ingestion_error": "Cannot process empty file",
                            "ingestion_failed_at": datetime.utcnow().isoformat()
                        }
                    }
                    await self.knowledge_item_repo.update_by_id(doc_id, **update_data)
                    await self.session.commit()
                    return ServiceResult(
                        success=False,
                        status=ServiceResultStatus.BAD_REQUEST,
                        message="Cannot process empty file",
                        errors=["Cannot process empty file"]
                    )
                
                # Determine file type and create appropriate parser
                file_extension = file_path.split('.')[-1].lower()
                
                # Map file extensions to parser types
                parser_type_map = {
                    "pdf": "pdf",
                    "docx": "docx",
                    "doc": "doc",
                    "txt": "text",
                    "md": "text",
                    "markdown": "text"
                }
                parser_type = parser_type_map.get(file_extension, "text")
                
                parser = ParserFactory.create_parser(parser_type, {})
                if not parser:
                    return ServiceResult.error_result(f"No parser available for file type: {file_extension}")
                
                # Create a ContentBlob entity for parsing
                from core_platform.entities.knowledge import ContentBlob
                from core_platform.entities.enums import ContentBlobKind
                
                # Determine content type
                content_type_map = {
                    "pdf": "application/pdf",
                    "txt": "text/plain",
                    "md": "text/markdown",
                    "doc": "application/msword",
                    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                }
                content_type = content_type_map.get(file_extension, "application/octet-stream")
                
                # Create ContentBlob entity for parsing
                content_blob = ContentBlob(
                    knowledge_item_id=doc_id,
                    kind=ContentBlobKind.RAW.value,
                    mime_type=content_type,
                    bytes_size=len(file_content),
                    checksum=knowledge_item.file_hash,
                    inline_text=file_content.decode('utf-8', errors='ignore') if content_type.startswith('text/') else None
                )
                
                # Add properties for parser compatibility
                content_blob.content_data = file_content
                content_blob.size_bytes = content_blob.bytes_size
                content_blob.content_type = content_blob.mime_type
                
                # Step 1: Convert DOCX/DOC to PDF if needed for consistent page-aware processing
                from core_platform.services.iq_framework.utils.document_converter import (
                    convert_contentblob_doc_to_pdf, cleanup_temp_directory
                )
                
                original_file_extension = file_path.split('.')[-1].lower()
                temp_dir = None
                
                # Convert DOCX/DOC to PDF for processing using ContentBlob
                if original_file_extension in ['doc', 'docx']:
                    logger.info(f"Converting {original_file_extension} file to PDF for processing...")
                    pdf_content, temp_dir = convert_contentblob_doc_to_pdf(content_blob, knowledge_item.title)
                    
                    if pdf_content:
                        # Update content blob with converted PDF content
                        content_blob.content_data = pdf_content
                        content_blob.size_bytes = len(pdf_content)
                        content_blob.mime_type = "application/pdf"
                        content_blob.content_type = "application/pdf"
                        logger.info(f"Successfully converted DOCX to PDF ({len(pdf_content)} bytes)")
                        
                        # Create PDF parser for the converted content
                        parser = ParserFactory.create_parser("pdf", {})
                        if not parser:
                            return ServiceResult.error_result("Failed to create PDF parser for converted content")
                        logger.info("Created PDF parser for converted DOCX content")
                    else:
                        logger.warning(f"Failed to convert DOCX to PDF, falling back to original file")
                
                try:
                    # Parse document with page structure (now always PDF for DOCX files)
                    parse_result = await parser.parse(content_blob, {
                        "filename": knowledge_item.title,
                        "doc_id": str(doc_id),
                        "include_structure": True,
                        "include_tables": True,
                        "preserve_page_info": True  # Enable page information preservation
                    })
                    
                    if not parse_result.success:
                        return ServiceResult.error_result(f"Document parsing failed: {parse_result.error}")
                    
                    # Step 2: Always use page-aware semantic chunking (since we converted to PDF)
                    chunker_type = "page_aware_semantic"
                    chunker_config = {
                        "chunk_size": 512,
                        "chunk_overlap": 50,
                        "min_chunk_size": 100,
                        "preserve_page_boundaries": True,
                        "cross_page_chunking": False,  # Disable cross-page chunking for one chunk per page
                        "max_chunks_per_page": 1  # Enforce exactly one chunk per page
                    }
                    
                    # Add document type info to chunk metadata
                    chunker_config["original_file_type"] = original_file_extension
                    chunker_config["was_converted"] = temp_dir is not None
                    
                finally:
                    # Clean up temporary directory if created
                    if temp_dir:
                        cleanup_temp_directory(temp_dir)
                
                chunker = ChunkerFactory.create_chunker(chunker_type, chunker_config)
                
                if not chunker:
                    return ServiceResult.error_result("Failed to create chunker")
                
                # Create chunking options
                from core_platform.services.iq_framework.components.chunking.base_chunker import ChunkingOptions
                chunking_options = ChunkingOptions(
                    chunk_size=512,
                    chunk_overlap=50,
                    min_chunk_size=100,
                    preserve_sentences=True
                )
                
                # Use page-aware chunking if available, otherwise fall back to regular chunking
                if hasattr(chunker, 'chunk_with_structure') and chunker_type == "page_aware_semantic":
                    chunk_result = await chunker.chunk_with_structure(
                        knowledge_item=knowledge_item,
                        parsed_content=parse_result.content,
                        options=chunking_options
                    )
                else:
                    # Fall back to regular chunking
                    parsed_text = parse_result.content.text if parse_result.content else ""
                    chunk_result = await chunker.chunk(
                        knowledge_item=knowledge_item,
                        text_content=parsed_text,
                        options=chunking_options
                    )

                if not chunk_result.success:
                    return ServiceResult.error_result(f"Document chunking failed: {chunk_result.error}")
                
                # Step 3: Generate embeddings for chunks
                embedder = EmbedderFactory.create_embedder("openai", {
                    "model": "text-embedding-3-small",
                    "dimensions": 1536
                })
                
                if not embedder:
                    # Fallback to local embedder if OpenAI not available
                    embedder = EmbedderFactory.create_embedder("local", {
                        "model": "sentence-transformers/all-MiniLM-L6-v2"
                    })
                
                if not embedder:
                    return ServiceResult.error_result("No embedder available")
                
                # Generate embeddings for all chunks using batch processing
                embeddings = []
                logger.info(f"📊 Processing {len(chunk_result.chunks)} chunks for embedding generation")
                
                # Process chunks in batches for efficient embedding generation
                import asyncio
                import time
                
                BATCH_SIZE = 50  # Process 50 chunks at a time
                chunks = chunk_result.chunks
                total_chunks = len(chunks)
                
                async def process_batch(batch_idx, chunk_batch):
                    """Process a batch of chunks by calling embed_batch once."""
                    start_idx = batch_idx * BATCH_SIZE
                    batch_size = len(chunk_batch)
                    batch_start_time = time.time()
                    
                    logger.info(f"🚀 [BATCH {batch_idx + 1}] STARTED - Processing chunks {start_idx}-{start_idx + batch_size - 1} of {total_chunks}")
                    
                    # Extract texts from chunks
                    texts = [chunk.text for chunk in chunk_batch]
                    
                    # Call embed_batch once for the entire batch
                    embed_result = await embedder.embed_batch(texts)
                    
                    batch_duration = time.time() - batch_start_time
                    
                    if embed_result.success and embed_result.embeddings:
                        # Map embeddings back to chunks - PRESERVE PAGE NUMBERS!
                        batch_results = []
                        for idx, (chunk, embedding) in enumerate(zip(chunk_batch, embed_result.embeddings)):
                            # Log page number for first chunk in batch for verification
                            if idx == 0:
                                logger.info(f"🔍 [BATCH {batch_idx + 1}] First chunk - page: {chunk.page}, chunk_index: {chunk.chunk_index}, text preview: {chunk.text[:50]}...")
                            
                            batch_results.append({
                                "chunk_id": chunk.id,
                                "text": chunk.text,
                                "embedding": embedding,
                                "page": chunk.page,  # ← CRITICAL: Preserve page number!
                                "section": chunk.section,  # ← Preserve section
                                "chunk_index": chunk.chunk_index,  # ← Preserve index
                                "metadata": chunk.chunk_metadata  # Additional metadata
                            })
                        logger.info(f"✅ [BATCH {batch_idx + 1}] COMPLETED - Generated {len(batch_results)} embeddings in {batch_duration:.2f}s")
                        return batch_results
                    else:
                        logger.warning(f"❌ [BATCH {batch_idx + 1}] FAILED after {batch_duration:.2f}s - {embed_result.error if hasattr(embed_result, 'error') else 'Unknown error'}")
                        return []
                
                # Split chunks into batches
                batches = [chunks[i:i + BATCH_SIZE] for i in range(0, total_chunks, BATCH_SIZE)]
                logger.info(f"📦 Split {total_chunks} chunks into {len(batches)} batches of up to {BATCH_SIZE} chunks each")
                
                # Process all batches in parallel
                logger.info(f"⏱️  [EMBEDDING START] Beginning parallel batch processing at {time.strftime('%H:%M:%S')}")
                overall_start_time = time.time()
                
                batch_tasks = [process_batch(idx, batch) for idx, batch in enumerate(batches)]
                batch_results = await asyncio.gather(*batch_tasks, return_exceptions=True)
                
                overall_duration = time.time() - overall_start_time
                
                # Flatten batch results and filter out exceptions
                for batch_result in batch_results:
                    if batch_result is not None and not isinstance(batch_result, Exception):
                        embeddings.extend(batch_result)
                
                logger.info(f"🏁 [EMBEDDING COMPLETE] Successfully generated {len(embeddings)} embeddings from {total_chunks} chunks")
                logger.info(f"⏱️  [TIMING] Total embedding time: {overall_duration:.2f}s | Avg per chunk: {overall_duration/total_chunks:.3f}s | Avg per batch: {overall_duration/len(batches):.2f}s")
                
                # Step 4: Store chunks and embeddings in database using repositories
                from core_platform.entities.enums import ContentBlobKind
                
                # Store content blob using repository
                logger.info(f"Storing content blob for document {doc_id}")
                # Use the parsed text from the parse result
                parsed_text = parse_result.content.text if parse_result.content else ""
                content_blob_data = {
                    "knowledge_item_id": doc_id,
                    "kind": ContentBlobKind.PARSED.value,
                    "mime_type": "text/plain",
                    "inline_text": parsed_text,
                    "bytes_size": len(parsed_text.encode('utf-8')),
                    "checksum": knowledge_item.file_hash
                }
                
                try:
                    content_blob = await self.content_blob_repo.create_from_dict(content_blob_data)
                    logger.info(f"Successfully created content blob: {content_blob.id}")
                except Exception as e:
                    logger.error(f"Failed to create content blob: {e}")
                    raise
                
                # Store chunks with embeddings using repository
                for idx, embedding_data in enumerate(embeddings):
                    # Get the corresponding chunk from chunk_result for page information
                    chunk_entity = chunk_result.chunks[idx] if idx < len(chunk_result.chunks) else None
                    
                    chunk_data = {
                        "knowledge_item_id": doc_id,
                        "chunk_index": idx,
                        "text": embedding_data["text"],
                        "embedding_vector": embedding_data["embedding"],  # Store as vector
                        "embedding_dim": len(embedding_data["embedding"]),
                        "page": embedding_data.get("page") or (chunk_entity.page if chunk_entity else None),  # Use from embedding_data first
                        "section": embedding_data.get("section") or (chunk_entity.section if chunk_entity else None),  # Use from embedding_data first
                        "chunk_metadata": {
                            "chunk_id": embedding_data["chunk_id"],
                            **embedding_data.get("metadata", {}),
                            # Preserve page information from chunk entity
                            **({"page_info": chunk_entity.chunk_metadata.get("page_info")} if chunk_entity and chunk_entity.chunk_metadata else {})
                        }
                    }
                    
                    # Log page number for first few chunks
                    if idx < 3:
                        logger.info(f"🔍 [DB STORE] Chunk {idx} - page: {chunk_data['page']}, text preview: {chunk_data['text'][:50]}...")
                    
                    try:
                        chunk = await self.chunk_repo.create_from_dict(chunk_data)
                        logger.info(f"Successfully created chunk {idx}: {chunk.id}")
                    except Exception as e:
                        logger.error(f"Failed to create chunk {idx}: {e}")
                        raise
                
                # Step 5: Store embeddings in Pinecone (batch processing)
                logger.info(f"📊 Storing {len(embeddings)} embeddings in Pinecone for document {doc_id}")
                try:
                    from core_platform.services.vector import PineconeVectorService
                    
                    # Initialize Pinecone service
                    pinecone_service = PineconeVectorService()
                    
                    # Get all chunks from database in one query
                    chunks = await self.chunk_repo.get_by_knowledge_item_id(doc_id)
                    
                    # Prepare chunk data for Pinecone
                    pinecone_chunks = []
                    for idx, embedding_data in enumerate(embeddings):
                        if chunks and len(chunks) > idx:
                            chunk_obj = chunks[idx]
                            pinecone_chunks.append({
                                'id': str(chunk_obj.id),
                                'chunk_index': idx,
                                'text': embedding_data["text"],
                                'embedding_vector': embedding_data["embedding"],
                                'page': chunk_obj.page,
                                'section': chunk_obj.section,
                                'created_at': chunk_obj.created_at.isoformat() if chunk_obj.created_at else None
                            })
                    
                    # Batch upsert to Pinecone with detailed logging
                    if pinecone_chunks:
                        PINECONE_BATCH_SIZE = 100  # Pinecone optimal batch size
                        total_pinecone_chunks = len(pinecone_chunks)
                        
                        # Split into batches
                        pinecone_batches = [
                            pinecone_chunks[i:i + PINECONE_BATCH_SIZE] 
                            for i in range(0, total_pinecone_chunks, PINECONE_BATCH_SIZE)
                        ]
                        logger.info(f"📦 Split {total_pinecone_chunks} vectors into {len(pinecone_batches)} batches of up to {PINECONE_BATCH_SIZE} vectors each")
                        
                        # Process batches sequentially with timing
                        logger.info(f"⏱️  [PINECONE START] Beginning vector upload at {time.strftime('%H:%M:%S')}")
                        pinecone_start_time = time.time()
                        
                        successful_batches = 0
                        failed_batches = 0
                        total_uploaded = 0
                        
                        for batch_idx, batch in enumerate(pinecone_batches):
                            batch_start_time = time.time()
                            batch_size = len(batch)
                            start_idx = batch_idx * PINECONE_BATCH_SIZE
                            
                            logger.info(f"🚀 [PINECONE BATCH {batch_idx + 1}/{len(pinecone_batches)}] STARTED - Uploading vectors {start_idx}-{start_idx + batch_size - 1} of {total_pinecone_chunks}")
                            
                            try:
                                # Use batch upsert if available
                                if hasattr(pinecone_service, 'upsert_chunk_vectors_batch'):
                                    batch_success = await pinecone_service.upsert_chunk_vectors_batch(
                                        chunks=batch,
                                        workspace_id=pine_scope,
                                        knowledge_item_id=str(doc_id),
                                        batch_size=PINECONE_BATCH_SIZE
                                    )
                                else:
                                    batch_success = await pinecone_service.upsert_chunk_vectors(
                                        chunks=batch,
                                        workspace_id=pine_scope,
                                        knowledge_item_id=str(doc_id)
                                    )
                                
                                batch_duration = time.time() - batch_start_time
                                
                                if batch_success:
                                    successful_batches += 1
                                    total_uploaded += batch_size
                                    logger.info(f"✅ [PINECONE BATCH {batch_idx + 1}/{len(pinecone_batches)}] COMPLETED - Uploaded {batch_size} vectors in {batch_duration:.2f}s")
                                else:
                                    failed_batches += 1
                                    logger.warning(f"❌ [PINECONE BATCH {batch_idx + 1}/{len(pinecone_batches)}] FAILED after {batch_duration:.2f}s")
                                    
                            except Exception as batch_error:
                                failed_batches += 1
                                batch_duration = time.time() - batch_start_time
                                logger.error(f"❌ [PINECONE BATCH {batch_idx + 1}/{len(pinecone_batches)}] ERROR after {batch_duration:.2f}s: {batch_error}")
                        
                        pinecone_duration = time.time() - pinecone_start_time
                        
                        # Summary
                        if successful_batches == len(pinecone_batches):
                            logger.info(f"🏁 [PINECONE COMPLETE] Successfully uploaded {total_uploaded} vectors to Pinecone")
                        else:
                            logger.warning(f"⚠️  [PINECONE PARTIAL] Uploaded {total_uploaded}/{total_pinecone_chunks} vectors ({successful_batches}/{len(pinecone_batches)} batches succeeded, {failed_batches} failed)")
                        
                        logger.info(f"⏱️  [TIMING] Total Pinecone upload time: {pinecone_duration:.2f}s | Avg per vector: {pinecone_duration/total_pinecone_chunks:.3f}s | Avg per batch: {pinecone_duration/len(pinecone_batches):.2f}s")
                    else:
                        logger.warning(f"⚠️  No chunks to store in Pinecone for document {doc_id}")
                        
                except Exception as e:
                    logger.error(f"❌ Failed to store embeddings in Pinecone: {e}")
                    # Don't fail the entire ingestion if Pinecone fails

                # Step 6: Knowledge graph extraction (LLM) — non-fatal on failure
                try:
                    from core_platform.services.knowledge.graph_extraction_service import (
                        GraphExtractionService,
                    )

                    chunks_for_graph = await self.chunk_repo.get_by_knowledge_item_id(doc_id)
                    graph_summary = await GraphExtractionService(self.session).extract_and_persist_for_document(
                        knowledge_item_id=doc_id,
                        chunks=chunks_for_graph,
                        workspace_id=knowledge_item.workspace_id,
                        account_id=self.account_id,
                    )
                    logger.info(
                        "Knowledge graph extraction for %s: entities=%s relations=%s batches=%s skipped=%s err=%s",
                        doc_id,
                        graph_summary.entities_created,
                        graph_summary.relations_created,
                        graph_summary.batches_run,
                        graph_summary.skipped,
                        graph_summary.error,
                    )
                except Exception as graph_exc:
                    logger.warning(
                        "Knowledge graph extraction failed (ingestion continues): %s",
                        graph_exc,
                        exc_info=True,
                    )
                
                # Step 7: Indexing (skipped for now)
                logger.info(f"Document {doc_id} processed successfully - indexing skipped")
                
                # Update document status using repository
                update_data = {
                    "status": KnowledgeItemStatus.PUBLISHED,
                    "published_at": datetime.utcnow(),
                    "attributes": {
                        **(knowledge_item.attributes or {}),
                        "ingested_at": datetime.utcnow().isoformat(),
                        "chunk_count": len(embeddings)
                    }
                }
                await self.knowledge_item_repo.update_by_id(doc_id, **update_data)
                
                # Commit all changes
                logger.info(f"Committing all changes for document {doc_id}")
                try:
                    await self.session.commit()
                    logger.info(f"Successfully committed changes for document {doc_id}")
                except Exception as e:
                    logger.error(f"Failed to commit changes for document {doc_id}: {e}")
                    await self.session.rollback()
                    raise
                
                # Refresh the knowledge item to avoid lazy loading issues
                await self.session.refresh(knowledge_item)
                
                ingestion_data = {
                    "doc_id": str(doc_id),
                    "status": "completed",
                    "chunks_created": len(embeddings),
                    "content_size": len(parsed_text),
                    "workflow_id": f"workflow_{doc_id}"
                }
                
                return ServiceResult.success_result(
                    message="Document ingestion completed successfully",
                    data=ingestion_data
                )
                
            except Exception as e:
                logger.error(f"Ingestion workflow failed: {e}")
                await self.session.rollback()
                return ServiceResult.error_result(f"Ingestion failed: {str(e)}")
                
        except Exception as e:
            logger.error(f"Error starting ingestion: {e}")
            return ServiceResult.error_result("Failed to start ingestion")
    
    async def get_document(
        self,
        doc_id: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get full document information.
        
        Args:
            doc_id: Document ID
            
        Returns:
            ServiceResult with complete document data
        """
        try:
            logger.info(f"get_document called for doc_id: {doc_id}")
            logger.info(f"Current user: {self.current_user_id}, Workspace: {self.workspace_id}")
            
            # Skip permission check since ENFORCE_AUTHORIZATION is False
            # auth_result = await self.pre_call_authorization(
            #     "get_document",
            #     self._create_auth_context("read", resource_id=doc_id, workspace_id=self.workspace_id)
            # )
            # logger.info(f"Authorization result: {auth_result.success}, message: {auth_result.message}")

            # if not auth_result.success:
            #     logger.error(f"Authorization failed: {auth_result.message}")
            #     return ServiceResult.error_result("Insufficient permissions to get document")

            # Get document from database using repository with department relationship
            knowledge_item = await self.knowledge_item_repo.get_by_id(doc_id, load_relationships=["department"])

            if not knowledge_item:
                logger.error(f"Document not found: {doc_id}")
                return ServiceResult.error_result("Document not found")
            
            logger.info(f"Document found - workspace: {knowledge_item.workspace_id}, owner: {knowledge_item.owner_id}")
            
            # Check workspace match for multi-tenancy
            if not await self._item_accessible(knowledge_item):
                logger.error(
                    f"Document not accessible in current scope: doc workspace {knowledge_item.workspace_id}, "
                    f"context workspace {self.workspace_id}, account {self.account_id}"
                )
                return self._error_result_with_status("Document not found", ServiceResultStatus.FORBIDDEN)
            
            # Handle status as either string or enum
            status = knowledge_item.status.value if hasattr(knowledge_item.status, 'value') else knowledge_item.status
            
            # Build complete document data matching DocumentResponse
            document_data = {
                "id": knowledge_item.id,
                "workspace_id": knowledge_item.workspace_id,
                "department_id": knowledge_item.department_id,
                "department_name": knowledge_item.department.name if knowledge_item.department else None,
                "type": knowledge_item.type,
                "status": status,
                "title": knowledge_item.title,
                "summary": knowledge_item.summary or "",
                "source": knowledge_item.source,
                "source_uri": knowledge_item.source_uri,
                "file_hash": knowledge_item.file_hash,
                "owner_id": knowledge_item.owner_id,
                "visibility": knowledge_item.visibility,
                "version": knowledge_item.version,
                "revision_no": knowledge_item.revision_no,
                "effective_date": knowledge_item.effective_date.isoformat() if knowledge_item.effective_date else None,
                "tags": knowledge_item.tags or [],
                "attributes": knowledge_item.attributes or {},
                "published_at": knowledge_item.published_at.isoformat() if knowledge_item.published_at else None,
                "created_at": knowledge_item.created_at.isoformat(),
                "updated_at": knowledge_item.updated_at.isoformat()
            }
            
            return ServiceResult.success_result(
                message="Document retrieved successfully",
                data=document_data
            )
            
        except Exception as e:
            logger.error(f"Error getting document: {e}")
            return ServiceResult.error_result("Failed to get document")

    async def update_document(
        self,
        doc_id: UUID,
        account_id: UUID,
        department_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Update document metadata.

        Args:
            doc_id: Document ID to update
            account_id: Account ID for department validation
            department_id: Department ID to assign (None to remove assignment)

        Returns:
            ServiceResult with updated document data
        """
        try:
            update_data = {}
            logger.info(f"update_document called for doc_id: {doc_id}, department_id: {department_id}")
            logger.info(f"Current user: {self.current_user_id}, Workspace: {self.workspace_id}")

            # Get document from database using repository
            knowledge_item = await self.knowledge_item_repo.get_by_id(doc_id)

            if not knowledge_item:
                logger.error(f"Document not found: {doc_id}")
                return self._error_result_with_status("Document not found", ServiceResultStatus.NOT_FOUND)

            # Check if session is available
            if self.session is None:
                logger.error("Database session is not available")
                return self._error_result_with_status("Database session not available", ServiceResultStatus.ERROR)


            # Handle department_id update
            if department_id is None:
                # Explicitly set to None to remove department assignment
                update_data['department_id'] = None
                logger.info("Removing department assignment from document")
            else:
                # Validate the department exists and is accessible
                from core_platform.services.core.department_service import DepartmentService

                department_service = DepartmentService(self.session)
                dept_result = await department_service.find_by_account(
                    account_id=account_id,
                    department_id=department_id
                )

                if not dept_result.success or not dept_result.data:
                    logger.error(f"Department {department_id} not found or not accessible in account {account_id}")
                    return self._error_result_with_status(
                        "Department not found or not accessible",
                        ServiceResultStatus.NOT_FOUND
                    )
                # Valid department, add to update data
                update_data['department_id'] = department_id
                logger.info(f"Department {department_id} validated successfully")

            # Update the document using repository
            updated_item = await self.knowledge_item_repo.update_by_id(
                doc_id,
                current_user_id=self.current_user_id,
                **update_data
            )

            if not updated_item:
                logger.error(f"Failed to update document {doc_id}")
                return ServiceResult.error_result("Failed to update document")

            # Commit the changes
            await self.session.commit()

            logger.info(f"Document {doc_id} updated successfully")

            # Reload the item with department relationship to get department name
            updated_item = await self.knowledge_item_repo.get_by_id(doc_id, load_relationships=["department"])

            # Build complete document data matching DocumentResponse
            # Handle status as either string or enum
            status = updated_item.status.value if hasattr(updated_item.status, 'value') else updated_item.status

            document_data = {
                "id": updated_item.id,
                "workspace_id": updated_item.workspace_id,
                "department_id": updated_item.department_id,
                "department_name": updated_item.department.name if updated_item.department else None,
                "type": updated_item.type,
                "status": status,
                "title": updated_item.title,
                "summary": updated_item.summary or "",
                "source": updated_item.source,
                "source_uri": updated_item.source_uri,
                "file_hash": updated_item.file_hash,
                "owner_id": updated_item.owner_id,
                "visibility": updated_item.visibility,
                "version": updated_item.version,
                "revision_no": updated_item.revision_no,
                "effective_date": updated_item.effective_date.isoformat() if updated_item.effective_date else None,
                "tags": updated_item.tags or [],
                "attributes": updated_item.attributes or {},
                "published_at": updated_item.published_at.isoformat() if updated_item.published_at else None,
                "created_at": updated_item.created_at.isoformat(),
                "updated_at": updated_item.updated_at.isoformat()
            }

            return ServiceResult.success_result(
                message="Document updated successfully",
                data=document_data
            )

        except Exception as e:
            logger.error(f"Error updating document: {e}", exc_info=True)
            return ServiceResult.error_result(f"Failed to update document: {str(e)}")

    async def get_document_status(
        self,
        doc_id: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get document processing status.
        
        Args:
            doc_id: Document ID
            
        Returns:
            ServiceResult with document status
        """
        try:
            # Check permissions
            auth_result = await self.pre_call_authorization(
                "get_document_status",
                self._create_auth_context("read", resource_id=doc_id, workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error_result("Insufficient permissions to get document status")
            
            # Get document from database using repository
            knowledge_item = await self.knowledge_item_repo.get_by_id(doc_id)
            
            if not await self._item_accessible(knowledge_item):
                return self._error_result_with_status("Document not found", ServiceResultStatus.NOT_FOUND)
            
            # Get chunk count using repository
            chunks = await self.chunk_repo.get_by_knowledge_item_id(doc_id)
            
            status_data = {
                "doc_id": doc_id,
                "title": knowledge_item.title,
                "status": knowledge_item.status.value if hasattr(knowledge_item.status, 'value') else knowledge_item.status,
                "chunks_count": len(chunks),
                "created_at": knowledge_item.created_at.isoformat(),
                "updated_at": knowledge_item.updated_at.isoformat(),
                "tags": knowledge_item.tags,
                "attributes": knowledge_item.attributes
            }
            
            return ServiceResult.success_result(
                message="Document status retrieved successfully",
                data=status_data
            )
            
        except Exception as e:
            logger.error(f"Error getting document status: {e}")
            return ServiceResult.error_result("Failed to get document status")
    
    async def get_document_file(
        self,
        doc_id: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get document file path and metadata for serving.
        
        Args:
            doc_id: Document ID
            
        Returns:
            ServiceResult with file path and metadata
        """
        try:
            # Skip permission check since ENFORCE_AUTHORIZATION is False
            # auth_result = await self.pre_call_authorization(
            #     "get_document_file",
            #     self._create_auth_context("read", resource_id=doc_id, workspace_id=self.workspace_id)
            # )
            # if not auth_result.success:
            #     return ServiceResult.error_result("Insufficient permissions to access document file")
            
            # Get document from database using repository
            logger.info(f"Fetching document {doc_id} from repository, user workspace: {self.workspace_id}")
            knowledge_item = await self.knowledge_item_repo.get_by_id(doc_id)
            
            logger.info(f"get_document_file: doc_id={doc_id}, found={knowledge_item is not None}")
            if knowledge_item:
                logger.info(f"Document workspace: {knowledge_item.workspace_id}, User workspace: {self.workspace_id}")
                logger.info(f"Item accessible: {await self._item_accessible(knowledge_item)}")
            
            if not knowledge_item:
                logger.error(f"Document not found in get_document_file: {doc_id}")
                return self._error_result_with_status("Document not found", ServiceResultStatus.NOT_FOUND)
            
            if not await self._item_accessible(knowledge_item):
                logger.error(
                    f"Access denied in get_document_file: doc workspace {knowledge_item.workspace_id}, "
                    f"context workspace {self.workspace_id}"
                )
                return self._error_result_with_status("Document not accessible", ServiceResultStatus.FORBIDDEN)
            
            # Get file path from source_uri
            source_uri = knowledge_item.source_uri
            if not source_uri:
                return self._error_result_with_status("Document has no associated file", ServiceResultStatus.NOT_FOUND)
            
            # Handle different storage types
            import os
            import tempfile
            from pathlib import Path
            
            file_path = None
            temp_file = None
            
            if source_uri.startswith("s3://"):
                # Handle S3 storage - download file to temporary location
                logger.info(f"Downloading S3 file: {source_uri}")
                
                try:
                    # Get S3 storage instance
                    storage = await self._get_s3_storage_instance()
                    if not storage:
                        return self._error_result_with_status("S3 storage not available", ServiceResultStatus.INTERNAL_ERROR)
                    
                    # Extract S3 key from URI (s3://bucket/key)
                    s3_key = source_uri.replace("s3://", "").split("/", 1)[1] if "/" in source_uri.replace("s3://", "") else ""
                    
                    # Download file from S3
                    storage_result = await storage.retrieve_file(
                        file_path=s3_key,
                        workspace_id=knowledge_item.workspace_id,
                    )
                    
                    if not storage_result.success:
                        logger.error(f"Failed to download S3 file: {storage_result.error}")
                        return self._error_result_with_status(f"Failed to retrieve file from S3: {storage_result.error}", ServiceResultStatus.NOT_FOUND)
                    
                    # Get file content from storage result
                    file_content = storage_result.metadata.get("file_content")
                    if not file_content:
                        return self._error_result_with_status("File content not available", ServiceResultStatus.NOT_FOUND)
                    
                    # Create temporary file
                    original_filename = knowledge_item.attributes.get("filename") if knowledge_item.attributes else knowledge_item.title
                    temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=f"_{original_filename}")
                    temp_file.write(file_content)
                    temp_file.close()
                    
                    file_path = temp_file.name
                    logger.info(f"S3 file downloaded to temporary location: {file_path}")
                    
                except Exception as e:
                    logger.error(f"Error downloading S3 file: {e}")
                    return self._error_result_with_status(f"Failed to download file from S3: {str(e)}", ServiceResultStatus.INTERNAL_ERROR)
                    
            elif source_uri.startswith("/storage/"):
                # Handle legacy local storage
                file_path = os.path.join("./public", source_uri.lstrip("/"))
            else:
                # Direct file path
                file_path = source_uri
            
            # Verify file exists (for local files)
            if not source_uri.startswith("s3://") and not os.path.exists(file_path):
                logger.error(f"File not found at path: {file_path}")
                return self._error_result_with_status("Document file not found on disk", ServiceResultStatus.NOT_FOUND)
            
            # Determine file type from attributes or filename
            file_type = ""
            filename = knowledge_item.title
            
            if knowledge_item.attributes:
                # Check for content_type in attributes
                content_type = knowledge_item.attributes.get("content_type", "")
                if "pdf" in content_type:
                    file_type = "pdf"
                elif "word" in content_type or "docx" in content_type:
                    file_type = "docx"
                elif "text" in content_type:
                    file_type = "txt"
                
                # Get original filename if available
                filename = knowledge_item.attributes.get("filename", filename)
            
            # If file type not determined from attributes, check file extension
            if not file_type and source_uri:
                ext = source_uri.split(".")[-1].lower()
                file_type = ext
            
            file_data = {
                "file_path": file_path,
                "file_type": file_type,
                "filename": filename,
                "title": knowledge_item.title,
                "source_uri": source_uri,
                "is_temp_file": temp_file is not None,  # Flag to indicate if cleanup is needed
                "storage_type": "s3" if source_uri.startswith("s3://") else "local"
            }
            
            return ServiceResult.success_result(
                message="Document file information retrieved successfully",
                data=file_data
            )
            
        except Exception as e:
            logger.error(f"Error getting document file: {e}")
            return ServiceResult.error_result("Failed to get document file")
    
    async def hybrid_search(
        self,
        query: str,
        limit: int = 10,
        filters: Optional[Dict[str, Any]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Perform hybrid search combining BM25 and vector similarity.
        
        Args:
            query: Search query
            limit: Maximum results to return
            filters: Additional filters
            
        Returns:
            ServiceResult with search results
        """
        try:
            # Check permissions
            auth_result = await self.pre_call_authorization(
                "search_content",
                self._create_auth_context("read", workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error_result("Insufficient permissions to search")
            
            from core_platform.services.iq_framework.components import (
                EmbedderFactory
            )
            from sqlalchemy import select, text
            import numpy as np
            
            # Step 1: Generate embedding for query
            embedder = EmbedderFactory.create_embedder("openai", {
                "model": "text-embedding-3-small",
                "dimensions": 1536
            })
            
            if not embedder:
                embedder = EmbedderFactory.create_embedder("local", {
                    "model": "sentence-transformers/all-MiniLM-L6-v2"
                })
            
            if not embedder:
                return ServiceResult.error_result("No embedder available for search")
            
            # Generate query embedding
            embed_result = await embedder.embed_text(query, {
                "type": "query"
            })
            
            if not embed_result.success or not embed_result.embeddings:
                return ServiceResult.error_result("Failed to generate query embedding")
            
            query_embedding = embed_result.embeddings[0]
            
            # Step 2: Vector similarity search using pgvector
            from core_platform.entities.knowledge import Chunk, KnowledgeItem
            
            # Perform cosine similarity search with pgvector
            vector_stmt = select(
                Chunk,
                text("1 - (embedding <=> :query_vec) as similarity")
            ).join(
                KnowledgeItem, Chunk.knowledge_item_id == KnowledgeItem.id
            ).where(
                knowledge_item_workspace_or_account_scope(
                    self.workspace_id,
                    self.account_id if self.workspace_id is None else None,
                )
            ).order_by(
                text("similarity DESC")
            ).limit(limit * 2)  # Get more results to merge with BM25
            
            # Convert embedding to pgvector format
            query_vec_str = '[' + ','.join(map(str, query_embedding)) + ']'
            
            vector_results = await self.session.execute(
                vector_stmt,
                {"query_vec": query_vec_str}
            )
            vector_chunks = vector_results.all()
            
            # Step 3: BM25 text search (skipped for now)
            bm25_results = []
            
            # Step 4: Merge and re-rank results
            # Create a unified scoring system
            results_map = {}
            
            # Add vector search results with scores
            for chunk, similarity in vector_chunks:
                chunk_id = str(chunk.id)
                results_map[chunk_id] = {
                    "chunk": chunk,
                    "vector_score": float(similarity),
                    "bm25_score": 0.0,
                    "content": chunk.content,
                    "doc_id": str(chunk.knowledge_item_id),
                    "metadata": chunk.metadata_
                }
            
            # Add BM25 scores
            for bm25_result in bm25_results:
                chunk_id = bm25_result.get("chunk_id")
                if chunk_id in results_map:
                    results_map[chunk_id]["bm25_score"] = bm25_result.get("score", 0.0)
                else:
                    # Fetch chunk if not in vector results
                    chunk = await self.chunk_repo.get_by_id(UUID(chunk_id))
                    if chunk:
                        results_map[chunk_id] = {
                            "chunk": chunk,
                            "vector_score": 0.0,
                            "bm25_score": bm25_result.get("score", 0.0),
                            "content": chunk.content,
                            "doc_id": str(chunk.knowledge_item_id),
                            "metadata": chunk.metadata_
                        }
            
            # Combine scores (weighted average)
            vector_weight = 0.6
            bm25_weight = 0.4
            
            for result in results_map.values():
                # Normalize scores to 0-1 range
                result["combined_score"] = (
                    vector_weight * result["vector_score"] +
                    bm25_weight * min(result["bm25_score"] / 10, 1.0)  # Normalize BM25
                )
            
            # Sort by combined score
            sorted_results = sorted(
                results_map.values(),
                key=lambda x: x["combined_score"],
                reverse=True
            )[:limit]
            
            # Format results
            search_results = []
            unique_docs = set()
            
            for result in sorted_results:
                doc_id = result["doc_id"]
                if doc_id not in unique_docs:
                    unique_docs.add(doc_id)
                    
                    # Get document info
                    knowledge_item = await self.knowledge_item_repo.get_by_id(UUID(doc_id))
                    
                    # Extract page information from chunk
                    chunk_obj = result.get("chunk")
                    page_info = None
                    section_info = None
                    if chunk_obj:
                        page_info = chunk_obj.page
                        section_info = chunk_obj.section
                    
                    search_results.append({
                        "doc_id": doc_id,
                        "title": knowledge_item.title if knowledge_item else "Unknown",
                        "content": result["content"][:500],  # Truncate for preview
                        "score": result["combined_score"],
                        "vector_score": result["vector_score"],
                        "bm25_score": result["bm25_score"],
                        "page": page_info,
                        "section": section_info,
                        "metadata": result["metadata"],
                        "has_page_info": page_info is not None
                    })
            
            return ServiceResult.success_result(
                message="Search completed successfully",
                data={
                    "query": query,
                    "results": search_results,
                    "total": len(search_results)
                }
            )
            
        except Exception as e:
            logger.error(f"Hybrid search failed: {e}")
            return ServiceResult.error_result(f"Search failed: {str(e)}")
    
    async def list_documents(
        self,
        page: int = 1,
        limit: int = 20,
        status_filter: Optional[str] = None,
        tags_filter: Optional[List[str]] = None,
        topics_filter: Optional[List[str]] = None,
        search_query: Optional[str] = None,
        department_ids_filter: Optional[List[UUID]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        List documents with filtering and pagination.

        Args:
            page: Page number
            limit: Results per page
            status_filter: Filter by status
            tags_filter: Filter by tags
            topics_filter: Filter by topics
            search_query: Optional search query for title, summary, and tags
            department_ids_filter: Filter by department IDs

        Returns:
            ServiceResult with document list
        """
        try:
            # Use repository to list documents with filters
            from core_platform.entities.enums import KnowledgeItemStatus
            
            # Convert status filter to enum if provided
            status_enum = None
            if status_filter:
                try:
                    status_enum = KnowledgeItemStatus(status_filter)
                except ValueError:
                    return ServiceResult.error_result(f"Invalid status filter: {status_filter}")
            
            # Get documents from repository with topics filtering
            # Calculate offset from page
            offset = (page - 1) * limit
            items = await self.knowledge_item_repo.get_by_workspace(
                workspace_id=self.workspace_id,
                account_id=self.account_id if self.workspace_id is None else None,
                offset=offset,
                limit=limit,
                status_filter=status_enum,
                tags_filter=tags_filter,
                topics_filter=topics_filter,
                search_query=search_query,
                department_ids_filter=department_ids_filter
            )

            # Get total count for pagination with all filters
            total_count = await self.knowledge_item_repo.count_by_workspace(
                workspace_id=self.workspace_id,
                account_id=self.account_id if self.workspace_id is None else None,
                status_filter=status_enum,
                tags_filter=tags_filter,
                topics_filter=topics_filter,
                search_query=search_query,
                department_ids_filter=department_ids_filter
            )

            # Format results - include all required fields for DocumentResponse
            documents = []
            for item in items:
                # Handle status as either string or enum
                status = item.status.value if hasattr(item.status, 'value') else item.status
                doc_type = item.type.value if hasattr(item.type, "value") else item.type
                doc_source = item.source.value if hasattr(item.source, "value") else item.source
                documents.append({
                    "id": item.id,  # Changed from doc_id to id
                    "workspace_id": item.workspace_id,
                    "department_id": item.department_id,
                    "department_name": item.department.name if item.department else None,
                    "type": doc_type,
                    "status": status,
                    "title": item.title,
                    "summary": item.summary or "",
                    "source": doc_source,
                    "source_uri": item.source_uri,
                    "file_hash": item.file_hash,
                    "owner_id": item.owner_id,
                    "visibility": item.visibility,
                    "version": item.version,
                    "revision_no": item.revision_no,
                    "effective_date": item.effective_date.isoformat() if item.effective_date else None,
                    "tags": item.tags or [],
                    "attributes": item.attributes or {},
                    "published_at": item.published_at.isoformat() if item.published_at else None,
                    "created_at": item.created_at.isoformat(),
                    "updated_at": item.updated_at.isoformat()
                })
            
            # Calculate total pages
            total_pages = (total_count + limit - 1) // limit
            has_next = page < total_pages

            list_data = {
                "documents": documents,
                "total_count": total_count,
                "page": page,
                "page_size": limit,  # Use page_size instead of limit
                "total_pages": total_pages,
                "has_next": has_next
            }
            
            return ServiceResult.success_result(
                message="Documents retrieved successfully",
                data=list_data
            )
            
        except Exception as e:
            logger.error(f"Error listing documents: {e}", exc_info=True)
            return ServiceResult.error_result(f"Failed to list documents: {str(e)}")
    
    async def delete_document(
        self,
        doc_id: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Delete document (soft delete).
        
        Args:
            doc_id: Document ID to delete
            
        Returns:
            ServiceResult with deletion results
        """
        try:
            # Check permissions
            auth_result = await self.pre_call_authorization(
                "delete_document",
                self._create_auth_context("delete", resource_id=doc_id, workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error_result("Insufficient permissions to delete document")
            
            # Get document from database using repository
            knowledge_item = await self.knowledge_item_repo.get_by_id(doc_id)
            
            if not await self._item_accessible(knowledge_item):
                return self._error_result_with_status("Document not found", ServiceResultStatus.NOT_FOUND)
            
            # Soft delete using repository
            await self.knowledge_item_repo.delete_by_id(doc_id, soft=True)
            
            deletion_data = {
                "doc_id": doc_id,
                "deleted_at": knowledge_item.deleted_at.isoformat(),
                "message": "Document deleted successfully"
            }
            
            return ServiceResult.success_result(
                message="Document deleted successfully",
                data=deletion_data
            )
            
        except Exception as e:
            logger.error(f"Error deleting document: {e}")
            return ServiceResult.error_result("Failed to delete document")
    
    async def delete_all_documents(
        self
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Delete all documents in the workspace (soft delete) and remove from vector database.
        
        Returns:
            ServiceResult with deletion results
        """
        try:
            # Check permissions
            auth_result = await self.pre_call_authorization(
                "delete_all_documents",
                self._create_auth_context("delete", workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error_result("Insufficient permissions to delete all documents")
            
            documents = await self.knowledge_item_repo.get_by_workspace(
                workspace_id=self.workspace_id,
                account_id=self.account_id if self.workspace_id is None else None,
                limit=10000,
            )
            
            if not documents:
                return ServiceResult.success_result(
                    message="No documents found to delete",
                    data={"deleted_count": 0, "vector_deleted": True}
                )
            
            # Collect all chunk IDs for vector deletion
            all_chunk_ids = []
            doc_ids = []
            
            for doc in documents:
                doc_ids.append(doc.id)
                chunks = await self.chunk_repo.get_by_knowledge_item_id(doc.id)
                all_chunk_ids.extend([chunk.id for chunk in chunks])
            
            # Delete from vector database (Pinecone) if chunks exist
            vector_deleted = True
            if all_chunk_ids:
                try:
                    from core_platform.services.vector.pinecone_service import PineconeVectorService
                    
                    pinecone_service = PineconeVectorService()
                    
                    for doc in documents:
                        scope = self._pinecone_scope_for_item(doc)
                        ok = await pinecone_service.delete_by_knowledge_item(
                            workspace_id=scope,
                            knowledge_item_id=str(doc.id),
                        )
                        if not ok:
                            vector_deleted = False
                            logger.warning(
                                "Failed to delete Pinecone vectors for document %s (namespace %s)",
                                doc.id,
                                scope,
                            )
                        else:
                            logger.info(
                                "Deleted Pinecone vectors for document %s in namespace %s",
                                doc.id,
                                scope,
                            )
                    
                    # Also try through indexer as backup
                    try:
                        from core_platform.services.iq_framework.components import IndexerFactory
                        
                        indexer_workspace = pinecone_namespace_for_knowledge(
                            self.workspace_id, self.account_id
                        )
                        indexer = IndexerFactory.create_indexer("hybrid", {
                            "db_session": self.session,
                            "workspace_id": indexer_workspace
                        })
                        
                        if indexer:
                            index_result = await indexer.delete_chunks(all_chunk_ids)
                            if index_result.success:
                                logger.info(f"Successfully deleted vectors via indexer for all documents")
                            else:
                                logger.warning(f"Indexer deletion failed: {index_result.error}")
                    except Exception as indexer_e:
                        logger.warning(f"Indexer deletion failed: {indexer_e}")
                        
                except Exception as e:
                    logger.error(f"Error deleting vectors for all documents: {e}")
                    vector_deleted = False
            
            # Hard delete all chunks from PostgreSQL first
            chunks_deleted = 0
            for chunk_id in all_chunk_ids:
                chunk_delete_success = await self.chunk_repo.delete_by_id(chunk_id, soft=False)
                if chunk_delete_success:
                    chunks_deleted += 1
            
            # Hard delete all documents from PostgreSQL
            deleted_count = 0
            for doc_id in doc_ids:
                delete_success = await self.knowledge_item_repo.delete_by_id(doc_id, soft=False)
                if delete_success:
                    deleted_count += 1
            
            deletion_data = {
                "deleted_count": deleted_count,
                "chunks_deleted": chunks_deleted,
                "vector_deleted": vector_deleted,
                "message": f"Successfully deleted {deleted_count} documents. {chunks_deleted}/{len(all_chunk_ids)} chunks deleted from database, vectors {'deleted' if vector_deleted else 'deletion failed'}"
            }
            
            return ServiceResult.success_result(
                message=f"Successfully deleted {deleted_count} documents",
                data=deletion_data
            )
            
        except Exception as e:
            logger.error(f"Error deleting all documents: {e}")
            return ServiceResult.error_result("Failed to delete all documents")
    
    async def submit_review(
        self,
        doc_id: UUID,
        decision: str,
        scores: Optional[Dict[str, float]] = None,
        comments: Optional[str] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Submit a review for a document.
        
        Args:
            doc_id: Document ID to review
            decision: Review decision (approve, reject, needs_revision)
            scores: Optional scoring criteria
            comments: Optional review comments
            
        Returns:
            ServiceResult with review submission results
        """
        try:
            # Check permissions
            auth_result = await self.pre_call_authorization(
                "submit_review",
                self._create_auth_context("review", resource_id=doc_id, workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error_result("Insufficient permissions to submit review")
            
            # Get document from database using repository
            knowledge_item = await self.knowledge_item_repo.get_by_id(doc_id)
            
            if not await self._item_accessible(knowledge_item):
                return self._error_result_with_status("Document not found", ServiceResultStatus.NOT_FOUND)
            
            # Create review record using repository
            from core_platform.entities.enums import ReviewStatus
            
            review_data = {
                "knowledge_item_id": doc_id,
                "reviewer_id": self.current_user_id,
                "decision": decision,
                "scores": scores or {},
                "comments": comments,
                "status": ReviewStatus.SUBMITTED
            }
            
            review = await self.review_repo.create_from_dict(review_data)
            
            # Update document status based on decision
            if decision == "approve":
                from core_platform.entities.enums import KnowledgeItemStatus
                await self.knowledge_item_repo.update_by_id(doc_id, status=KnowledgeItemStatus.APPROVED)
            
            review_data = {
                "review_id": review.id,
                "doc_id": doc_id,
                "reviewer_id": self.current_user_id,
                "decision": decision,
                "scores": scores or {},
                "comments": comments,
                "status": "submitted",
                "created_at": review.created_at.isoformat()
            }
            
            return ServiceResult.success_result(
                message="Review submitted successfully",
                data=review_data
            )
            
        except Exception as e:
            logger.error(f"Error submitting review: {e}")
            return ServiceResult.error_result("Failed to submit review")
    
    async def get_document_faqs(self, doc_id: UUID) -> ServiceResult[Dict[str, Any]]:
        """
        Get FAQs for a document.
        
        Args:
            doc_id: Document ID to get FAQs for
            
        Returns:
            ServiceResult with document FAQs
        """
        try:
            # Check permissions
            auth_result = await self.pre_call_authorization(
                "get_faqs",
                self._create_auth_context("faq.read", resource_id=doc_id, workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error_result("Insufficient permissions to view FAQs")
            
            # Get document from database
            knowledge_item = await self.knowledge_item_repo.get_by_id(doc_id)
            
            if not await self._item_accessible(knowledge_item):
                return self._error_result_with_status("Document not found", ServiceResultStatus.NOT_FOUND)
            
            # Get FAQs (default to empty list if None)
            faqs = knowledge_item.faqs or []
            
            logger.info(f"Retrieved {len(faqs)} FAQs for document {doc_id}")
            
            return ServiceResult.success_result(
                "FAQs retrieved successfully",
                data={
                    "doc_id": doc_id,
                    "faqs": faqs,
                    "message": f"Found {len(faqs)} FAQs"
                }
            )
            
        except Exception as e:
            logger.error(f"Error getting document FAQs: {e}")
            return ServiceResult.error_result("Failed to get document FAQs")
    
    async def update_document_faqs(
        self,
        doc_id: UUID,
        faqs: List[str]
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Update FAQs for a document.
        
        Args:
            doc_id: Document ID to update FAQs for
            faqs: New list of FAQs
            
        Returns:
            ServiceResult with updated FAQs
        """
        try:
            # Check permissions
            auth_result = await self.pre_call_authorization(
                "update_faqs",
                self._create_auth_context("faq.update", resource_id=doc_id, workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error_result("Insufficient permissions to update FAQs")
            
            # Get document from database
            knowledge_item = await self.knowledge_item_repo.get_by_id(doc_id)
            
            if not await self._item_accessible(knowledge_item):
                return self._error_result_with_status("Document not found", ServiceResultStatus.NOT_FOUND)
            
            # Update FAQs
            knowledge_item.faqs = faqs
            await self.session.commit()
            
            logger.info(f"Updated FAQs for document {doc_id}: {len(faqs)} FAQs")
            
            return ServiceResult.success_result(
                "FAQs updated successfully",
                data={
                    "doc_id": doc_id,
                    "faqs": faqs,
                    "message": f"Updated {len(faqs)} FAQs"
                }
            )
            
        except Exception as e:
            logger.error(f"Error updating FAQs: {e}")
            return ServiceResult.error_result("Failed to update FAQs")
    
    async def delete_document_faq(
        self,
        doc_id: UUID,
        faq_index: int
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Delete a specific FAQ from a document.
        
        Args:
            doc_id: Document ID to delete FAQ from
            faq_index: Index of the FAQ to delete
            
        Returns:
            ServiceResult with remaining FAQs
        """
        try:
            # Check permissions
            auth_result = await self.pre_call_authorization(
                "delete_faq",
                self._create_auth_context("faq.delete", resource_id=doc_id, workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error_result("Insufficient permissions to delete FAQ")
            
            # Get document from database
            knowledge_item = await self.knowledge_item_repo.get_by_id(doc_id)
            
            if not await self._item_accessible(knowledge_item):
                return self._error_result_with_status("Document not found", ServiceResultStatus.NOT_FOUND)
            
            # Check if FAQs exist
            if not knowledge_item.faqs:
                return ServiceResult.error_result("No FAQs found for this document")
            
            # Validate index
            if faq_index < 0 or faq_index >= len(knowledge_item.faqs):
                return ServiceResult.error_result(f"Invalid FAQ index: {faq_index}. Valid range: 0-{len(knowledge_item.faqs)-1}")
            
            # Remove FAQ at index
            remaining_faqs = knowledge_item.faqs.copy()
            deleted_faq = remaining_faqs.pop(faq_index)
            
            knowledge_item.faqs = remaining_faqs
            await self.session.commit()
            
            logger.info(f"Deleted FAQ at index {faq_index} for document {doc_id}: '{deleted_faq}'")
            
            return ServiceResult.success_result(
                "FAQ deleted successfully",
                data={
                    "doc_id": doc_id,
                    "remaining_faqs": remaining_faqs,
                    "message": f"Deleted FAQ at index {faq_index}. {len(remaining_faqs)} FAQs remaining."
                }
            )
            
        except Exception as e:
            logger.error(f"Error deleting FAQ: {e}")
            return ServiceResult.error_result("Failed to delete FAQ")
    
    async def generate_document_faqs(
        self,
        doc_id: UUID,
        num_faqs: int = 5
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Generate FAQs for a document using LLM.
        
        Args:
            doc_id: Document ID to generate FAQs for
            num_faqs: Number of FAQs to generate (1-20)
            
        Returns:
            ServiceResult with generated FAQs
        """
        try:
            # Check permissions
            auth_result = await self.pre_call_authorization(
                "generate_faqs",
                self._create_auth_context("faq.generate", resource_id=doc_id, workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error_result("Insufficient permissions to generate FAQs")
            
            # Get document from database
            knowledge_item = await self.knowledge_item_repo.get_by_id(doc_id)
            
            if not await self._item_accessible(knowledge_item):
                return self._error_result_with_status("Document not found", ServiceResultStatus.NOT_FOUND)
            
            # Check if document is processed (has chunks)
            if knowledge_item.status not in ["finished", "published"]:
                return ServiceResult.error_result("Document must be fully processed before generating FAQs")
            
            # Get document chunks for context
            chunks = await self.chunk_repo.get_by_knowledge_item_id(doc_id)
            if not chunks:
                return ServiceResult.error_result("No content found for FAQ generation")
            
            # Prepare document context (use first 10 chunks, limit to 7000 chars)
            document_text = "\n\n".join([chunk.text for chunk in chunks[:10]])
            if len(document_text) > 7000:
                document_text = document_text[:7000] + "..."
            
            # Create FAQ generation prompt
            prompt = f"""Based on the following document content, generate {num_faqs} relevant and useful frequently asked questions (FAQs).

Document Content:
{document_text}

Please generate FAQs that:
1. Are commonly asked by users of this type of document
2. Cover the most important concepts and procedures
3. Are clear and specific
4. Can be answered using the document content
5. Do not include any numbering, indices, or bullet points — only the plain text of each FAQ. (This is Must). Just separate by '\n'
for example:
---
What is the purpose of the SOP No: P&E/AGL/SOP/222 in Airside maintenance and engineering works?,
Who is the owner of the SOP for Human factors in Airside maintenance and engineering works?,
What are the roles and responsibilities of the Specialist/Sr Specialist in the recruitment process as per the SOP?,
How is the performance of an individual monitored according to the SOP?,
What measures are taken to manage fatigue and stress in the workplace as per the SOP?
---

Format each FAQ as a complete question. Return only the questions, one per line, without numbering or additional formatting."""

            # Use AskIQ service to generate FAQs (same pattern as ask_question)
            # Create IQ context
            iq_context = IQContext(
                user_id=self.current_user_id,
                workspace_id=self.workspace_id,
                account_id=self.account_id,
                request_id=self.request_id,
                session=self.session
            )
            
            # Create ask input for FAQ generation
            from core_platform.services.iq_framework.base.iq_service_protocols import AskInput
            ask_input = AskInput(
                query=prompt,  # Use the FAQ generation prompt as the query
                context=None,
                max_results=1  # We only need one response
            )
            
            # Get AskIQ service (same as ask_question method)
            ask_service = self.get_service("AskIQ")
            if not ask_service:
                return ServiceResult.error_result("AskIQ service not available for FAQ generation")
            
            start_time = datetime.now()
            
            # Execute FAQ generation using AskIQ
            result = await ask_service._execute_with_monitoring(ask_input, iq_context)
            
            generation_time = (datetime.now() - start_time).total_seconds() * 1000
            
            if not result.success:
                return ServiceResult.error_result(f"Failed to generate FAQs: {result.message}")
            
            # Extract FAQ content from AskIQ response
            faq_output = result.data
            generated_text = faq_output.answer.strip()
            faqs = [faq.strip() for faq in generated_text.split('\n') if faq.strip()]
            
            # Limit to requested number
            faqs = faqs[:num_faqs]
            
            # Update document with generated FAQs
            knowledge_item.faqs = faqs
            await self.session.commit()
            
            logger.info(f"Generated {len(faqs)} FAQs for document {doc_id}")
            
            return ServiceResult.success_result(
                "FAQs generated successfully",
                data={
                    "doc_id": doc_id,
                    "faqs": faqs,
                    "generation_time_ms": generation_time,
                    "message": f"Generated {len(faqs)} FAQs"
                }
            )
            
        except Exception as e:
            logger.error(f"Error generating FAQs: {e}")
            return ServiceResult.error_result("Failed to generate FAQs")

    # Tags CRUD Methods
    async def get_document_tags(self, doc_id: UUID) -> ServiceResult[Dict[str, Any]]:
        """Get all tags for a document."""
        try:
            auth_result = await self.pre_call_authorization(
                "get_tags",
                self._create_auth_context("tag.read", resource_id=doc_id, workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error_result("Insufficient permissions to view tags")
            
            knowledge_item = await self.knowledge_item_repo.get_by_id(doc_id)
            
            if not await self._item_accessible(knowledge_item):
                return self._error_result_with_status("Document not found", ServiceResultStatus.NOT_FOUND)
            
            tags = knowledge_item.tags or []
            
            logger.info(f"Retrieved {len(tags)} tags for document {doc_id}")
            
            return ServiceResult.success_result(
                "Tags retrieved successfully",
                data={
                    "doc_id": doc_id,
                    "tags": tags,
                    "message": f"Found {len(tags)} tags"
                }
            )
            
        except Exception as e:
            logger.error(f"Error getting document tags: {e}")
            return ServiceResult.error_result("Failed to get document tags")

    async def add_document_tag(self, doc_id: UUID, tag: str) -> ServiceResult[Dict[str, Any]]:
        """Add a tag to a document."""
        try:
            auth_result = await self.pre_call_authorization(
                "add_tag",
                self._create_auth_context("tag.create", resource_id=doc_id, workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error_result("Insufficient permissions to add tags")
            
            knowledge_item = await self.knowledge_item_repo.get_by_id(doc_id)
            
            if not await self._item_accessible(knowledge_item):
                return self._error_result_with_status("Document not found", ServiceResultStatus.NOT_FOUND)
            
            # Check for case-insensitive duplicates
            existing_tags = knowledge_item.tags or []
            if any(existing_tag.lower() == tag.lower() for existing_tag in existing_tags):
                return ServiceResult.error_result(f"Tag '{tag}' already exists (case-insensitive)")
            
            # Add tag using the entity method
            knowledge_item.add_tag(tag)
            await self.session.commit()
            
            tags = knowledge_item.tags or []
            
            logger.info(f"Added tag '{tag}' to document {doc_id}")
            
            return ServiceResult.success_result(
                "Tag added successfully",
                data={
                    "doc_id": doc_id,
                    "tag": tag,
                    "tags": tags,
                    "message": f"Added tag '{tag}'. Total tags: {len(tags)}"
                }
            )
            
        except Exception as e:
            logger.error(f"Error adding tag: {e}")
            return ServiceResult.error_result("Failed to add tag")

    async def remove_document_tag(self, doc_id: UUID, tag_index: int) -> ServiceResult[Dict[str, Any]]:
        """Remove a tag from a document by index."""
        try:
            auth_result = await self.pre_call_authorization(
                "remove_tag",
                self._create_auth_context("tag.delete", resource_id=doc_id, workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error_result("Insufficient permissions to remove tags")
            
            knowledge_item = await self.knowledge_item_repo.get_by_id(doc_id)
            
            if not await self._item_accessible(knowledge_item):
                return self._error_result_with_status("Document not found", ServiceResultStatus.NOT_FOUND)
            
            if not knowledge_item.tags:
                return ServiceResult.error_result("No tags found for this document")
            
            if tag_index < 0 or tag_index >= len(knowledge_item.tags):
                return ServiceResult.error_result(f"Invalid tag index: {tag_index}. Valid range: 0-{len(knowledge_item.tags)-1}")
            
            # Remove tag by index
            remaining_tags = knowledge_item.tags.copy()
            removed_tag = remaining_tags.pop(tag_index)
            
            knowledge_item.tags = remaining_tags
            await self.session.commit()
            
            logger.info(f"Removed tag at index {tag_index} for document {doc_id}: '{removed_tag}'")
            
            return ServiceResult.success_result(
                "Tag removed successfully",
                data={
                    "doc_id": doc_id,
                    "tag": removed_tag,
                    "remaining_tags": remaining_tags,
                    "message": f"Removed tag at index {tag_index}. {len(remaining_tags)} tags remaining."
                }
            )
            
        except Exception as e:
            logger.error(f"Error removing tag: {e}")
            return ServiceResult.error_result("Failed to remove tag")

    async def update_document_tags(self, doc_id: UUID, tags: List[str]) -> ServiceResult[Dict[str, Any]]:
        """Update all tags for a document."""
        try:
            auth_result = await self.pre_call_authorization(
                "update_tags",
                self._create_auth_context("tag.update", resource_id=doc_id, workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error_result("Insufficient permissions to update tags")
            
            knowledge_item = await self.knowledge_item_repo.get_by_id(doc_id)
            
            if not await self._item_accessible(knowledge_item):
                return self._error_result_with_status("Document not found", ServiceResultStatus.NOT_FOUND)
            
            # Remove duplicates while preserving order (case-insensitive)
            seen = set()
            unique_tags = []
            duplicates_removed = 0
            
            for tag in tags:
                tag_lower = tag.lower()
                if tag_lower not in seen:
                    seen.add(tag_lower)
                    unique_tags.append(tag)
                else:
                    duplicates_removed += 1
            
            # Update all tags with deduplicated list
            knowledge_item.tags = unique_tags
            await self.session.commit()
            
            logger.info(f"Updated tags for document {doc_id}: {len(unique_tags)} unique tags (removed {duplicates_removed} duplicates)")
            
            return ServiceResult.success_result(
                "Tags updated successfully",
                data={
                    "doc_id": doc_id,
                    "tags": unique_tags,
                    "message": f"Updated {len(unique_tags)} unique tags" + (f" (removed {duplicates_removed} duplicates)" if duplicates_removed > 0 else "")
                }
            )
            
        except Exception as e:
            logger.error(f"Error updating tags: {e}")
            return ServiceResult.error_result("Failed to update tags")

    # Topics CRUD Methods
    async def get_document_topics(self, doc_id: UUID) -> ServiceResult[Dict[str, Any]]:
        """Get all topics for a document."""
        try:
            auth_result = await self.pre_call_authorization(
                "get_topics",
                self._create_auth_context("topic.read", resource_id=doc_id, workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error_result("Insufficient permissions to view topics")
            
            knowledge_item = await self.knowledge_item_repo.get_by_id(doc_id)
            
            if not await self._item_accessible(knowledge_item):
                return self._error_result_with_status("Document not found", ServiceResultStatus.NOT_FOUND)
            
            topics = knowledge_item.topics or []
            
            logger.info(f"Retrieved {len(topics)} topics for document {doc_id}")
            
            return ServiceResult.success_result(
                "Topics retrieved successfully",
                data={
                    "doc_id": doc_id,
                    "topics": topics,
                    "message": f"Found {len(topics)} topics"
                }
            )
            
        except Exception as e:
            logger.error(f"Error getting document topics: {e}")
            return ServiceResult.error_result("Failed to get document topics")

    async def add_document_topic(self, doc_id: UUID, topic: str) -> ServiceResult[Dict[str, Any]]:
        """Add a topic to a document."""
        try:
            auth_result = await self.pre_call_authorization(
                "add_topic",
                self._create_auth_context("topic.create", resource_id=doc_id, workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error_result("Insufficient permissions to add topics")
            
            knowledge_item = await self.knowledge_item_repo.get_by_id(doc_id)
            
            if not await self._item_accessible(knowledge_item):
                return self._error_result_with_status("Document not found", ServiceResultStatus.NOT_FOUND)
            
            # Check for case-insensitive duplicates
            existing_topics = knowledge_item.topics or []
            if any(existing_topic.lower() == topic.lower() for existing_topic in existing_topics):
                return ServiceResult.error_result(f"Topic '{topic}' already exists (case-insensitive)")
            
            # Add topic using the entity method
            knowledge_item.add_topic(topic)
            await self.session.commit()
            
            topics = knowledge_item.topics or []
            
            logger.info(f"Added topic '{topic}' to document {doc_id}")
            
            return ServiceResult.success_result(
                "Topic added successfully",
                data={
                    "doc_id": doc_id,
                    "topic": topic,
                    "topics": topics,
                    "message": f"Added topic '{topic}'. Total topics: {len(topics)}"
                }
            )
            
        except Exception as e:
            logger.error(f"Error adding topic: {e}")
            return ServiceResult.error_result("Failed to add topic")

    async def remove_document_topic(self, doc_id: UUID, topic_index: int) -> ServiceResult[Dict[str, Any]]:
        """Remove a topic from a document by index."""
        try:
            auth_result = await self.pre_call_authorization(
                "remove_topic",
                self._create_auth_context("topic.delete", resource_id=doc_id, workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error_result("Insufficient permissions to remove topics")
            
            knowledge_item = await self.knowledge_item_repo.get_by_id(doc_id)
            
            if not await self._item_accessible(knowledge_item):
                return self._error_result_with_status("Document not found", ServiceResultStatus.NOT_FOUND)
            
            if not knowledge_item.topics:
                return ServiceResult.error_result("No topics found for this document")
            
            if topic_index < 0 or topic_index >= len(knowledge_item.topics):
                return ServiceResult.error_result(f"Invalid topic index: {topic_index}. Valid range: 0-{len(knowledge_item.topics)-1}")
            
            # Remove topic by index
            remaining_topics = knowledge_item.topics.copy()
            removed_topic = remaining_topics.pop(topic_index)
            
            knowledge_item.topics = remaining_topics
            await self.session.commit()
            
            logger.info(f"Removed topic at index {topic_index} for document {doc_id}: '{removed_topic}'")
            
            return ServiceResult.success_result(
                "Topic removed successfully",
                data={
                    "doc_id": doc_id,
                    "topic": removed_topic,
                    "remaining_topics": remaining_topics,
                    "message": f"Removed topic at index {topic_index}. {len(remaining_topics)} topics remaining."
                }
            )
            
        except Exception as e:
            logger.error(f"Error removing topic: {e}")
            return ServiceResult.error_result("Failed to remove topic")

    async def update_document_topics(self, doc_id: UUID, topics: List[str]) -> ServiceResult[Dict[str, Any]]:
        """Update all topics for a document."""
        try:
            auth_result = await self.pre_call_authorization(
                "update_topics",
                self._create_auth_context("topic.update", resource_id=doc_id, workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error_result("Insufficient permissions to update topics")
            
            knowledge_item = await self.knowledge_item_repo.get_by_id(doc_id)
            
            if not await self._item_accessible(knowledge_item):
                return self._error_result_with_status("Document not found", ServiceResultStatus.NOT_FOUND)
            
            # Remove duplicates while preserving order (case-insensitive)
            seen = set()
            unique_topics = []
            duplicates_removed = 0
            
            for topic in topics:
                topic_lower = topic.lower()
                if topic_lower not in seen:
                    seen.add(topic_lower)
                    unique_topics.append(topic)
                else:
                    duplicates_removed += 1
            
            # Update all topics with deduplicated list
            knowledge_item.topics = unique_topics
            await self.session.commit()
            
            logger.info(f"Updated topics for document {doc_id}: {len(unique_topics)} unique topics (removed {duplicates_removed} duplicates)")
            
            return ServiceResult.success_result(
                "Topics updated successfully",
                data={
                    "doc_id": doc_id,
                    "topics": unique_topics,
                    "message": f"Updated {len(unique_topics)} unique topics" + (f" (removed {duplicates_removed} duplicates)" if duplicates_removed > 0 else "")
                }
            )
            
        except Exception as e:
            logger.error(f"Error updating topics: {e}")
            return ServiceResult.error_result("Failed to update topics")

    # Global Tags/Topics/FAQs Methods
    async def get_all_tags(
        self, 
        filter_topics: Optional[List[str]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """Get all unique tags across user's documents with optional topic filtering."""
        try:
            auth_result = await self.pre_call_authorization(
                "get_all_tags",
                self._create_auth_context("tag.read", workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error_result("Insufficient permissions to view tags")
            
            documents = await self.knowledge_item_repo.get_by_workspace(
                workspace_id=self.workspace_id,
                account_id=self.account_id if self.workspace_id is None else None,
            )
            
            if not documents:
                return ServiceResult.success_result(
                    "No documents found",
                    data={
                        "tags": [],
                        "total_documents": 0,
                        "filtered_documents": 0,
                        "message": "No documents found for this workspace or account"
                    }
                )
            
            # Apply topic filter (filter tags by topics)
            filtered_documents = []
            for doc in documents:
                # Check topic filter
                if filter_topics:
                    doc_topics = [topic.lower() for topic in (doc.topics or [])]
                    if not any(topic.lower() in doc_topics for topic in filter_topics):
                        continue
                
                filtered_documents.append(doc)
            
            # Collect all unique tags
            all_tags = set()
            for doc in filtered_documents:
                if doc.tags:
                    all_tags.update(doc.tags)
            
            unique_tags = sorted(list(all_tags))
            
            logger.info(f"Retrieved {len(unique_tags)} unique tags from {len(filtered_documents)} documents")
            
            return ServiceResult.success_result(
                "Tags retrieved successfully",
                data={
                    "tags": unique_tags,
                    "total_documents": len(documents),
                    "filtered_documents": len(filtered_documents),
                    "message": f"Found {len(unique_tags)} unique tags from {len(filtered_documents)} documents"
                }
            )
            
        except Exception as e:
            logger.error(f"Error getting all tags: {e}")
            return ServiceResult.error_result("Failed to get all tags")

    async def get_all_topics(
        self, 
        filter_tags: Optional[List[str]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """Get all unique topics across user's documents with optional tag filtering."""
        try:
            auth_result = await self.pre_call_authorization(
                "get_all_topics",
                self._create_auth_context("topic.read", workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error_result("Insufficient permissions to view topics")
            
            documents = await self.knowledge_item_repo.get_by_workspace(
                workspace_id=self.workspace_id,
                account_id=self.account_id if self.workspace_id is None else None,
            )
            
            if not documents:
                return ServiceResult.success_result(
                    "No documents found",
                    data={
                        "topics": [],
                        "total_documents": 0,
                        "filtered_documents": 0,
                        "message": "No documents found for this workspace or account"
                    }
                )
            
            # Apply tag filter (filter topics by tags)
            filtered_documents = []
            for doc in documents:
                # Check tag filter
                if filter_tags:
                    doc_tags = [tag.lower() for tag in (doc.tags or [])]
                    if not any(tag.lower() in doc_tags for tag in filter_tags):
                        continue
                
                filtered_documents.append(doc)
            
            # Collect all unique topics with their associated document IDs
            topics_map = {}  # Map of topic -> list of document IDs
            for doc in filtered_documents:
                if doc.topics:
                    for topic in doc.topics:
                        if topic not in topics_map:
                            topics_map[topic] = []
                        topics_map[topic].append(doc.id)

            # Convert to list of objects with sorted topics
            topics_with_docs = [
                {"topic": topic, "document_ids": doc_ids}
                for topic, doc_ids in sorted(topics_map.items())
            ]

            logger.info(f"Retrieved {len(topics_with_docs)} unique topics from {len(filtered_documents)} documents")

            return ServiceResult.success_result(
                "Topics retrieved successfully",
                data={
                    "topics": topics_with_docs,
                    "total_documents": len(documents),
                    "filtered_documents": len(filtered_documents),
                    "message": f"Found {len(topics_with_docs)} unique topics from {len(filtered_documents)} documents"
                }
            )
            
        except Exception as e:
            logger.error(f"Error getting all topics: {e}")
            return ServiceResult.error_result("Failed to get all topics")

    async def get_all_faqs(
        self, 
        filter_tags: Optional[List[str]] = None, 
        filter_topics: Optional[List[str]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """Get all unique FAQs across user's documents with optional filtering."""
        try:
            auth_result = await self.pre_call_authorization(
                "get_all_faqs",
                self._create_auth_context("faq.read", workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error_result("Insufficient permissions to view FAQs")
            
            documents = await self.knowledge_item_repo.get_by_workspace(
                workspace_id=self.workspace_id,
                account_id=self.account_id if self.workspace_id is None else None,
            )
            
            if not documents:
                return ServiceResult.success_result(
                    "No documents found",
                    data={
                        "faqs": [],
                        "total_documents": 0,
                        "filtered_documents": 0,
                        "message": "No documents found for this workspace or account"
                    }
                )
            
            # Apply filters
            filtered_documents = []
            for doc in documents:
                # Check tag filter
                if filter_tags:
                    doc_tags = [tag.lower() for tag in (doc.tags or [])]
                    if not any(tag.lower() in doc_tags for tag in filter_tags):
                        continue
                
                # Check topic filter
                if filter_topics:
                    doc_topics = [topic.lower() for topic in (doc.topics or [])]
                    if not any(topic.lower() in doc_topics for topic in filter_topics):
                        continue
                
                filtered_documents.append(doc)
            
            # Collect all unique FAQs
            all_faqs = set()
            for doc in filtered_documents:
                if doc.faqs:
                    all_faqs.update(doc.faqs)
            
            unique_faqs = sorted(list(all_faqs))
            
            logger.info(f"Retrieved {len(unique_faqs)} unique FAQs from {len(filtered_documents)} documents")
            
            return ServiceResult.success_result(
                "FAQs retrieved successfully",
                data={
                    "faqs": unique_faqs,
                    "total_documents": len(documents),
                    "filtered_documents": len(filtered_documents),
                    "message": f"Found {len(unique_faqs)} unique FAQs from {len(filtered_documents)} documents"
                }
            )
            
        except Exception as e:
            logger.error(f"Error getting all FAQs: {e}")
            return ServiceResult.error_result("Failed to get all FAQs")
