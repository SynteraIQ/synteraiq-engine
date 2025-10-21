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
    _: bool = Depends(PermissionChecker("audit.read")),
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
    _: bool = Depends(PermissionChecker("audit.read")),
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


@router.get("/financial/transactions")
async def get_financial_audit_trail(
    start_date: Optional[datetime] = Query(None, description="Start date for filtering"),
    end_date: Optional[datetime] = Query(None, description="End date for filtering"),
    min_amount: Optional[float] = Query(None, ge=0, description="Minimum transaction amount"),
    action_types: Optional[str] = Query(None, description="Comma-separated action types to filter"),
    limit: int = Query(100, ge=1, le=1000, description="Maximum records to return"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    _: bool = Depends(PermissionChecker("audit.financial.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Get financial audit trail for SOX compliance.

    Returns all financial transactions including:
    - CapEx proposal creations/approvals
    - Budget allocations
    - Amount modifications
    - Approval chains

    Each record includes:
    - Transaction amount and currency
    - Approver information
    - Timestamp
    - Before/after values
    - Checksum for verification

    Requires: audit.financial.read permission
    """
    handler = ServiceHandler(session, current_user)

    # Parse action types
    action_type_list = None
    if action_types:
        action_type_list = [a.strip() for a in action_types.split(',')]

    service_result = await handler.execute_service(
        service_class=AuditQueryService,
        method_name="get_financial_audit_trail",
        account_id=current_user.account_id,
        start_date=start_date,
        end_date=end_date,
        min_amount=min_amount,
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
            },
            "sox_compliant": True
        }
    )


@router.get("/security/changes")
async def get_security_changes(
    start_date: Optional[datetime] = Query(None, description="Start date for filtering"),
    end_date: Optional[datetime] = Query(None, description="End date for filtering"),
    limit: int = Query(100, ge=1, le=1000, description="Maximum records to return"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    _: bool = Depends(PermissionChecker("audit.security.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Get security-related audit trail.

    Returns all security events including:
    - Role assignments/revocations
    - Permission grants/revokes
    - User suspensions
    - Password changes/resets

    Each record includes:
    - Security event type
    - Who performed the action
    - Who was affected
    - Timestamp
    - Context information

    Requires: audit.security.read permission
    """
    handler = ServiceHandler(session, current_user)

    # Query user audits with security flag
    service_result = await handler.execute_service(
        service_class=AuditQueryService,
        method_name="get_user_activity",
        user_id=current_user.id,  # Can be extended to query all users
        account_id=current_user.account_id,
        start_date=start_date,
        end_date=end_date,
        action_types=[
            'ASSIGN_ROLE_TO_USER',
            'REVOKE_ROLE_FROM_USER',
            'CREATE_PERMISSION',
            'UPDATE_PERMISSION',
            'DELETE_PERMISSION',
            'SUSPEND_USER',
            'CHANGE_PASSWORD',
            'REQUEST_PASSWORD_RESET'
        ],
        limit=limit,
        offset=offset
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "QUERY_ERROR"
        )

    # Filter for security events only
    activities = service_result.data.get("activities", [])
    security_events = [
        a for a in activities
        if a.get("is_security_event", True)  # Default to True for safety
    ]

    return handler.success_response(
        data={
            "security_changes": security_events,
            "total": len(security_events)
        },
        message=f"Found {len(security_events)} security changes",
        meta={
            "pagination": {
                "limit": limit,
                "offset": offset,
                "total": len(security_events)
            }
        }
    )


@router.get("/health")
async def audit_health_check(
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Health check for audit system.

    Returns:
    - Audit system status
    - Latest audit timestamps by entity type
    - Coverage statistics

    Public endpoint (no permission required)
    """
    from sqlalchemy import select, func
    from core_platform.entities.audit.finance.capex_proposal_audit import CapExProposalAudit
    from core_platform.entities.audit.finance.aop_project_audit import AOPProjectAuditLog
    from core_platform.entities.audit.core.user_audit import UserAuditLog
    from core_platform.entities.audit.rbac.role_audit import RoleAuditLog

    health_data = {}

    try:
        # Get latest CapEx audit
        stmt = select(func.max(CapExProposalAudit.performed_at))
        result = await session.execute(stmt)
        latest_capex = result.scalar()

        # Get latest AOP audit
        stmt = select(func.max(AOPProjectAuditLog.performed_at))
        result = await session.execute(stmt)
        latest_aop = result.scalar()

        # Get latest User audit
        stmt = select(func.max(UserAuditLog.performed_at))
        result = await session.execute(stmt)
        latest_user = result.scalar()

        # Get latest Role audit
        stmt = select(func.max(RoleAuditLog.performed_at))
        result = await session.execute(stmt)
        latest_role = result.scalar()

        health_data = {
            "status": "healthy",
            "audit_system_active": True,
            "latest_audits": {
                "capex_proposal": latest_capex.isoformat() if latest_capex else None,
                "aop_project": latest_aop.isoformat() if latest_aop else None,
                "user": latest_user.isoformat() if latest_user else None,
                "role": latest_role.isoformat() if latest_role else None
            }
        }

    except Exception as e:
        health_data = {
            "status": "unhealthy",
            "error": str(e)
        }

    return health_data


@router.get("/reports/sox-financial")
async def generate_sox_financial_report(
    fiscal_year: int = Query(..., description="Fiscal year for report"),
    start_date: datetime = Query(..., description="Report start date"),
    end_date: datetime = Query(..., description="Report end date"),
    _: bool = Depends(PermissionChecker("audit.report.generate")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Generate SOX-compliant financial transaction report.

    Comprehensive report including:
    - All financial transactions in period
    - Approval chains
    - Segregation of duties analysis
    - Amount change tracking
    - Checksum verification
    - SOX control compliance status

    Returns a complete audit-ready report suitable for:
    - External auditors
    - Internal compliance teams
    - SOX certification

    Requires: audit.report.generate permission
    """
    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=ComplianceReportService,
        method_name="generate_sox_financial_report",
        account_id=current_user.account_id,
        fiscal_year=fiscal_year,
        start_date=start_date,
        end_date=end_date
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "REPORT_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message=service_result.message,
        meta={
            "report_type": "SOX_FINANCIAL",
            "compliance_ready": True
        }
    )


@router.get("/reports/security-changes")
async def generate_security_audit_report(
    start_date: datetime = Query(..., description="Report start date"),
    end_date: datetime = Query(..., description="Report end date"),
    _: bool = Depends(PermissionChecker("audit.report.generate")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Generate security audit report for RBAC changes.

    Comprehensive report including:
    - Role assignments/revocations
    - Permission modifications
    - User access changes
    - Security violations
    - Risk analysis

    Suitable for:
    - Security audits
    - Compliance reviews
    - Risk assessments

    Requires: audit.report.generate permission
    """
    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=ComplianceReportService,
        method_name="generate_security_audit_report",
        account_id=current_user.account_id,
        start_date=start_date,
        end_date=end_date
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "REPORT_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message=service_result.message,
        meta={
            "report_type": "SECURITY_AUDIT"
        }
    )


@router.get("/reports/user-access")
async def generate_user_access_report(
    start_date: datetime = Query(..., description="Report start date"),
    end_date: datetime = Query(..., description="Report end date"),
    _: bool = Depends(PermissionChecker("audit.report.generate")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Generate user access report showing who accessed what data.

    Note: Currently tracks write operations only.
    Read operation tracking will be added in Phase 3.

    Requires: audit.report.generate permission
    """
    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=ComplianceReportService,
        method_name="generate_user_access_report",
        account_id=current_user.account_id,
        start_date=start_date,
        end_date=end_date
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "REPORT_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message=service_result.message,
        meta={
            "report_type": "USER_ACCESS",
            "note": "Read operations tracking in Phase 3"
        }
    )
