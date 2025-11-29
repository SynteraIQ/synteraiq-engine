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
from core_platform.utils.currency_utils import normalize_unit, to_absolute, to_display
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


@activity.defn(name="save_cross_util_allocations")
async def save_cross_util_allocations(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Save project selections for cross-utilization and calculate remaining shortfall.

    CapEx-specific activity for handling cross-utilization budget allocations.
    Generic activity - can be called from any allocation step (not tied to HOD).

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
    project_selections = params.get("project_selections", []) or []  # Handle None or missing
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
    proposal_currency = normalize_unit(context.get("proposal_currency", "Lacs"))
    logger.info(f"💰 Proposal currency: {proposal_currency} | Will convert allocation amounts to absolute rupees")

    # Handle empty selections (HOD cleared all initiator selections)
    # In this case, shortfall = full requested amount
    if not project_selections:
        logger.info(
            f"💰 HOD cleared all selections | "
            f"request={cross_util_request_id} | "
            f"Setting shortfall to full requested amount"
        )

        # Get requested amount from context (already set at workflow submission)
        requested_amount_rupees = Decimal(str(context.get("cross_util_requested_amount", 0)))
        requested_amount_display = to_display(requested_amount_rupees, proposal_currency)

        return {
            "total_allocated": 0,
            "total_allocated_display": 0,
            "remaining_shortfall": float(requested_amount_rupees),
            "remaining_shortfall_display": float(requested_amount_display),
            "currency_unit": proposal_currency,
            "allocations_saved": 0
        }

    logger.info(
        f"💰 Saving HOD allocations | "
        f"request={cross_util_request_id} | "
        f"projects={len(project_selections)}"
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

            # FIX 3: Supersede existing allocations before creating new ones
            # This handles the hold/release flow where HOD may re-approve with different selections
            existing_allocations = await allocation_repo.find_by_filters(
                cross_utilization_request_id=cross_util_request_id
            )

            superseded_count = 0
            for existing in existing_allocations:
                if existing.status in ['pending', 'approved']:
                    # Release budget reservation before superseding
                    try:
                        if existing.aop_project_id:
                            await budget_mutation_service.release_budget_reservation(
                                project_id=existing.aop_project_id,
                                amount=existing.allocated_amount,
                                fiscal_year=fiscal_year,
                                reference_type="cross_utilization",
                                reference_id=cross_util_request_id,
                                department_id=existing.donor_department_id
                            )
                            logger.info(
                                f"  🔄 Released reservation: {existing.allocated_amount:,.2f} rupees "
                                f"from project {existing.aop_project_id}"
                            )
                    except Exception as e:
                        logger.warning(f"  ⚠️ Failed to release reservation for allocation {existing.id}: {e}")

                    # Mark as superseded
                    existing.status = 'superseded'
                    superseded_count += 1

            if superseded_count > 0:
                logger.info(f"🔄 Superseded {superseded_count} existing allocations for re-approval")

            # Save allocations and reserve budget
            allocations_created = []
            total_allocated_rupees = Decimal("0")

            for selection in project_selections:
                project_id = UUID(selection["project_id"])
                project_name = selection.get("project_name", "")

                # IMPORTANT: Amount from UI is in display units (e.g., 5.0 for ₹5L)
                # Convert to absolute rupees before storing (consistent with BudgetAllocation)
                amount_display = Decimal(str(selection.get("amount", 0)))
                amount_rupees = to_absolute(amount_display, proposal_currency)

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
                
                # Validate department_id is set (required for donor_department_id)
                if not department_id:
                    logger.error(
                        f"Project {project.name} (ID: {project_id}) does not have a department_id set. "
                        f"Cannot create cross-utilization allocation. Skipping this allocation."
                    )
                    continue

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
            total_allocated_display = to_display(total_allocated_rupees, proposal_currency)
            remaining_shortfall_display = to_display(remaining_shortfall, proposal_currency)

            logger.info(
                f"✅ Saved {len(allocations_created)} allocations | "
                f"total_allocated={total_allocated_rupees:,.2f} rupees | "
                f"remaining_shortfall={remaining_shortfall:,.2f} rupees"
            )

            await session.commit()

            return {
                "total_allocated": float(total_allocated_rupees),
                "total_allocated_display": float(total_allocated_display),
                "remaining_shortfall": float(remaining_shortfall),
                "remaining_shortfall_display": float(remaining_shortfall_display),
                "currency_unit": proposal_currency,
                "allocations_saved": len(allocations_created)
            }

        except Exception as e:
            await session.rollback()
            logger.error(f"Error saving HOD allocations: {e}")
            raise Exception(f"Failed to save HOD allocations: {str(e)}") from e

    raise Exception("Unexpected code path in save_cross_util_allocations")
