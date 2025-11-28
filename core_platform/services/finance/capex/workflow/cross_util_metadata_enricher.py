"""
Cross-Utilization Metadata Enricher

Helper functions to enrich workflow steps with cross-util allocation metadata.
Used by workflow_submission_service to add allocation-specific fields to steps
after the resolver-based step creation.

IMPORTANT: Every amount injected into step metadata is stored in the proposal's
display unit (typically Lacs/Crores). This keeps the frontend simple and aligns
with the user's view of the numbers. Actual persistence to budget tables still
happens in absolute rupees while saving allocations.

Key rules for this module:
- `proposal_currency` (aka display unit) is copied into every cross-util step.
- `initiator_selections[].amount`, `shortfall_amount`, and any other numeric field
  MUST remain in display units.
- Conversions to absolute rupees take place only inside budget-saving activities
  (see `flow.temporal.activities.capex_activities._convert_to_absolute_rupees`).
"""

from typing import Dict, Any, List, Optional
from decimal import Decimal
import logging

from core_platform.utils.currency_utils import (
    normalize_unit,
    to_absolute,
    to_display,
)

logger = logging.getLogger(__name__)


def enrich_step_with_cross_util_metadata(
    step: Dict[str, Any],
    proposal: Any,
    level_config: Dict[str, Any],
    level_idx: int,
    cross_util_request_id: Optional[str] = None
) -> None:
    """
    Enrich a step with cross-utilization allocation metadata.

    Modifies the step dict in-place to add:
    - can_edit_allocations flag
    - initiator_selections (project selections from proposal)
    - cross_util_request_id, shortfall_amount, etc.

    Args:
        step: Step dictionary to enrich (modified in-place)
        proposal: Proposal entity with cross-util data
        level_config: Approval level configuration from matrix
        level_idx: Level index (0-based)
        cross_util_request_id: Optional cross-util request ID (if relationship not loaded)
    """
    if not proposal.is_cross_util:
        return  # Not a cross-util proposal, nothing to enrich

    # Initialize metadata if not present
    if 'metadata' not in step:
        step['metadata'] = {}

    # Determine can_edit_allocations: check explicit config first, then resolver-based defaults
    resolver = level_config.get('resolver')

    # Priority 1: Check explicit can_edit_allocations from approval matrix
    if 'can_edit_allocations' in level_config:
        can_edit_allocations = bool(level_config.get('can_edit_allocations'))
        logger.info(f"  ✓ Using explicit can_edit_allocations={can_edit_allocations} from approval matrix")
    else:
        # Priority 2: Resolver-based defaults
        if resolver == 'source':
            # Source HOD can edit (for internal cross-util, adjusts initiator selections)
            can_edit_allocations = True
            logger.info(f"  ✓ Auto-set can_edit_allocations=true (source resolver)")
        elif resolver == 'strategic':
            # Strategic resolver can edit (SPG, VP, CEO - account-level approvers)
            can_edit_allocations = True
            logger.info(f"  ✓ Auto-set can_edit_allocations=true (strategic resolver)")
        elif resolver == 'donors':
            # Donor HODs can only approve, not edit
            can_edit_allocations = False
            logger.info(f"  ✓ Auto-set can_edit_allocations=false (donors resolver)")
        elif resolver == 'role':
            # Role-based resolver cannot edit (simple role assignment)
            can_edit_allocations = False
            logger.info(f"  ✓ Auto-set can_edit_allocations=false (role resolver)")
        else:
            # Default: cannot edit
            can_edit_allocations = False
            logger.info(f"  ✓ Auto-set can_edit_allocations=false (resolver={resolver}, default)")

    # Set the flag in metadata (always set, even if False, for UI clarity)
    step['metadata']['can_edit_allocations'] = can_edit_allocations

    # Add cross-util identifiers
    step['metadata']['is_cross_util_step'] = True

    # Add proposal currency (display unit used everywhere in metadata)
    amount_unit = normalize_unit(proposal.currency or "Lacs")
    step['metadata']['proposal_currency'] = amount_unit
    step['metadata']['amount_display_unit'] = amount_unit  # Alias for clarity in UI
    logger.debug(
        "  ✓ Using proposal currency unit '%s' for cross-util metadata on step '%s'",
        amount_unit,
        step.get('name'),
    )

    # Add cross_util_request_id - ALWAYS add for cross-util steps
    # Try multiple sources: parameter, relationship, or query directly
    request_id = None
    if cross_util_request_id:
        request_id = cross_util_request_id
        logger.debug(f"  ✓ Using cross_util_request_id from parameter: {request_id}")
    elif proposal.cross_util_request:
        request_id = str(proposal.cross_util_request.id)
        logger.debug(f"  ✓ Using cross_util_request_id from relationship: {request_id}")

    # Always add cross_util_type even if request_id not found yet
    if proposal.cross_util_type:
        step['metadata']['cross_util_type'] = proposal.cross_util_type

    if request_id:
        step['metadata']['cross_util_request_id'] = request_id
        logger.info(f"  ✓ Added cross_util_request_id={request_id} to step '{step.get('name')}'")

        # Add fiscal_year and shortfall if relationship is loaded
        if proposal.cross_util_request:
            step['metadata']['fiscal_year'] = proposal.cross_util_request.fiscal_year
            # Add shortfall amount (total needed - proposal amount) in display units
            if proposal.cross_util_request.shortfall_amount:
                shortfall_display = Decimal(str(proposal.cross_util_request.shortfall_amount))
                shortfall_abs = to_absolute(shortfall_display, amount_unit)
                step['metadata']['shortfall_amount'] = float(shortfall_display)
                step['metadata']['shortfall_amount_display'] = float(shortfall_display)
                step['metadata']['shortfall_amount_abs'] = float(shortfall_abs)
                logger.debug(
                    "  ✓ Stored shortfall_amount=%s (%s) | abs=%s rupees",
                    shortfall_display,
                    amount_unit,
                    shortfall_abs,
                )
    else:
        # IMPORTANT: cross_util_request_id is required for cross-util steps
        # Log warning but don't fail - it might be created later or missing temporarily
        logger.warning(
            f"⚠️ cross_util_request_id not found for cross-util step '{step.get('name')}' | "
            f"proposal.is_cross_util={proposal.is_cross_util} | "
            f"cross_util_type={proposal.cross_util_type} | "
            f"This step will not be able to save allocations without request_id"
        )

    # Add initiator selections (if this step can edit allocations)
    # NOTE: Values are already in display units at proposal creation time, so keep as-is.
    if can_edit_allocations and proposal.cross_util_initiator_selections:
        initiator_selections = []
        for selection in proposal.cross_util_initiator_selections:
            # Handle both dict (JSONB) and object formats
            if isinstance(selection, dict):
                project_id = selection.get('project_id')
                project_name = selection.get('project_name', '')
                raw_amount = selection.get('amount')
            else:
                project_id = getattr(selection, 'project_id', None)
                project_name = getattr(selection, 'project_name', '')
                raw_amount = getattr(selection, 'amount', None)

            if raw_amount is None:
                logger.warning(
                    "  ⚠️ Initiator selection missing amount (project_id=%s). Defaulting to 0 %s.",
                    project_id,
                    amount_unit,
                )
            amount_display = Decimal(str(raw_amount or 0))
            amount_abs = to_absolute(amount_display, amount_unit)
            entry = {
                'project_id': str(project_id or ''),
                'project_name': project_name,
                'amount': float(amount_display),  # legacy key
                'amount_display': float(amount_display),
                'amount_abs': float(amount_abs),
                'currency_unit': amount_unit,
            }
            initiator_selections.append(entry)

        step['metadata']['initiator_selections'] = initiator_selections
        logger.info(
            "  ✓ Added %s initiator selections to step '%s' (unit: %s)",
            len(initiator_selections),
            step.get('name'),
            amount_unit,
        )
        logger.debug(
            "    ↳ First selection preview: %s",
            initiator_selections[0] if initiator_selections else None,
        )

    # Add department context for allocation
    if proposal.department_id:
        step['metadata']['department_id'] = str(proposal.department_id)
        # Add department_name for UI display
        if proposal.department:
            step['metadata']['department_name'] = proposal.department.name

    # Determine cross-util action and step_role based on resolver
    # (resolver already retrieved above)
    if resolver == 'source':
        # Source HOD
        step['metadata']['cross_util_action'] = 'allocate'
        step['metadata']['step_role'] = 'source_hod'
    elif resolver == 'donors':
        # Donor HOD steps
        step['metadata']['cross_util_action'] = 'approve_allocation'
        step['metadata']['step_role'] = 'donor_hod'
    elif resolver == 'strategic':
        # Strategic resolver (SPG, VP, CEO - account-level approvers)
        business_role_code = level_config.get('business_role_code', '').upper()
        if business_role_code == 'SPG' and proposal.cross_util_type == 'external':
            # SPG for external cross-util allocates shortfall
            step['metadata']['cross_util_action'] = 'allocate_shortfall'
            step['metadata']['step_role'] = 'spg'
        else:
            # VP/CEO or SPG for internal cross-util
            step['metadata']['cross_util_action'] = 'allocate'
            step['metadata']['step_role'] = 'senior_approver'
    elif resolver == 'role':
        # Role-based resolver (simple role assignment)
        step['metadata']['cross_util_action'] = 'approve'
        step['metadata']['step_role'] = 'role_approver'


