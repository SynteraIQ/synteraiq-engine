"""
SearchIQ - Hybrid search capabilities for knowledge items.

Provides advanced search functionality combining:
- Vector similarity search
- BM25 text search  
- Metadata filtering
- Faceted search
- Search suggestions
"""

from typing import Any, Dict, List, Optional, Tuple, Union
from uuid import UUID
from datetime import datetime, timezone
import logging

from core_platform.services.iq_framework.base.base_iq_service import BaseIQService
from core_platform.services.iq_framework.base.iq_service_protocols import ISearchIQ
from core_platform.repositories.knowledge import (
    KnowledgeItemRepository,
    ChunkRepository,
    CitationRepository
)
from core_platform.entities.knowledge.knowledge_item import KnowledgeItem
from core_platform.entities.knowledge.chunk import Chunk
from core_platform.entities.knowledge.citation import Citation
from core_platform.entities.enums import KnowledgeItemStatus, KnowledgeItemType

logger = logging.getLogger(__name__)

class SearchIQ(BaseIQService, ISearchIQ):
    """Hybrid search service for knowledge items"""
    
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
            raise ValueError("SearchIQ requires workspace_id and/or account_id")
        self.workspace_id = workspace_id
        self.account_id = account_id
        
        # Initialize repositories
        self.knowledge_item_repo = KnowledgeItemRepository(session)
        self.chunk_repo = ChunkRepository(session)
        self.citation_repo = CitationRepository(session)
        
        # Search configuration
        self.default_vector_weight = 0.7
        self.default_text_weight = 0.3
        self.default_similarity_threshold = 0.7
        self.default_max_results = 20
    
    def get_service_name(self) -> str:
        """Get the service name for this IQ service."""
        return "SearchIQ"
    
    async def process(
        self, 
        input_data: Any, 
        context: Any
    ) -> Any:
        """
        Process search input using the search method.
        
        Args:
            input_data: Search input data
            context: IQ operation context
            
        Returns:
            Search results
        """
        # Extract search parameters from input_data
        query = input_data.get("query", "") if isinstance(input_data, dict) else str(input_data)
        filters = input_data.get("filters", {}) if isinstance(input_data, dict) else {}
        search_type = input_data.get("search_type", "hybrid") if isinstance(input_data, dict) else "hybrid"
        max_results = input_data.get("max_results", 20) if isinstance(input_data, dict) else 20
        include_content = input_data.get("include_content", False) if isinstance(input_data, dict) else False
        
        # Call the search method
        return await self.search(
            query=query,
            filters=filters,
            search_type=search_type,
            max_results=max_results,
            include_content=include_content
        )
    
    async def search(
        self,
        query: str,
        filters: Optional[Dict[str, Any]] = None,
        search_type: str = "hybrid",
        max_results: int = 20,
        include_content: bool = False,
        include_citations: bool = False
    ) -> Dict[str, Any]:
        """
        Perform hybrid search on knowledge items.
        
        Args:
            query: Search query string
            filters: Optional filters (status, type, tags, attributes, date_range)
            search_type: Type of search ("hybrid", "vector", "text", "metadata")
            max_results: Maximum number of results
            include_content: Whether to include content snippets
            include_citations: Whether to include citations
            
        Returns:
            Search results with metadata
        """
        try:
            start_time = datetime.now(timezone.utc)
            
            # Parse and validate filters
            parsed_filters = self._parse_filters(filters or {})
            
            # Perform search based on type
            if search_type == "hybrid":
                results = await self._hybrid_search(
                    query=query,
                    filters=parsed_filters,
                    max_results=max_results,
                    include_content=include_content
                )
            elif search_type == "vector":
                results = await self._vector_search(
                    query=query,
                    filters=parsed_filters,
                    max_results=max_results,
                    include_content=include_content
                )
            elif search_type == "text":
                results = await self._text_search(
                    query=query,
                    filters=parsed_filters,
                    max_results=max_results,
                    include_content=include_content
                )
            elif search_type == "metadata":
                results = await self._metadata_search(
                    query=query,
                    filters=parsed_filters,
                    max_results=max_results
                )
            else:
                raise ValueError(f"Unsupported search type: {search_type}")
            
            # Add citations if requested
            if include_citations and results.get("items"):
                results["items"] = await self._add_citations_to_results(results["items"])
            
            # Calculate query time
            query_time_ms = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            
            return {
                "query": query,
                "search_type": search_type,
                "filters": parsed_filters,
                "results": results,
                "query_time_ms": query_time_ms,
                "total_found": results.get("total_count", 0),
                "returned_count": len(results.get("items", [])),
                "timestamp": start_time
            }
            
        except Exception as e:
            logger.error(f"Search failed: {e}", exc_info=True)
            return {
                "query": query,
                "search_type": search_type,
                "error": str(e),
                "results": {"items": [], "total_count": 0},
                "query_time_ms": 0,
                "timestamp": datetime.now(timezone.utc)
            }
    
    async def _hybrid_search(
        self,
        query: str,
        filters: Dict[str, Any],
        max_results: int,
        include_content: bool
    ) -> Dict[str, Any]:
        """Perform hybrid search combining vector and text search."""
        # TODO: Implement embedding generation for query
        # For now, use text search as fallback
        return await self._text_search(query, filters, max_results, include_content)
    
    async def _vector_search(
        self,
        query: str,
        filters: Dict[str, Any],
        max_results: int,
        include_content: bool
    ) -> Dict[str, Any]:
        """Perform vector similarity search."""
        # TODO: Implement vector search with embeddings
        # For now, return empty results
        return {
            "items": [],
            "total_count": 0,
            "search_method": "vector"
        }
    
    async def _text_search(
        self,
        query: str,
        filters: Dict[str, Any],
        max_results: int,
        include_content: bool
    ) -> Dict[str, Any]:
        """Perform full-text search."""
        try:
            # Search knowledge items by content
            knowledge_items = await self.knowledge_item_repo.search_by_content(
                search_term=query,
                workspace_id=self.workspace_id,
                account_id=self.account_id if self.workspace_id is None else None,
                status_filter=filters.get("status"),
                type_filter=filters.get("type"),
                limit=max_results
            )
            
            # Apply additional filters
            filtered_items = self._apply_filters(knowledge_items, filters)
            
            # Format results
            formatted_items = []
            for item in filtered_items:
                formatted_item = {
                    "id": item.id,
                    "type": item.type.value if item.type else None,
                    "title": item.title,
                    "summary": item.summary,
                    "status": item.status.value if item.status else None,
                    "tags": item.tags or [],
                    "attributes": item.attributes or {},
                    "created_at": item.created_at,
                    "updated_at": item.updated_at,
                    "relevance_score": 1.0  # TODO: Calculate actual relevance
                }
                
                if include_content:
                    # Get content snippets from chunks
                    chunks = await self.chunk_repo.get_by_knowledge_item(
                        knowledge_item_id=item.id,
                        include_embeddings=False,
                        limit=3
                    )
                    formatted_item["content_snippets"] = [
                        {
                            "text": chunk.text[:200] + "..." if len(chunk.text) > 200 else chunk.text,
                            "page": chunk.page_number,
                            "section": chunk.section
                        }
                        for chunk in chunks
                    ]
                
                formatted_items.append(formatted_item)
            
            return {
                "items": formatted_items,
                "total_count": len(formatted_items),
                "search_method": "text"
            }
            
        except Exception as e:
            logger.error(f"Text search failed: {e}", exc_info=True)
            return {
                "items": [],
                "total_count": 0,
                "search_method": "text",
                "error": str(e)
            }
    
    async def _metadata_search(
        self,
        query: str,
        filters: Dict[str, Any],
        max_results: int
    ) -> Dict[str, Any]:
        """Perform metadata-only search."""
        try:
            # Search by attributes if query looks like metadata
            if ":" in query:
                # Parse key:value format
                key, value = query.split(":", 1)
                attributes = {key.strip(): value.strip()}
                
                knowledge_items = await self.knowledge_item_repo.get_by_attributes(
                    attributes=attributes,
                    workspace_id=self.workspace_id,
                    account_id=self.account_id if self.workspace_id is None else None,
                    limit=max_results
                )
            else:
                # Search by tags
                knowledge_items = await self.knowledge_item_repo.get_by_tags(
                    workspace_id=self.workspace_id,
                    tags=[query],
                    match_all=False,
                    limit=max_results
                )
            
            # Apply additional filters
            filtered_items = self._apply_filters(knowledge_items, filters)
            
            # Format results
            formatted_items = [
                {
                    "id": item.id,
                    "type": item.type.value if item.type else None,
                    "title": item.title,
                    "summary": item.summary,
                    "status": item.status.value if item.status else None,
                    "tags": item.tags or [],
                    "attributes": item.attributes or {},
                    "created_at": item.created_at,
                    "updated_at": item.updated_at,
                    "relevance_score": 1.0
                }
                for item in filtered_items
            ]
            
            return {
                "items": formatted_items,
                "total_count": len(formatted_items),
                "search_method": "metadata"
            }
            
        except Exception as e:
            logger.error(f"Metadata search failed: {e}", exc_info=True)
            return {
                "items": [],
                "total_count": 0,
                "search_method": "metadata",
                "error": str(e)
            }
    
    async def _add_citations_to_results(self, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Add citations to search results."""
        for item in items:
            try:
                citations = await self.citation_repo.get_by_knowledge_item(
                    knowledge_item_id=item["id"],
                    include_metadata=True
                )
                
                item["citations"] = [
                    {
                        "id": citation.id,
                        "chunk_id": citation.chunk_id,
                        "page": citation.page,
                        "section": citation.section,
                        "anchor_start": citation.anchor_start,
                        "anchor_end": citation.anchor_end,
                        "confidence": citation.confidence,
                        "source_type": citation.source_type
                    }
                    for citation in citations
                ]
            except Exception as e:
                logger.warning(f"Failed to get citations for item {item['id']}: {e}")
                item["citations"] = []
        
        return items
    
    def _parse_filters(self, filters: Dict[str, Any]) -> Dict[str, Any]:
        """Parse and validate search filters."""
        parsed = {}
        
        # Status filter
        if "status" in filters:
            status_values = filters["status"]
            if isinstance(status_values, list):
                parsed["status"] = [KnowledgeItemStatus(s) for s in status_values if s in [s.value for s in KnowledgeItemStatus]]
            elif isinstance(status_values, str):
                if status_values in [s.value for s in KnowledgeItemStatus]:
                    parsed["status"] = KnowledgeItemStatus(status_values)
        
        # Type filter
        if "type" in filters:
            type_values = filters["type"]
            if isinstance(type_values, list):
                parsed["type"] = [KnowledgeItemType(t) for t in type_values if t in [t.value for t in KnowledgeItemType]]
            elif isinstance(type_values, str):
                if type_values in [t.value for t in KnowledgeItemType]:
                    parsed["type"] = KnowledgeItemType(type_values)
        
        # Tags filter
        if "tags" in filters:
            parsed["tags"] = filters["tags"] if isinstance(filters["tags"], list) else [filters["tags"]]
        
        # Attributes filter
        if "attributes" in filters:
            parsed["attributes"] = filters["attributes"]
        
        # Date range filter
        if "date_range" in filters:
            date_range = filters["date_range"]
            if isinstance(date_range, dict):
                parsed["date_from"] = date_range.get("from")
                parsed["date_to"] = date_range.get("to")
        
        return parsed
    
    def _apply_filters(self, items: List[KnowledgeItem], filters: Dict[str, Any]) -> List[KnowledgeItem]:
        """Apply additional filters to search results."""
        filtered_items = items
        
        # Apply tag filters
        if "tags" in filters:
            tag_filter = set(filters["tags"])
            filtered_items = [
                item for item in filtered_items
                if item.tags and any(tag in item.tags for tag in tag_filter)
            ]
        
        # Apply date range filters
        if "date_from" in filters or "date_to" in filters:
            date_from = filters.get("date_from")
            date_to = filters.get("date_to")
            
            filtered_items = [
                item for item in filtered_items
                if (not date_from or item.created_at >= datetime.fromisoformat(date_from.replace('Z', '+00:00'))) and
                   (not date_to or item.created_at <= datetime.fromisoformat(date_to.replace('Z', '+00:00')))
            ]
        
        return filtered_items
    
    async def get_search_suggestions(
        self,
        query: str,
        max_suggestions: int = 10
    ) -> List[str]:
        """
        Get search suggestions based on query.
        
        Args:
            query: Partial query string
            max_suggestions: Maximum number of suggestions
            
        Returns:
            List of search suggestions
        """
        try:
            # Get popular queries that start with the input
            # TODO: Implement proper suggestion logic using telemetry data
            # For now, return basic suggestions based on existing content
            
            suggestions = []
            
            # Get suggestions from knowledge item titles
            knowledge_items = await self.knowledge_item_repo.search_by_content(
                search_term=query,
                workspace_id=self.workspace_id,
                account_id=self.account_id if self.workspace_id is None else None,
                limit=max_suggestions
            )
            
            for item in knowledge_items:
                if item.title and query.lower() in item.title.lower():
                    suggestions.append(item.title)
            
            # Get suggestions from tags
            if len(suggestions) < max_suggestions:
                # TODO: Implement tag-based suggestions
                pass
            
            return suggestions[:max_suggestions]
            
        except Exception as e:
            logger.error(f"Failed to get search suggestions: {e}", exc_info=True)
            return []
    
    async def get_available_filters(self) -> Dict[str, Any]:
        """
        Get available filter options for search.
        
        Returns:
            Dictionary with available filter options
        """
        try:
            # Get filter options from workspace data
            stats = await self.knowledge_item_repo.get_workspace_stats(
                workspace_id=self.workspace_id,
                account_id=self.account_id if self.workspace_id is None else None,
            )
            
            return {
                "status_options": list(KnowledgeItemStatus),
                "type_options": list(KnowledgeItemType),
                "available_tags": [],  # TODO: Get from actual data
                "date_range": {
                    "earliest": None,  # TODO: Get from actual data
                    "latest": None
                },
                "workspace_stats": stats
            }
            
        except Exception as e:
            logger.error(f"Failed to get available filters: {e}", exc_info=True)
            return {
                "status_options": list(KnowledgeItemStatus),
                "type_options": list(KnowledgeItemType),
                "available_tags": [],
                "date_range": {"earliest": None, "latest": None},
                "workspace_stats": {}
            }
