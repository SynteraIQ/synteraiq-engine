"""Authenticated streaming endpoint for the Family Safety assistant demo."""

import asyncio
import json
import logging
from typing import Any, Mapping
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from ai_platform.agents.family_safety_demo import (
    FamilySafetyDemoOrchestrator,
    MockNodleSightingSource,
)
from ai_platform.agents.runtime import AgentExecutionContext, AgentRuntimeError
from ai_platform.llm_gateway.chat_simple_client import create_chat_llm_client
from api_gateway.contracts.v1.family_safety_demo import (
    FamilySafetyDemoRunRequest,
    FamilySafetyDemoRunResponse,
)
from api_gateway.dependencies.auth import CurrentUser, get_current_user

router = APIRouter(prefix="/core/agents", tags=["Agents"])
logger = logging.getLogger(__name__)


@router.post("/demo/run")
async def run_family_safety_demo(
    request: FamilySafetyDemoRunRequest,
    current_user: CurrentUser = Depends(get_current_user),
) -> StreamingResponse:
    """Stream the backend agent workflow using the mock Nodle source."""
    try:
        llm_gateway = create_chat_llm_client(enable_routing=False, enable_cache=False)
    except ValueError as exc:
        raise HTTPException(
            status_code=503,
            detail="The agent demo needs a configured LLM provider.",
        ) from exc

    context = AgentExecutionContext(
        user_id=str(current_user.id),
        account_id=str(current_user.account_id),
        workspace_id=(
            str(current_user.workspace_id) if current_user.workspace_id else None
        ),
        request_id=str(uuid4()),
    )

    async def event_stream():
        events: asyncio.Queue[dict[str, object] | None] = asyncio.Queue()

        async def publish(event: Mapping[str, Any]) -> None:
            await events.put(dict(event))

        async def execute_workflow() -> None:
            try:
                orchestrator = FamilySafetyDemoOrchestrator(
                    llm_gateway=llm_gateway,
                    sighting_source=MockNodleSightingSource(),
                    progress_callback=publish,
                )
                result = await orchestrator.run(request.message, context)
                response = FamilySafetyDemoRunResponse.model_validate(
                    result.model_dump()
                )
                await events.put(
                    {"type": "completed", "result": response.model_dump(mode="json")}
                )
            except ValueError as exc:
                await events.put({"type": "error", "message": str(exc)})
            except AgentRuntimeError:
                logger.exception("Family Safety agent workflow failed")
                await events.put(
                    {
                        "type": "error",
                        "message": "The agent workflow could not complete.",
                    }
                )
            except Exception:
                logger.exception("Unexpected Family Safety agent workflow failure")
                await events.put(
                    {
                        "type": "error",
                        "message": "The agent workflow could not complete.",
                    }
                )
            finally:
                await events.put(None)

        workflow_task = asyncio.create_task(execute_workflow())
        try:
            while True:
                try:
                    event = await asyncio.wait_for(events.get(), timeout=15)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                if event is None:
                    break
                yield f"data: {json.dumps(event, default=str)}\n\n"
            await workflow_task
        finally:
            if not workflow_task.done():
                workflow_task.cancel()
                try:
                    await workflow_task
                except asyncio.CancelledError:
                    pass

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
