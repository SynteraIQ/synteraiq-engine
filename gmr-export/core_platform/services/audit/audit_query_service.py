"""
Audit Query Service

Provides query capabilities for audit trails across all entities.
Supports filtering, pagination, and aggregation for compliance reporting.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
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

        Uses AuditRepository following clean architecture pattern.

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
            from core_platform.repositories.audit import AuditRepository

            # Use repository for data access (clean architecture)
            audit_repo = AuditRepository(self.session)

            # Get activities across all entity types
            activities = await audit_repo.get_user_activity(
                user_id=user_id,
                action_types=action_types,
                start_date=start_date,
                end_date=end_date,
                limit=limit,
                offset=offset
            )

            return ServiceResult.success_result(
                data={
                    "activities": activities,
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

        Uses AuditRepository following clean architecture pattern.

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
            from core_platform.repositories.audit import AuditRepository

            # Use repository for data access (clean architecture)
            audit_repo = AuditRepository(self.session)

            history = await audit_repo.get_entity_history(
                entity_type=entity_type,
                entity_id=entity_id,
                start_date=start_date,
                end_date=end_date,
                limit=limit,
                offset=offset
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

        except ValueError as e:
            # Invalid entity type
            logger.error(f"Invalid entity type: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=str(e),
                errors=["INVALID_ENTITY_TYPE"]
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

        Uses AuditRepository for data access, applies business logic for financial filtering.

        Args:
            account_id: Account ID for multi-tenancy
            start_date: Start date for filtering
            end_date: End date for filtering
            min_amount: Minimum transaction amount to include (business logic filter)
            action_types: List of action types to filter
            limit: Maximum records to return
            offset: Pagination offset

        Returns:
            ServiceResult with financial audit records
        """
        try:
            from core_platform.repositories.audit import AuditRepository

            # Use repository for data access (clean architecture)
            audit_repo = AuditRepository(self.session)

            financial_audits = []

            # Default financial action types
            default_action_types = [
                'CREATE_CAPEX_PROPOSAL',
                'UPDATE_CAPEX_PROPOSAL',
                'APPROVE_CAPEX_PROPOSAL',
                'REJECT_CAPEX_PROPOSAL'
            ]

            # Get CapEx Proposal audits
            capex_audits = await audit_repo.get_audits_by_entity_type(
                entity_type="capex_proposal",
                action_types=action_types or default_action_types,
                start_date=start_date,
                end_date=end_date,
                limit=limit,
                offset=offset
            )

            # Apply business logic: min_amount filtering and field extraction
            for audit in capex_audits:
                new_values = audit.get('new_values') or {}
                amount = new_values.get('amount') or new_values.get('requested_amount')

                # Business logic: filter by minimum amount
                if min_amount and amount:
                    try:
                        if float(amount) < min_amount:
                            continue
                    except (ValueError, TypeError):
                        pass

                # Enrich audit record with financial-specific fields
                audit["entity_type"] = "capex_proposal"
                audit["amount"] = amount
                audit["currency"] = new_values.get('currency')
                financial_audits.append(audit)

            # Get AOP Project audits (budget allocations)
            aop_audits = await audit_repo.get_audits_by_entity_type(
                entity_type="aop_project",
                start_date=start_date,
                end_date=end_date,
                limit=limit,
                offset=offset
            )

            # Apply business logic: min_amount filtering for budgets
            for audit in aop_audits:
                new_values = audit.get('new_values') or {}
                budget = new_values.get('total_budget')

                # Business logic: filter by minimum budget
                if min_amount and budget:
                    try:
                        if float(budget) < min_amount:
                            continue
                    except (ValueError, TypeError):
                        pass

                # Enrich audit record with financial-specific fields
                audit["entity_type"] = "aop_project"
                audit["amount"] = budget
                audit["currency"] = new_values.get('currency')
                financial_audits.append(audit)

            # Sort by timestamp
            financial_audits.sort(key=lambda x: x.get('performed_at') or '', reverse=True)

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
