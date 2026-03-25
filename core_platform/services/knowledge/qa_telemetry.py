"""Persist lightweight Q&A rows to kb_queries for Knowledge insights (JSON query_context)."""

from __future__ import annotations

from typing import Optional
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.knowledge.telemetry import Telemetry


async def record_knowledge_qa_telemetry(
    session: AsyncSession,
    *,
    account_id: UUID,
    workspace_id: Optional[UUID],
    user_id: UUID,
    query_text: str,
    processing_time_ms: int,
    confidence: float,
    context_chunks_used: int,
    total_chunks_retrieved: int,
    query_kind: str,
) -> None:
    ctx = {
        "account_id": str(account_id),
        "user_id": str(user_id),
        "kind": query_kind,
        "scope": "knowledge_qa",
    }
    if workspace_id is not None:
        ctx["workspace_id"] = str(workspace_id)
    row = Telemetry(
        query_id=uuid4(),
        query_text=(query_text or "")[:2000],
        generation_time_ms=max(0, int(processing_time_ms or 0)),
        confidence=float(confidence) if confidence is not None else None,
        query_context=ctx,
        result_metadata={
            "context_chunks_used": int(context_chunks_used or 0),
            "total_chunks_retrieved": int(total_chunks_retrieved or 0),
        },
    )
    session.add(row)
    await session.flush()
