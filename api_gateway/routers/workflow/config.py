"""
Workflow Configuration Router

Provides metadata and configuration endpoints for workflow system.

Endpoints:
- GET /resolvers - List available approver resolvers
"""

from typing import Dict, Any, List
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.db.async_session import get_async_session
from api_gateway.middleware.authorization import PermissionChecker

from core_platform.services.finance.capex.workflow.resolver_registry import ResolverRegistry

router = APIRouter(
    prefix="/workflows/config",
    tags=["Workflow Configuration"],
    responses={
        401: {"description": "Unauthorized"},
        403: {"description": "Forbidden"}
    }
)


@router.get(
    "/resolvers",
    summary="List available approver resolvers",
    description="Returns metadata for all registered approver resolution strategies (for Admin UI)"
)
async def list_resolvers(
    _: bool = Depends(PermissionChecker("workflow.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    List all available approver resolvers with metadata.

    Returns resolver metadata for Admin UI configuration:
    - code: Unique resolver identifier
    - name: Human-readable name
    - description: What this resolver does
    - scope: "department" | "account" | "multi_department"
    - required_context: Context keys needed for resolution
    - use_cases: Typical use cases

    Used by Admin UI when configuring approval matrices.
    """

    handler = ServiceHandler(session, current_user)

    # Get all registered resolvers
    resolvers = ResolverRegistry.list_all()

    return handler.success_response(
        data={
            "resolvers": resolvers,
            "total": len(resolvers)
        },
        message=f"Found {len(resolvers)} available resolvers"
    )
