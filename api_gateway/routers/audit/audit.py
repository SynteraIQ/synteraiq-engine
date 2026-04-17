"""
Audit Trail Router

Provides API endpoints for querying audit trails and generating compliance reports.
"""

from typing import Optional, List, Dict, Any
from uuid import UUID
from datetime import datetime
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session
from core_platform.services.audit.audit_query_service import AuditQueryService
from core_platform.services.audit.compliance_report_service import ComplianceReportService
from api_gateway.mappers.audit.audit_event import AuditEventMapper

router = APIRouter(prefix="/audit", tags=["Audit"])


# ============================================================================
# Helper Functions for Consistent Data Transformation
# ============================================================================
def transform_audit_event_to_response(entity: Any, user_lookup: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """Transform a single audit event entity to response format using mapper."""
    if entity is None:
        return None

    response = AuditEventMapper.to_response(entity, user_lookup)
    if hasattr(response, 'model_dump'):
        return response.model_dump()
    return response


def transform_audit_events_to_response(entities: List[Any], user_lookup: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
    """Transform multiple audit event entities to response format using mapper."""
    return [transform_audit_event_to_response(entity, user_lookup) for entity in entities if entity]


@router.get("/user-activity")
async def get_user_activity(
    user_id: Optional[UUID] = Query(None, description="User ID to query (defaults to current user)"),
    start_date: Optional[datetime] = Query(None, description="Start date for filtering"),
    end_date: Optional[datetime] = Query(None, description="End date for filtering"),
    action_types: Optional[str] = Query(None, description="Comma-separated action types to filter"),
    limit: int = Query(100, ge=1, le=1000, description="Maximum records to return"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Get audit trail of all actions performed by a specific user.

    Returns activity history including:
    - CapEx proposals created/updated/approved
    - Budget allocations
    - Role assignments
    - User management actions

    Requires: audit.read permission
    """
    handler = ServiceHandler(session, current_user)

    # Default to current user if not specified
    query_user_id = user_id or current_user.id

    # Parse action types
    action_type_list = None
    if action_types:
        action_type_list = [a.strip() for a in action_types.split(',')]

    service_result = await handler.execute_service(
        service_class=AuditQueryService,
        method_name="get_user_activity",
        user_id=query_user_id,
        account_id=current_user.account_id,
        start_date=start_date,
        end_date=end_date,
        action_types=action_type_list,
        limit=limit,
        offset=offset
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "QUERY_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message=service_result.message,
        meta={
            "pagination": {
                "limit": limit,
                "offset": offset,
                "total": service_result.data.get("total", 0)
            }
        }
    )


@router.get("/entity-history/{entity_type}/{entity_id}")
async def get_entity_history(
    entity_type: str,
    entity_id: UUID,
    start_date: Optional[datetime] = Query(None, description="Start date for filtering"),
    end_date: Optional[datetime] = Query(None, description="End date for filtering"),
    limit: int = Query(100, ge=1, le=1000, description="Maximum records to return"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Get complete audit history for a specific entity.

    Supported entity types:
    - capex_proposal
    - aop_project
    - user
    - role
    - department

    Returns chronological history of all changes with:
    - Action type
    - Who made the change
    - When it was made
    - Old and new values
    - Changed fields

    Requires: audit.read permission
    """
    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=AuditQueryService,
        method_name="get_entity_history",
        entity_type=entity_type,
        entity_id=entity_id,
        account_id=current_user.account_id,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
        offset=offset
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "QUERY_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message=service_result.message,
        meta={
            "pagination": {
                "limit": limit,
                "offset": offset,
                "total": service_result.data.get("total", 0)
            }
        }
    )


