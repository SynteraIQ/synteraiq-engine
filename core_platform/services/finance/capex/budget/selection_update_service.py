"""
Selection Update Service

Manages selection state and history tracking for CrossUtilizationRequest.
This service ensures CrossUtilizationRequest remains the single source of truth
for allocation selections across all workflow steps.
"""

import logging
from typing import Dict, Any, Optional, List
from uuid import UUID
from decimal import Decimal
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.finance.capex.cross_utilization_request import CrossUtilizationRequest
from core_platform.repositories.finance.capex.budget.cross_utilization_request import (
    CrossUtilizationRequestRepository
)
from core_platform.utils.currency_utils import to_absolute, to_display, normalize_unit

logger = logging.getLogger(__name__)


class SelectionUpdateService:
    """
    Service for managing selection state in CrossUtilizationRequest.

    Provides methods to:
    - Update current selections
    - Record selection changes in history
    - Get current selections
    - Get selection history
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.request_repo = CrossUtilizationRequestRepository(session)

    async def initialize_selections(
        self,
        request_id: UUID,
        initiator_selections: List[Dict[str, Any]],
        currency_unit: str,
        initiated_by: UUID
    ) -> None:
        """
        Initialize selections from initiator's proposal selections.

        Args:
            request_id: CrossUtilizationRequest ID
            initiator_selections: List of selection dicts from proposal
            currency_unit: Currency unit (e.g., "Lacs", "Crores")
            initiated_by: User who initiated the selections
        """
        request = await self.request_repo.get_by_id(request_id)
        if not request:
            raise ValueError(f"CrossUtilizationRequest {request_id} not found")

        # Normalize currency unit
        currency_unit = normalize_unit(currency_unit)

        # Convert initiator selections to standardized format
        selections = []
        total_amount = Decimal('0')
        total_amount_abs = Decimal('0')

        for selection in initiator_selections:
            # Handle both dict (JSONB) and object formats
            if isinstance(selection, dict):
                project_id = selection.get('project_id')
                project_name = selection.get('project_name', '')
                aop_project_id = selection.get('aop_project_id')
                department_id = selection.get('department_id')
                department_name = selection.get('department_name', '')
                department_code = selection.get('department_code', '')
                project_no = selection.get('project_no', '')
                raw_amount = selection.get('amount') or selection.get('amount_display')
            else:
                project_id = getattr(selection, 'project_id', None)
                project_name = getattr(selection, 'project_name', '')
                aop_project_id = getattr(selection, 'aop_project_id', None)
                department_id = getattr(selection, 'department_id', None)
                department_name = getattr(selection, 'department_name', '')
                department_code = getattr(selection, 'department_code', '')
                project_no = getattr(selection, 'project_no', '')
                raw_amount = getattr(selection, 'amount', None) or getattr(selection, 'amount_display', None)

            amount_display = Decimal(str(raw_amount or 0))
            amount_abs = to_absolute(amount_display, currency_unit)

            entry = {
                'project_id': str(project_id) if project_id else None,
                'project_name': project_name,
                'project_no': project_no,
                'aop_project_id': str(aop_project_id) if aop_project_id else None,
                'department_id': str(department_id) if department_id else None,
                'department_name': department_name,
                'department_code': department_code,
                'amount': float(amount_display),
                'amount_display': float(amount_display),
                'amount_abs': float(amount_abs),
                'currency_unit': currency_unit,
                'allocation_status': 'pending',
                'allocated_by': None,
                'allocated_at': None
            }
            selections.append(entry)
            total_amount += amount_display
            total_amount_abs += amount_abs

        # Create current_selections structure
        current_selections = {
            'selections': selections,
            'total_amount': float(total_amount),
            'total_amount_abs': float(total_amount_abs),
            'currency_unit': currency_unit,
            'status': 'initiator',
            'version': 1
        }

        # Create initial history entry
        selection_history = [{
            'version': 1,
            'resolver': 'initiator',
            'updated_by': str(initiated_by),
            'updated_at': datetime.utcnow().isoformat(),
            'selections': selections,
            'total_amount': float(total_amount),
            'total_amount_abs': float(total_amount_abs),
            'action': 'initialized'
        }]

        # Update request
        request.current_selections = current_selections
        request.selection_history = selection_history
        request.selections_updated_by = initiated_by
        request.selections_updated_at = datetime.utcnow()
        request.selections_version = 1

        logger.info(
            f"✅ Initialized selections for request {request_id}: "
            f"{len(selections)} selections, total={total_amount} {currency_unit}"
        )

    async def update_selections(
        self,
        request_id: UUID,
        new_selections: List[Dict[str, Any]],
        currency_unit: str,
        updated_by: UUID,
        resolver: str,
        action: str = 'updated'
    ) -> None:
        """
        Update current selections and record change in history.

        IDEMPOTENT: If called multiple times with same selections, only updates once.

        Args:
            request_id: CrossUtilizationRequest ID
            new_selections: List of updated selection dicts
            currency_unit: Currency unit
            updated_by: User updating the selections
            resolver: Resolver type ('source', 'strategic', etc.)
            action: Action type ('updated', 'modified', etc.)
        """
        request = await self.request_repo.get_by_id(request_id)
        if not request:
            raise ValueError(f"CrossUtilizationRequest {request_id} not found")

        # Normalize currency unit
        currency_unit = normalize_unit(currency_unit)

        # Convert new selections to standardized format
        selections = []
        total_amount = Decimal('0')
        total_amount_abs = Decimal('0')

        for selection in new_selections:
            amount_display = Decimal(str(selection.get('amount') or selection.get('amount_display', 0)))
            amount_abs = to_absolute(amount_display, currency_unit)

            entry = {
                'project_id': str(selection.get('project_id')) if selection.get('project_id') else None,
                'project_name': selection.get('project_name', ''),
                'project_no': selection.get('project_no', ''),
                'aop_project_id': str(selection.get('aop_project_id')) if selection.get('aop_project_id') else None,
                'department_id': str(selection.get('department_id')) if selection.get('department_id') else None,
                'department_name': selection.get('department_name', ''),
                'department_code': selection.get('department_code', ''),
                'amount': float(amount_display),
                'amount_display': float(amount_display),
                'amount_abs': float(amount_abs),
                'currency_unit': currency_unit,
                'allocation_status': selection.get('allocation_status', 'pending'),
                'allocated_by': str(selection.get('allocated_by')) if selection.get('allocated_by') else None,
                'allocated_at': selection.get('allocated_at')
            }
            selections.append(entry)
            total_amount += amount_display
            total_amount_abs += amount_abs

        # IDEMPOTENCY CHECK: Compare with current_selections
        # Only update if selections actually changed
        current_selections_data = request.current_selections or {}
        current_selections_list = current_selections_data.get('selections', [])

        # Check if selections are identical (comparing project_id and amount_abs)
        selections_changed = self._are_selections_different(
            current_selections_list,
            selections
        )

        if not selections_changed:
            logger.info(
                f"⏭️  Selections unchanged for request {request_id} - skipping update (idempotent)"
            )
            return

        # Update current_selections
        new_version = request.selections_version + 1
        current_selections = {
            'selections': selections,
            'total_amount': float(total_amount),
            'total_amount_abs': float(total_amount_abs),
            'currency_unit': currency_unit,
            'status': resolver,
            'version': new_version
        }

        # Add to history
        history_entry = {
            'version': new_version,
            'resolver': resolver,
            'updated_by': str(updated_by),
            'updated_at': datetime.utcnow().isoformat(),
            'selections': selections,
            'total_amount': float(total_amount),
            'total_amount_abs': float(total_amount_abs),
            'action': action
        }

        # Get existing history or create new list
        history = request.selection_history or []
        history.append(history_entry)

        # Update request
        request.current_selections = current_selections
        request.selection_history = history
        request.selections_updated_by = updated_by
        request.selections_updated_at = datetime.utcnow()
        request.selections_version = new_version

        logger.info(
            f"✅ Updated selections for request {request_id} (v{new_version}): "
            f"{len(selections)} selections, resolver={resolver}, action={action}"
        )

    def _are_selections_different(
        self,
        current: List[Dict[str, Any]],
        new: List[Dict[str, Any]]
    ) -> bool:
        """
        Compare two selection lists to check if they're different.

        Returns True if different, False if identical.
        """
        if len(current) != len(new):
            return True

        # Create sorted lists of (project_id, amount_abs) tuples for comparison
        def selection_key(sel):
            project_id = sel.get('project_id') or sel.get('aop_project_id') or ''
            amount = float(sel.get('amount_abs', 0))
            return (str(project_id), amount)

        current_sorted = sorted([selection_key(s) for s in current])
        new_sorted = sorted([selection_key(s) for s in new])

        return current_sorted != new_sorted

    async def get_current_selections(self, request_id: UUID) -> Optional[Dict[str, Any]]:
        """
        Get current selections for a request.

        Args:
            request_id: CrossUtilizationRequest ID

        Returns:
            Current selections dict or None if not found
        """
        request = await self.request_repo.get_by_id(request_id)
        if not request:
            return None

        return request.current_selections

    async def get_selection_history(self, request_id: UUID) -> List[Dict[str, Any]]:
        """
        Get selection history for a request.

        Args:
            request_id: CrossUtilizationRequest ID

        Returns:
            List of history entries
        """
        request = await self.request_repo.get_by_id(request_id)
        if not request:
            return []

        return request.selection_history or []

