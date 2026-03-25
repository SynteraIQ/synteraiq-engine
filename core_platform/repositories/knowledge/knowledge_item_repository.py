"""
KnowledgeItem Repository - Data access layer for knowledge items
"""

from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy import select, and_, or_, func, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload

from core_platform.entities.knowledge.knowledge_item import KnowledgeItem
from core_platform.entities.core.workspace import Workspace
from core_platform.entities.core.memberships import AccountMembership
from core_platform.entities.enums import KnowledgeItemType, KnowledgeItemStatus, KnowledgeItemSource
from core_platform.repositories.base_repository import BaseRepository
from core_platform.utils.search import build_tokenized_search


def knowledge_item_workspace_or_account_scope(
    workspace_id: Optional[UUID],
    account_id: Optional[UUID],
):
    """
    Scope knowledge items to one workspace, or to an entire account (all workspaces
    plus account-level rows with workspace_id NULL owned by account members).
    """
    if workspace_id is not None:
        return KnowledgeItem.workspace_id == workspace_id
    if account_id is None:
        raise ValueError("account_id is required when workspace_id is None")
    ws_subq = select(Workspace.id).where(Workspace.account_id == account_id)
    owners_subq = select(AccountMembership.user_id).where(
        and_(
            AccountMembership.account_id == account_id,
            AccountMembership.deleted_at.is_(None),
        )
    )
    return or_(
        KnowledgeItem.workspace_id.in_(ws_subq),
        and_(KnowledgeItem.workspace_id.is_(None), KnowledgeItem.owner_id.in_(owners_subq)),
    )


