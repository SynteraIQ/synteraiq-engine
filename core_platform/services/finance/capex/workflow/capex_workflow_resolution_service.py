"""
CapEx Workflow Resolution Service

Dynamically resolves and creates workflows based on CapEx proposal details,
approval thresholds, approval chains, and budget availability.

This implements the Dynamic Workflow Resolution design from DYNAMIC_WORKFLOW_RESOLUTION.md
"""

from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4
from decimal import Decimal
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.finance.capex import ApprovalMatrixRepository
from core_platform.repositories.core.business_role import BusinessRoleRepository
from core_platform.repositories.core.user import UserRepository
from core_platform.services.workflow.core.approver_resolution_service import ApproverResolutionService
from core_platform.entities.finance.capex.capex_proposal import CapExProposal
from core_platform.entities.finance.capex.approval_matrix import ApprovalMatrix
from core_platform.entities.workflow import WorkflowDefinition
from core_platform.entities.workflow.steps import (
    TriggerStep,
    ApprovalStep,
    ApprovalChainStep,
    BusinessRoleAssignment,
    UserAssignment
)
from core_platform.exceptions import BusinessException, ResourceNotFoundException
from core_platform.utils.logging import get_logger
from core_platform.utils.currency_utils import format_currency, to_absolute
from core_platform.services.finance.capex.budget import CrossUtilizationService
from core_platform.repositories.core.account import AccountRepository
from core_platform.constants import get_currency_unit
from core_platform.constants.finance.capex_workflow import (
    STEP_ID_TRIGGER,
    STEP_ID_PATTERN_APPROVAL_CHAIN_LEVEL,
    STEP_ID_PATTERN_APPROVAL_LEVEL,
    STEP_NAME_TRIGGER,
    ENTITY_TYPE_CAPEX_PROPOSAL,
    ENTITY_TYPE_CAPEX_PROPOSAL_LOWER,
    EXECUTION_TYPE_SEQUENTIAL,
    STRATEGY_APPROVAL_MATRIX,
    WORKFLOW_TYPE_CAPEX_APPROVAL,
    WORKFLOW_NAME_PREFIX,
    WORKFLOW_NAME_SEPARATOR,
    DEFAULT_MATRIX_NAME,
    DEFAULT_SUBMITTER_NAME,
    DEFAULT_UNKNOWN_USER,
)


logger = get_logger(__name__)

