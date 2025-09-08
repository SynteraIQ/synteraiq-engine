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
from typing import Optional, Dict, Any, List
from uuid import UUID
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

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
from core_platform.utils.logging import get_logger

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
        "ingest_document": ["doc:create", "doc:ingest"],
        "ask_question": ["doc:read", "chat:ask"],
        "search_content": ["doc:read", "search:query"],
        "publish_content": ["doc:publish", "review:approve"],
        "train_models": ["admin:train", "model:manage"],
    }
    
    RESOURCE_TYPE = "knowledge"
    
    def __init__(
        self,
        session: AsyncSession,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
        workspace_id: Optional[UUID] = None
    ):
        super().__init__(session, current_user_id, request_id)
        IQCompositionMixin.__init__(self)
        
        self.workspace_id = workspace_id
        
        # Initialize and compose base IQ services
        self._initialize_iq_services()
    
    def _initialize_iq_services(self):
        """Initialize and compose the base IQ services."""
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
            current_user_id=self.current_user_id,
            request_id=self.request_id,
            workspace_id=self.workspace_id
        )
        
        publish_iq = PublishIQ(
            session=self.session,
            current_user_id=self.current_user_id,
            request_id=self.request_id,
            workspace_id=self.workspace_id
        )
        
        train_iq = TrainIQ(
            session=self.session,
            current_user_id=self.current_user_id,
            request_id=self.request_id,
            workspace_id=self.workspace_id
        )
        
        # Add services to composition
        self.add_service(ingest_iq, position=0)   # First in pipeline
        self.add_service(ask_iq, position=1)      # Second in pipeline
        self.add_service(search_iq, position=2)   # Third in pipeline
        self.add_service(publish_iq, position=3)  # Fourth in pipeline
        self.add_service(train_iq, position=4)    # Fifth in pipeline
        
        logger.info(f"Initialized KnowledgeIQ with services: {self.get_pipeline()}")
    
    async def ingest_document(
        self,
        source_uri: str,
        content_type: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Ingest a document using IngestIQ.
        
        Args:
            source_uri: URI of the document to ingest
            content_type: MIME type of the document
            metadata: Optional metadata for the document
            
        Returns:
            ServiceResult with ingestion results
        """
        try:
            # Check permissions
            auth_result = await self.pre_call_authorization(
                "ingest_document",
                self._create_auth_context("ingest", workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error("Insufficient permissions to ingest document")
            
            # Create IQ context
            context = IQContext(
                user_id=self.current_user_id,
                workspace_id=self.workspace_id,
                request_id=self.request_id
            )
            
            # Create ingest input
            from core_platform.services.iq_framework.base.iq_service_protocols import IngestInput
            ingest_input = IngestInput(
                source_uri=source_uri,
                content_type=content_type,
                metadata=metadata
            )
            
            # Get IngestIQ service
            ingest_service = self.get_service("IngestIQ")
            if not ingest_service:
                return ServiceResult.error("IngestIQ service not available")
            
            # Execute ingestion
            result = await ingest_service._execute_with_monitoring(ingest_input, context)
            
            if result.success:
                logger.info(f"Successfully ingested document: {source_uri}")
                return ServiceResult.success(
                    result.data,
                    message="Document ingested successfully"
                )
            else:
                logger.error(f"Failed to ingest document: {result.message}")
                return ServiceResult.error(f"Ingestion failed: {result.message}")
                
        except Exception as e:
            logger.error(f"Error in document ingestion: {e}")
            return ServiceResult.error("Document ingestion failed", ServiceResultStatus.SERVER_ERROR)
    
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
            # Check permissions
            auth_result = await self.pre_call_authorization(
                "ask_question",
                self._create_auth_context("ask", workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error("Insufficient permissions to ask questions")
            
            # Create IQ context
            iq_context = IQContext(
                user_id=self.current_user_id,
                workspace_id=self.workspace_id,
                request_id=self.request_id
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
                return ServiceResult.error("AskIQ service not available")
            
            # Execute question answering
            result = await ask_service._execute_with_monitoring(ask_input, iq_context)
            
            if result.success:
                logger.info(f"Successfully answered question: {query[:50]}...")
                return ServiceResult.success(
                    result.data,
                    message="Question answered successfully"
                )
            else:
                logger.error(f"Failed to answer question: {result.message}")
                return ServiceResult.error(f"Question answering failed: {result.message}")
                
        except Exception as e:
            logger.error(f"Error in question answering: {e}")
            return ServiceResult.error("Question answering failed", ServiceResultStatus.SERVER_ERROR)
    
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
            # Check permissions
            auth_result = await self.pre_call_authorization(
                "search_content",
                self._create_auth_context("search", workspace_id=self.workspace_id)
            )
            if not auth_result.success:
                return ServiceResult.error("Insufficient permissions to search content")
            
            # TODO: Implement SearchIQ when available
            # For now, return a placeholder
            return ServiceResult.success(
                {"results": [], "total_count": 0},
                message="Search functionality coming soon"
            )
                
        except Exception as e:
            logger.error(f"Error in content search: {e}")
            return ServiceResult.error("Content search failed", ServiceResultStatus.SERVER_ERROR)
    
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
                return ServiceResult.error("Insufficient permissions to publish content")
            
            # TODO: Implement PublishIQ when available
            # For now, return a placeholder
            return ServiceResult.success(
                {"item_id": str(item_id), "status": "published"},
                message="Publishing functionality coming soon"
            )
                
        except Exception as e:
            logger.error(f"Error in content publishing: {e}")
            return ServiceResult.error("Content publishing failed", ServiceResultStatus.SERVER_ERROR)
    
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
                return ServiceResult.error("Insufficient permissions to train models")
            
            # TODO: Implement TrainIQ when available
            # For now, return a placeholder
            return ServiceResult.success(
                {"model_id": "placeholder", "accuracy": 0.0},
                message="Training functionality coming soon"
            )
                
        except Exception as e:
            logger.error(f"Error in model training: {e}")
            return ServiceResult.error("Model training failed", ServiceResultStatus.SERVER_ERROR)
    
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
            user_id=self.current_user_id,
            resource_type=self.RESOURCE_TYPE,
            resource_id=resource_id,
            action=action,
            workspace_id=workspace_id or self.workspace_id
        )
