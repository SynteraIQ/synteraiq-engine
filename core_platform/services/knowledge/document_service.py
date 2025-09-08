"""
Document Service for KnowledgeIQ

Handles document lifecycle management, upload, and metadata operations.
"""

from typing import Optional, List, Dict, Any
from uuid import UUID
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_authorized_service import BaseAuthorizedService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.entities.knowledge import KnowledgeItem, ContentBlob
from core_platform.entities.enums import KnowledgeItemType, KnowledgeItemStatus, KnowledgeItemSource
from core_platform.exceptions import ValidationException, NotFoundException, UnauthorizedException
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class DocumentService(BaseAuthorizedService):
    """
    Service for document management operations.
    
    Handles:
    - Document creation and upload initialization
    - Document metadata management
    - Document status tracking
    - Document listing and filtering
    - Document deletion (soft delete)
    """
    
    # Service-specific permissions
    PERMISSION_MAP = {
        "create_document": ["doc:create"],
        "read_document": ["doc:read"],
        "update_document": ["doc:update"],
        "delete_document": ["doc:delete"],
        "list_documents": ["doc:list"],
    }
    
    RESOURCE_TYPE = "document"
    
    def __init__(self, session: AsyncSession, current_user_id: Optional[UUID] = None, request_id: Optional[str] = None):
        super().__init__(session, current_user_id, request_id)
        # TODO: Initialize repositories when they're created
        # self.document_repo = DocumentRepository(session)
        # self.content_blob_repo = ContentBlobRepository(session)
    
    async def create_document(
        self,
        workspace_id: UUID,
        title: str,
        filename: str,
        content_type: str,
        size_bytes: int,
        tags: Optional[List[str]] = None,
        attributes: Optional[Dict[str, Any]] = None,
        source: str = KnowledgeItemSource.MANUAL_UPLOAD.value
    ) -> ServiceResult[KnowledgeItem]:
        """
        Create a new knowledge item document.
        
        Args:
            workspace_id: Workspace where document will be created
            title: Document title
            filename: Original filename
            content_type: MIME type
            size_bytes: File size in bytes
            tags: Optional tags for categorization
            attributes: Optional document-specific attributes
            source: Source type (default: manual_upload)
            
        Returns:
            ServiceResult with created KnowledgeItem
        """
        try:
            # Validate inputs
            if not title or len(title.strip()) == 0:
                raise ValidationException("Document title is required")
            
            if size_bytes <= 0:
                raise ValidationException("File size must be positive")
            
            # Check permissions
            auth_result = await self.pre_call_authorization(
                "create_document",
                self._create_auth_context("create", resource_id=None, workspace_id=workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error("Insufficient permissions to create document")
            
            # Create knowledge item
            knowledge_item = KnowledgeItem(
                workspace_id=workspace_id,
                type=KnowledgeItemType.DOCUMENT.value,
                status=KnowledgeItemStatus.DRAFT.value,
                title=title.strip(),
                source=source,
                owner_id=self.current_user_id,
                visibility="private",  # Default to private
                tags=tags or [],
                attributes=attributes or {}
            )
            
            # TODO: Save to database when repository is implemented
            # await self.document_repo.create(knowledge_item)
            
            # Create content blob record
            content_blob = ContentBlob(
                knowledge_item_id=knowledge_item.id,
                kind="raw",
                mime_type=content_type,
                bytes_size=size_bytes,
                # storage_url will be set when file is uploaded
            )
            
            # TODO: Save content blob when repository is implemented
            # await self.content_blob_repo.create(content_blob)
            
            logger.info(f"Created document {knowledge_item.id} for workspace {workspace_id}")
            
            return ServiceResult.success(knowledge_item)
            
        except ValidationException as e:
            logger.warning(f"Validation error creating document: {e}")
            return ServiceResult.error(str(e), ServiceResultStatus.VALIDATION_ERROR)
        except Exception as e:
            logger.error(f"Error creating document: {e}")
            return ServiceResult.error("Failed to create document", ServiceResultStatus.SERVER_ERROR)
    
    async def get_document(self, doc_id: UUID) -> ServiceResult[KnowledgeItem]:
        """
        Get document by ID.
        
        Args:
            doc_id: Document UUID
            
        Returns:
            ServiceResult with KnowledgeItem
        """
        try:
            # TODO: Get from repository when implemented
            # document = await self.document_repo.get_by_id(doc_id)
            # if not document:
            #     raise NotFoundException(f"Document {doc_id} not found")
            
            # Check permissions
            auth_result = await self.pre_call_authorization(
                "read_document",
                self._create_auth_context("read", resource_id=doc_id)
            )
            if not auth_result.success:
                return ServiceResult.error("Insufficient permissions to read document")
            
            # TODO: Return actual document when repository is implemented
            raise NotImplementedError("Repository not yet implemented")
            
        except NotFoundException as e:
            logger.warning(f"Document not found: {e}")
            return ServiceResult.error(str(e), ServiceResultStatus.ERROR)
        except UnauthorizedException as e:
            logger.warning(f"Unauthorized access to document {doc_id}: {e}")
            return ServiceResult.error("Unauthorized", ServiceResultStatus.UNAUTHORIZED)
        except Exception as e:
            logger.error(f"Error getting document {doc_id}: {e}")
            return ServiceResult.error("Failed to get document", ServiceResultStatus.SERVER_ERROR)
    
    async def list_documents(
        self,
        workspace_id: UUID,
        page: int = 1,
        page_size: int = 20,
        status_filter: Optional[str] = None,
        type_filter: Optional[str] = None,
        search_query: Optional[str] = None
    ) -> ServiceResult[List[KnowledgeItem]]:
        """
        List documents in workspace with filtering.
        
        Args:
            workspace_id: Workspace ID
            page: Page number
            page_size: Page size
            status_filter: Filter by status
            type_filter: Filter by type
            search_query: Search in title and summary
            
        Returns:
            ServiceResult with list of KnowledgeItems
        """
        try:
            # Check permissions
            auth_result = await self.pre_call_authorization(
                "list_documents",
                self._create_auth_context("list", workspace_id=workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error("Insufficient permissions to list documents")
            
            # TODO: Implement repository query when available
            # documents = await self.document_repo.list_by_workspace(
            #     workspace_id=workspace_id,
            #     page=page,
            #     page_size=page_size,
            #     status_filter=status_filter,
            #     type_filter=type_filter,
            #     search_query=search_query
            # )
            
            logger.info(f"Listed documents for workspace {workspace_id}")
            return ServiceResult.success([])  # TODO: Return actual documents
            
        except Exception as e:
            logger.error(f"Error listing documents: {e}")
            return ServiceResult.error("Failed to list documents", ServiceResultStatus.SERVER_ERROR)
    
    async def update_document_status(
        self,
        doc_id: UUID,
        status: str,
        progress_percentage: Optional[int] = None,
        current_step: Optional[str] = None,
        error_message: Optional[str] = None
    ) -> ServiceResult[KnowledgeItem]:
        """
        Update document processing status.
        
        Args:
            doc_id: Document UUID
            status: New status
            progress_percentage: Progress percentage (0-100)
            current_step: Current processing step
            error_message: Error message if failed
            
        Returns:
            ServiceResult with updated KnowledgeItem
        """
        try:
            # Check permissions
            auth_result = await self.pre_call_authorization(
                "update_document",
                self._create_auth_context("update", resource_id=doc_id)
            )
            if not auth_result.success:
                return ServiceResult.error("Insufficient permissions to update document")
            
            # TODO: Update document status in repository
            # document = await self.document_repo.get_by_id(doc_id)
            # if not document:
            #     raise NotFoundException(f"Document {doc_id} not found")
            
            # document.status = status
            # if progress_percentage is not None:
            #     document.attributes = document.attributes or {}
            #     document.attributes["progress_percentage"] = progress_percentage
            # if current_step:
            #     document.attributes = document.attributes or {}
            #     document.attributes["current_step"] = current_step
            # if error_message:
            #     document.attributes = document.attributes or {}
            #     document.attributes["error_message"] = error_message
            
            # await self.document_repo.update(document)
            
            logger.info(f"Updated document {doc_id} status to {status}")
            return ServiceResult.success(None)  # TODO: Return updated document
            
        except NotFoundException as e:
            logger.warning(f"Document not found for status update: {e}")
            return ServiceResult.error(str(e), ServiceResultStatus.ERROR)
        except Exception as e:
            logger.error(f"Error updating document status: {e}")
            return ServiceResult.error("Failed to update document status", ServiceResultStatus.SERVER_ERROR)
    
    async def delete_document(self, doc_id: UUID) -> ServiceResult[bool]:
        """
        Soft delete a document.
        
        Args:
            doc_id: Document UUID
            
        Returns:
            ServiceResult with success status
        """
        try:
            # Check permissions
            auth_result = await self.pre_call_authorization(
                "delete_document",
                self._create_auth_context("delete", resource_id=doc_id)
            )
            if not auth_result.success:
                return ServiceResult.error("Insufficient permissions to delete document")
            
            # TODO: Soft delete document in repository
            # document = await self.document_repo.get_by_id(doc_id)
            # if not document:
            #     raise NotFoundException(f"Document {doc_id} not found")
            
            # document.deleted_at = datetime.utcnow()
            # await self.document_repo.update(document)
            
            logger.info(f"Soft deleted document {doc_id}")
            return ServiceResult.success(True)
            
        except NotFoundException as e:
            logger.warning(f"Document not found for deletion: {e}")
            return ServiceResult.error(str(e), ServiceResultStatus.ERROR)
        except Exception as e:
            logger.error(f"Error deleting document: {e}")
            return ServiceResult.error("Failed to delete document", ServiceResultStatus.SERVER_ERROR)
    
    def _create_auth_context(self, action: str, resource_id: Optional[UUID] = None, workspace_id: Optional[UUID] = None):
        """Create authorization context for this service."""
        from core_platform.services.base_authorized_service import AuthorizationContext
        
        return AuthorizationContext(
            user_id=self.current_user_id,
            resource_type=self.RESOURCE_TYPE,
            resource_id=resource_id,
            action=action,
            workspace_id=workspace_id
        )