def _ensure_json_serializable(obj: Any) -> Any:
    """
    Recursively convert UUID and other non-JSON-serializable objects to strings.

    Args:
        obj: Object to serialize (dict, list, UUID, datetime, etc.)

    Returns:
        JSON-serializable version of obj
    """
    if isinstance(obj, UUID):
        return str(obj)
    elif isinstance(obj, datetime):
        return obj.isoformat()
    elif isinstance(obj, Decimal):
        return float(obj)
    elif isinstance(obj, dict):
        return {k: _ensure_json_serializable(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [_ensure_json_serializable(item) for item in obj]
    elif isinstance(obj, (str, int, float, bool, type(None))):
        return obj
    else:
        # For other types, try to convert to string
        return str(obj)


def _count_steps_in_items(items: List[Dict[str, Any]]) -> int:
    """
    Count total steps in items list.

    Items can be Steps (direct) or StepGroups (containing nested steps).

    Args:
        items: List of workflow items (Steps or StepGroups)

    Returns:
        Total number of steps
    """
    total = 0
    for item in items:
        # Check if item is a StepGroup (has nested 'steps')
        if 'steps' in item and isinstance(item['steps'], list):
            total += len(item['steps'])
        else:
            # It's a direct Step
            total += 1
    return total


def _generate_workflow_name(
    proposal_category: str,
    proposal_id: UUID,
    matrix_name: str,
    prefix: str = WORKFLOW_NAME_PREFIX,
    separator: str = WORKFLOW_NAME_SEPARATOR,
    max_matrix_name_length: int = 20
) -> str:
    """
    Generate dynamic workflow name from proposal and matrix metadata.

    Args:
        proposal_category: Proposal category (e.g., "budgeted", "unbudgeted")
        proposal_id: Proposal UUID
        matrix_name: Approval matrix name
        prefix: Workflow name prefix (default: "WF")
        separator: Separator between name parts (default: "_")
        max_matrix_name_length: Maximum length for matrix name in workflow name

    Returns:
        Generated workflow name (e.g., "WF_BUDGETED_a1b2c3d4_Standard_Approval")
    """
    # Sanitize matrix name: limit length and replace special characters
    safe_matrix_name = matrix_name[:max_matrix_name_length].replace(' ', separator).replace('-', separator)

    return f"{prefix}{separator}{proposal_category.upper()}{separator}{proposal_id.hex[:8]}{separator}{safe_matrix_name}"


class CapExWorkflowResolutionService:
    """
    Service for dynamically resolving workflows based on proposal details.

    Key responsibilities (SIMPLIFIED):
    1. Match approval matrix based on proposal amount, category, etc.
    2. Read approval levels from matrix JSON
    3. Resolve actual approvers for each level
    4. Generate workflow definition for Temporal
    5. Handle budget shortfall and cross-utilization
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.matrix_repo = ApprovalMatrixRepository(session)
        self.business_role_repo = BusinessRoleRepository(session)
        self.user_repo = UserRepository(session)
        self.approver_service = ApproverResolutionService(session)
        self.account_repo = AccountRepository(session)

    async def _match_approval_matrix(
        self,
        proposal: CapExProposal,
        is_cross_util: bool = False
    ) -> Optional[ApprovalMatrix]:
        """
        Find the highest-priority matrix that matches proposal conditions.

        IMPORTANT: All amounts are in account's default currency unit (NOT absolute currency).
        Direct comparison without conversion.

        Conditions checked:
        - amount_min <= proposal.amount (in account currency unit)
        - amount_max >= proposal.amount (in account currency unit)
        - category (budgeted/unbudgeted)
        - requires_cross_util flag (for filtering cross-util matrices)
        - cross_util_type (for filtering internal vs external cross-util)

        Args:
            proposal: The proposal to match
            is_cross_util: Indicates whether this is a cross-util proposal (for filtering matrices)

        Returns:
            Matching ApprovalMatrix or None if no match
        """
        # Get account currency unit from account settings
        account = await self.account_repo.get_by_id(proposal.account_id)
        account_currency = account.currency if account else "INR"
        currency_unit = get_currency_unit(account_currency)

        logger.info(
            f"🔢 Amount for Matrix Matching | "
            f"amount={proposal.amount} {currency_unit} | "
            f"is_cross_util={is_cross_util} | "
            f"account_currency={account_currency}"
        )

        proposal_conditions = {
            "amount": float(proposal.amount),  # In account currency unit (same as matrix storage)
            "category": proposal.category,
            "requires_cross_util": is_cross_util,
        }

        # Add cross_util_type only if it's a cross-util proposal (for filtering)
        if is_cross_util and proposal.cross_util_type:
            proposal_conditions["cross_util_type"] = proposal.cross_util_type

        if proposal.department_id:
            proposal_conditions["department_id"] = str(proposal.department_id)

        # Use repository method to find matching matrix
        matrix = await self.matrix_repo.find_matching_matrix(
            account_id=proposal.account_id,
            proposal_conditions=proposal_conditions,
            workspace_id=proposal.workspace_id,
            playbook_id=proposal.playbook_id
        )

        if matrix:
            logger.info(f"Matched approval matrix: {matrix.name} (priority={matrix.priority})")
        else:
            logger.info("No approval matrix matched proposal conditions")

        return matrix


    async def _resolve_approval_steps(
        self,
        approval_levels: List[Dict[str, Any]],
        proposal: CapExProposal,
        matrix: ApprovalMatrix,
        is_cross_util: bool = False
    ) -> List[Dict[str, Any]]:
        """
        Resolve approval steps from approval levels.

        Processes each approval level individually, creating either an ApprovalStep or
        ApprovalChainStep based on whether the level has a dynamic resolver (e.g., "donors").
        This allows mixing both step types in the same workflow definition.

        IMPORTANT: This is the ONLY place where approval steps are created from the matrix.
        Steps should NOT be duplicated or added from other sources.

        Args:
            approval_levels: JSON array of approval levels from ApprovalMatrix
            proposal: CapEx proposal
            matrix: ApprovalMatrix entity (for metadata)
            is_cross_util: Whether this is for a cross-util proposal

        Returns:
            List containing a mix of ApprovalStep and ApprovalChainStep dictionaries,
            one per approval level. Each level produces its own step based on whether
            it has a dynamic resolver.

        Note:
            - Does NOT resolve users at this stage (runtime resolution)
            - Validates business_role_code exists for ApprovalStep instances
            - Maps all relevant fields from ApprovalLevel to step instances
            - Level and sequence are set based on approval level number from matrix
            - Each approval level produces exactly ONE step (either ApprovalStep or ApprovalChainStep)
        """
        result_steps = []

        # Preserve array order (UI uses array index for ordering, level field may not match)
        # Process each level individually - can create mix of ApprovalStep and ApprovalChainStep
        for idx, level_data in enumerate(approval_levels):
            resolver = level_data.get('resolver')
            level_num = level_data.get('level', 0)

            # Check if this level has a dynamic resolver (e.g., "donors")
            if resolver == 'donors':  # Add other dynamic resolvers here if needed
                # Create ApprovalChainStep for this level (dynamic expansion at runtime)
                logger.info(f"   Level {idx + 1} (level {level_num}): Creating ApprovalChainStep with resolver '{resolver}'")

                # Generate name for ApprovalChainStep (typically for "donors" resolver)
                # Use same naming logic as ApprovalStep: explicit name > generated from role + resolver > fallback
                chain_name = level_data.get('name')
                if not chain_name:
                    # Generate descriptive name from business role + resolver (same as ApprovalStep)
                    role_id = level_data.get('business_role_id')
                    role_code = level_data.get('business_role_code')

                    if role_id:
                        try:
                            from uuid import UUID
                            business_role = await self.business_role_repo.get_by_id(UUID(str(role_id)))

                            if business_role and business_role.account_id == proposal.account_id:
                                role_name = business_role.name or business_role.code or "Approver"

                                # Generate name based on resolver (same pattern as ApprovalStep)
                                if resolver == 'source':
                                    chain_name = f"{role_name} (Requesting Department)"
                                elif resolver == 'donors':
                                    chain_name = f"{role_name} (Contributing Departments)"
                                elif resolver == 'strategic':
                                    chain_name = f"{role_name} (Strategic)"
                                else:
                                    chain_name = f"{role_name} Approval"
                            else:
                                # Fallback if role not found
                                chain_name = f"Approval Chain Level {level_num}"
                        except Exception as e:
                            logger.warning(
                                f"  ⚠️ Failed to lookup business role {role_id} for ApprovalChainStep name: {e} | "
                                f"Using fallback name"
                            )
                            chain_name = f"Approval Chain Level {level_num}"
                    elif role_code:
                        # Use role code if available but role_id lookup failed
                        if resolver == 'source':
                            chain_name = f"{role_code} (Requesting Department)"
                        elif resolver == 'donors':
                            chain_name = f"{role_code} (Contributing Departments)"
                        elif resolver == 'strategic':
                            chain_name = f"{role_code} (Strategic)"
                        else:
                            chain_name = f"{role_code} Approval"
                    else:
                        # Final fallback if no role information available
                        chain_name = f"Approval Chain Level {level_num}"

                chain_step = ApprovalChainStep(
                    id=STEP_ID_PATTERN_APPROVAL_CHAIN_LEVEL.format(level_num=level_num),
                    name=chain_name,
                    type="approval_chain",
                    execution_type=EXECUTION_TYPE_SEQUENTIAL,
                    steps=[],  # Will be populated at runtime
                    strategy=STRATEGY_APPROVAL_MATRIX,
                    expansion_config={
                        "is_cross_util": is_cross_util,
                        "resolver": resolver
                    },
                    level=level_num,  # Use approval level number from matrix
                    sequence=idx + 1,  # Use index for sequence
                    metadata={
                        "matrix_id": str(matrix.id),
                        "matrix_name": matrix.name,
                        "level_num": level_num,
                        "is_cross_util": is_cross_util,
                        "phase": "proposal_approval",
                        "resolver": resolver,
                        "description": level_data.get('description'),
                        "when": level_data.get('when'),
                        "applies_to": level_data.get('applies_to')
                    }
                )

                chain_dict = chain_step.model_dump(exclude={'description', 'display_name', 'assignment_type', 'is_assigned_to_user', 'is_runtime_resolution', 'is_auto_complete', 'requires_human_action', 'is_dynamic'})
                chain_dict = _ensure_json_serializable(chain_dict)
                result_steps.append(chain_dict)

            else:
                # Create ApprovalStep for this level (concrete step)
                role_id = level_data.get('business_role_id')  # Already validated by ApprovalMatrixService._normalize_approval_levels
                role_code = level_data.get('business_role_code')  # Always populated by ApprovalMatrixService._normalize_approval_levels

                logger.info(
                    f"   Level {idx + 1} (level {level_num}): Creating ApprovalStep | "
                    f"role_id={role_id} | role_code={role_code}"
                )

                # Lookup business role by ID (already validated, faster than lookup by code)
                try:
                    from uuid import UUID
                    business_role = await self.business_role_repo.get_by_id(UUID(str(role_id)))

                    if not business_role or business_role.account_id != proposal.account_id:
                        raise BusinessException(
                            f"Business role '{role_id}' not found or doesn't belong to account for level {level_num}",
                            code="BUSINESS_ROLE_NOT_FOUND"
                        )

                    logger.info(
                        f"  ✅ Business role found: {business_role.name} (id={business_role.id}, code={business_role.code}) | "
                        f"scope={business_role.scope}"
                    )

                    # IMPORTANT: Don't resolve users now - resolve at RUNTIME when step activates!
                    # This allows:
                    # 1. Workflow definition to be created even if no users assigned yet
                    # 2. Dynamic resolution (if users change after submission)
                    # 3. Graceful error handling (step waits instead of workflow failing)

                    # Extract strategy info for metadata
                    strategy = level_data.get('strategy', {})
                    is_parallel = strategy.get('mode') == 'parallel' if strategy else False
                    resolver = level_data.get('resolver')  # For dynamic resolution (e.g., "donors", "source")

                    # Generate step name from business role + resolver context
                    # Priority: explicit name > generated from role + resolver > fallback
                    if level_data.get('name'):
                        step_name = level_data.get('name')
                    else:
                        # Generate descriptive name from business role + resolver
                        role_name = business_role.name or business_role.code or "Approver"

                        if resolver == 'source':
                            step_name = f"{role_name} (Requesting Department)"
                        elif resolver == 'donors':
                            step_name = f"{role_name} (Contributing Departments)"
                        elif resolver == 'strategic':
                            step_name = f"{role_name} (Strategic)"
                        else:
                            # Default: role-based approval
                            step_name = f"{role_name} Approval"

                    # Create approval step with polymorphic BusinessRoleAssignment
                    # Store only identifiers (role_id, role_code) - names resolved at runtime
                    # This ensures workflow definitions don't become stale if roles are renamed
                    approval_step = ApprovalStep(
                        id=STEP_ID_PATTERN_APPROVAL_LEVEL.format(level_num=level_num),
                        name=step_name,

                        # ✅ Polymorphic assignment - only store identifiers, not names
                        assignment=BusinessRoleAssignment(
                            role_code=role_code,
                            role_id=business_role.id,
                            role_name=None,  # Don't store name - resolve at runtime to avoid stale data
                            resolver=resolver  # For dynamic resolution (cross-util, etc.)
                        ),

                        # Approval-specific fields
                        level=level_num,  # Use approval level number from matrix
                        sequence=idx + 1,  # Use index for sequence
                        # level_order: Omitted - uses default=1 from ApprovalStep (for parallel steps at same level, not needed here)
                        # decision_type: How multiple approvers make decisions ("any" = one approval suffices, "all" = all must approve)
                        decision_type=level_data.get('approval_requirement') or 'any',  # Default to 'any' if None or missing
                        sla_hours=level_data.get('sla_hours') or 72,  # Default to 72 if None or missing
                        allows_delegation=level_data.get('can_delegate', True),

                        # Optional metadata (preserve all level_data fields for runtime use)
                        metadata={
                            'is_parallel': is_parallel,
                            'resolver': level_data.get('resolver'),  # For dynamic resolution
                            'when': level_data.get('when'),  # Conditional execution
                            'strategy': strategy,  # Parallel execution config
                            'description': level_data.get('description'),  # Step description
                            'applies_to': level_data.get('applies_to'),  # Which approvals this applies to
                            # CRITICAL: Add department_id for permission resolution (used for "source" and "donors" resolvers)
                            'department_id': str(proposal.department_id) if proposal.department_id else None,
                        }
                    )

                    # Convert to dict for workflow definition (exclude computed properties)
                    approval_step_dict = approval_step.model_dump(exclude={'description', 'display_name', 'assignment_type', 'is_assigned_to_user', 'is_runtime_resolution', 'is_auto_complete', 'requires_human_action'})
                    approval_step_dict = _ensure_json_serializable(approval_step_dict)
                    result_steps.append(approval_step_dict)

                except BusinessException as e:
                    logger.error(f"Failed to lookup business role for level {level_num}: {e}")
                    raise

        # Return mixed list of ApprovalStep and ApprovalChainStep instances
        logger.info(f"   Resolved {len(result_steps)} step(s) from {len(approval_levels)} approval level(s)")
        return result_steps

    async def _check_budget_availability(
        self,
        proposal: CapExProposal
    ) -> Dict[str, Any]:
        """
        Check if proposal amount exceeds available budget.

        Returns:
            {
                "available": Decimal,  # Available budget in department (in proposal currency units)
                "required": Decimal,   # Proposal amount (in proposal currency units)
                "shortfall": Decimal   # Amount exceeding available budget (in proposal currency units)
            }
        """
        # If no AOP project, no budget check needed
        if not proposal.aop_project_id:
            return {
                "available": proposal.amount,
                "required": proposal.amount,
                "shortfall": Decimal('0')
            }

        # Get AOP project year to check available budget
        from core_platform.repositories.finance.capex.aop import AOPProjectYearRepository
        aop_year_repo = AOPProjectYearRepository(self.session)

        # Get the project year for the proposal's fiscal year
        project_year = await aop_year_repo.find_by_project_and_year(
            project_id=proposal.aop_project_id,
            fiscal_year=proposal.fiscal_year
        )

        if not project_year:
            logger.warning(f"No AOP project year found for project {proposal.aop_project_id}, FY {proposal.fiscal_year}")
            return {
                "available": Decimal('0'),
                "required": proposal.amount,
                "shortfall": proposal.amount
            }

        # Get available budget (in absolute rupees)
        # available = planned - allocated - reserved - actuals
        available_rupees = project_year.available_amount

        # Convert to same currency unit as proposal for comparison
        # Proposal is in LACS, so convert available from rupees to lacs
        currency = proposal.currency or 'LACS'
        if currency.upper() in ['LACS', 'L', 'LAC', 'LAKHS', 'LAKH']:
            available_in_units = available_rupees / Decimal('100000')  # Rupees to Lacs
        elif currency.upper() in ['CR', 'CRORES', 'CRORE']:
            available_in_units = available_rupees / Decimal('10000000')  # Rupees to Crores
        else:
            available_in_units = available_rupees  # Already in rupees

        # Calculate shortfall (in proposal currency units)
        shortfall = max(Decimal('0'), proposal.amount - available_in_units)

        logger.info(
            f"Budget check | "
            f"available={available_in_units} {currency} | "
            f"required={proposal.amount} {currency} | "
            f"shortfall={shortfall} {currency}"
        )

        return {
            "available": available_in_units,
            "required": proposal.amount,
            "shortfall": shortfall
        }

    async def _enrich_initiator_selections(
        self,
        initiator_selections: List[Dict[str, Any]],
        currency_unit: str
    ) -> List[Dict[str, Any]]:
        """
        Enrich initiator selections with department and project metadata.

        Args:
            initiator_selections: Raw selections from proposal
            currency_unit: Currency unit for the selections

        Returns:
            Enriched selections with full metadata
        """
        from core_platform.repositories.finance.capex.aop.aop_project import AOPProjectRepository
        from core_platform.repositories.core.department import DepartmentRepository

        enriched = []
        aop_repo = AOPProjectRepository(self.session)
        dept_repo = DepartmentRepository(self.session)

        for selection in initiator_selections:
            # Handle both dict and object formats
            if isinstance(selection, dict):
                project_id = selection.get('project_id')
                aop_project_id = selection.get('aop_project_id')
                department_id = selection.get('department_id')
                project_name = selection.get('project_name', '')
                department_name = selection.get('department_name', '')
                department_code = selection.get('department_code', '')
                project_no = selection.get('project_no', '')
            else:
                project_id = getattr(selection, 'project_id', None)
                aop_project_id = getattr(selection, 'aop_project_id', None)
                department_id = getattr(selection, 'department_id', None)
                project_name = getattr(selection, 'project_name', '')
                department_name = getattr(selection, 'department_name', '')
                department_code = getattr(selection, 'department_code', '')
                project_no = getattr(selection, 'project_no', '')

            # Enrich with AOP project metadata if aop_project_id exists
            if aop_project_id:
                try:
                    aop_project = await aop_repo.get_by_id(UUID(str(aop_project_id)))
                    if aop_project:
                        project_name = aop_project.name or project_name
                        project_no = aop_project.project_no or project_no
                        if not department_id and aop_project.department_id:
                            department_id = aop_project.department_id
                except Exception as e:
                    logger.warning(f"Failed to load AOP project {aop_project_id}: {e}")

            # Enrich with department metadata if department_id exists
            if department_id:
                try:
                    department = await dept_repo.get_by_id(UUID(str(department_id)))
                    if department:
                        department_name = department.name or department_name
                        department_code = department.code or department_code
                except Exception as e:
                    logger.warning(f"Failed to load department {department_id}: {e}")

            # Create enriched selection
            enriched_selection = {
                'project_id': str(project_id) if project_id else None,
                'aop_project_id': str(aop_project_id) if aop_project_id else None,
                'project_name': project_name,
                'project_no': project_no,
                'department_id': str(department_id) if department_id else None,
                'department_name': department_name,
                'department_code': department_code,
                'amount': selection.get('amount') if isinstance(selection, dict) else getattr(selection, 'amount', 0),
                'amount_display': selection.get('amount_display') or selection.get('amount') if isinstance(selection, dict) else getattr(selection, 'amount_display', None) or getattr(selection, 'amount', 0),
            }
            enriched.append(enriched_selection)

        return enriched

    async def create_workflow_definition_for_proposal(
        self,
        proposal: CapExProposal,
        account_id: UUID,
        workspace_id: UUID,
        current_user_id: UUID
    ) -> WorkflowDefinition:
        """
        Create complete WorkflowDefinition entity for proposal.

        Simplified single method that:
        1. Creates CrossUtilizationRequest if cross-util proposal
        2. Matches approval matrix
        3. Creates trigger step
        4. Reads approval steps from matrix
        5. Creates WorkflowDefinition entity
        6. Returns entity

        Args:
            proposal: CapEx proposal entity
            account_id: Account ID
            workspace_id: Workspace ID
            current_user_id: User creating the workflow

        Returns:
            WorkflowDefinition entity (added to session, not committed)

        Raises:
            BusinessException: If no approval matrix matches or no approvers found
        """
        logger.info(
            f"Creating workflow definition for proposal {proposal.id} | "
            f"amount={proposal.amount} | category={proposal.category}"
        )

        steps = []
        is_cross_util = proposal.is_cross_util

        # Step 1: Create CrossUtilizationRequest if needed
        cross_util_request_id = None
        if is_cross_util:
            cross_util_service = CrossUtilizationService(self.session)
            budget_shortfall = proposal.budget_shortfall or Decimal('0')

            logger.info(
                f"📝 Creating CrossUtilizationRequest for proposal {proposal.id} | "
                f"type={proposal.cross_util_type} | shortfall={budget_shortfall}"
            )

            requested_amount_absolute = to_absolute(proposal.amount, proposal.currency)
            initiator_id = proposal.submitted_by or proposal.created_by

            if not proposal.submitted_by:
                logger.warning(
                    f"⚠️ proposal.submitted_by is not set, using created_by as fallback | "
                    f"proposal_id={proposal.id}"
                )

            # Prepare initiator selections for request (if available)
            enriched_selections = None
            if proposal.cross_util_initiator_selections:
                enriched_selections = await self._enrich_initiator_selections(
                    proposal.cross_util_initiator_selections,
                    proposal.currency or "Lacs"
                )

            cross_util_request = await cross_util_service.create_request(
                account_id=proposal.account_id,
                workspace_id=proposal.workspace_id,
                playbook_id=proposal.playbook_id,
                triggering_entity_type='CapExProposal',
                triggering_entity_id=proposal.id,
                requesting_entity_type='Department',
                requesting_entity_id=proposal.department_id,
                fiscal_year=proposal.fiscal_year,
                request_type=proposal.cross_util_type,
                requested_amount=requested_amount_absolute,
                justification=proposal.justification or f"Budget shortfall for proposal {proposal.proposal_no}",
                initiated_by=initiator_id,
                requesting_department_id=proposal.department_id,
                initiator_selections=enriched_selections,
                currency_unit=proposal.currency or "Lacs"
            )
            cross_util_request_id = cross_util_request.id
            logger.info(f"✅ Created CrossUtilizationRequest {cross_util_request_id}")

        # Step 2: Match approval matrix
        logger.info(f"🔍 Matching approval matrix...")
        matrix = await self._match_approval_matrix(proposal, is_cross_util=is_cross_util)

        if not matrix:
            formatted_amount = format_currency(Decimal(str(proposal.amount)), proposal.currency or 'Lacs')
            raise BusinessException(
                message=(
                    f"No approval matrix configured for proposals with amount {formatted_amount} {proposal.currency} "
                    f"and category '{proposal.category}'. Please configure an approval matrix for this workspace."
                ),
                code="NO_APPROVAL_MATRIX"
            )

        logger.info(f"✅ Matched approval matrix: {matrix.name} (id={matrix.id})")

        if not matrix.approval_levels:
            raise BusinessException(
                message=f"Approval matrix '{matrix.name}' has no approval levels configured. Please configure approval levels.",
                code="NO_APPROVAL_LEVELS"
            )

        # Step 3: Create trigger step
        initiator_id = proposal.submitted_by or proposal.created_by
        submitter = None
        submitter_name = DEFAULT_SUBMITTER_NAME
        submitter_email = None

        if proposal.submitted_by:
            submitter = await self.user_repo.get_by_id(proposal.submitted_by)

        if not submitter and proposal.created_by:
            submitter = await self.user_repo.get_by_id(proposal.created_by)

        if submitter:
            submitter_name = f"{submitter.first_name} {submitter.last_name}".strip()
            submitter_email = submitter.email
            if not submitter_name:
                submitter_name = submitter.email or DEFAULT_UNKNOWN_USER
        else:
            logger.warning(f"Could not find user {initiator_id} for trigger step")
            submitter_name = DEFAULT_UNKNOWN_USER

        trigger_step = TriggerStep(
            id=STEP_ID_TRIGGER,
            name=STEP_NAME_TRIGGER,
            assignment=UserAssignment(users=[initiator_id]),
            entity_type=ENTITY_TYPE_CAPEX_PROPOSAL,
            entity_id=proposal.id,
            entity_number=proposal.proposal_no,
            entity_name=proposal.name,
            initiator_id=initiator_id,
            initiator_name=submitter_name,
            initiator_email=submitter_email,
            triggered_at=proposal.submitted_at or datetime.now(timezone.utc),
            metadata={
                "proposal_no": proposal.proposal_no,
                "amount": float(proposal.amount),
                "category": proposal.category,
                "priority": proposal.priority
            }
        )

        trigger_step_dict = trigger_step.model_dump(exclude={'description', 'display_name', 'assignment_type', 'is_assigned_to_user', 'is_runtime_resolution', 'is_auto_complete', 'requires_human_action'})
        steps.append(_ensure_json_serializable(trigger_step_dict))
        logger.info(f"✅ Added trigger step")

        # Step 4: Read approval steps from matrix ONLY
        # IMPORTANT: All approval steps must come from the approval matrix.
        # No additional steps should be added here - the matrix is the single source of truth.
        logger.info(f"🔧 Reading approval steps from matrix...")
        approval_steps = await self._resolve_approval_steps(
            approval_levels=matrix.approval_levels,
            proposal=proposal,
            matrix=matrix,
            is_cross_util=is_cross_util
        )

        steps.extend(approval_steps)
        logger.info(f"✅ Added {len(approval_steps)} approval step(s) from matrix (total steps: {len(steps)})")

        # Step 5: Create workflow definition dict
        workflow_dict = {
            "workflow_type": WORKFLOW_TYPE_CAPEX_APPROVAL,
            "entity_type": ENTITY_TYPE_CAPEX_PROPOSAL_LOWER,
            "entity_id": str(proposal.id),
            "proposal_id": str(proposal.id),
            "proposal_no": proposal.proposal_no,
            "proposal_name": proposal.name,
            "proposal_amount": float(proposal.amount),
            "proposal_category": proposal.category,
            "items": steps,
            "is_cross_util": is_cross_util,
            "matrix_id": str(matrix.id),
            "matrix_name": matrix.name,
            "approval_expansion_strategy": STRATEGY_APPROVAL_MATRIX,
            "total_workflow_steps": len(steps),
            "approval_levels": len(matrix.approval_levels),
            "estimated_duration_hours": sum(step.get("sla_hours", 24) for step in steps if step.get("type") == "approval") if steps else 0
        }

        workflow_dict = _ensure_json_serializable(workflow_dict)

        # Step 6: Generate workflow name and create entity
        workflow_name = _generate_workflow_name(
            proposal_category=proposal.category,
            proposal_id=proposal.id,
            matrix_name=matrix.name
        )

        workflow_def = WorkflowDefinition(
            id=uuid4(),
            account_id=account_id,
            workspace_id=workspace_id,
            name=workflow_name,
            description=f"Workflow for {proposal.category} proposal (Approval Matrix: {matrix.name})",
            workflow_type=WORKFLOW_TYPE_CAPEX_APPROVAL,
            definition=workflow_dict,
            is_active=True,
            created_by=current_user_id,
            updated_by=current_user_id
        )

        self.session.add(workflow_def)

        logger.info(
            f"✅ Created workflow definition: {workflow_def.id} | "
            f"name={workflow_name} | matrix={matrix.name} | steps={len(steps)}"
        )

        return workflow_def

