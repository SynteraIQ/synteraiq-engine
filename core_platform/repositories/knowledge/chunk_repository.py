"""
Chunk Repository - Data access layer for text chunks with embeddings
"""

from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy import select, and_, or_, func, desc, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.dialects.postgresql import array

from core_platform.entities.knowledge.chunk import Chunk
from core_platform.repositories.base_repository import BaseRepository

class ChunkRepository(BaseRepository[Chunk]):
    """Repository for chunk data operations with vector search capabilities"""
    
    def __init__(self, session: AsyncSession):
        super().__init__(Chunk, session)
    
    async def get_by_knowledge_item_id(
        self,
        knowledge_item_id: UUID
    ) -> List[Chunk]:
        """
        Get all chunks for a knowledge item.
        
        Args:
            knowledge_item_id: Knowledge item ID
            
        Returns:
            List of chunks
        """
        return await self.get_by_knowledge_item(knowledge_item_id)
    
    async def get_by_knowledge_item(
        self,
        knowledge_item_id: UUID,
        include_embeddings: bool = False,
        limit: int = 1000,
        offset: int = 0
    ) -> List[Chunk]:
        """
        Get chunks for a knowledge item.
        
        Args:
            knowledge_item_id: Knowledge item ID
            include_embeddings: Whether to include embedding vectors
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of chunks
        """
        stmt = select(Chunk).where(
            and_(
                Chunk.knowledge_item_id == knowledge_item_id,
                Chunk.deleted_at.is_(None)
            )
        ).order_by(Chunk.chunk_index)
        
        if not include_embeddings:
            # Exclude embedding column for performance
            stmt = stmt.options(selectinload(Chunk.embedding).load_only())
        
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_by_page_range(
        self,
        knowledge_item_id: UUID,
        start_page: int,
        end_page: int,
        include_embeddings: bool = False
    ) -> List[Chunk]:
        """
        Get chunks within a specific page range.
        
        Args:
            knowledge_item_id: Knowledge item ID
            start_page: Start page number
            end_page: End page number
            include_embeddings: Whether to include embedding vectors
            
        Returns:
            List of chunks in the page range
        """
        stmt = select(Chunk).where(
            and_(
                Chunk.knowledge_item_id == knowledge_item_id,
                Chunk.page_number >= start_page,
                Chunk.page_number <= end_page,
                Chunk.deleted_at.is_(None)
            )
        ).order_by(Chunk.chunk_index)
        
        if not include_embeddings:
            stmt = stmt.options(selectinload(Chunk.embedding).load_only())
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_by_section(
        self,
        knowledge_item_id: UUID,
        section: str,
        include_embeddings: bool = False
    ) -> List[Chunk]:
        """
        Get chunks by section name.
        
        Args:
            knowledge_item_id: Knowledge item ID
            section: Section name
            include_embeddings: Whether to include embedding vectors
            
        Returns:
            List of chunks in the section
        """
        stmt = select(Chunk).where(
            and_(
                Chunk.knowledge_item_id == knowledge_item_id,
                Chunk.section == section,
                Chunk.deleted_at.is_(None)
            )
        ).order_by(Chunk.chunk_index)
        
        if not include_embeddings:
            stmt = stmt.options(selectinload(Chunk.embedding).load_only())
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def vector_search(
        self,
        workspace_id: UUID,
        query_embedding: List[float],
        limit: int = 10,
        similarity_threshold: float = 0.7,
        knowledge_item_ids: Optional[List[UUID]] = None,
        page_filter: Optional[Tuple[int, int]] = None
    ) -> List[Tuple[Chunk, float]]:
        """
        Perform vector similarity search on chunks.
        
        Args:
            workspace_id: Workspace ID for filtering
            query_embedding: Query embedding vector
            limit: Maximum results
            similarity_threshold: Minimum similarity score
            knowledge_item_ids: Optional list of knowledge item IDs to search
            page_filter: Optional (start_page, end_page) tuple
            
        Returns:
            List of (chunk, similarity_score) tuples
        """
        # Build the vector search query
        stmt = select(
            Chunk,
            func.cosine_similarity(Chunk.embedding, array(query_embedding)).label('similarity')
        ).join(
            Chunk.knowledge_item
        ).where(
            and_(
                Chunk.knowledge_item.has(workspace_id=workspace_id),
                Chunk.deleted_at.is_(None),
                func.cosine_similarity(Chunk.embedding, array(query_embedding)) >= similarity_threshold
            )
        )
        
        # Add knowledge item filter if provided
        if knowledge_item_ids:
            stmt = stmt.where(Chunk.knowledge_item_id.in_(knowledge_item_ids))
        
        # Add page filter if provided
        if page_filter:
            start_page, end_page = page_filter
            stmt = stmt.where(
                and_(
                    Chunk.page_number >= start_page,
                    Chunk.page_number <= end_page
                )
            )
        
        # Order by similarity and limit results
        stmt = stmt.order_by(desc('similarity')).limit(limit)
        
        result = await self.session.execute(stmt)
        return [(row.Chunk, row.similarity) for row in result]
    
    async def hybrid_search(
        self,
        workspace_id: UUID,
        query_text: str,
        query_embedding: List[float],
        limit: int = 10,
        vector_weight: float = 0.7,
        text_weight: float = 0.3,
        knowledge_item_ids: Optional[List[UUID]] = None
    ) -> List[Tuple[Chunk, float]]:
        """
        Perform hybrid search combining text search and vector similarity.
        
        Args:
            workspace_id: Workspace ID for filtering
            query_text: Text query for BM25-style search
            query_embedding: Query embedding vector
            limit: Maximum results
            vector_weight: Weight for vector similarity (0-1)
            text_weight: Weight for text similarity (0-1)
            knowledge_item_ids: Optional list of knowledge item IDs to search
            
        Returns:
            List of (chunk, combined_score) tuples
        """
        # Build hybrid search query
        stmt = select(
            Chunk,
            (
                vector_weight * func.cosine_similarity(Chunk.embedding, array(query_embedding)) +
                text_weight * func.to_tsvector('english', Chunk.text).match(func.plainto_tsquery('english', query_text))
            ).label('combined_score')
        ).join(
            Chunk.knowledge_item
        ).where(
            and_(
                Chunk.knowledge_item.has(workspace_id=workspace_id),
                Chunk.deleted_at.is_(None)
            )
        )
        
        # Add knowledge item filter if provided
        if knowledge_item_ids:
            stmt = stmt.where(Chunk.knowledge_item_id.in_(knowledge_item_ids))
        
        # Order by combined score and limit results
        stmt = stmt.order_by(desc('combined_score')).limit(limit)
        
        result = await self.session.execute(stmt)
        return [(row.Chunk, row.combined_score) for row in result]
    
    async def text_search(
        self,
        workspace_id: UUID,
        query_text: str,
        limit: int = 50,
        offset: int = 0,
        knowledge_item_ids: Optional[List[UUID]] = None
    ) -> List[Chunk]:
        """
        Perform full-text search on chunk content.
        
        Args:
            workspace_id: Workspace ID for filtering
            query_text: Text query
            limit: Maximum results
            offset: Result offset
            knowledge_item_ids: Optional list of knowledge item IDs to search
            
        Returns:
            List of matching chunks
        """
        stmt = select(Chunk).join(
            Chunk.knowledge_item
        ).where(
            and_(
                Chunk.knowledge_item.has(workspace_id=workspace_id),
                Chunk.deleted_at.is_(None),
                or_(
                    Chunk.text.ilike(f"%{query_text}%"),
                    Chunk.title.ilike(f"%{query_text}%")
                )
            )
        )
        
        # Add knowledge item filter if provided
        if knowledge_item_ids:
            stmt = stmt.where(Chunk.knowledge_item_id.in_(knowledge_item_ids))
        
        stmt = stmt.order_by(desc(Chunk.updated_at))
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_by_metadata(
        self,
        workspace_id: UUID,
        metadata_filters: Dict[str, Any],
        limit: int = 100,
        offset: int = 0
    ) -> List[Chunk]:
        """
        Get chunks by metadata filters.
        
        Args:
            workspace_id: Workspace ID
            metadata_filters: Dictionary of metadata filters
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of matching chunks
        """
        stmt = select(Chunk).join(
            Chunk.knowledge_item
        ).where(
            and_(
                Chunk.knowledge_item.has(workspace_id=workspace_id),
                Chunk.deleted_at.is_(None)
            )
        )
        
        # Add JSONB metadata filters
        for key, value in metadata_filters.items():
            stmt = stmt.where(
                Chunk.chunk_metadata.op('->>')(key) == str(value)
            )
        
        stmt = stmt.order_by(desc(Chunk.created_at))
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_embedding_stats(
        self,
        workspace_id: UUID
    ) -> Dict[str, Any]:
        """
        Get statistics about embeddings in a workspace.
        
        Args:
            workspace_id: Workspace ID
            
        Returns:
            Dictionary with embedding statistics
        """
        # Count chunks with and without embeddings
        total_stmt = select(func.count(Chunk.id)).join(
            Chunk.knowledge_item
        ).where(
            and_(
                Chunk.knowledge_item.has(workspace_id=workspace_id),
                Chunk.deleted_at.is_(None)
            )
        )
        
        embedded_stmt = select(func.count(Chunk.id)).join(
            Chunk.knowledge_item
        ).where(
            and_(
                Chunk.knowledge_item.has(workspace_id=workspace_id),
                Chunk.embedding.isnot(None),
                Chunk.deleted_at.is_(None)
            )
        )
        
        total_result = await self.session.execute(total_stmt)
        embedded_result = await self.session.execute(embedded_stmt)
        
        total_count = total_result.scalar() or 0
        embedded_count = embedded_result.scalar() or 0
        
        # Get embedding dimensions (assuming all embeddings have same dimension)
        dim_stmt = select(func.array_length(Chunk.embedding, 1)).join(
            Chunk.knowledge_item
        ).where(
            and_(
                Chunk.knowledge_item.has(workspace_id=workspace_id),
                Chunk.embedding.isnot(None),
                Chunk.deleted_at.is_(None)
            )
        ).limit(1)
        
        dim_result = await self.session.execute(dim_stmt)
        embedding_dimension = dim_result.scalar()
        
        return {
            "workspace_id": str(workspace_id),
            "total_chunks": total_count,
            "embedded_chunks": embedded_count,
            "embedding_coverage": embedded_count / total_count if total_count > 0 else 0,
            "embedding_dimension": embedding_dimension,
            "generated_at": datetime.now(timezone.utc)
        }
    
    async def update_embedding(
        self,
        chunk_id: UUID,
        embedding: List[float],
        model_name: str,
        model_version: Optional[str] = None
    ) -> Optional[Chunk]:
        """
        Update chunk embedding.
        
        Args:
            chunk_id: Chunk ID
            embedding: New embedding vector
            model_name: Model used to generate embedding
            model_version: Optional model version
            
        Returns:
            Updated chunk if found
        """
        update_data = {
            "embedding": embedding,
            "embedding_model": model_name,
            "updated_at": datetime.now(timezone.utc)
        }
        
        if model_version:
            update_data["embedding_model_version"] = model_version
        
        return await self.update_by_id(chunk_id, **update_data)
    
    async def get_chunks_needing_embeddings(
        self,
        workspace_id: UUID,
        limit: int = 100
    ) -> List[Chunk]:
        """
        Get chunks that need embeddings generated.
        
        Args:
            workspace_id: Workspace ID
            limit: Maximum results
            
        Returns:
            List of chunks without embeddings
        """
        stmt = select(Chunk).join(
            Chunk.knowledge_item
        ).where(
            and_(
                Chunk.knowledge_item.has(workspace_id=workspace_id),
                Chunk.embedding.is_(None),
                Chunk.deleted_at.is_(None)
            )
        ).order_by(Chunk.created_at).limit(limit)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def bulk_update_embeddings(
        self,
        chunk_embeddings: List[Tuple[UUID, List[float], str, Optional[str]]]
    ) -> int:
        """
        Bulk update embeddings for multiple chunks.
        
        Args:
            chunk_embeddings: List of (chunk_id, embedding, model_name, model_version) tuples
            
        Returns:
            Number of chunks updated
        """
        updated_count = 0
        
        for chunk_id, embedding, model_name, model_version in chunk_embeddings:
            result = await self.update_embedding(
                chunk_id=chunk_id,
                embedding=embedding,
                model_name=model_name,
                model_version=model_version
            )
            if result:
                updated_count += 1
        
        return updated_count
