"""
Citation Repository - Data access layer for citations and source references
"""

from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy import select, and_, or_, func, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core_platform.entities.knowledge.citation import Citation
from core_platform.repositories.base_repository import BaseRepository

class CitationRepository(BaseRepository[Citation]):
    """Repository for citation data operations"""
    
    def __init__(self, session: AsyncSession):
        super().__init__(Citation, session)
    
    async def get_by_chunk(
        self,
        chunk_id: UUID,
        include_metadata: bool = True
    ) -> List[Citation]:
        """
        Get citations for a specific chunk.
        
        Args:
            chunk_id: Chunk ID
            include_metadata: Whether to include citation metadata
            
        Returns:
            List of citations for the chunk
        """
        stmt = select(Citation).where(
            and_(
                Citation.chunk_id == chunk_id,
                Citation.deleted_at.is_(None)
            )
        ).order_by(Citation.anchor_start)
        
        if include_metadata:
            stmt = stmt.options(selectinload(Citation.citation_metadata))
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_by_knowledge_item(
        self,
        knowledge_item_id: UUID,
        include_metadata: bool = True
    ) -> List[Citation]:
        """
        Get all citations for a knowledge item.
        
        Args:
            knowledge_item_id: Knowledge item ID
            include_metadata: Whether to include citation metadata
            
        Returns:
            List of citations for the knowledge item
        """
        stmt = select(Citation).join(
            Citation.chunk
        ).where(
            and_(
                Citation.chunk.has(knowledge_item_id=knowledge_item_id),
                Citation.deleted_at.is_(None)
            )
        ).order_by(Citation.chunk_id, Citation.anchor_start)
        
        if include_metadata:
            stmt = stmt.options(selectinload(Citation.citation_metadata))
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_by_page(
        self,
        knowledge_item_id: UUID,
        page_number: int,
        include_metadata: bool = True
    ) -> List[Citation]:
        """
        Get citations for a specific page.
        
        Args:
            knowledge_item_id: Knowledge item ID
            page_number: Page number
            include_metadata: Whether to include citation metadata
            
        Returns:
            List of citations for the page
        """
        stmt = select(Citation).join(
            Citation.chunk
        ).where(
            and_(
                Citation.chunk.has(knowledge_item_id=knowledge_item_id),
                Citation.chunk.has(page_number=page_number),
                Citation.deleted_at.is_(None)
            )
        ).order_by(Citation.anchor_start)
        
        if include_metadata:
            stmt = stmt.options(selectinload(Citation.citation_metadata))
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_by_section(
        self,
        knowledge_item_id: UUID,
        section: str,
        include_metadata: bool = True
    ) -> List[Citation]:
        """
        Get citations for a specific section.
        
        Args:
            knowledge_item_id: Knowledge item ID
            section: Section name
            include_metadata: Whether to include citation metadata
            
        Returns:
            List of citations for the section
        """
        stmt = select(Citation).join(
            Citation.chunk
        ).where(
            and_(
                Citation.chunk.has(knowledge_item_id=knowledge_item_id),
                Citation.chunk.has(section=section),
                Citation.deleted_at.is_(None)
            )
        ).order_by(Citation.anchor_start)
        
        if include_metadata:
            stmt = stmt.options(selectinload(Citation.citation_metadata))
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_by_anchor_range(
        self,
        chunk_id: UUID,
        start_pos: int,
        end_pos: int,
        include_metadata: bool = True
    ) -> List[Citation]:
        """
        Get citations within a specific anchor range.
        
        Args:
            chunk_id: Chunk ID
            start_pos: Start position
            end_pos: End position
            include_metadata: Whether to include citation metadata
            
        Returns:
            List of citations in the anchor range
        """
        stmt = select(Citation).where(
            and_(
                Citation.chunk_id == chunk_id,
                Citation.anchor_start >= start_pos,
                Citation.anchor_end <= end_pos,
                Citation.deleted_at.is_(None)
            )
        ).order_by(Citation.anchor_start)
        
        if include_metadata:
            stmt = stmt.options(selectinload(Citation.citation_metadata))
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_by_source_type(
        self,
        workspace_id: UUID,
        source_type: str,
        limit: int = 100,
        offset: int = 0
    ) -> List[Citation]:
        """
        Get citations by source type across a workspace.
        
        Args:
            workspace_id: Workspace ID
            source_type: Source type (e.g., 'internal', 'external', 'reference')
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of citations with the specified source type
        """
        stmt = select(Citation).join(
            Citation.chunk
        ).join(
            Citation.chunk.has(knowledge_item_id=Citation.chunk.knowledge_item_id)
        ).where(
            and_(
                Citation.chunk.has(
                    knowledge_item_id=Citation.chunk.knowledge_item_id
                ).has(workspace_id=workspace_id),
                Citation.source_type == source_type,
                Citation.deleted_at.is_(None)
            )
        ).order_by(desc(Citation.created_at))
        
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_by_confidence_range(
        self,
        workspace_id: UUID,
        min_confidence: float,
        max_confidence: float,
        limit: int = 100,
        offset: int = 0
    ) -> List[Citation]:
        """
        Get citations by confidence score range.
        
        Args:
            workspace_id: Workspace ID
            min_confidence: Minimum confidence score
            max_confidence: Maximum confidence score
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of citations in the confidence range
        """
        stmt = select(Citation).join(
            Citation.chunk
        ).join(
            Citation.chunk.has(knowledge_item_id=Citation.chunk.knowledge_item_id)
        ).where(
            and_(
                Citation.chunk.has(
                    knowledge_item_id=Citation.chunk.knowledge_item_id
                ).has(workspace_id=workspace_id),
                Citation.confidence >= min_confidence,
                Citation.confidence <= max_confidence,
                Citation.deleted_at.is_(None)
            )
        ).order_by(desc(Citation.confidence))
        
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_high_confidence_citations(
        self,
        workspace_id: UUID,
        confidence_threshold: float = 0.8,
        limit: int = 100
    ) -> List[Citation]:
        """
        Get high-confidence citations.
        
        Args:
            workspace_id: Workspace ID
            confidence_threshold: Minimum confidence score
            limit: Maximum results
            
        Returns:
            List of high-confidence citations
        """
        return await self.get_by_confidence_range(
            workspace_id=workspace_id,
            min_confidence=confidence_threshold,
            max_confidence=1.0,
            limit=limit
        )
    
    async def get_low_confidence_citations(
        self,
        workspace_id: UUID,
        confidence_threshold: float = 0.5,
        limit: int = 100
    ) -> List[Citation]:
        """
        Get low-confidence citations that might need review.
        
        Args:
            workspace_id: Workspace ID
            confidence_threshold: Maximum confidence score
            limit: Maximum results
            
        Returns:
            List of low-confidence citations
        """
        return await self.get_by_confidence_range(
            workspace_id=workspace_id,
            min_confidence=0.0,
            max_confidence=confidence_threshold,
            limit=limit
        )
    
    async def get_citation_stats(
        self,
        workspace_id: UUID
    ) -> Dict[str, Any]:
        """
        Get citation statistics for a workspace.
        
        Args:
            workspace_id: Workspace ID
            
        Returns:
            Dictionary with citation statistics
        """
        # Total count
        total_stmt = select(func.count(Citation.id)).join(
            Citation.chunk
        ).join(
            Citation.chunk.has(knowledge_item_id=Citation.chunk.knowledge_item_id)
        ).where(
            and_(
                Citation.chunk.has(
                    knowledge_item_id=Citation.chunk.knowledge_item_id
                ).has(workspace_id=workspace_id),
                Citation.deleted_at.is_(None)
            )
        )
        
        total_result = await self.session.execute(total_stmt)
        total_count = total_result.scalar() or 0
        
        # Count by source type
        source_type_stmt = select(
            Citation.source_type,
            func.count(Citation.id).label('count')
        ).join(
            Citation.chunk
        ).join(
            Citation.chunk.has(knowledge_item_id=Citation.chunk.knowledge_item_id)
        ).where(
            and_(
                Citation.chunk.has(
                    knowledge_item_id=Citation.chunk.knowledge_item_id
                ).has(workspace_id=workspace_id),
                Citation.deleted_at.is_(None)
            )
        ).group_by(Citation.source_type)
        
        source_type_result = await self.session.execute(source_type_stmt)
        source_type_counts = {row.source_type: row.count for row in source_type_result}
        
        # Average confidence
        confidence_stmt = select(func.avg(Citation.confidence)).join(
            Citation.chunk
        ).join(
            Citation.chunk.has(knowledge_item_id=Citation.chunk.knowledge_item_id)
        ).where(
            and_(
                Citation.chunk.has(
                    knowledge_item_id=Citation.chunk.knowledge_item_id
                ).has(workspace_id=workspace_id),
                Citation.deleted_at.is_(None)
            )
        )
        
        confidence_result = await self.session.execute(confidence_stmt)
        avg_confidence = confidence_result.scalar() or 0.0
        
        # Confidence distribution
        confidence_dist_stmt = select(
            func.case(
                (Citation.confidence >= 0.9, 'high'),
                (Citation.confidence >= 0.7, 'medium'),
                else_='low'
            ).label('confidence_level'),
            func.count(Citation.id).label('count')
        ).join(
            Citation.chunk
        ).join(
            Citation.chunk.has(knowledge_item_id=Citation.chunk.knowledge_item_id)
        ).where(
            and_(
                Citation.chunk.has(
                    knowledge_item_id=Citation.chunk.knowledge_item_id
                ).has(workspace_id=workspace_id),
                Citation.deleted_at.is_(None)
            )
        ).group_by('confidence_level')
        
        confidence_dist_result = await self.session.execute(confidence_dist_stmt)
        confidence_distribution = {row.confidence_level: row.count for row in confidence_dist_result}
        
        return {
            "workspace_id": str(workspace_id),
            "total_citations": total_count,
            "by_source_type": source_type_counts,
            "average_confidence": avg_confidence,
            "confidence_distribution": confidence_distribution,
            "generated_at": datetime.now(timezone.utc)
        }
    
    async def update_confidence(
        self,
        citation_id: UUID,
        confidence: float,
        updated_by: UUID
    ) -> Optional[Citation]:
        """
        Update citation confidence score.
        
        Args:
            citation_id: Citation ID
            confidence: New confidence score
            updated_by: User ID who made the update
            
        Returns:
            Updated citation if found
        """
        return await self.update_by_id(
            citation_id,
            confidence=confidence,
            updated_by=updated_by
        )
    
    async def bulk_update_confidence(
        self,
        citation_updates: List[Tuple[UUID, float, UUID]]
    ) -> int:
        """
        Bulk update confidence scores for multiple citations.
        
        Args:
            citation_updates: List of (citation_id, confidence, updated_by) tuples
            
        Returns:
            Number of citations updated
        """
        updated_count = 0
        
        for citation_id, confidence, updated_by in citation_updates:
            result = await self.update_confidence(
                citation_id=citation_id,
                confidence=confidence,
                updated_by=updated_by
            )
            if result:
                updated_count += 1
        
        return updated_count
