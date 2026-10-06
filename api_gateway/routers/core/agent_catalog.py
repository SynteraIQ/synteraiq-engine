"""Read-only endpoints for the configured agent specification catalog."""

from fastapi import APIRouter, Depends

from ai_platform.agents.catalog import load_agent_specs
from api_gateway.contracts.v1.agent_catalog import AgentCatalogResponse
from api_gateway.dependencies.auth import CurrentUser, get_current_user

router = APIRouter(prefix="/core/agents", tags=["Agents"])


@router.get("/catalog", response_model=AgentCatalogResponse)
async def list_agent_catalog(
    current_user: CurrentUser = Depends(get_current_user),
) -> AgentCatalogResponse:
    """Return the published agent specs for the Family Safety Agents screen."""
    return AgentCatalogResponse(success=True, data=load_agent_specs())
