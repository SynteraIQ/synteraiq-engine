"""
Repository for knowledge graph entities and relations (Postgres).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, Tuple, Collection
from uuid import UUID

from sqlalchemy import delete, func, or_, select, and_

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.knowledge.chunk import Chunk
from core_platform.entities.knowledge.kb_graph import KbGraphEntity, KbGraphRelation
from core_platform.repositories.base_repository import BaseRepository


class KnowledgeGraphRepository:
    """Data access for kb_graph_entities and kb_graph_relations."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def delete_by_knowledge_item_id(self, knowledge_item_id: UUID) -> None:
        """Remove all graph rows for a document (relations first for ORM safety)."""
        await self.session.execute(
            delete(KbGraphRelation).where(
                KbGraphRelation.knowledge_item_id == knowledge_item_id
            )
        )
        await self.session.execute(
            delete(KbGraphEntity).where(
                KbGraphEntity.knowledge_item_id == knowledge_item_id
            )
        )

    async def count_by_knowledge_item_id(
        self, knowledge_item_id: UUID
    ) -> Tuple[int, int]:
        """Return (entity_count, relation_count)."""
        ec = await self.session.execute(
            select(func.count())
            .select_from(KbGraphEntity)
            .where(KbGraphEntity.knowledge_item_id == knowledge_item_id)
        )
        rc = await self.session.execute(
            select(func.count())
            .select_from(KbGraphRelation)
            .where(KbGraphRelation.knowledge_item_id == knowledge_item_id)
        )
        return int(ec.scalar_one() or 0), int(rc.scalar_one() or 0)

    async def count_entities_by_type(
        self, knowledge_item_id: UUID
    ) -> Dict[str, int]:
        rows = await self.session.execute(
            select(KbGraphEntity.entity_type, func.count())
            .where(KbGraphEntity.knowledge_item_id == knowledge_item_id)
            .group_by(KbGraphEntity.entity_type)
        )
        return {str(r[0]): int(r[1]) for r in rows.all()}

    async def list_entities_for_document(
        self,
        knowledge_item_id: UUID,
        limit: int = 200,
        offset: int = 0,
        entity_type: Optional[str] = None,
    ) -> List[KbGraphEntity]:
        stmt = select(KbGraphEntity).where(
            KbGraphEntity.knowledge_item_id == knowledge_item_id
        )
        if entity_type:
            stmt = stmt.where(KbGraphEntity.entity_type == entity_type)
        stmt = stmt.order_by(KbGraphEntity.label).limit(limit).offset(offset)
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def list_entities_for_document_by_ids(
        self,
        knowledge_item_id: UUID,
        entity_ids: Collection[UUID],
        entity_type: Optional[str] = None,
    ) -> List[KbGraphEntity]:
        """Load entities for this document whose ids are in the given set."""
        id_set = set(entity_ids)
        if not id_set:
            return []
        stmt = select(KbGraphEntity).where(
            KbGraphEntity.knowledge_item_id == knowledge_item_id,
            KbGraphEntity.id.in_(id_set),
        )
        if entity_type:
            stmt = stmt.where(KbGraphEntity.entity_type == entity_type)
        stmt = stmt.order_by(KbGraphEntity.label)
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def list_relations_for_document(
        self,
        knowledge_item_id: UUID,
        limit: int = 500,
        offset: int = 0,
        min_confidence: Optional[float] = None,
    ) -> List[KbGraphRelation]:
        stmt = select(KbGraphRelation).where(
            KbGraphRelation.knowledge_item_id == knowledge_item_id
        )
        if min_confidence is not None:
            stmt = stmt.where(
                or_(
                    KbGraphRelation.confidence.is_(None),
                    KbGraphRelation.confidence >= min_confidence,
                )
            )
        stmt = stmt.limit(limit).offset(offset)
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def get_chunk_pages_by_ids(
        self, chunk_ids: List[UUID]
    ) -> Dict[UUID, Optional[int]]:
        """Return chunk id -> page number for provenance in graph payloads."""
        if not chunk_ids:
            return {}
        res = await self.session.execute(
            select(Chunk.id, Chunk.page).where(Chunk.id.in_(chunk_ids))
        )
        return {row[0]: row[1] for row in res.all()}

    async def get_entity_ids_for_chunk_ids(
        self, chunk_ids: List[UUID]
    ) -> List[UUID]:
        if not chunk_ids:
            return []
        res = await self.session.execute(
            select(KbGraphEntity.id).where(
                KbGraphEntity.source_chunk_id.in_(chunk_ids)
            )
        )
        return [r[0] for r in res.all()]

    async def expand_neighbors(
        self,
        seed_entity_ids: Set[UUID],
        knowledge_item_ids: List[UUID],
        max_hops: int = 2,
        min_confidence: Optional[float] = 0.35,
    ) -> Tuple[Set[UUID], List[KbGraphRelation]]:
        """
        Expand seed entities by undirected hops within the given documents.
        Returns (all_entity_ids_seen, relations_in_subgraph).
        """
        if not seed_entity_ids or not knowledge_item_ids:
            return set(), []

        known: Set[UUID] = set(seed_entity_ids)
        frontier: Set[UUID] = set(seed_entity_ids)
        collected_relations: List[KbGraphRelation] = []
        seen_relation_ids: Set[UUID] = set()

        kid_filter = KbGraphRelation.knowledge_item_id.in_(knowledge_item_ids)

        for _hop in range(max_hops):
            if not frontier:
                break
            stmt = select(KbGraphRelation).where(
                and_(
                    kid_filter,
                    or_(
                        KbGraphRelation.subject_entity_id.in_(frontier),
                        KbGraphRelation.object_entity_id.in_(frontier),
                    ),
                )
            )
            if min_confidence is not None:
                stmt = stmt.where(
                    or_(
                        KbGraphRelation.confidence.is_(None),
                        KbGraphRelation.confidence >= min_confidence,
                    )
                )
            res = await self.session.execute(stmt)
            batch = list(res.scalars().all())
            next_frontier: Set[UUID] = set()
            for rel in batch:
                if rel.id in seen_relation_ids:
                    continue
                seen_relation_ids.add(rel.id)
                collected_relations.append(rel)
                for eid in (rel.subject_entity_id, rel.object_entity_id):
                    if eid not in known:
                        known.add(eid)
                        next_frontier.add(eid)
            frontier = next_frontier

        return known, collected_relations

    async def get_entities_by_ids(self, ids: Set[UUID]) -> List[KbGraphEntity]:
        if not ids:
            return []
        res = await self.session.execute(
            select(KbGraphEntity).where(KbGraphEntity.id.in_(ids))
        )
        return list(res.scalars().all())


class KbGraphEntityRepository(BaseRepository[KbGraphEntity]):
    def __init__(self, session: AsyncSession):
        super().__init__(KbGraphEntity, session)


class KbGraphRelationRepository(BaseRepository[KbGraphRelation]):
    def __init__(self, session: AsyncSession):
        super().__init__(KbGraphRelation, session)
