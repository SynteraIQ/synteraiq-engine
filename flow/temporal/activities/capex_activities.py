"""
CapEx-Specific Temporal Activities

Domain-specific activities for CapEx workflow operations.
Keeps generic workflow_persistence.py clean of domain logic.
"""

from typing import Dict, Any
from uuid import UUID
from decimal import Decimal
from temporalio import activity

from core_platform.db import get_async_session
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


def _convert_to_absolute_rupees(amount: Decimal, currency: str) -> Decimal:
    """
    Convert amount from display unit to absolute rupees.

    Proposal amounts are stored in display units (Lacs/Crores).
    Allocations must be stored in absolute rupees (consistent with BudgetAllocation).

    Args:
        amount: Amount in display unit (e.g., 5.0 for ₹5L)
        currency: Unit (Lacs, L, Cr, Crores, INR, etc.) - case-insensitive

    Returns:
        Amount in absolute rupees (e.g., 500000 for ₹5L)
    """
    if not currency:
        logger.warning("Currency not provided, assuming amount is already in absolute rupees")
        return amount

    # Normalize currency (case-insensitive, strip whitespace)
    normalized = currency.strip().upper() if currency else 'INR'

    # Check for Lacs/Lakhs variants
    if normalized in ['LACS', 'L', 'LAC', 'LAKHS', 'LAKH']:
        return amount * Decimal('100000')  # 1 Lakh = 1,00,000
    # Check for Crores variants
    elif normalized in ['CR', 'CRORES', 'CRORE']:
        return amount * Decimal('10000000')  # 1 Crore = 1,00,00,000
    else:
        # Default: assume already in rupees (INR, Rupees, etc.)
        logger.debug(f"Currency '{currency}' (normalized: '{normalized}') not recognized as display unit. Assuming amount is already in absolute rupees.")
        return amount