class KnowledgeItemRepository(BaseRepository[KnowledgeItem]):
    """Repository for knowledge item data operations"""
    
    def __init__(self, session: AsyncSession):
        super().__init__(KnowledgeItem, session)
    
    async def get_by_id_with_relations(
        self, 
        item_id: UUID,
        include_blobs: bool = True,
        include_chunks: bool = False,
        include_reviews: bool = False
    ) -> Optional[KnowledgeItem]:
        """
        Get knowledge item by ID with optional relationships.
        
        Args:
            item_id: Knowledge item ID
            include_blobs: Include content blobs
            include_chunks: Include chunks
            include_reviews: Include reviews
            
        Returns:
            Knowledge item with relationships if found
        """
        stmt = select(KnowledgeItem).where(KnowledgeItem.id == item_id)
        
        # Add relationship loading
        if include_blobs:
            stmt = stmt.options(selectinload(KnowledgeItem.content_blobs))
        if include_chunks:
            stmt = stmt.options(selectinload(KnowledgeItem.chunks))
        if include_reviews:
            stmt = stmt.options(selectinload(KnowledgeItem.reviews))
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_by_workspace(
        self,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None,
        status_filter: Optional[KnowledgeItemStatus] = None,
        type_filter: Optional[KnowledgeItemType] = None,
        source_filter: Optional[KnowledgeItemSource] = None,
        tags_filter: Optional[List[str]] = None,
        topics_filter: Optional[List[str]] = None,
        search_query: Optional[str] = None,
        department_ids_filter: Optional[List[UUID]] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[KnowledgeItem]:
        """
        Get knowledge items by workspace with filters and optional search.

        Args:
            workspace_id: Workspace ID (if set, limits to that workspace)
            account_id: Account ID (required when workspace_id is None — all workspaces in account)
            status_filter: Optional status filter
            type_filter: Optional type filter
            source_filter: Optional source filter
            tags_filter: Optional tags filter (array of tag strings)
            topics_filter: Optional topics filter (array of topic strings)
            search_query: Optional search query for title, summary, and tags
            department_ids_filter: Optional department IDs filter (array of UUIDs)
            limit: Maximum results
            offset: Result offset

        Returns:
            List of knowledge items
        """
        scope = knowledge_item_workspace_or_account_scope(workspace_id, account_id)
        stmt = select(KnowledgeItem).where(
            and_(
                scope,
                KnowledgeItem.deleted_at.is_(None)
            )
        )
        
        if status_filter:
            stmt = stmt.where(KnowledgeItem.status == status_filter)
        if type_filter:
            stmt = stmt.where(KnowledgeItem.type == type_filter)
        if source_filter:
            stmt = stmt.where(KnowledgeItem.source == source_filter)
        
        # Add tags filtering
        if tags_filter:
            # Filter by tags using PostgreSQL array operations
            tag_conditions = []
            for tag in tags_filter:
                tag_conditions.append(
                    func.array_to_string(KnowledgeItem.tags, ',').ilike(f'%{tag}%')
                )
            if tag_conditions:
                stmt = stmt.where(or_(*tag_conditions))

        # Add department_ids filtering
        if department_ids_filter:
            stmt = stmt.where(KnowledgeItem.department_id.in_(department_ids_filter))

        # Add topics filtering
        if topics_filter:
            # Filter by topics using PostgreSQL array operations
            topic_conditions = []
            for topic in topics_filter:
                topic_conditions.append(
                    func.array_to_string(KnowledgeItem.topics, ',').ilike(f'%{topic}%')
                )
            if topic_conditions:
                stmt = stmt.where(or_(*topic_conditions))

        # Add search query filtering - tokenized multi-word search
        if search_query:
            # Build tokenized search for text columns
            search_filter = build_tokenized_search(
                search_term=search_query,
                columns=[KnowledgeItem.title, KnowledgeItem.summary],
                match_all=True
            )
            if search_filter is not None:
                stmt = stmt.where(search_filter)

        stmt = stmt.order_by(desc(KnowledgeItem.created_at))
        stmt = stmt.limit(limit).offset(offset)

        # Load department relationship
        stmt = stmt.options(selectinload(KnowledgeItem.department))

        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def search_by_content(
        self,
        search_term: str,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None,
        status_filter: Optional[KnowledgeItemStatus] = None,
        type_filter: Optional[KnowledgeItemType] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[KnowledgeItem]:
        """
        Search knowledge items by title, summary, or tags.
        
        Args:
            search_term: Search term
            workspace_id: Workspace ID (optional if account_id set)
            account_id: Account ID when listing across the account
            status_filter: Optional status filter
            type_filter: Optional type filter
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of matching knowledge items
        """
        # Build tokenized search for text columns
        search_filter = build_tokenized_search(
            search_term=search_term,
            columns=[KnowledgeItem.title, KnowledgeItem.summary],
            match_all=True
        )

        scope = knowledge_item_workspace_or_account_scope(workspace_id, account_id)
        base_conditions = [
            scope,
            KnowledgeItem.deleted_at.is_(None)
        ]
        if search_filter is not None:
            base_conditions.append(search_filter)

        stmt = select(KnowledgeItem).where(and_(*base_conditions))
        
        if status_filter:
            stmt = stmt.where(KnowledgeItem.status == status_filter)
        if type_filter:
            stmt = stmt.where(KnowledgeItem.type == type_filter)
        
        stmt = stmt.order_by(desc(KnowledgeItem.updated_at))
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_by_tags(
        self,
        workspace_id: UUID,
        tags: List[str],
        match_all: bool = False,
        limit: int = 50,
        offset: int = 0
    ) -> List[KnowledgeItem]:
        """
        Get knowledge items by tags.
        
        Args:
            workspace_id: Workspace ID
            tags: List of tags to search for
            match_all: If True, item must have all tags; if False, any tag
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of matching knowledge items
        """
        stmt = select(KnowledgeItem).where(
            and_(
                KnowledgeItem.workspace_id == workspace_id,
                KnowledgeItem.deleted_at.is_(None)
            )
        )
        
        if match_all:
            # Item must contain all tags
            for tag in tags:
                stmt = stmt.where(KnowledgeItem.tags.op('?')(tag))
        else:
            # Item must contain any tag
            tag_conditions = [KnowledgeItem.tags.op('?')(tag) for tag in tags]
            stmt = stmt.where(or_(*tag_conditions))
        
        stmt = stmt.order_by(desc(KnowledgeItem.updated_at))
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_by_attributes(
        self,
        attributes: Dict[str, Any],
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[KnowledgeItem]:
        """
        Get knowledge items by JSONB attributes.
        
        Args:
            attributes: Dictionary of attribute filters
            workspace_id: Workspace ID (optional if account_id set)
            account_id: Account ID when listing across the account
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of matching knowledge items
        """
        scope = knowledge_item_workspace_or_account_scope(workspace_id, account_id)
        stmt = select(KnowledgeItem).where(
            and_(
                scope,
                KnowledgeItem.deleted_at.is_(None)
            )
        )
        
        # Add JSONB attribute filters
        for key, value in attributes.items():
            stmt = stmt.where(
                KnowledgeItem.attributes.op('->>')(key) == str(value)
            )
        
        stmt = stmt.order_by(desc(KnowledgeItem.updated_at))
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_by_status(
        self,
        status: KnowledgeItemStatus,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[KnowledgeItem]:
        """
        Get knowledge items by status.
        
        Args:
            status: Status to filter by
            workspace_id: Workspace ID (optional if account_id set)
            account_id: Account ID when listing across the account
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of knowledge items with the specified status
        """
        return await self.get_by_workspace(
            workspace_id=workspace_id,
            account_id=account_id,
            status_filter=status,
            limit=limit,
            offset=offset
        )
    
    async def get_ready_for_processing(
        self,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None,
        limit: int = 10
    ) -> List[KnowledgeItem]:
        """
        Get knowledge items ready for processing (parsed status).
        
        Args:
            workspace_id: Workspace ID (optional if account_id set)
            account_id: Account ID when listing across the account
            limit: Maximum results
            
        Returns:
            List of knowledge items ready for processing
        """
        return await self.get_by_status(
            workspace_id=workspace_id,
            account_id=account_id,
            status=KnowledgeItemStatus.PARSED,
            limit=limit
        )
    
    async def get_published_items(
        self,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[KnowledgeItem]:
        """
        Get published knowledge items.
        
        Args:
            workspace_id: Workspace ID (optional if account_id set)
            account_id: Account ID when listing across the account
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of published knowledge items
        """
        return await self.get_by_status(
            workspace_id=workspace_id,
            account_id=account_id,
            status=KnowledgeItemStatus.PUBLISHED,
            limit=limit,
            offset=offset
        )
    
    async def update_status(
        self,
        item_id: UUID,
        status: KnowledgeItemStatus,
        updated_by: UUID
    ) -> Optional[KnowledgeItem]:
        """
        Update knowledge item status.
        
        Args:
            item_id: Knowledge item ID
            status: New status
            updated_by: User ID who made the update
            
        Returns:
            Updated knowledge item if found
        """
        return await self.update_by_id(
            item_id,
            status=status,
            updated_by=updated_by
        )
    
    async def add_tags(
        self,
        item_id: UUID,
        tags: List[str],
        updated_by: UUID
    ) -> Optional[KnowledgeItem]:
        """
        Add tags to a knowledge item.
        
        Args:
            item_id: Knowledge item ID
            tags: Tags to add
            updated_by: User ID who made the update
            
        Returns:
            Updated knowledge item if found
        """
        item = await self.get_by_id(item_id)
        if not item:
            return None
        
        # Merge with existing tags
        existing_tags = item.tags or []
        new_tags = list(set(existing_tags + tags))
        
        return await self.update_by_id(
            item_id,
            tags=new_tags,
            updated_by=updated_by
        )
    
    async def remove_tags(
        self,
        item_id: UUID,
        tags: List[str],
        updated_by: UUID
    ) -> Optional[KnowledgeItem]:
        """
        Remove tags from a knowledge item.
        
        Args:
            item_id: Knowledge item ID
            tags: Tags to remove
            updated_by: User ID who made the update
            
        Returns:
            Updated knowledge item if found
        """
        item = await self.get_by_id(item_id)
        if not item:
            return None
        
        # Remove specified tags
        existing_tags = item.tags or []
        new_tags = [tag for tag in existing_tags if tag not in tags]
        
        return await self.update_by_id(
            item_id,
            tags=new_tags,
            updated_by=updated_by
        )
    
    async def get_lineage(
        self,
        item_id: UUID
    ) -> Dict[str, Any]:
        """
        Get the lineage (derived_from and derived_items) of a knowledge item.
        
        Args:
            item_id: Knowledge item ID
            
        Returns:
            Dictionary with lineage information
        """
        item = await self.get_by_id(item_id)
        if not item:
            return {}
        
        # Get parent item if exists
        parent = None
        if item.derived_from_id:
            parent = await self.get_by_id(item.derived_from_id)
        
        # Get derived items
        derived_stmt = select(KnowledgeItem).where(
            KnowledgeItem.derived_from_id == item_id
        )
        derived_result = await self.session.execute(derived_stmt)
        derived_items = list(derived_result.scalars().all())
        
        return {
            "item": item,
            "parent": parent,
            "derived_items": derived_items,
            "lineage_depth": await self._calculate_lineage_depth(item_id)
        }
    
    async def _calculate_lineage_depth(self, item_id: UUID) -> int:
        """Calculate the depth of lineage for an item."""
        depth = 0
        current_id = item_id
        
        while current_id:
            item = await self.get_by_id(current_id)
            if not item or not item.derived_from_id:
                break
            current_id = item.derived_from_id
            depth += 1
            
            # Prevent infinite loops
            if depth > 100:
                break
        
        return depth
    
    async def count_by_workspace(
        self,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None,
        status_filter: Optional[KnowledgeItemStatus] = None,
        type_filter: Optional[KnowledgeItemType] = None,
        tags_filter: Optional[List[str]] = None,
        topics_filter: Optional[List[str]] = None,
        search_query: Optional[str] = None,
        department_ids_filter: Optional[List[UUID]] = None
    ) -> int:
        """
        Count knowledge items in a workspace (or account) with filters.

        Args:
            workspace_id: Workspace ID (if set, limits to that workspace)
            account_id: Account ID (required when workspace_id is None)
            status_filter: Optional status filter
            type_filter: Optional type filter
            tags_filter: Optional tags filter (array of tag strings)
            topics_filter: Optional topics filter (array of topic strings)
            search_query: Optional search query for title, summary, and tags
            department_ids_filter: Optional department IDs filter (array of UUIDs)

        Returns:
            Count of knowledge items
        """
        scope = knowledge_item_workspace_or_account_scope(workspace_id, account_id)
        stmt = select(func.count(KnowledgeItem.id)).where(
            and_(
                scope,
                KnowledgeItem.deleted_at.is_(None)
            )
        )

        if status_filter:
            stmt = stmt.where(KnowledgeItem.status == status_filter)
        if type_filter:
            stmt = stmt.where(KnowledgeItem.type == type_filter)

        # Add tags filtering
        if tags_filter:
            tag_conditions = []
            for tag in tags_filter:
                tag_conditions.append(
                    func.array_to_string(KnowledgeItem.tags, ',').ilike(f'%{tag}%')
                )
            if tag_conditions:
                stmt = stmt.where(or_(*tag_conditions))

        # Add department_ids filtering
        if department_ids_filter:
            stmt = stmt.where(KnowledgeItem.department_id.in_(department_ids_filter))

        # Add topics filtering
        if topics_filter:
            topic_conditions = []
            for topic in topics_filter:
                topic_conditions.append(
                    func.array_to_string(KnowledgeItem.topics, ',').ilike(f'%{topic}%')
                )
            if topic_conditions:
                stmt = stmt.where(or_(*topic_conditions))

        # Add search query filtering - tokenized multi-word search
        if search_query:
            search_filter = build_tokenized_search(
                search_term=search_query,
                columns=[KnowledgeItem.title, KnowledgeItem.summary],
                match_all=True
            )
            if search_filter is not None:
                stmt = stmt.where(search_filter)

        result = await self.session.execute(stmt)
        return result.scalar() or 0
    
    async def get_workspace_stats(
        self,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None,
    ) -> Dict[str, Any]:
        """
        Get statistics for knowledge items in a workspace or account.
        
        Args:
            workspace_id: Workspace ID (optional if account_id set)
            account_id: Account ID when aggregating across the account
            
        Returns:
            Dictionary with statistics
        """
        # Count by status
        status_counts = {}
        for status in KnowledgeItemStatus:
            count = await self.count_by_workspace(
                workspace_id=workspace_id,
                account_id=account_id,
                status_filter=status
            )
            status_counts[status.value] = count
        
        # Count by type
        type_counts = {}
        for item_type in KnowledgeItemType:
            count = await self.count_by_workspace(
                workspace_id=workspace_id,
                account_id=account_id,
                type_filter=item_type
            )
            type_counts[item_type.value] = count
        
        total_count = await self.count_by_workspace(workspace_id=workspace_id, account_id=account_id)
        
        ws_key = str(workspace_id) if workspace_id else None
        return {
            "workspace_id": ws_key,
            "account_id": str(account_id) if account_id else None,
            "total_items": total_count,
            "by_status": status_counts,
            "by_type": type_counts,
            "generated_at": datetime.now(timezone.utc)
        }
