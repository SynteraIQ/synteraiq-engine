"""
ContentBlob Repository - Data access layer for content blobs
"""

from typing import Any, Dict, List, Optional
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy import select, and_, or_, func, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core_platform.entities.knowledge.content_blob import ContentBlob
from core_platform.entities.enums import ContentBlobKind
from core_platform.repositories.base_repository import BaseRepository

class ContentBlobRepository(BaseRepository[ContentBlob]):
    """Repository for content blob data operations"""
    
    def __init__(self, session: AsyncSession):
        super().__init__(ContentBlob, session)
    
    async def get_by_knowledge_item(
        self,
        knowledge_item_id: UUID,
        kind_filter: Optional[ContentBlobKind] = None,
        include_content: bool = False
    ) -> List[ContentBlob]:
        """
        Get content blobs for a knowledge item.
        
        Args:
            knowledge_item_id: Knowledge item ID
            kind_filter: Optional content kind filter
            include_content: Whether to include content data
            
        Returns:
            List of content blobs
        """
        stmt = select(ContentBlob).where(
            and_(
                ContentBlob.knowledge_item_id == knowledge_item_id,
                ContentBlob.deleted_at.is_(None)
            )
        )
        
        if kind_filter:
            stmt = stmt.where(ContentBlob.kind == kind_filter)
        
        stmt = stmt.order_by(desc(ContentBlob.created_at))
        
        # Optionally include content data
        if include_content:
            stmt = stmt.options(selectinload(ContentBlob.content_data))
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_latest_by_kind(
        self,
        knowledge_item_id: UUID,
        kind: ContentBlobKind
    ) -> Optional[ContentBlob]:
        """
        Get the latest content blob of a specific kind for a knowledge item.
        
        Args:
            knowledge_item_id: Knowledge item ID
            kind: Content kind
            
        Returns:
            Latest content blob of the specified kind
        """
        stmt = select(ContentBlob).where(
            and_(
                ContentBlob.knowledge_item_id == knowledge_item_id,
                ContentBlob.kind == kind,
                ContentBlob.deleted_at.is_(None)
            )
        ).order_by(desc(ContentBlob.created_at)).limit(1)
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_by_kind(
        self,
        workspace_id: UUID,
        kind: ContentBlobKind,
        limit: int = 100,
        offset: int = 0
    ) -> List[ContentBlob]:
        """
        Get content blobs by kind across a workspace.
        
        Args:
            workspace_id: Workspace ID
            kind: Content kind
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of content blobs
        """
        stmt = select(ContentBlob).join(
            ContentBlob.knowledge_item
        ).where(
            and_(
                ContentBlob.knowledge_item.has(workspace_id=workspace_id),
                ContentBlob.kind == kind,
                ContentBlob.deleted_at.is_(None)
            )
        ).order_by(desc(ContentBlob.created_at))
        
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_by_content_type(
        self,
        workspace_id: UUID,
        content_type: str,
        limit: int = 100,
        offset: int = 0
    ) -> List[ContentBlob]:
        """
        Get content blobs by content type across a workspace.
        
        Args:
            workspace_id: Workspace ID
            content_type: Content type (e.g., 'application/pdf')
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of content blobs
        """
        stmt = select(ContentBlob).join(
            ContentBlob.knowledge_item
        ).where(
            and_(
                ContentBlob.knowledge_item.has(workspace_id=workspace_id),
                ContentBlob.content_type == content_type,
                ContentBlob.deleted_at.is_(None)
            )
        ).order_by(desc(ContentBlob.created_at))
        
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_by_size_range(
        self,
        workspace_id: UUID,
        min_size: Optional[int] = None,
        max_size: Optional[int] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[ContentBlob]:
        """
        Get content blobs by size range.
        
        Args:
            workspace_id: Workspace ID
            min_size: Minimum size in bytes
            max_size: Maximum size in bytes
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of content blobs
        """
        stmt = select(ContentBlob).join(
            ContentBlob.knowledge_item
        ).where(
            and_(
                ContentBlob.knowledge_item.has(workspace_id=workspace_id),
                ContentBlob.deleted_at.is_(None)
            )
        )
        
        if min_size is not None:
            stmt = stmt.where(ContentBlob.size_bytes >= min_size)
        if max_size is not None:
            stmt = stmt.where(ContentBlob.size_bytes <= max_size)
        
        stmt = stmt.order_by(desc(ContentBlob.size_bytes))
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_large_blobs(
        self,
        workspace_id: UUID,
        size_threshold: int = 10 * 1024 * 1024,  # 10MB
        limit: int = 50
    ) -> List[ContentBlob]:
        """
        Get large content blobs that might need special handling.
        
        Args:
            workspace_id: Workspace ID
            size_threshold: Size threshold in bytes
            limit: Maximum results
            
        Returns:
            List of large content blobs
        """
        return await self.get_by_size_range(
            workspace_id=workspace_id,
            min_size=size_threshold,
            limit=limit
        )
    
    async def get_by_processing_status(
        self,
        workspace_id: UUID,
        processing_status: str,
        limit: int = 100,
        offset: int = 0
    ) -> List[ContentBlob]:
        """
        Get content blobs by processing status.
        
        Args:
            workspace_id: Workspace ID
            processing_status: Processing status
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of content blobs
        """
        stmt = select(ContentBlob).join(
            ContentBlob.knowledge_item
        ).where(
            and_(
                ContentBlob.knowledge_item.has(workspace_id=workspace_id),
                ContentBlob.processing_status == processing_status,
                ContentBlob.deleted_at.is_(None)
            )
        ).order_by(desc(ContentBlob.created_at))
        
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def update_processing_status(
        self,
        blob_id: UUID,
        status: str,
        error_message: Optional[str] = None,
        processing_metadata: Optional[Dict[str, Any]] = None
    ) -> Optional[ContentBlob]:
        """
        Update content blob processing status.
        
        Args:
            blob_id: Content blob ID
            status: New processing status
            error_message: Optional error message
            processing_metadata: Optional processing metadata
            
        Returns:
            Updated content blob if found
        """
        update_data = {
            "processing_status": status,
            "updated_at": datetime.now(timezone.utc)
        }
        
        if error_message is not None:
            update_data["error_message"] = error_message
        if processing_metadata is not None:
            update_data["processing_metadata"] = processing_metadata
        
        return await self.update_by_id(blob_id, **update_data)
    
    async def get_processing_errors(
        self,
        workspace_id: UUID,
        limit: int = 50,
        offset: int = 0
    ) -> List[ContentBlob]:
        """
        Get content blobs with processing errors.
        
        Args:
            workspace_id: Workspace ID
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of content blobs with errors
        """
        stmt = select(ContentBlob).join(
            ContentBlob.knowledge_item
        ).where(
            and_(
                ContentBlob.knowledge_item.has(workspace_id=workspace_id),
                ContentBlob.error_message.isnot(None),
                ContentBlob.deleted_at.is_(None)
            )
        ).order_by(desc(ContentBlob.updated_at))
        
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_storage_stats(
        self,
        workspace_id: UUID
    ) -> Dict[str, Any]:
        """
        Get storage statistics for content blobs in a workspace.
        
        Args:
            workspace_id: Workspace ID
            
        Returns:
            Dictionary with storage statistics
        """
        # Total count and size
        stmt = select(
            func.count(ContentBlob.id).label('count'),
            func.sum(ContentBlob.size_bytes).label('total_size')
        ).join(
            ContentBlob.knowledge_item
        ).where(
            and_(
                ContentBlob.knowledge_item.has(workspace_id=workspace_id),
                ContentBlob.deleted_at.is_(None)
            )
        )
        
        result = await self.session.execute(stmt)
        row = result.first()
        total_count = row.count or 0
        total_size = row.total_size or 0
        
        # Count by kind
        kind_counts = {}
        for kind in ContentBlobKind:
            count_stmt = select(func.count(ContentBlob.id)).join(
                ContentBlob.knowledge_item
            ).where(
                and_(
                    ContentBlob.knowledge_item.has(workspace_id=workspace_id),
                    ContentBlob.kind == kind,
                    ContentBlob.deleted_at.is_(None)
                )
            )
            count_result = await self.session.execute(count_stmt)
            kind_counts[kind.value] = count_result.scalar() or 0
        
        # Count by content type
        content_type_stmt = select(
            ContentBlob.content_type,
            func.count(ContentBlob.id).label('count'),
            func.sum(ContentBlob.size_bytes).label('size')
        ).join(
            ContentBlob.knowledge_item
        ).where(
            and_(
                ContentBlob.knowledge_item.has(workspace_id=workspace_id),
                ContentBlob.deleted_at.is_(None)
            )
        ).group_by(ContentBlob.content_type)
        
        content_type_result = await self.session.execute(content_type_stmt)
        content_type_stats = {}
        for row in content_type_result:
            content_type_stats[row.content_type] = {
                "count": row.count,
                "size_bytes": row.size or 0
            }
        
        return {
            "workspace_id": str(workspace_id),
            "total_blobs": total_count,
            "total_size_bytes": total_size,
            "by_kind": kind_counts,
            "by_content_type": content_type_stats,
            "generated_at": datetime.now(timezone.utc)
        }
    
    async def cleanup_old_versions(
        self,
        knowledge_item_id: UUID,
        keep_versions: int = 5
    ) -> int:
        """
        Clean up old content blob versions, keeping only the most recent ones.
        
        Args:
            knowledge_item_id: Knowledge item ID
            keep_versions: Number of versions to keep per kind
            
        Returns:
            Number of blobs deleted
        """
        # Get all blobs for the knowledge item, grouped by kind
        blobs = await self.get_by_knowledge_item(knowledge_item_id)
        
        # Group by kind and sort by creation date
        blobs_by_kind = {}
        for blob in blobs:
            kind = blob.kind
            if kind not in blobs_by_kind:
                blobs_by_kind[kind] = []
            blobs_by_kind[kind].append(blob)
        
        # Sort each group by creation date (newest first)
        for kind in blobs_by_kind:
            blobs_by_kind[kind].sort(
                key=lambda x: x.created_at,
                reverse=True
            )
        
        # Delete old versions
        deleted_count = 0
        for kind, kind_blobs in blobs_by_kind.items():
            if len(kind_blobs) > keep_versions:
                # Keep the most recent versions, delete the rest
                blobs_to_delete = kind_blobs[keep_versions:]
                for blob in blobs_to_delete:
                    await self.delete_by_id(blob.id, soft=True)
                    deleted_count += 1
        
        return deleted_count
