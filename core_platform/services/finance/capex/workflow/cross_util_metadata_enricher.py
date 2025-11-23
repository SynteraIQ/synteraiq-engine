"""
Cross-Utilization Metadata Enricher

Helper functions to enrich workflow steps with cross-util allocation metadata.
Used by workflow_submission_service to add allocation-specific fields to steps
after the resolver-based step creation.
"""

from typing import Dict, Any, List, Optional
from decimal import Decimal
import logging

logger = logging.getLogger(__name__)


def enrich_step_with_cross_util_metadata(
    step: Dict[str, Any],
    proposal: Any,
    level_config: Dict[str, Any],
    level_idx: int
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
    """
    if not proposal.is_cross_util:
        return  # Not a cross-util proposal, nothing to enrich

    # Initialize metadata if not present
    if 'metadata' not in step:
        step['metadata'] = {}

    # Add can_edit_allocations from level config
    can_edit_allocations = level_config.get('can_edit_allocations', False)
    if can_edit_allocations:
        step['metadata']['can_edit_allocations'] = True
        logger.info(f"  ✓ Added can_edit_allocations=true to step '{step.get('name')}'")

    # Add cross-util identifiers
    step['metadata']['is_cross_util_step'] = True

    # Add proposal currency for amount conversion (display units → absolute rupees)
    # Allocation amounts from UI are in display units (Lacs), but must be stored in absolute rupees
    if proposal.currency:
        step['metadata']['proposal_currency'] = proposal.currency
        logger.debug(f"  ✓ Added proposal_currency={proposal.currency} to step metadata")

    if proposal.cross_util_request:
        step['metadata']['cross_util_request_id'] = str(proposal.cross_util_request.id)
        step['metadata']['cross_util_type'] = proposal.cross_util_type
        step['metadata']['fiscal_year'] = proposal.cross_util_request.fiscal_year

        # Add shortfall amount (total needed - proposal amount)
        if proposal.cross_util_request.shortfall_amount:
            step['metadata']['shortfall_amount'] = float(proposal.cross_util_request.shortfall_amount)

    # Add initiator selections (if this step can edit allocations)
    # NOTE: cross_util_initiator_selections is stored as JSONB (list of dicts), not objects
    if can_edit_allocations and proposal.cross_util_initiator_selections:
        initiator_selections = []
        for selection in proposal.cross_util_initiator_selections:
            # Handle both dict (JSONB) and object formats
            if isinstance(selection, dict):
                initiator_selections.append({
                    'project_id': str(selection.get('project_id', '')),
                    'project_name': selection.get('project_name', ''),
                    'amount': float(selection.get('amount', 0))
                })
            else:
                # Handle object format (if it's ever used)
                initiator_selections.append({
                    'project_id': str(getattr(selection, 'project_id', '')),
                    'project_name': getattr(selection, 'project_name', ''),
                    'amount': float(getattr(selection, 'amount', 0))
                })
        step['metadata']['initiator_selections'] = initiator_selections
        logger.info(f"  ✓ Added {len(initiator_selections)} initiator selections to step")

    # Add department context for allocation
    if proposal.department_id:
        step['metadata']['department_id'] = str(proposal.department_id)

    # Determine cross-util action based on level and resolver
    resolver = level_config.get('resolver')
    if resolver == 'requesting_department' and level_idx == 0:
        # First level with requesting_department resolver = Source HOD
        step['metadata']['cross_util_action'] = 'allocate'
        step['metadata']['step_role'] = 'source_hod'
    elif resolver == 'donor_departments':
        # Donor HOD steps
        step['metadata']['cross_util_action'] = 'approve_allocation'
        step['metadata']['step_role'] = 'donor_hod'
    elif resolver == 'account' and proposal.cross_util_type:
        # SPG/account-level step
        if 'shortfall' in (level_config.get('name', '').lower() or ''):
            step['metadata']['cross_util_action'] = 'allocate_shortfall'
            step['metadata']['step_role'] = 'spg'


def enrich_steps_with_cross_util_metadata(
    steps: List[Dict[str, Any]],
    proposal: Any,
    approval_levels: List[Dict[str, Any]]
) -> None:
    """
    Enrich multiple steps with cross-util metadata.

    Iterates through steps and their corresponding approval level configs,
    adding cross-util metadata where applicable.

    Args:
        steps: List of step dictionaries to enrich (modified in-place)
        proposal: Proposal entity with cross-util data
        approval_levels: List of approval level configurations from matrix
    """
    if not proposal.is_cross_util:
        logger.info("  ℹ️ Not a cross-util proposal, skipping metadata enrichment")
        return

    logger.info("🎨 Enriching steps with cross-util allocation metadata...")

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

            enrich_step_with_cross_util_metadata(step, proposal, level_config, level_idx)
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
