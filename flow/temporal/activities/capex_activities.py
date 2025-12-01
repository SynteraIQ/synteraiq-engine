"""
CapEx-Specific Temporal Activities

Domain-specific activities for CapEx workflow operations.
Keeps generic workflow_persistence.py clean of domain logic.
"""

from typing import Dict, Any
from uuid import UUID
from decimal import Decimal
from temporalio import activity

from core_platform.db.async_session import get_async_session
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

    logger.info(
        f"💰 Saving allocations | "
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
            existing_allocations = await allocation_repo.find_by_request(
                request_id=cross_util_request_id
            )

            superseded_count = 0
            for existing in existing_allocations:
                if existing.status in ['pending', 'approved']:
                    # Release budget reservation before superseding
                    try:
                        if existing.donor_project_id:  # ✅ Correct field name
                            await budget_mutation_service.release_budget_reservation(
                                project_id=existing.donor_project_id,
                                amount=existing.allocated_amount,
                                fiscal_year=fiscal_year,
                                reference_type="cross_utilization",
                                reference_id=cross_util_request_id,
                                department_id=existing.donor_department_id
                            )
                            logger.info(
                                f"  🔄 Released reservation: {existing.allocated_amount:,.2f} rupees "
                                f"from project {existing.donor_project_id}"
                            )
                    except Exception as e:
                        logger.warning(f"  ⚠️ Failed to release reservation for allocation {existing.id}: {e}")

                    # Mark as superseded
                    existing.status = 'superseded'
                    superseded_count += 1

            if superseded_count > 0:
                logger.info(f"🔄 Superseded {superseded_count} existing allocations for re-approval")

            # STEP 1: Determine resolver type from step_run metadata (needed for selection history)
            resolver = 'source'  # Default resolver
            step_id = params.get("step_id")
            if step_id:
                try:
                    from core_platform.repositories.workflow import StepRunRepository
                    step_run_repo = StepRunRepository(session)
                    workflow_run_id = UUID(params.get("workflow_run_id"))
                    step_run = await step_run_repo.find_by_workflow_run_and_step_id(
                        workflow_run_id=workflow_run_id,
                        step_id=step_id
                    )
                    if step_run and step_run.context:
                        step_metadata = step_run.context.get('metadata', {})
                        resolver = step_metadata.get('resolver', 'source')
                        logger.info(f"  📝 Resolver type from step metadata: {resolver}")
                except Exception as e:
                    logger.warning(f"  ⚠️ Could not determine resolver type from step_run: {e}, using default 'source'")

            # STEP 2: Build enriched selections from project_selections (BEFORE creating allocations)
            # This is the PRIMARY update point for both Source HOD (resolver='source') and SPG (resolver='strategic')
            enriched_selections = []
            from core_platform.repositories.finance.capex import AOPProjectRepository
            from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository
            from core_platform.repositories.core.department import DepartmentRepository
            project_repo = AOPProjectRepository(session)
            budget_repo = BudgetAllocationRepository(session)
            dept_repo = DepartmentRepository(session)

            for selection in project_selections:
                project_id = UUID(selection["project_id"])
                project_name = selection.get("project_name", "")

                # IMPORTANT: Amount from UI is in display units (e.g., 5.0 for ₹5L)
                # Convert to absolute rupees for storage
                amount_display = Decimal(str(selection.get("amount", 0)))
                amount_rupees = to_absolute(amount_display, proposal_currency)

                logger.debug(
                    f"  💰 Converting selection amount: {amount_display} {proposal_currency} → {amount_rupees:,.2f} rupees "
                    f"(project: {project_name})"
                )

                # Get project and department info
                project = await project_repo.get_by_id(project_id)
                if not project:
                    logger.warning(f"Project {project_id} not found, skipping selection")
                    continue

                department_id = project.department_id
                if not department_id:
                    logger.error(
                        f"Project {project.name} (ID: {project_id}) does not have a department_id set. "
                        f"Cannot create selection. Skipping."
                    )
                    continue

                department = None
                if department_id:
                    department = await dept_repo.get_by_id(department_id)

                # Build enriched selection (single source of truth format)
                enriched_selection = {
                    'project_id': str(project_id),
                    'aop_project_id': str(project_id),
                    'project_name': project.name if project else project_name,
                    'project_no': project.project_no if project else '',
                    'department_id': str(department_id) if department_id else None,
                    'department_name': department.name if department else '',
                    'department_code': department.code if department else '',
                    'amount': float(amount_display),
                    'amount_display': float(amount_display),
                    'amount_abs': float(amount_rupees),
                    'currency_unit': proposal_currency,
                    'allocation_status': 'pending',  # Will be updated when allocation is created
                    'allocated_by': str(allocated_by) if allocated_by else None,
                    'allocated_at': None  # Will be set when allocation is created
                }
                enriched_selections.append(enriched_selection)

            # STEP 3: Update current_selections FIRST (via SelectionUpdateService)
            # This is the PRIMARY update point - current_selections is updated BEFORE allocations are created
            if enriched_selections:
                from core_platform.services.finance.capex.budget.selection_update_service import SelectionUpdateService
                selection_service = SelectionUpdateService(session)
                await selection_service.update_selections(
                    request_id=cross_util_request_id,
                    new_selections=enriched_selections,
                    currency_unit=proposal_currency,
                    updated_by=allocated_by,
                    resolver=resolver,  # 'source' for Source HOD, 'strategic' for SPG
                    action='updated'
                )
                logger.info(
                    f"✅ Updated request.current_selections FIRST with {len(enriched_selections)} selections "
                    f"(resolver={resolver}, version incremented) - This is the PRIMARY update point"
                )

                # Reload request to get updated current_selections
                await session.refresh(cross_util_request)
            else:
                # Empty selections - clear current_selections
                from core_platform.services.finance.capex.budget.selection_update_service import SelectionUpdateService
                selection_service = SelectionUpdateService(session)
                await selection_service.update_selections(
                    request_id=cross_util_request_id,
                    new_selections=[],
                    currency_unit=proposal_currency,
                    updated_by=allocated_by,
                    resolver=resolver,
                    action='updated'
                )
                await session.refresh(cross_util_request)
                logger.info(f"✅ Cleared request.current_selections (resolver={resolver})")

            # STEP 4: Create allocations based on updated current_selections (derived from selections)
            # Allocations are now derived from current_selections, not created independently
            allocations_created = []
            total_allocated_rupees = Decimal("0")

            # Read from updated current_selections
            selections = cross_util_request.current_selections.get('selections', []) if cross_util_request.current_selections else []

            for selection in selections:
                project_id = UUID(selection.get('project_id') or selection.get('aop_project_id'))
                if not project_id:
                    logger.warning(f"Selection missing project_id, skipping allocation creation")
                    continue

                amount_rupees = Decimal(str(selection.get('amount_abs', 0)))
                if amount_rupees <= 0:
                    logger.warning(f"Selection has invalid amount_abs: {amount_rupees}, skipping")
                    continue

                # Get project to verify it exists
                project = await project_repo.get_by_id(project_id)
                if not project:
                    logger.warning(f"Project {project_id} not found, skipping allocation")
                    continue

                department_id = UUID(selection.get('department_id')) if selection.get('department_id') else None
                if not department_id:
                    logger.error(f"Selection missing department_id for project {project.name}, skipping allocation")
                    continue

                # Find BudgetAllocation for this AOP project (required for donor_budget_id)
                budget_allocations, _ = await budget_repo.list_by_filters(
                    account_id=cross_util_request.account_id,
                    entity_type='AOPProject',
                    entity_id=project_id,
                    fiscal_year=fiscal_year,
                    budget_type='capex',
                    is_active=True,
                    limit=1,
                    offset=0
                )

                budget_alloc = budget_allocations[0] if budget_allocations else None
                if not budget_alloc:
                    logger.error(
                        f"BudgetAllocation not found for project {project.name} (ID: {project_id}) "
                        f"for fiscal year {fiscal_year}. Cannot create cross-utilization allocation. Skipping."
                    )
                    continue

                # Create allocation based on selection from current_selections
                allocation = CrossUtilizationAllocation(
                    account_id=cross_util_request.account_id,
                    request_id=cross_util_request_id,
                    donor_budget_id=budget_alloc.id,
                    donor_department_id=department_id,
                    donor_project_id=project_id,
                    allocated_amount=amount_rupees,  # From current_selections
                    status="pending",
                    allocated_by=allocated_by,
                    donor_name=project.name,
                    donor_code=project.project_no or ""
                )

                created = await allocation_repo.create(allocation)
                allocations_created.append(created)
                total_allocated_rupees += amount_rupees

                # Reserve budget for this allocation (expects absolute rupees)
                try:
                    await budget_mutation_service.reserve_budget(
                        project_id=project_id,
                        amount=amount_rupees,
                        fiscal_year=fiscal_year,
                        reference_type="cross_utilization",
                        reference_id=cross_util_request_id,
                        department_id=department_id
                    )
                    amount_display = to_display(amount_rupees, proposal_currency)
                    logger.info(f"  ✅ Reserved {amount_rupees:,.2f} rupees ({amount_display} {proposal_currency}) from project {project.name}")
                except Exception as e:
                    logger.error(f"  ❌ Failed to reserve budget for project {project.name}: {e}")
                    # Continue with other allocations even if one fails
                    continue

            # Calculate remaining shortfall (both in absolute rupees)
            remaining_shortfall = requested_amount - total_allocated_rupees
            total_allocated_display = to_display(total_allocated_rupees, proposal_currency)
            remaining_shortfall_display = to_display(remaining_shortfall, proposal_currency)

            logger.info(
                f"✅ Created {len(allocations_created)} allocations from current_selections | "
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