def enrich_steps_with_cross_util_metadata(
    steps: List[Dict[str, Any]],
    proposal: Any,
    approval_levels: List[Dict[str, Any]],
    cross_util_request_id: Optional[str] = None
) -> None:
    """
    Enrich multiple steps with cross-util metadata.

    Iterates through steps and their corresponding approval level configs,
    adding cross-util metadata where applicable.

    Args:
        steps: List of step dictionaries to enrich (modified in-place)
        proposal: Proposal entity with cross-util data
        approval_levels: List of approval level configurations from matrix
        cross_util_request_id: Optional cross-util request ID (if relationship not loaded)
    """
    if not proposal.is_cross_util:
        logger.info("  ℹ️ Not a cross-util proposal, skipping metadata enrichment")
        return

    logger.info("🎨 Enriching steps with cross-util allocation metadata...")

    # Try to get cross_util_request_id if not provided
    if not cross_util_request_id and proposal.cross_util_request:
        cross_util_request_id = str(proposal.cross_util_request.id)
        logger.info(f"  ✓ Found cross_util_request_id from proposal relationship: {cross_util_request_id}")

    # Create mapping of level number to level config
    level_configs = {level['level']: level for level in approval_levels}

    enriched_count = 0
    for step in steps:
        # Only enrich approval steps (not trigger, not approval_chain)
        if step.get('type') != 'approval':
            continue

        # Get the level for this step
        step_level = step.get('level')
        if step_level and step_level in level_configs:
            level_config = level_configs[step_level]
            level_idx = step_level - 1  # Convert to 0-based index

            enrich_step_with_cross_util_metadata(step, proposal, level_config, level_idx, cross_util_request_id)
            enriched_count += 1

    logger.info(f"✅ Enriched {enriched_count} steps with cross-util metadata")


def get_cross_util_summary(proposal: Any) -> Dict[str, Any]:
    """
    Get summary of cross-util data for logging/debugging.

    Args:
        proposal: Proposal entity

    Returns:
        Dictionary with cross-util summary info
    """
    if not proposal.is_cross_util:
        return {"is_cross_util": False}

    summary = {
        "is_cross_util": True,
        "cross_util_type": proposal.cross_util_type,
        "has_request": bool(proposal.cross_util_request),
    }

    if proposal.cross_util_request:
        summary.update({
            "request_id": str(proposal.cross_util_request.id),
            "fiscal_year": proposal.cross_util_request.fiscal_year,
            "shortfall_amount": float(proposal.cross_util_request.shortfall_amount) if proposal.cross_util_request.shortfall_amount else None,
        })

    if proposal.cross_util_initiator_selections:
        summary["initiator_selections_count"] = len(proposal.cross_util_initiator_selections)
        # Handle both dict (JSONB) and object formats
        total_amount = 0
        for selection in proposal.cross_util_initiator_selections:
            if isinstance(selection, dict):
                total_amount += float(selection.get('amount', 0))
            else:
                total_amount += float(getattr(selection, 'amount', 0))
        summary["total_selected_amount"] = total_amount

    return summary
