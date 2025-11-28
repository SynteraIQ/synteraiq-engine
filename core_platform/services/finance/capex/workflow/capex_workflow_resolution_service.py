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

    async def resolve_workflow_for_proposal(
        self,
        proposal: CapExProposal
    ) -> Dict[str, Any]:
        """
        Complete workflow resolution for a proposal.

        Steps:
        1. Match approval matrix for the requested amount
        2. Get approval chain
        3. Resolve approvers for each level
        4. If the proposal is a cross-util proposal, create a cross-utilization request
        5. Generate workflow definition

        Args:
            proposal: CapEx proposal entity

        Returns:
            Workflow definition dict with steps and approvers

        Raises:
            BusinessException: If no matrix matches or no approvers found
        """
        logger.info(
            f"Resolving workflow for proposal {proposal.id} | "
            f"amount={proposal.amount} | "
            f"category={proposal.category} | "
            f"cross_util_type={proposal.cross_util_type}"
        )

        # Step 1: Use proposal's stored cross-util settings
        # The shortfall and initiator selections were already calculated and saved during proposal creation
        # Only budgeted proposals can use cross-utilization
        needs_cross_util =  proposal.is_cross_util
        budget_shortfall = Decimal('0')

        # Debug logging for cross-util detection
        logger.info(
            f"🔍 Cross-util check | "
            f"proposal_id={proposal.id} | "
            f"category={proposal.category} | "
            f"cross_util_type={proposal.cross_util_type} | "
            f"is_cross_util={proposal.is_cross_util} | "
            f"needs_cross_util={needs_cross_util}"
        )

        if needs_cross_util:
            # Use proposal's stored budget_shortfall (calculated during proposal creation)
            # This ensures consistency - no recalculation
            budget_shortfall = proposal.budget_shortfall or Decimal('0')

            logger.info(
                f"🔄 Cross-utilization detected (using stored values) | "
                f"type={proposal.cross_util_type} | "
                f"shortfall={budget_shortfall} {proposal.currency} | "
                f"aop_project={proposal.aop_project_id} | "
                f"initiator_selections={'present' if proposal.cross_util_initiator_selections else 'none'}"
            )

        # Create CrossUtilizationRequest if needed
        # IMPORTANT: Create cross-util request whenever cross-util is enabled,
        # even if budget_shortfall is 0 or None (the shortfall might be covered by initiator selections)
        cross_util_request_id = None
        if needs_cross_util:
            cross_util_service = CrossUtilizationService(self.session)

            logger.info(
                f"📝 Creating CrossUtilizationRequest for proposal {proposal.id} | "
                f"needs_cross_util={needs_cross_util} | "
                f"budget_shortfall={budget_shortfall} | "
                f"cross_util_type={proposal.cross_util_type}"
            )

            # IMPORTANT: Use proposal.amount (requested amount) for cross-util request
            # Approval matrices are matched based on requested amount, not budget_shortfall
            # Cross-util is used only for filtering matrices (budgeted/unbudgeted)
            # Convert to absolute currency using utility function (not hardcoded for India)
            requested_amount_absolute = to_absolute(proposal.amount, proposal.currency)

            logger.info(
                f"💰 Cross-util amount conversion | "
                f"requested_amount={proposal.amount} {proposal.currency or 'absolute'} | "
                f"amount_absolute={requested_amount_absolute:,.2f}"
            )

            logger.info(
                f"🔄 Creating CrossUtilizationRequest | "
                f"proposal={proposal.id} | "
                f"type={proposal.cross_util_type} | "
                f"requested_amount={proposal.amount} {proposal.currency or 'absolute'} ({requested_amount_absolute:,.2f} absolute) | "
                f"department={proposal.department_id} | "
                f"fiscal_year={proposal.fiscal_year}"
            )

            # Use submitted_by if available, otherwise fallback to created_by
            initiator_id = proposal.submitted_by or proposal.created_by

            # Verify submitted_by is set (should be set by upper layer before workflow resolution)
            if not proposal.submitted_by:
                logger.warning(
                    f"⚠️ proposal.submitted_by is not set, using created_by as fallback | "
                    f"proposal_id={proposal.id} | created_by={proposal.created_by}"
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
                request_type=proposal.cross_util_type,  # 'internal' or 'external'
                requested_amount=requested_amount_absolute,  # ✅ Absolute currency
                justification=proposal.justification or f"Budget shortfall for proposal {proposal.proposal_no}",
                initiated_by=initiator_id,
                requesting_department_id=proposal.department_id  # Same as requesting_entity_id for department requests
            )
            cross_util_request_id = cross_util_request.id
            logger.info(
                f"✅ Created CrossUtilizationRequest {cross_util_request_id} | "
                f"shortfall={budget_shortfall} | type={proposal.cross_util_type}"
            )

        # Step 2: Match approval matrix (single matrix for all proposals)
        logger.info(f"🔍 Matching approval matrix...")
        logger.info(f"   Proposal: {proposal.id} | Amount: {proposal.amount} | Category: {proposal.category}")
        if needs_cross_util:
            logger.info(f"   Cross-util type: {proposal.cross_util_type} | Shortfall: {budget_shortfall}")

        # Match approval matrix based on requested amount
        # Cross-util flag is used only for filtering matrices (budgeted/unbudgeted)
        matrix = await self._match_approval_matrix(proposal, is_cross_util=needs_cross_util)

        if matrix:
            logger.info(f"✅ APPROVAL matrix matched: {matrix.name} (id={matrix.id})")
            logger.info(f"   Priority: {matrix.priority} | Levels: {len(matrix.approval_levels)}")
        else:
            logger.error(f"❌ NO APPROVAL matrix matched!")

        approval_steps = []

        logger.info(f"🎯 Primary matrix for validation: {matrix.name if matrix else 'None'}")

        if not matrix:
            # For ANY proposal (external cross-util or not), approval matrix is required
            # Matrix matching is always based on requested amount (proposal.amount)
            formatted_amount = format_currency(Decimal(str(proposal.amount)), proposal.currency or 'Lacs')
            logger.error(
                f"❌ NO APPROVAL MATRIX MATCHED | "
                f"proposal={proposal.id} | "
                f"amount={formatted_amount} | "
                f"category={proposal.category} | "
                f"is_cross_util={needs_cross_util} | "
                f"requires_cross_util={needs_cross_util} | "
                f"workspace={proposal.workspace_id}"
            )
            raise BusinessException(
                message=(
                    f"No approval matrix configured for proposals with amount {formatted_amount} {proposal.currency} "
                    f"and category '{proposal.category}'. Please configure an approval matrix for this workspace."
                ),
                code="NO_APPROVAL_MATRIX"
            )
        else:
            formatted_amount = format_currency(Decimal(str(proposal.amount)), proposal.currency or 'Lacs')
            logger.info(
                f"✅ APPROVAL MATRIX MATCHED | "
                f"matrix_id={matrix.id} | "
                f"matrix_name={matrix.name} | "
                f"priority={matrix.priority} | "
                f"approval_levels={len(matrix.approval_levels)} | "
                f"amount_matched={formatted_amount}"
            )

            # Step 3: Check approval levels from JSON
            # Validation: Matrix must have approval levels to generate workflow steps
            if not matrix.approval_levels:
                logger.error(f"Approval matrix '{matrix.name}' has no approval levels configured")
                raise BusinessException(
                    message=f"Approval matrix '{matrix.name}' has no approval levels configured. Please configure approval levels.",
                    code="NO_APPROVAL_LEVELS"
                )

            logger.info(f"Using {len(matrix.approval_levels)} approval levels from matrix JSON")

            # Step 4: Resolve approvers for each level
            approval_steps = await self._resolve_approval_steps(matrix.approval_levels, proposal)

        # Step 5: Generate workflow definition
        workflow_def = await self._generate_workflow_definition(
            proposal=proposal,
            matrix=matrix,
            approval_steps=approval_steps,
            is_cross_util=needs_cross_util,
            budget_shortfall=budget_shortfall,
            cross_util_request_id=cross_util_request_id
        )

        logger.info(f"✅ Workflow resolved | steps={len(approval_steps)} | cross_util={needs_cross_util}")

        return workflow_def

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
        proposal: CapExProposal
    ) -> List[Dict[str, Any]]:
        """
        Resolve approvers for each level from JSON approval_levels.

        Converts approval level configurations from matrix into ApprovalStep objects.
        Uses BusinessRoleAssignment for runtime user resolution.

        Args:
            approval_levels: JSON array of approval levels from ApprovalMatrix
            proposal: CapEx proposal

        Returns:
            List of approval step dictionaries (JSON serializable)

        Note:
            - Does NOT resolve users at this stage (runtime resolution)
            - Validates business_role_code exists
            - Maps all relevant fields from ApprovalLevel to ApprovalStep
        """
        approval_steps = []

        # Preserve array order (UI uses array index for ordering, level field may not match)
        for level_data in approval_levels:
            level_num = level_data.get('level', 0)
            role_id = level_data.get('business_role_id')  # Already validated by ApprovalMatrixService._normalize_approval_levels
            role_code = level_data.get('business_role_code')  # Always populated by ApprovalMatrixService._normalize_approval_levels

            logger.info(
                f"Resolving level {level_num} | "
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

                # Use generic step name (don't include role name - it can be renamed)
                # Name will be resolved at runtime from role_id/role_code
                step_name = level_data.get('name') or f"Approval Level {level_num}"

                # Extract strategy info for metadata
                strategy = level_data.get('strategy', {})
                is_parallel = strategy.get('mode') == 'parallel' if strategy else False
                resolver = level_data.get('resolver')  # For dynamic resolution (e.g., "donors", "source")

                # Create approval step with polymorphic BusinessRoleAssignment
                # Store only identifiers (role_id, role_code) - names resolved at runtime
                # This ensures workflow definitions don't become stale if roles are renamed
                approval_step = ApprovalStep(
                    id=f"approval_level_{level_num}",
                    name=step_name,

                    # ✅ Polymorphic assignment - only store identifiers, not names
                    assignment=BusinessRoleAssignment(
                        role_code=role_code,
                        role_id=business_role.id,
                        role_name=None,  # Don't store name - resolve at runtime to avoid stale data
                        resolver=resolver  # For dynamic resolution (cross-util, etc.)
                    ),

                    # Approval-specific fields
                    level=level_num,
                    # level_order: Omitted - uses default=1 from ApprovalStep (for parallel steps at same level, not needed here)
                    # decision_type: How multiple approvers make decisions ("any" = one approval suffices, "all" = all must approve)
                    decision_type=level_data.get('approval_requirement', 'any'),
                    sla_hours=level_data.get('sla_hours', 72),
                    allows_delegation=level_data.get('can_delegate', True),

                    # Optional metadata (preserve all level_data fields for runtime use)
                    metadata={
                        'is_parallel': is_parallel,
                        'resolver': level_data.get('resolver'),  # For dynamic resolution
                        'when': level_data.get('when'),  # Conditional execution
                        'strategy': strategy,  # Parallel execution config
                        'description': level_data.get('description'),  # Step description
                        'applies_to': level_data.get('applies_to'),  # Which approvals this applies to
                    }
                )

                # Convert to dict for workflow definition (exclude computed properties)
                approval_step_dict = approval_step.model_dump(exclude={'description', 'display_name', 'assignment_type', 'is_assigned_to_user', 'is_runtime_resolution', 'is_auto_complete', 'requires_human_action'})
                approval_step_dict = _ensure_json_serializable(approval_step_dict)
                approval_steps.append(approval_step_dict)

            except BusinessException as e:
                logger.error(f"Failed to lookup business role for level {level_num}: {e}")
                raise

        return approval_steps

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

    async def _generate_workflow_definition(
        self,
        proposal: CapExProposal,
        matrix: ApprovalMatrix,
        approval_steps: List[Dict[str, Any]],
        is_cross_util: bool = False,
        budget_shortfall: Decimal = Decimal('0'),
        cross_util_request_id: Optional[UUID] = None
    ) -> Dict[str, Any]:
        """
        Generate complete workflow definition for Temporal execution.

        For cross-util proposals, generates 5-step workflow:
        1. Trigger step (proposal submitted)
        2. HOD approval + budget allocation
        3. SPG intervention (conditional)
        4. Donor HOD approvals (parallel, conditional)
        5. Regular proposal approval chain (GM/VP/CEO)

        For regular proposals, generates 2-step workflow:
        1. Trigger step (proposal submitted)
        2. Regular proposal approval chain
        3. Placeholder for dynamic donor HOD steps (external only)
        4. Main proposal approval chain

        Returns:
            Workflow definition dict ready for Temporal
        """
        steps = []

        # Step 0: Trigger Step (will be auto-completed by workflow)
        # Get submitter details for trigger step
        submitter = None
        submitter_name = "System"
        submitter_email = None
        initiator_id = proposal.submitted_by or proposal.created_by

        # Fetch submitter with fallback
        if proposal.submitted_by:
            submitter = await self.user_repo.get_by_id(proposal.submitted_by)
            if not submitter:
                logger.warning(
                    f"Submitter {proposal.submitted_by} not found, will try creator"
                )

        if not submitter and proposal.created_by:
            # Fallback to creator if submitter not found or is None
            submitter = await self.user_repo.get_by_id(proposal.created_by)
            logger.info(f"Using creator {proposal.created_by} as initiator")

        if submitter:
            submitter_name = f"{submitter.first_name} {submitter.last_name}".strip()
            submitter_email = submitter.email
            if not submitter_name or submitter_name == "":
                submitter_name = submitter.email or "Unknown User"
        else:
            logger.error(f"Could not find user {initiator_id} for trigger step")

        # Create typed trigger step (Pydantic validates)
        trigger_step = TriggerStep(
            id="trigger_submit",
            name="Proposal Submitted",

            # ✅ Polymorphic assignment (auto-set by validator from initiator_id)
            assignment=UserAssignment(users=[initiator_id]),

            # Entity context
            entity_type="CapExProposal",
            entity_id=proposal.id,
            entity_number=proposal.proposal_no,
            entity_name=proposal.name,

            # Initiator details
            initiator_id=initiator_id,
            initiator_name=submitter_name,
            initiator_email=submitter_email,

            # Trigger details
            triggered_at=proposal.submitted_at or datetime.now(timezone.utc),

            # Metadata (entity-specific)
            metadata={
                "proposal_no": proposal.proposal_no,
                "amount": float(proposal.amount),
                "category": proposal.category,
                "priority": proposal.priority
            }
        )

        # Convert to dict and ensure JSON serializable (UUIDs → strings, exclude computed properties)
        trigger_step_dict = trigger_step.model_dump(exclude={'description', 'display_name', 'assignment_type', 'is_assigned_to_user', 'is_runtime_resolution', 'is_auto_complete', 'requires_human_action'})
        steps.append(_ensure_json_serializable(trigger_step_dict))
        logger.info(f"✅ Step 1 added: TriggerStep (Proposal Submitted)")

        # Create approval chain steps based on proposal type
        logger.info(f"🏗️ BUILDING APPROVAL CHAINS...")
        logger.info(f"   is_cross_util={is_cross_util}")
        logger.info(f"   matrix={'✅ ' + matrix.name if matrix else '❌ None'}")

        if is_cross_util and matrix:
            # For cross-util proposals: Create cross-util approval chain (HOD/SPG/Donor HOD)
            logger.info(f"🔧 Creating Cross-Util Approval Chain...")
            logger.info(f"   Matrix: {matrix.name} (id={matrix.id})")
            logger.info(f"   Approval levels: {len(matrix.approval_levels)}")

            cross_util_strategy_config = {
                "cross_util_type": proposal.cross_util_type,
                "cross_util_request_id": str(cross_util_request_id) if cross_util_request_id else None,
                "shortfall_amount": float(budget_shortfall),
                "required_amount": float(proposal.amount),
                "department_id": str(proposal.department_id) if proposal.department_id else None,
                "fiscal_year": proposal.fiscal_year,
                "initiator_selections": proposal.cross_util_initiator_selections if proposal.cross_util_initiator_selections else None
            }

            cross_util_chain_step = ApprovalChainStep(
                id="cross_util_approval_chain",
                name=f"Cross-Util Budget Assembly ({proposal.cross_util_type})",
                type="approval_chain",
                execution_type="sequential",  # Execute HOD → SPG → Donor HODs sequentially
                steps=[],  # Will be populated at runtime
                strategy="approval_matrix",
                expansion_config=cross_util_strategy_config,
                level=2,
                sequence=2,
                metadata={
                    "matrix_id": str(matrix.id),
                    "matrix_name": matrix.name,
                    "expected_levels": len(matrix.approval_levels),
                    "is_cross_util": True,
                    "phase": "budget_assembly"
                }
            )

            cross_util_chain_dict = cross_util_chain_step.model_dump(exclude={'description', 'display_name', 'assignment_type', 'is_assigned_to_user', 'is_runtime_resolution', 'is_auto_complete', 'requires_human_action', 'is_dynamic'})
            cross_util_chain_dict = _ensure_json_serializable(cross_util_chain_dict)
            steps.append(cross_util_chain_dict)
            logger.info(f"✅ Step 2 added: Cross-Util ApprovalChainStep")
            logger.info(f"   - ID: cross_util_approval_chain")
            logger.info(f"   - Matrix ID in metadata: {matrix.id}")

            # Add regular proposal approval chain/steps after cross-util chain
            if matrix:
                logger.info(f"🔧 Processing approval matrix...")
                logger.info(f"   Matrix: {matrix.name} (id={matrix.id})")
                logger.info(f"   Approval levels: {len(matrix.approval_levels)}")

                # Check if any approval level has resolver="donors" (needs dynamic expansion)
                has_donor_resolver = any(
                    level.get('resolver') == 'donors'
                    for level in (matrix.approval_levels or [])
                )

                if has_donor_resolver:
                    # Use ApprovalChainStep for dynamic expansion (donor HODs determined at runtime)
                    logger.info(f"   Detected 'donors' resolver - using ApprovalChainStep (dynamic expansion)")

                    regular_chain_step = ApprovalChainStep(
                        id="regular_approval_chain",
                        name="Proposal Approval Chain",
                        type="approval_chain",
                        execution_type="sequential",
                        steps=[],  # Will be populated at runtime
                        strategy="approval_matrix",
                        expansion_config={
                            "is_cross_util": is_cross_util,
                            "deferred_resolution": False
                        },
                        level=3,  # After cross-util chain
                        sequence=3,
                        metadata={
                            "matrix_id": str(matrix.id),
                            "matrix_name": matrix.name,
                            "expected_levels": len(matrix.approval_levels),
                            "is_cross_util": False,
                            "phase": "proposal_approval",
                            "deferred_resolution": False
                        }
                    )

                    regular_chain_dict = regular_chain_step.model_dump(exclude={'description', 'display_name', 'assignment_type', 'is_assigned_to_user', 'is_runtime_resolution', 'is_auto_complete', 'requires_human_action', 'is_dynamic'})
                    regular_chain_dict = _ensure_json_serializable(regular_chain_dict)
                    steps.append(regular_chain_dict)
                    logger.info(f"✅ Step 3 added: Regular ApprovalChainStep (dynamic)")
                    logger.info(f"   - ID: regular_approval_chain")
                    logger.info(f"   - Matrix ID: {matrix.id}")
                else:
                    # Create concrete ApprovalStep instances directly (no dynamic resolvers)
                    logger.info(f"   No 'donors' resolver - creating concrete ApprovalStep instances directly")

                    regular_approval_steps = await self._resolve_approval_steps(
                        matrix.approval_levels,
                        proposal
                    )

                    # Adjust level/sequence to come after cross-util chain
                    base_level = 3
                    base_sequence = 3
                    for idx, step_dict in enumerate(regular_approval_steps):
                        step_dict['level'] = base_level + idx
                        step_dict['sequence'] = base_sequence + idx
                        # Note: step_dict is already JSON serializable from _resolve_approval_steps()

                    steps.extend(regular_approval_steps)
                    logger.info(f"✅ Added {len(regular_approval_steps)} direct approval steps")
                    logger.info(f"   - Steps start at level {base_level}, sequence {base_sequence}")
        elif is_cross_util and not matrix:
            logger.error(f"❌ PROBLEM: is_cross_util=True but matrix is None!")
            logger.error(f"   This means approval matrix matching failed earlier.")

        else:
            # Regular proposal (non-cross-util): Add approval chain/steps only
            if matrix:
                logger.info(f"🔧 Processing approval matrix...")
                logger.info(f"   Matrix: {matrix.name} (id={matrix.id})")
                logger.info(f"   Approval levels: {len(matrix.approval_levels)}")

                # Check if any approval level has resolver="donors" (needs dynamic expansion)
                has_donor_resolver = any(
                    level.get('resolver') == 'donors'
                    for level in (matrix.approval_levels or [])
                )

                if has_donor_resolver:
                    # Use ApprovalChainStep for dynamic expansion (donor HODs determined at runtime)
                    logger.info(f"   Detected 'donors' resolver - using ApprovalChainStep (dynamic expansion)")

                    regular_chain_step = ApprovalChainStep(
                        id="regular_approval_chain",
                        name="Proposal Approval Chain",
                        type="approval_chain",
                        execution_type="sequential",
                        steps=[],  # Will be populated at runtime
                        strategy="approval_matrix",
                        expansion_config={
                            "is_cross_util": is_cross_util,
                            "deferred_resolution": False
                        },
                        level=2,  # Standalone (no cross-util chain before it)
                        sequence=2,
                        metadata={
                            "matrix_id": str(matrix.id),
                            "matrix_name": matrix.name,
                            "expected_levels": len(matrix.approval_levels),
                            "is_cross_util": False,
                            "phase": "proposal_approval",
                            "deferred_resolution": False
                        }
                    )

                    regular_chain_dict = regular_chain_step.model_dump(exclude={'description', 'display_name', 'assignment_type', 'is_assigned_to_user', 'is_runtime_resolution', 'is_auto_complete', 'requires_human_action', 'is_dynamic'})
                    regular_chain_dict = _ensure_json_serializable(regular_chain_dict)
                    steps.append(regular_chain_dict)
                    logger.info(f"✅ Step 2 added: Regular ApprovalChainStep (dynamic)")
                    logger.info(f"   - ID: regular_approval_chain")
                    logger.info(f"   - Matrix ID: {matrix.id}")
                else:
                    # Create concrete ApprovalStep instances directly (no dynamic resolvers)
                    logger.info(f"   No 'donors' resolver - creating concrete ApprovalStep instances directly")

                    regular_approval_steps = await self._resolve_approval_steps(
                        matrix.approval_levels,
                        proposal
                    )

                    # Adjust level/sequence for standalone proposal
                    base_level = 2
                    base_sequence = 2
                    for idx, step_dict in enumerate(regular_approval_steps):
                        step_dict['level'] = base_level + idx
                        step_dict['sequence'] = base_sequence + idx
                        # Note: step_dict is already JSON serializable from _resolve_approval_steps()

                    steps.extend(regular_approval_steps)
                    logger.info(f"✅ Added {len(regular_approval_steps)} direct approval steps")
                    logger.info(f"   - Steps start at level {base_level}, sequence {base_sequence}")
            else:
                logger.error(f"❌ CRITICAL: Regular proposal has no matching approval matrix!")

        # Log final workflow structure
        logger.info(f"")
        logger.info(f"{'='*80}")
        logger.info(f"📋 WORKFLOW DEFINITION SUMMARY")
        logger.info(f"{'='*80}")
        logger.info(f"Total workflow items: {len(steps)}")
        logger.info(f"Needs cross-util: {is_cross_util}")
        logger.info(f"")
        for idx, step in enumerate(steps, 1):
            step_type = step.get('type', 'unknown')
            step_name = step.get('name', 'Unknown')
            step_id = step.get('id', 'unknown')
            logger.info(f"  [{idx}] {step_type.upper()}: {step_name}")
            logger.info(f"      ID: {step_id}")
            if 'metadata' in step and 'matrix_id' in step['metadata']:
                logger.info(f"      Matrix ID: {step['metadata']['matrix_id']}")
                logger.info(f"      Matrix Name: {step['metadata'].get('matrix_name', 'Unknown')}")
                logger.info(f"      Phase: {step['metadata'].get('phase', 'N/A')}")
        logger.info(f"")
        logger.info(f"Matrix Usage:")
        logger.info(f"  Approval matrix: {matrix.name if matrix else '❌ None'}")
        logger.info(f"{'='*80}")

        # NOTE:
        # - If approval matrix has resolver="donors": ApprovalChainStep is created (expands at runtime)
        # - Otherwise: Concrete ApprovalStep instances are created DIRECTLY in workflow definition
        # - For ApprovalChainStep instances: Individual approval steps will be created at RUNTIME by ApprovalChainExecutor
        #   The executor will:
        #   1. Load the approval matrix based on metadata.matrix_id
        #   2. Create individual ApprovalStep instances for each level in the matrix
        #   3. Execute them according to execution_type (sequential/parallel)
        #   4. Apply conditional logic based on level configuration (e.g., "when": "shortfall_exists")

        # Generate complete workflow definition
        # Decision based on resolver in approval levels:
        # - resolver="donors" → ApprovalChainStep (dynamic expansion at runtime)
        # - Other resolvers → Concrete ApprovalStep instances (created directly)
        workflow_def = {
            "workflow_type": "capex_approval",
            "entity_type": "capex_proposal",
            "entity_id": str(proposal.id),
            "proposal_id": str(proposal.id),
            "proposal_no": proposal.proposal_no,
            "proposal_name": proposal.name,
            "proposal_amount": float(proposal.amount),
            "proposal_category": proposal.category,

            # Workflow items: list of steps in execution order
            "items": steps,

            # Matrix information
            "is_cross_util": is_cross_util,
            "matrix_id": str(matrix.id) if matrix else None,
            "matrix_name": matrix.name if matrix else None,

            # Approval chain expansion metadata
            "approval_expansion_strategy": "approval_matrix",
            "total_workflow_steps": len(steps),
            "approval_levels": len(matrix.approval_levels) if matrix else 0,
            "estimated_duration_hours": sum(step.get("sla_hours", 24) for step in approval_steps) if approval_steps else 0
        }

        return workflow_def

    async def create_workflow_definition_for_proposal(
        self,
        proposal: CapExProposal,
        account_id: UUID,
        workspace_id: UUID,
        current_user_id: UUID
    ) -> WorkflowDefinition:
        """
        Create complete WorkflowDefinition entity for proposal.

        This is the new method that wraps resolve_workflow_for_proposal()
        and returns a WorkflowDefinition entity instead of a Dict.

        Steps:
        1. Call existing resolve_workflow_for_proposal() for business logic
        2. Generate dynamic workflow name from metadata
        3. Create WorkflowDefinition entity
        4. Add to session (FastAPI handles commit)
        5. Return WorkflowDefinition entity

        Args:
            proposal: CapEx proposal entity
            account_id: Account ID
            workspace_id: Workspace ID
            current_user_id: User creating the workflow

        Returns:
            WorkflowDefinition entity (added to session, not committed)

        Raises:
            BusinessException: If no approval matrix matches or no approvers found

        Note:
            Does NOT update proposal status or lock - those happen in activity
            callbacks when workflow executor starts processing.
        """
        logger.info(
            f"Creating workflow definition for proposal {proposal.id} | "
            f"amount={proposal.amount} | category={proposal.category}"
        )

        # 1. Use existing business logic to resolve complete workflow
        workflow_dict = await self.resolve_workflow_for_proposal(proposal)

        # Ensure entire workflow dict is JSON serializable (UUIDs → strings)
        workflow_dict = _ensure_json_serializable(workflow_dict)

        # Count steps from items (can be Steps or StepGroups)
        total_steps = _count_steps_in_items(workflow_dict.get('items', []))

        logger.info(
            f"🔧 Workflow Definition Generated | "
            f"proposal={proposal.id} | "
            f"workflow_type={workflow_dict.get('workflow_type')} | "
            f"matrix={workflow_dict.get('matched_matrix_name')} | "
            f"total_steps={total_steps} | "
            f"is_cross_util={workflow_dict.get('is_cross_util', False)} | "
            f"approval_levels={workflow_dict.get('total_approval_levels', 0)}"
        )

        # 2. Generate dynamic workflow name from metadata (not hardcoded)
        matrix_name = workflow_dict.get('matched_matrix_name', 'Unknown_Matrix')
        # Sanitize matrix name for use in workflow name
        safe_matrix_name = matrix_name[:20].replace(' ', '_').replace('-', '_')
        workflow_name = f"WF_{proposal.category.upper()}_{proposal.id.hex[:8]}_{safe_matrix_name}"

        logger.info(f"Generated workflow name: {workflow_name}")

        # 3. Create WorkflowDefinition entity
        workflow_def = WorkflowDefinition(
            id=uuid4(),
            account_id=account_id,
            workspace_id=workspace_id,
            name=workflow_name,
            description=workflow_dict.get(
                'description',
                f"Auto-generated workflow for {proposal.category} proposal (Matrix: {matrix_name})"
            ),
            workflow_type="capex_approval",
            definition=workflow_dict,  # Full workflow definition with all business logic applied
            is_active=True,
            created_by=current_user_id,
            updated_by=current_user_id
        )

        # 4. Add to session (FastAPI dependency injection handles commit)
        self.session.add(workflow_def)

        logger.info(
            f"✅ Created workflow definition: {workflow_def.id} | "
            f"name={workflow_name} | "
            f"matrix={matrix_name} | "
            f"steps={total_steps}"
        )

        # 5. Return entity (ready to use)
        return workflow_def

