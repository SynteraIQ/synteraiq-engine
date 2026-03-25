"""
PublishIQ - Content publishing and distribution workflows.

Provides capabilities for:
- Content curation and approval
- Publishing workflows
- Distribution management
- Version control
- Access control
"""

from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID
from datetime import datetime, timezone
import logging

from core_platform.services.iq_framework.base.base_iq_service import BaseIQService
from core_platform.services.iq_framework.base.iq_service_protocols import IPublishIQ
from core_platform.repositories.knowledge import (
    KnowledgeItemRepository,
    ReviewRepository,
    ContentBlobRepository
)
from core_platform.entities.knowledge.knowledge_item import KnowledgeItem
from core_platform.entities.knowledge.review import Review
from core_platform.entities.enums import KnowledgeItemStatus, ReviewStatus, ReviewDecision

logger = logging.getLogger(__name__)

class PublishIQ(BaseIQService, IPublishIQ):
    """Content publishing and distribution service"""
    
    def __init__(
        self,
        session,
        current_user_id: UUID,
        request_id: str,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None,
    ):
        super().__init__(
            session=session,
            current_user_id=current_user_id,
            request_id=request_id
        )
        if workspace_id is None and account_id is None:
            raise ValueError("PublishIQ requires workspace_id and/or account_id")
        self.workspace_id = workspace_id
        self.account_id = account_id
        
        # Initialize repositories
        self.knowledge_item_repo = KnowledgeItemRepository(session)
        self.review_repo = ReviewRepository(session)
        self.content_blob_repo = ContentBlobRepository(session)
        
        # Publishing configuration
        self.auto_publish_threshold = 0.8  # Auto-publish if confidence > 80%
        self.require_review_for_publish = True
    
    def get_service_name(self) -> str:
        """Get the service name for this IQ service."""
        return "PublishIQ"
    
    async def process(
        self, 
        input_data: Any, 
        context: Any
    ) -> Any:
        """
        Process publishing input using the publish_content method.
        
        Args:
            input_data: Publishing input data
            context: IQ operation context
            
        Returns:
            Publishing results
        """
        # Extract publishing parameters from input_data
        knowledge_item_id = input_data.get("knowledge_item_id") if isinstance(input_data, dict) else input_data
        publish_options = input_data.get("publish_options", {}) if isinstance(input_data, dict) else {}
        
        # Call the publish_content method
        return await self.publish_content(
            knowledge_item_id=knowledge_item_id,
            publish_options=publish_options
        )
    
    async def publish_content(
        self,
        knowledge_item_id: UUID,
        publish_options: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Publish a knowledge item.
        
        Args:
            knowledge_item_id: Knowledge item ID to publish
            publish_options: Publishing options (visibility, distribution, etc.)
            
        Returns:
            Publishing result with status and metadata
        """
        try:
            # Get the knowledge item
            knowledge_item = await self.knowledge_item_repo.get_by_id(knowledge_item_id)
            if not knowledge_item:
                return {
                    "success": False,
                    "error": "Knowledge item not found",
                    "knowledge_item_id": knowledge_item_id
                }
            
            # Validate item is ready for publishing
            validation_result = await self._validate_for_publishing(knowledge_item)
            if not validation_result["valid"]:
                return {
                    "success": False,
                    "error": validation_result["error"],
                    "knowledge_item_id": knowledge_item_id,
                    "validation_issues": validation_result.get("issues", [])
                }
            
            # Check if review is required
            if self.require_review_for_publish:
                review_result = await self._check_review_requirements(knowledge_item)
                if not review_result["approved"]:
                    return {
                        "success": False,
                        "error": "Item requires approval before publishing",
                        "knowledge_item_id": knowledge_item_id,
                        "review_status": review_result["status"],
                        "required_actions": review_result.get("required_actions", [])
                    }
            
            # Apply publishing options
            publish_metadata = self._apply_publish_options(knowledge_item, publish_options or {})
            
            # Update item status to published
            updated_item = await self.knowledge_item_repo.update_status(
                item_id=knowledge_item_id,
                status=KnowledgeItemStatus.PUBLISHED,
                updated_by=self.current_user_id
            )
            
            if not updated_item:
                return {
                    "success": False,
                    "error": "Failed to update item status",
                    "knowledge_item_id": knowledge_item_id
                }
            
            # Create publishing record
            publish_record = await self._create_publish_record(
                knowledge_item=updated_item,
                publish_metadata=publish_metadata
            )
            
            return {
                "success": True,
                "knowledge_item_id": knowledge_item_id,
                "status": "published",
                "published_at": datetime.now(timezone.utc),
                "published_by": self.current_user_id,
                "publish_metadata": publish_metadata,
                "publish_record_id": publish_record.get("id")
            }
            
        except Exception as e:
            logger.error(f"Publishing failed for item {knowledge_item_id}: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "knowledge_item_id": knowledge_item_id
            }
    
    async def unpublish_content(
        self,
        knowledge_item_id: UUID,
        reason: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Unpublish a knowledge item.
        
        Args:
            knowledge_item_id: Knowledge item ID to unpublish
            reason: Reason for unpublishing
            
        Returns:
            Unpublishing result with status
        """
        try:
            # Get the knowledge item
            knowledge_item = await self.knowledge_item_repo.get_by_id(knowledge_item_id)
            if not knowledge_item:
                return {
                    "success": False,
                    "error": "Knowledge item not found",
                    "knowledge_item_id": knowledge_item_id
                }
            
            if knowledge_item.status != KnowledgeItemStatus.PUBLISHED:
                return {
                    "success": False,
                    "error": f"Item is not published (current status: {knowledge_item.status})",
                    "knowledge_item_id": knowledge_item_id
                }
            
            # Update item status to ready (or draft)
            updated_item = await self.knowledge_item_repo.update_status(
                item_id=knowledge_item_id,
                status=KnowledgeItemStatus.READY,
                updated_by=self.current_user_id
            )
            
            if not updated_item:
                return {
                    "success": False,
                    "error": "Failed to update item status",
                    "knowledge_item_id": knowledge_item_id
                }
            
            # Create unpublishing record
            unpublish_record = await self._create_unpublish_record(
                knowledge_item=updated_item,
                reason=reason
            )
            
            return {
                "success": True,
                "knowledge_item_id": knowledge_item_id,
                "status": "unpublished",
                "unpublished_at": datetime.now(timezone.utc),
                "unpublished_by": self.current_user_id,
                "reason": reason,
                "unpublish_record_id": unpublish_record.get("id")
            }
            
        except Exception as e:
            logger.error(f"Unpublishing failed for item {knowledge_item_id}: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "knowledge_item_id": knowledge_item_id
            }
    
    async def get_publishing_queue(
        self,
        status_filter: Optional[str] = None,
        limit: int = 50,
        offset: int = 0
    ) -> Dict[str, Any]:
        """
        Get items in the publishing queue.
        
        Args:
            status_filter: Filter by status (ready, under_review, etc.)
            limit: Maximum results
            offset: Result offset
            
        Returns:
            Publishing queue with items and metadata
        """
        try:
            # Get items ready for publishing
            if status_filter == "ready":
                items = await self.knowledge_item_repo.get_by_status(
                    workspace_id=self.workspace_id,
                    account_id=self.account_id if self.workspace_id is None else None,
                    status=KnowledgeItemStatus.READY,
                    limit=limit,
                    offset=offset
                )
            elif status_filter == "under_review":
                # Get items that have pending reviews
                items = await self._get_items_under_review(limit, offset)
            else:
                # Get all items that could be published
                items = await self.knowledge_item_repo.get_by_workspace(
                    workspace_id=self.workspace_id,
                    account_id=self.account_id if self.workspace_id is None else None,
                    status_filter=KnowledgeItemStatus.READY,
                    limit=limit,
                    offset=offset
                )
            
            # Enrich with publishing metadata
            enriched_items = []
            for item in items:
                # Get review status
                reviews = await self.review_repo.get_by_knowledge_item(item.id)
                review_status = self._determine_review_status(reviews)
                
                # Get publishing readiness
                readiness = await self._assess_publishing_readiness(item, reviews)
                
                enriched_item = {
                    "id": item.id,
                    "title": item.title,
                    "type": item.type.value if item.type else None,
                    "status": item.status.value if item.status else None,
                    "created_at": item.created_at,
                    "updated_at": item.updated_at,
                    "review_status": review_status,
                    "publishing_readiness": readiness,
                    "can_publish": readiness["ready"],
                    "issues": readiness.get("issues", [])
                }
                
                enriched_items.append(enriched_item)
            
            return {
                "items": enriched_items,
                "total_count": len(enriched_items),
                "status_filter": status_filter,
                "generated_at": datetime.now(timezone.utc)
            }
            
        except Exception as e:
            logger.error(f"Failed to get publishing queue: {e}", exc_info=True)
            return {
                "items": [],
                "total_count": 0,
                "error": str(e),
                "generated_at": datetime.now(timezone.utc)
            }
    
    async def _validate_for_publishing(self, knowledge_item: KnowledgeItem) -> Dict[str, Any]:
        """Validate that a knowledge item is ready for publishing."""
        issues = []
        
        # Check basic requirements
        if not knowledge_item.title:
            issues.append("Missing title")
        
        if not knowledge_item.summary:
            issues.append("Missing summary")
        
        if knowledge_item.status not in [KnowledgeItemStatus.READY, KnowledgeItemStatus.CHUNKED]:
            issues.append(f"Invalid status for publishing: {knowledge_item.status}")
        
        # Check content blobs
        content_blobs = await self.content_blob_repo.get_by_knowledge_item(
            knowledge_item.id,
            include_content=False
        )
        
        if not content_blobs:
            issues.append("No content blobs found")
        
        # Check for processing errors
        error_blobs = (
            await self.content_blob_repo.get_processing_errors(
                workspace_id=self.workspace_id,
                limit=100
            )
            if self.workspace_id is not None
            else []
        )
        
        item_error_blobs = [blob for blob in error_blobs if blob.knowledge_item_id == knowledge_item.id]
        if item_error_blobs:
            issues.append(f"Found {len(item_error_blobs)} content blobs with processing errors")
        
        return {
            "valid": len(issues) == 0,
            "issues": issues,
            "error": "; ".join(issues) if issues else None
        }
    
    async def _check_review_requirements(self, knowledge_item: KnowledgeItem) -> Dict[str, Any]:
        """Check if review requirements are met for publishing."""
        reviews = await self.review_repo.get_by_knowledge_item(knowledge_item.id)
        
        if not reviews:
            return {
                "approved": False,
                "status": "no_reviews",
                "required_actions": ["Submit for review"]
            }
        
        # Check if all reviews are completed and approved
        pending_reviews = [r for r in reviews if r.status == ReviewStatus.PENDING]
        in_progress_reviews = [r for r in reviews if r.status == ReviewStatus.IN_PROGRESS]
        completed_reviews = [r for r in reviews if r.status == ReviewStatus.COMPLETED]
        
        if pending_reviews or in_progress_reviews:
            return {
                "approved": False,
                "status": "under_review",
                "required_actions": ["Wait for review completion"]
            }
        
        # Check decision distribution
        approved_count = len([r for r in completed_reviews if r.decision == ReviewDecision.APPROVED])
        rejected_count = len([r for r in completed_reviews if r.decision == ReviewDecision.REJECTED])
        needs_revision_count = len([r for r in completed_reviews if r.decision == ReviewDecision.NEEDS_REVISION])
        
        if rejected_count > 0:
            return {
                "approved": False,
                "status": "rejected",
                "required_actions": ["Address review feedback", "Resubmit for review"]
            }
        
        if needs_revision_count > 0:
            return {
                "approved": False,
                "status": "needs_revision",
                "required_actions": ["Make requested revisions", "Resubmit for review"]
            }
        
        if approved_count == 0:
            return {
                "approved": False,
                "status": "no_approvals",
                "required_actions": ["Get at least one approval"]
            }
        
        return {
            "approved": True,
            "status": "approved",
            "approval_count": approved_count,
            "total_reviews": len(completed_reviews)
        }
    
    def _apply_publish_options(
        self,
        knowledge_item: KnowledgeItem,
        publish_options: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Apply publishing options to knowledge item."""
        metadata = {
            "published_at": datetime.now(timezone.utc),
            "published_by": self.current_user_id,
            "publish_options": publish_options
        }
        
        # Apply visibility settings
        if "visibility" in publish_options:
            metadata["visibility"] = publish_options["visibility"]
        
        # Apply distribution settings
        if "distribution" in publish_options:
            metadata["distribution"] = publish_options["distribution"]
        
        # Apply access control
        if "access_control" in publish_options:
            metadata["access_control"] = publish_options["access_control"]
        
        # Apply versioning
        if "version_notes" in publish_options:
            metadata["version_notes"] = publish_options["version_notes"]
        
        return metadata
    
    async def _create_publish_record(
        self,
        knowledge_item: KnowledgeItem,
        publish_metadata: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Create a record of the publishing action."""
        # TODO: Implement publish record creation
        # This could be stored in a separate publish_log table
        return {
            "id": UUID("00000000-0000-0000-0000-000000000000"),  # Placeholder
            "knowledge_item_id": knowledge_item.id,
            "published_at": publish_metadata["published_at"],
            "published_by": publish_metadata["published_by"],
            "metadata": publish_metadata
        }
    
    async def _create_unpublish_record(
        self,
        knowledge_item: KnowledgeItem,
        reason: Optional[str]
    ) -> Dict[str, Any]:
        """Create a record of the unpublishing action."""
        # TODO: Implement unpublish record creation
        return {
            "id": UUID("00000000-0000-0000-0000-000000000000"),  # Placeholder
            "knowledge_item_id": knowledge_item.id,
            "unpublished_at": datetime.now(timezone.utc),
            "unpublished_by": self.current_user_id,
            "reason": reason
        }
    
    async def _get_items_under_review(self, limit: int, offset: int) -> List[KnowledgeItem]:
        """Get items that are currently under review."""
        if self.workspace_id is None:
            return []
        pending_reviews = await self.review_repo.get_pending_reviews(
            workspace_id=self.workspace_id,
            limit=limit,
            offset=offset
        )
        
        in_progress_reviews = await self.review_repo.get_in_progress_reviews(
            workspace_id=self.workspace_id,
            limit=limit,
            offset=offset
        )
        
        # Get unique knowledge items
        item_ids = set()
        for review in pending_reviews + in_progress_reviews:
            item_ids.add(review.knowledge_item_id)
        
        # Fetch the knowledge items
        items = []
        for item_id in list(item_ids)[:limit]:
            item = await self.knowledge_item_repo.get_by_id(item_id)
            if item:
                items.append(item)
        
        return items
    
    def _determine_review_status(self, reviews: List[Review]) -> str:
        """Determine the overall review status from a list of reviews."""
        if not reviews:
            return "no_reviews"
        
        statuses = [review.status for review in reviews]
        decisions = [review.decision for review in reviews if review.decision]
        
        if ReviewStatus.PENDING in statuses:
            return "pending"
        elif ReviewStatus.IN_PROGRESS in statuses:
            return "in_progress"
        elif ReviewDecision.REJECTED in decisions:
            return "rejected"
        elif ReviewDecision.NEEDS_REVISION in decisions:
            return "needs_revision"
        elif ReviewDecision.APPROVED in decisions:
            return "approved"
        else:
            return "unknown"
    
    async def _assess_publishing_readiness(
        self,
        knowledge_item: KnowledgeItem,
        reviews: List[Review]
    ) -> Dict[str, Any]:
        """Assess if an item is ready for publishing."""
        issues = []
        ready = True
        
        # Check basic validation
        validation = await self._validate_for_publishing(knowledge_item)
        if not validation["valid"]:
            issues.extend(validation["issues"])
            ready = False
        
        # Check review requirements
        if self.require_review_for_publish:
            review_check = await self._check_review_requirements(knowledge_item)
            if not review_check["approved"]:
                issues.append(f"Review status: {review_check['status']}")
                ready = False
        
        return {
            "ready": ready,
            "issues": issues,
            "confidence": 1.0 if ready else 0.0
        }