@activity.defn(name="save_hod_cross_util_allocations")
async def save_hod_cross_util_allocations(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Save HOD's project selections for cross-utilization and calculate remaining shortfall.

    CapEx-specific activity for handling cross-utilization budget allocations.

    NOTE: The workflow + UI operate entirely in the proposal's display unit
    (e.g., Lacs). Every amount received in `project_selections` is therefore a
    display value and must be converted to absolute rupees before persistence.

    Args:
        params: {
            "step_id": str,
            "workflow_run_id": str,
            "project_selections": [{"project_id": str, "project_name": str, "amount": float}, ...],  # display units
            "allocated_by": str (UUID),
            "context": dict (workflow context with cross_util_request_id, etc.)
        }

    Returns:
        {
            "total_allocated": float,
            "remaining_shortfall": float,
            "allocations_saved": int
        }
    """
    project_selections = params["project_selections"]
    allocated_by = UUID(params["allocated_by"])
    context = params.get("context", {})

    # Get cross_util_request_id from context
    cross_util_request_id = context.get("cross_util_request_id")
    if not cross_util_request_id:
        logger.warning("No cross_util_request_id in context, cannot save HOD allocations")
        return {"total_allocated": 0, "remaining_shortfall": 0, "allocations_saved": 0}

    cross_util_request_id = UUID(cross_util_request_id) if isinstance(cross_util_request_id, str) else cross_util_request_id

    # Get proposal currency from context (display unit → absolute rupees conversion)
    # Amounts from UI / metadata are in display units (Lacs/Crores) and converted exactly once here.
    proposal_currency = context.get("proposal_currency", "Lacs")
    logger.info(f"💰 Proposal currency: {proposal_currency} | Will convert allocation amounts to absolute rupees")

    logger.info(
        f"💰 Saving HOD allocations | "
        f"request={cross_util_request_id} | "
        f"projects={len(project_selections)} | "
        f"total_allocated={total_allocated}"
    )

    async for session in get_async_session():
        try:
            # Import CapEx-specific repositories and services
            from core_platform.repositories.finance.capex.budget import (
                CrossUtilizationRequestRepository,
                CrossUtilizationAllocationRepository
            )
            from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository
            from core_platform.entities.finance.capex import CrossUtilizationAllocation
            from core_platform.services.finance.capex.budget.mutation_service import BudgetMutationService
            from core_platform.services.finance.capex.budget.project_port_adapter import AOPProjectPortAdapter

            request_repo = CrossUtilizationRequestRepository(session)
            allocation_repo = CrossUtilizationAllocationRepository(session)
            budget_alloc_repo = BudgetAllocationRepository(session)

            # Get the cross-util request to get requested amount
            cross_util_request = await request_repo.get_by_id(cross_util_request_id)
            if not cross_util_request:
                raise Exception(f"Cross-util request {cross_util_request_id} not found")

            requested_amount = cross_util_request.requested_amount
            fiscal_year = cross_util_request.fiscal_year

            # Initialize budget mutation service for reservations
            project_port = AOPProjectPortAdapter(session)
            budget_mutation_service = BudgetMutationService(session=session, project_service=project_port)

            # Save allocations and reserve budget
            allocations_created = []
            total_allocated_rupees = Decimal("0")

            for selection in project_selections:
                project_id = UUID(selection["project_id"])
                project_name = selection.get("project_name", "")

                # IMPORTANT: Amount from UI is in display units (e.g., 5.0 for ₹5L)
                # Convert to absolute rupees before storing (consistent with BudgetAllocation)
                amount_display = Decimal(str(selection.get("amount", 0)))
                amount_rupees = _convert_to_absolute_rupees(amount_display, proposal_currency)

                logger.debug(
                    f"  💰 Converting allocation amount: {amount_display} {proposal_currency} → {amount_rupees:,.2f} rupees "
                    f"(project: {project_name})"
                )

                # Get department from project
                from core_platform.repositories.finance.capex import AOPProjectRepository
                project_repo = AOPProjectRepository(session)
                project = await project_repo.get_by_id(project_id)

                if not project:
                    logger.warning(f"Project {project_id} not found, skipping allocation")
                    continue

                department_id = project.department_id

                # Create allocation with absolute rupees
                allocation = CrossUtilizationAllocation(
                    cross_utilization_request_id=cross_util_request_id,
                    aop_project_id=project_id,
                    donor_department_id=department_id,
                    allocated_amount=amount_rupees,  # ✅ Absolute rupees
                    status="pending",
                    allocated_by=allocated_by
                )

                created = await allocation_repo.create(allocation)
                allocations_created.append(created)
                total_allocated_rupees += amount_rupees

                # Reserve budget for this allocation (expects absolute rupees)
                try:
                    await budget_mutation_service.reserve_budget(
                        project_id=project_id,
                        amount=amount_rupees,  # ✅ Absolute rupees
                        fiscal_year=fiscal_year,
                        reference_type="cross_utilization",
                        reference_id=cross_util_request_id,
                        department_id=department_id
                    )
                    logger.info(f"  ✅ Reserved {amount_rupees:,.2f} rupees ({amount_display} {proposal_currency}) from project {project_name}")
                except Exception as e:
                    logger.error(f"  ❌ Failed to reserve budget for project {project_name}: {e}")
                    # Continue with other allocations even if one fails
                    continue

            # Calculate remaining shortfall (both in absolute rupees)
            remaining_shortfall = requested_amount - total_allocated_rupees

            logger.info(
                f"✅ Saved {len(allocations_created)} allocations | "
                f"total_allocated={total_allocated_rupees:,.2f} rupees | "
                f"remaining_shortfall={remaining_shortfall:,.2f} rupees"
            )

            await session.commit()

            return {
                "total_allocated": float(total_allocated_rupees),  # ✅ Absolute rupees
                "remaining_shortfall": float(remaining_shortfall),  # ✅ Absolute rupees
                "allocations_saved": len(allocations_created)
            }

        except Exception as e:
            await session.rollback()
            logger.error(f"Error saving HOD allocations: {e}")
            raise Exception(f"Failed to save HOD allocations: {str(e)}") from e

    raise Exception("Unexpected code path in save_hod_cross_util_allocations")
