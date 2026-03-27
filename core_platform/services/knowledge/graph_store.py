"""
GraphStore abstraction: Postgres implementation today; Neo4j can implement the same protocol later.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Optional, Protocol, Set, Tuple, runtime_checkable
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.knowledge.graph_repository import KnowledgeGraphRepository


@runtime_checkable
class GraphStore(Protocol):
    async def delete_by_knowledge_item_id(self, knowledge_item_id: UUID) -> None: ...

    async def document_graph_payload(
        self,
        knowledge_item_id: UUID,
        *,
        node_limit: int = 200,
        edge_limit: int = 500,
        offset_nodes: int = 0,
        entity_type: Optional[str] = None,
        min_confidence: Optional[float] = None,
    ) -> Dict[str, Any]: ...

    async def stats(self, knowledge_item_id: UUID) -> Dict[str, Any]: ...

    async def expand_from_entity_ids(
        self,
        seed_entity_ids: Set[UUID],
        knowledge_item_ids: List[UUID],
        max_hops: int = 2,
        min_confidence: Optional[float] = 0.35,
    ) -> Tuple[Set[UUID], List[Any], List[Any]]: ...


class PostgresGraphStore:
    """Postgres-backed GraphStore using KnowledgeGraphRepository."""

    def __init__(self, session: AsyncSession):
        self._repo = KnowledgeGraphRepository(session)

    async def delete_by_knowledge_item_id(self, knowledge_item_id: UUID) -> None:
        await self._repo.delete_by_knowledge_item_id(knowledge_item_id)

    async def document_graph_payload(
        self,
        knowledge_item_id: UUID,
        *,
        node_limit: int = 200,
        edge_limit: int = 500,
        offset_nodes: int = 0,
        entity_type: Optional[str] = None,
        min_confidence: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Build nodes/edges so the graph stays connected: entities are taken from
        relation endpoints (not an arbitrary label-sorted slice), then trimmed
        by degree if over node_limit. If there are no relations, fall back to
        listing entities with offset/limit (isolated nodes only).
        """
        relations = await self._repo.list_relations_for_document(
            knowledge_item_id,
            limit=edge_limit,
            offset=offset_nodes,
            min_confidence=min_confidence,
        )

        if not relations:
            entities = await self._repo.list_entities_for_document(
                knowledge_item_id,
                limit=node_limit,
                offset=offset_nodes,
                entity_type=entity_type,
            )
            chunk_ids = list({e.source_chunk_id for e in entities if e.source_chunk_id})
            pages_by_chunk = await self._repo.get_chunk_pages_by_ids(chunk_ids)
            nodes = [
                {
                    "id": str(e.id),
                    "label": e.label,
                    "entity_type": e.entity_type,
                    "canonical_key": e.canonical_key,
                    "properties": e.properties or {},
                    "source_chunk_id": str(e.source_chunk_id) if e.source_chunk_id else None,
                    "source_page": pages_by_chunk.get(e.source_chunk_id)
                    if e.source_chunk_id
                    else None,
                }
                for e in entities
            ]
            return {"nodes": nodes, "edges": []}

        endpoint_ids: Set[UUID] = set()
        for r in relations:
            endpoint_ids.add(r.subject_entity_id)
            endpoint_ids.add(r.object_entity_id)

        entities = await self._repo.list_entities_for_document_by_ids(
            knowledge_item_id,
            endpoint_ids,
            entity_type=entity_type,
        )
        entity_id_set = {e.id for e in entities}

        relations_out = [
            r
            for r in relations
            if r.subject_entity_id in entity_id_set
            and r.object_entity_id in entity_id_set
        ]

        if len(entities) > node_limit:
            degree: Dict[UUID, int] = defaultdict(int)
            for r in relations_out:
                degree[r.subject_entity_id] += 1
                degree[r.object_entity_id] += 1
            ranked = sorted(
                entity_id_set,
                key=lambda eid: (degree[eid], str(eid)),
                reverse=True,
            )
            kept = set(ranked[:node_limit])
            relations_out = [
                r
                for r in relations_out
                if r.subject_entity_id in kept and r.object_entity_id in kept
            ]
            entities = [e for e in entities if e.id in kept]

        chunk_ids = list({e.source_chunk_id for e in entities if e.source_chunk_id})
        pages_by_chunk = await self._repo.get_chunk_pages_by_ids(chunk_ids)

        nodes = [
            {
                "id": str(e.id),
                "label": e.label,
                "entity_type": e.entity_type,
                "canonical_key": e.canonical_key,
                "properties": e.properties or {},
                "source_chunk_id": str(e.source_chunk_id) if e.source_chunk_id else None,
                "source_page": pages_by_chunk.get(e.source_chunk_id)
                if e.source_chunk_id
                else None,
            }
            for e in entities
        ]
        edges = [
            {
                "id": str(r.id),
                "source": str(r.subject_entity_id),
                "target": str(r.object_entity_id),
                "predicate": r.predicate,
                "confidence": r.confidence,
                "provenance": r.provenance or {},
            }
            for r in relations_out
        ]
        return {"nodes": nodes, "edges": edges}

    async def stats(self, knowledge_item_id: UUID) -> Dict[str, Any]:
        ec, rc = await self._repo.count_by_knowledge_item_id(knowledge_item_id)
        by_type = await self._repo.count_entities_by_type(knowledge_item_id)
        return {
            "entity_count": ec,
            "relation_count": rc,
            "entities_by_type": by_type,
        }

    async def expand_from_entity_ids(
        self,
        seed_entity_ids: Set[UUID],
        knowledge_item_ids: List[UUID],
        max_hops: int = 2,
        min_confidence: Optional[float] = 0.35,
    ) -> Tuple[Set[UUID], List[Any], List[Any]]:
        all_ids, rels = await self._repo.expand_neighbors(
            seed_entity_ids,
            knowledge_item_ids,
            max_hops=max_hops,
            min_confidence=min_confidence,
        )
        entities = await self._repo.get_entities_by_ids(all_ids)
        return all_ids, rels, entities


def get_graph_store(session: AsyncSession) -> PostgresGraphStore:
    return PostgresGraphStore(session)
