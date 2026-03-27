"""
LLM-based extraction of entities and relations from knowledge chunks into kb_graph_* tables.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from ai_platform.llm_gateway import create_llm_client
from ai_platform.llm_gateway.client import LLMClient, LLMExecutorRequest
from ai_platform.llm_gateway.parser import OutputFormat
from core_platform.entities.knowledge.chunk import Chunk
from core_platform.entities.knowledge.kb_graph import KbGraphEntity, KbGraphRelation
from core_platform.repositories.knowledge.graph_repository import KnowledgeGraphRepository

logger = logging.getLogger(__name__)

CHUNKS_PER_BATCH = 6
MAX_TRIPLES_PER_BATCH = 40


EXTRACTION_SYSTEM_HINT = """You extract a compact knowledge graph from document text for search and Q&A.
Rules:
- Only assert facts supported by the text; if unsure, omit.
- Use short entity labels (proper nouns, roles, systems, policies).
- entity_type: uppercase snake case e.g. PERSON, ORG, POLICY, PROCESS, DOCUMENT, LOCATION, METRIC.
- predicate: short uppercase snake case e.g. REQUIRES, APPROVES, LOCATED_IN, PART_OF, RELATED_TO.
- confidence 0.0-1.0 per triple.
Return valid JSON only."""


@dataclass
class GraphExtractionSummary:
    entities_created: int
    relations_created: int
    batches_run: int
    skipped: bool
    error: Optional[str] = None


def _canonical_key(label: str, entity_type: str, chunk_id: Optional[UUID]) -> str:
    raw = f"{label.strip().lower()}|{entity_type.strip().upper()}|{chunk_id or ''}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:64]


def _clean_json_blob(text: str) -> str:
    text = text.strip()
    m = re.search(r"\{[\s\S]*\}\s*$", text)
    if m:
        return m.group(0)
    return text


class GraphExtractionService:
    def __init__(
        self,
        session: AsyncSession,
        llm_client: Optional[LLMClient] = None,
    ):
        self.session = session
        self._graph_repo = KnowledgeGraphRepository(session)
        self._llm = llm_client

    def _client(self) -> LLMClient:
        if self._llm is None:
            self._llm = create_llm_client(enable_routing=True, enable_cache=True)
        return self._llm

    async def extract_and_persist_for_document(
        self,
        *,
        knowledge_item_id: UUID,
        chunks: List[Chunk],
        workspace_id: Optional[UUID],
        account_id: Optional[UUID],
    ) -> GraphExtractionSummary:
        if os.getenv("KNOWLEDGE_GRAPH_EXTRACTION_ENABLED", "true").lower() in (
            "0",
            "false",
            "no",
        ):
            return GraphExtractionSummary(0, 0, 0, True, error="disabled_via_env")

        if not chunks:
            return GraphExtractionSummary(0, 0, 0, True, error="no_chunks")

        await self._graph_repo.delete_by_knowledge_item_id(knowledge_item_id)

        batches_run = 0
        total_entities = 0
        total_relations = 0

        for i in range(0, len(chunks), CHUNKS_PER_BATCH):
            batch = chunks[i : i + CHUNKS_PER_BATCH]
            try:
                n_e, n_r = await self._process_batch(
                    knowledge_item_id=knowledge_item_id,
                    workspace_id=workspace_id,
                    account_id=account_id,
                    batch=batch,
                )
                total_entities += n_e
                total_relations += n_r
                batches_run += 1
            except Exception as exc:
                logger.warning(
                    "Graph extraction batch failed for doc %s: %s",
                    knowledge_item_id,
                    exc,
                    exc_info=True,
                )

        return GraphExtractionSummary(
            entities_created=total_entities,
            relations_created=total_relations,
            batches_run=batches_run,
            skipped=False,
        )

    async def _process_batch(
        self,
        *,
        knowledge_item_id: UUID,
        workspace_id: Optional[UUID],
        account_id: Optional[UUID],
        batch: List[Chunk],
    ) -> Tuple[int, int]:
        lines: List[str] = []
        for c in batch:
            meta = f"[chunk_id={c.id} page={c.page or '?'}"
            if c.section:
                meta += f" section={c.section}"
            meta += "]\n"
            lines.append(meta + (c.text or "")[:8000])
        user_prompt = (
            "Extract entities and triples from the following excerpt(s). "
            f"At most {MAX_TRIPLES_PER_BATCH} triples.\n\n"
            + "\n\n---\n\n".join(lines)
            + '\n\nRespond with JSON: {"triples":[{"subject":"...","subject_type":"ORG",'
            '"predicate":"RELATED_TO","object":"...","object_type":"PERSON",'
            '"confidence":0.8}]}\n'
        )

        client = self._client()
        result = await client.execute(
            LLMExecutorRequest(
                task_type="analysis",
                prompt=EXTRACTION_SYSTEM_HINT + "\n\n" + user_prompt,
                output_format=OutputFormat.JSON,
                context={"temperature": 0.1, "max_tokens": 4096},
            )
        )
        if not result.get("success"):
            raise RuntimeError(result.get("error") or "LLM failed")

        parsed = result.get("parsed")
        if parsed is None and result.get("content"):
            try:
                parsed = json.loads(_clean_json_blob(result["content"]))
            except json.JSONDecodeError:
                parsed = None

        if not isinstance(parsed, dict):
            return 0, 0

        triples = parsed.get("triples") or parsed.get("relations") or []
        if not isinstance(triples, list):
            return 0, 0

        # Map (label, type) -> entity UUID within this batch
        key_to_id: Dict[Tuple[str, str], UUID] = {}
        entities: List[KbGraphEntity] = []
        relations: List[KbGraphRelation] = []

        def get_chunk_for_row(t: Dict[str, Any]) -> Optional[Chunk]:
            cid = t.get("chunk_id")
            if cid:
                try:
                    u = UUID(str(cid))
                    for ch in batch:
                        if ch.id == u:
                            return ch
                except (ValueError, TypeError):
                    pass
            return batch[0] if batch else None

        for t in triples[:MAX_TRIPLES_PER_BATCH]:
            if not isinstance(t, dict):
                continue
            sub = str(t.get("subject", "")).strip()
            obj = str(t.get("object", "")).strip()
            pred = str(t.get("predicate", "RELATED_TO")).strip()
            st = str(t.get("subject_type", "CONCEPT")).strip().upper() or "CONCEPT"
            ot = str(t.get("object_type", "CONCEPT")).strip().upper() or "CONCEPT"
            if len(sub) < 2 or len(obj) < 2 or len(pred) < 2:
                continue
            try:
                conf = float(t.get("confidence", 0.7))
            except (TypeError, ValueError):
                conf = 0.7
            conf = max(0.0, min(1.0, conf))

            ch = get_chunk_for_row(t)

            def ensure_entity(label: str, etype: str) -> UUID:
                k = (label.lower(), etype)
                if k in key_to_id:
                    return key_to_id[k]
                eid = uuid4()
                key_to_id[k] = eid
                ck = _canonical_key(label, etype, ch.id if ch else None)
                entities.append(
                    KbGraphEntity(
                        id=eid,
                        workspace_id=workspace_id,
                        account_id=account_id,
                        knowledge_item_id=knowledge_item_id,
                        canonical_key=ck,
                        label=label[:2000],
                        entity_type=etype[:120],
                        properties=None,
                        source_chunk_id=ch.id if ch else None,
                    )
                )
                return eid

            sid = ensure_entity(sub, st)
            oid = ensure_entity(obj, ot)
            prov = {
                "source_chunk_id": str(ch.id) if ch else None,
                "page": ch.page if ch else None,
            }
            relations.append(
                KbGraphRelation(
                    id=uuid4(),
                    workspace_id=workspace_id,
                    account_id=account_id,
                    knowledge_item_id=knowledge_item_id,
                    subject_entity_id=sid,
                    object_entity_id=oid,
                    predicate=pred[:255],
                    provenance=prov,
                    confidence=conf,
                )
            )

        for e in entities:
            self.session.add(e)
        for r in relations:
            self.session.add(r)
        await self.session.flush()

        return len(entities), len(relations)
