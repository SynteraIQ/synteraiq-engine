"""
KnowledgeIQ analytics for admin insights (document counts, Q&A telemetry aggregates).
"""

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.dependencies.workspace import get_current_workspace_optional
from core_platform.db.async_session import get_async_session
from core_platform.entities.core.workspace import Workspace
from core_platform.repositories.knowledge.knowledge_item_repository import KnowledgeItemRepository
from core_platform.repositories.knowledge.telemetry_repository import TelemetryRepository

router = APIRouter(prefix="/analytics", tags=["KnowledgeIQ Analytics"])


class KnowledgeInsightsResponse(BaseModel):
    """Summary metrics for the Knowledge AI Insights dashboard."""

    period_days: int = Field(..., description="Rolling window for Q&A stats")
    total_documents: int = Field(..., description="All non-deleted knowledge items in scope")
    ai_queries: int = Field(..., description="Q&A requests recorded in period (see telemetry)")
    avg_response_time_ms: Optional[float] = Field(
        None, description="Average generation time (ms) for recorded Q&A"
    )
    knowledge_score: Optional[int] = Field(
        None, description="Average confidence 0-100 when available"
    )


@router.get("/insights", response_model=KnowledgeInsightsResponse)
async def get_knowledge_insights(
    days: int = Query(30, ge=1, le=365, description="Days for Q&A aggregates"),
    current_user: CurrentUser = Depends(get_current_user),
    current_workspace: Optional[Workspace] = Depends(get_current_workspace_optional),
    session=Depends(get_async_session),
) -> KnowledgeInsightsResponse:
    """
    Aggregates document counts and Q&A telemetry for the current account (and workspace when set).
    """
    workspace_id: Optional[UUID] = current_workspace.id if current_workspace else None
    account_id = current_user.account_id

    item_repo = KnowledgeItemRepository(session)
    telemetry_repo = TelemetryRepository(session)

    total_documents = await item_repo.count_by_workspace(
        workspace_id=workspace_id,
        account_id=account_id,
    )

    ai_queries = await telemetry_repo.count_knowledge_qa_queries(
        account_id=account_id,
        workspace_id=workspace_id,
        days=days,
    )
    avg_ms = await telemetry_repo.avg_knowledge_qa_generation_ms(
        account_id=account_id,
        workspace_id=workspace_id,
        days=days,
    )
    avg_conf = await telemetry_repo.avg_knowledge_qa_confidence(
        account_id=account_id,
        workspace_id=workspace_id,
        days=days,
    )

    knowledge_score = None
    if avg_conf is not None:
        knowledge_score = int(round(max(0.0, min(1.0, avg_conf)) * 100))

    return KnowledgeInsightsResponse(
        period_days=days,
        total_documents=total_documents,
        ai_queries=ai_queries,
        avg_response_time_ms=round(avg_ms, 1) if avg_ms is not None else None,
        knowledge_score=knowledge_score,
    )
