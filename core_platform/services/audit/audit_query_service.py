"""
Audit Query Service

Provides query capabilities for audit trails across all entities.
Supports filtering, pagination, and aggregation for compliance reporting.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, func, desc, asc
from sqlalchemy.orm import selectinload

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
# OLD AUDIT ENTITIES - DEPRECATED - These have broken schema
# from core_platform.entities.audit.finance.capex_proposal_audit import CapExProposalAudit
# from core_platform.entities.audit.finance.aop_project_audit import AOPProjectAuditLog
# from core_platform.entities.audit.core.user_audit import UserAuditLog
# from core_platform.entities.audit.rbac.role_audit import RoleAuditLog
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class AuditQueryService(BaseService):
    """Service for querying audit trails across all entities."""

    def get_service_name(self) -> str:
        """Return service name for logging."""
        return "AuditQueryService"

    async def get_user_activity(
        self,
        user_id: UUID,
        account_id: UUID,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        action_types: Optional[List[str]] = None,
        limit: int = 100,
        offset: int = 0
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get audit trail of all actions performed by a specific user.

        Args:
            user_id: User ID to query
            account_id: Account ID for multi-tenancy
            start_date: Start date for filtering
            end_date: End date for filtering
            action_types: List of action types to filter (e.g., ['CREATE', 'UPDATE'])
            limit: Maximum records to return
            offset: Pagination offset

        Returns:
            ServiceResult with list of audit records and total count
        """
        try:
            # Query across all audit tables
            activities = []

            # CapEx Proposal Audits
            stmt = select(CapExProposalAudit).where(
                CapExProposalAudit.performed_by == user_id
            )

            if start_date:
                stmt = stmt.where(CapExProposalAudit.performed_at >= start_date)
            if end_date:
                stmt = stmt.where(CapExProposalAudit.performed_at <= end_date)
            if action_types:
                stmt = stmt.where(CapExProposalAudit.action.in_(action_types))

            stmt = stmt.order_by(desc(CapExProposalAudit.performed_at))
            stmt = stmt.limit(limit).offset(offset)

            result = await self.session.execute(stmt)
            capex_audits = result.scalars().all()

            for audit in capex_audits:
                activities.append({
                    "entity_type": "capex_proposal",
                    "entity_id": str(audit.proposal_id),
                    "action": audit.action,
                    "performed_at": audit.performed_at.isoformat() if audit.performed_at else None,
                    "performed_by": str(audit.performed_by) if audit.performed_by else None,
                    "old_values": audit.old_values,
                    "new_values": audit.new_values,
                    "changed_fields": audit.changed_fields,
                    "reason": audit.reason
                })

            # AOP Project Audits
            stmt = select(AOPProjectAuditLog).where(
                AOPProjectAuditLog.performed_by == user_id
            )

            if start_date:
                stmt = stmt.where(AOPProjectAuditLog.performed_at >= start_date)
            if end_date:
                stmt = stmt.where(AOPProjectAuditLog.performed_at <= end_date)
            if action_types:
                stmt = stmt.where(AOPProjectAuditLog.action.in_(action_types))

            stmt = stmt.order_by(desc(AOPProjectAuditLog.performed_at))
            stmt = stmt.limit(limit).offset(offset)

            result = await self.session.execute(stmt)
            aop_audits = result.scalars().all()

            for audit in aop_audits:
                activities.append({
                    "entity_type": "aop_project",
                    "entity_id": str(audit.project_id),
                    "action": audit.action,
                    "performed_at": audit.performed_at.isoformat() if audit.performed_at else None,
                    "performed_by": str(audit.performed_by) if audit.performed_by else None,
                    "old_values": audit.old_values,
                    "new_values": audit.new_values,
                    "changed_fields": audit.changed_fields,
                    "reason": audit.reason
                })

            # User Audits
            stmt = select(UserAuditLog).where(
                UserAuditLog.performed_by == user_id
            )

            if start_date:
                stmt = stmt.where(UserAuditLog.performed_at >= start_date)
            if end_date:
                stmt = stmt.where(UserAuditLog.performed_at <= end_date)
            if action_types:
                stmt = stmt.where(UserAuditLog.action.in_(action_types))

            stmt = stmt.order_by(desc(UserAuditLog.performed_at))
            stmt = stmt.limit(limit).offset(offset)

            result = await self.session.execute(stmt)
            user_audits = result.scalars().all()

            for audit in user_audits:
                activities.append({
                    "entity_type": "user",
                    "entity_id": str(audit.user_id),
                    "action": audit.action,
                    "performed_at": audit.performed_at.isoformat() if audit.performed_at else None,
                    "performed_by": str(audit.performed_by) if audit.performed_by else None,
                    "old_values": audit.old_values,
                    "new_values": audit.new_values,
                    "changed_fields": audit.changed_fields,
                    "reason": audit.reason,
                    "is_security_event": getattr(audit, 'is_security_event', False)
                })

            # Role Audits
            stmt = select(RoleAuditLog).where(
                RoleAuditLog.performed_by == user_id
            )

            if start_date:
                stmt = stmt.where(RoleAuditLog.performed_at >= start_date)
            if end_date:
                stmt = stmt.where(RoleAuditLog.performed_at <= end_date)
            if action_types:
                stmt = stmt.where(RoleAuditLog.action.in_(action_types))

            stmt = stmt.order_by(desc(RoleAuditLog.performed_at))
            stmt = stmt.limit(limit).offset(offset)

            result = await self.session.execute(stmt)
            role_audits = result.scalars().all()

            for audit in role_audits:
                activities.append({
                    "entity_type": "role",
                    "entity_id": str(audit.role_id),
                    "action": audit.action,
                    "performed_at": audit.performed_at.isoformat() if audit.performed_at else None,
                    "performed_by": str(audit.performed_by) if audit.performed_by else None,
                    "old_values": audit.old_values,
                    "new_values": audit.new_values,
                    "changed_fields": audit.changed_fields,
                    "reason": audit.reason
                })

            # Sort all activities by timestamp
            activities.sort(key=lambda x: x['performed_at'] or '', reverse=True)

            return ServiceResult.success_result(
                data={
                    "activities": activities[:limit],
                    "total": len(activities),
                    "user_id": str(user_id),
                    "filters": {
                        "start_date": start_date.isoformat() if start_date else None,
                        "end_date": end_date.isoformat() if end_date else None,
                        "action_types": action_types
                    }
                },
                message=f"Found {len(activities)} user activities"
            )

        except Exception as e:
            logger.error(f"Error querying user activity: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to query user activity",
                errors=[str(e)]
            )

    async def get_entity_history(
        self,
        entity_type: str,
        entity_id: UUID,
        account_id: UUID,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 100,
        offset: int = 0
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get complete audit history for a specific entity.

        Args:
            entity_type: Type of entity (capex_proposal, aop_project, user, role)
            entity_id: Entity ID to query
            account_id: Account ID for multi-tenancy
            start_date: Start date for filtering
            end_date: End date for filtering
            limit: Maximum records to return
            offset: Pagination offset

        Returns:
            ServiceResult with list of audit records
        """
        try:
            history = []

            # Map entity type to audit table
            if entity_type == "capex_proposal":
                stmt = select(CapExProposalAudit).where(
                    CapExProposalAudit.proposal_id == entity_id
                )

                if start_date:
                    stmt = stmt.where(CapExProposalAudit.performed_at >= start_date)
                if end_date:
                    stmt = stmt.where(CapExProposalAudit.performed_at <= end_date)

                stmt = stmt.order_by(desc(CapExProposalAudit.performed_at))
                stmt = stmt.limit(limit).offset(offset)

                result = await self.session.execute(stmt)
                audits = result.scalars().all()

                for audit in audits:
                    history.append({
                        "action": audit.action,
                        "performed_at": audit.performed_at.isoformat() if audit.performed_at else None,
                        "performed_by": str(audit.performed_by) if audit.performed_by else None,
                        "old_values": audit.old_values,
                        "new_values": audit.new_values,
                        "changed_fields": audit.changed_fields,
                        "reason": audit.reason,
                        "checksum": audit.checksum
                    })

            elif entity_type == "aop_project":
                stmt = select(AOPProjectAuditLog).where(
                    AOPProjectAuditLog.project_id == entity_id
                )

                if start_date:
                    stmt = stmt.where(AOPProjectAuditLog.performed_at >= start_date)
                if end_date:
                    stmt = stmt.where(AOPProjectAuditLog.performed_at <= end_date)

                stmt = stmt.order_by(desc(AOPProjectAuditLog.performed_at))
                stmt = stmt.limit(limit).offset(offset)

                result = await self.session.execute(stmt)
                audits = result.scalars().all()

                for audit in audits:
                    history.append({
                        "action": audit.action,
                        "performed_at": audit.performed_at.isoformat() if audit.performed_at else None,
                        "performed_by": str(audit.performed_by) if audit.performed_by else None,
                        "old_values": audit.old_values,
                        "new_values": audit.new_values,
                        "changed_fields": audit.changed_fields,
                        "reason": audit.reason
                    })

            elif entity_type == "user":
                stmt = select(UserAuditLog).where(
                    UserAuditLog.user_id == entity_id
                )

                if start_date:
                    stmt = stmt.where(UserAuditLog.performed_at >= start_date)
                if end_date:
                    stmt = stmt.where(UserAuditLog.performed_at <= end_date)

                stmt = stmt.order_by(desc(UserAuditLog.performed_at))
                stmt = stmt.limit(limit).offset(offset)

                result = await self.session.execute(stmt)
                audits = result.scalars().all()

                for audit in audits:
                    history.append({
                        "action": audit.action,
                        "performed_at": audit.performed_at.isoformat() if audit.performed_at else None,
                        "performed_by": str(audit.performed_by) if audit.performed_by else None,
                        "old_values": audit.old_values,
                        "new_values": audit.new_values,
                        "changed_fields": audit.changed_fields,
                        "reason": audit.reason,
                        "is_security_event": getattr(audit, 'is_security_event', False)
                    })

            elif entity_type == "role":
                stmt = select(RoleAuditLog).where(
                    RoleAuditLog.role_id == entity_id
                )

                if start_date:
                    stmt = stmt.where(RoleAuditLog.performed_at >= start_date)
                if end_date:
                    stmt = stmt.where(RoleAuditLog.performed_at <= end_date)

                stmt = stmt.order_by(desc(RoleAuditLog.performed_at))
                stmt = stmt.limit(limit).offset(offset)

                result = await self.session.execute(stmt)
                audits = result.scalars().all()

                for audit in audits:
                    history.append({
                        "action": audit.action,
                        "performed_at": audit.performed_at.isoformat() if audit.performed_at else None,
                        "performed_by": str(audit.performed_by) if audit.performed_by else None,
                        "old_values": audit.old_values,
                        "new_values": audit.new_values,
                        "changed_fields": audit.changed_fields,
                        "reason": audit.reason
                    })
            else:
                return ServiceResult.error_result(
                    message=f"Unsupported entity type: {entity_type}",
                    errors=["INVALID_ENTITY_TYPE"]
                )

            return ServiceResult.success_result(
                data={
                    "history": history,
                    "total": len(history),
                    "entity_type": entity_type,
                    "entity_id": str(entity_id)
                },
                message=f"Found {len(history)} audit records"
            )

        except Exception as e:
            logger.error(f"Error querying entity history: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to query entity history",
                errors=[str(e)]
            )

    async def get_financial_audit_trail(
        self,
        account_id: UUID,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        min_amount: Optional[float] = None,
        action_types: Optional[List[str]] = None,
        limit: int = 100,
        offset: int = 0
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get financial audit trail for SOX compliance.

        Args:
            account_id: Account ID for multi-tenancy
            start_date: Start date for filtering
            end_date: End date for filtering
            min_amount: Minimum transaction amount to include
            action_types: List of action types to filter
            limit: Maximum records to return
            offset: Pagination offset

        Returns:
            ServiceResult with financial audit records
        """
        try:
            financial_audits = []

            # Query CapEx Proposal Audits (financial transactions)
            stmt = select(CapExProposalAudit)

            # Filter by date range
            if start_date:
                stmt = stmt.where(CapExProposalAudit.performed_at >= start_date)
            if end_date:
                stmt = stmt.where(CapExProposalAudit.performed_at <= end_date)

            # Filter by action types (approvals, amount changes)
            if action_types:
                stmt = stmt.where(CapExProposalAudit.action.in_(action_types))
            else:
                # Default to financial actions
                stmt = stmt.where(CapExProposalAudit.action.in_([
                    'CREATE_CAPEX_PROPOSAL',
                    'UPDATE_CAPEX_PROPOSAL',
                    'APPROVE_CAPEX_PROPOSAL',
                    'REJECT_CAPEX_PROPOSAL'
                ]))

            stmt = stmt.order_by(desc(CapExProposalAudit.performed_at))
            stmt = stmt.limit(limit).offset(offset)

            result = await self.session.execute(stmt)
            audits = result.scalars().all()

            for audit in audits:
                # Extract amount from new_values
                new_values = audit.new_values or {}
                amount = new_values.get('amount') or new_values.get('requested_amount')

                # Apply min_amount filter
                if min_amount and amount:
                    try:
                        if float(amount) < min_amount:
                            continue
                    except (ValueError, TypeError):
                        pass

                financial_audits.append({
                    "entity_type": "capex_proposal",
                    "entity_id": str(audit.proposal_id),
                    "action": audit.action,
                    "performed_at": audit.performed_at.isoformat() if audit.performed_at else None,
                    "performed_by": str(audit.performed_by) if audit.performed_by else None,
                    "amount": amount,
                    "currency": new_values.get('currency'),
                    "old_values": audit.old_values,
                    "new_values": audit.new_values,
                    "changed_fields": audit.changed_fields,
                    "checksum": audit.checksum
                })

            # Query AOP Project Audits (budget allocations)
            stmt = select(AOPProjectAuditLog)

            if start_date:
                stmt = stmt.where(AOPProjectAuditLog.performed_at >= start_date)
            if end_date:
                stmt = stmt.where(AOPProjectAuditLog.performed_at <= end_date)

            stmt = stmt.order_by(desc(AOPProjectAuditLog.performed_at))
            stmt = stmt.limit(limit).offset(offset)

            result = await self.session.execute(stmt)
            aop_audits = result.scalars().all()

            for audit in aop_audits:
                new_values = audit.new_values or {}
                budget = new_values.get('total_budget')

                if min_amount and budget:
                    try:
                        if float(budget) < min_amount:
                            continue
                    except (ValueError, TypeError):
                        pass

                financial_audits.append({
                    "entity_type": "aop_project",
                    "entity_id": str(audit.project_id),
                    "action": audit.action,
                    "performed_at": audit.performed_at.isoformat() if audit.performed_at else None,
                    "performed_by": str(audit.performed_by) if audit.performed_by else None,
                    "amount": budget,
                    "currency": new_values.get('currency'),
                    "old_values": audit.old_values,
                    "new_values": audit.new_values,
                    "changed_fields": audit.changed_fields
                })

            # Sort by timestamp
            financial_audits.sort(key=lambda x: x['performed_at'] or '', reverse=True)

            return ServiceResult.success_result(
                data={
                    "financial_audits": financial_audits[:limit],
                    "total": len(financial_audits),
                    "filters": {
                        "account_id": str(account_id),
                        "start_date": start_date.isoformat() if start_date else None,
                        "end_date": end_date.isoformat() if end_date else None,
                        "min_amount": min_amount
                    }
                },
                message=f"Found {len(financial_audits)} financial audit records"
            )

        except Exception as e:
            logger.error(f"Error querying financial audit trail: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to query financial audit trail",
                errors=[str(e)]
            )
