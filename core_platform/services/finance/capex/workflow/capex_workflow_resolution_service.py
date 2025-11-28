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
from core_platform.utils.currency_utils import format_currency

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

    async def resolve_workflow_for_proposal(
        self,
        proposal: CapExProposal
    ) -> Dict[str, Any]:
        """
        Complete workflow resolution for a proposal.

        Steps:
        1. Match approval matrix
        2. Get approval chain
        3. Resolve approvers for each level
        4. Check budget availability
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
        needs_cross_util = proposal.category == 'budgeted' and proposal.is_cross_util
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

            logger.info(
                f"💰 Using Stored Budget Values | "
                f"proposal={proposal.id} | "
                f"required={proposal.amount} {proposal.currency} | "
                f"shortfall={budget_shortfall} {proposal.currency} | "
                f"is_cross_util={needs_cross_util} | "
                f"cross_util_type={proposal.cross_util_type}"
            )

        # Create CrossUtilizationRequest if needed and doesn't exist
        # IMPORTANT: Create cross-util request whenever cross-util is enabled,
        # even if budget_shortfall is 0 or None (the shortfall might be covered by initiator selections)
        cross_util_request_id = None
        if needs_cross_util:
            from ..budget import CrossUtilizationService

            cross_util_service = CrossUtilizationService(self.session)

            # Check if request already exists
            existing_request_id = await cross_util_service.get_request_id_by_triggering_entity(
                triggering_entity_type='CapExProposal',
                triggering_entity_id=proposal.id
            )

            if existing_request_id:
                cross_util_request_id = existing_request_id
                logger.info(f"✅ Found existing CrossUtilizationRequest: {cross_util_request_id}")
            else:
                # Create new CrossUtilizationRequest
                logger.info(
                    f"📝 Creating CrossUtilizationRequest for proposal {proposal.id} | "
                    f"needs_cross_util={needs_cross_util} | "
                    f"budget_shortfall={budget_shortfall} | "
                    f"cross_util_type={proposal.cross_util_type}"
                )

                # Validate required fields
                if not proposal.department_id:
                    logger.error("Cannot create CrossUtilizationRequest: proposal has no department_id")
                    raise BusinessException(
                        message="Proposal must be linked to a department for cross-utilization",
                        code="MISSING_DEPARTMENT"
                    )

                if not proposal.submitted_by:
                    logger.error("Cannot create CrossUtilizationRequest: proposal has no submitted_by")
                    raise BusinessException(
                        message="Proposal must be submitted by a user",
                        code="MISSING_SUBMITTER"
                    )

                # IMPORTANT: Convert budget_shortfall from display units (Lacs) to absolute rupees
                # budget_shortfall is stored in display units (same as proposal.amount)
                # But CrossUtilizationRequest.requested_amount must be in absolute rupees
                # (consistent with BudgetAllocation.allocated_amount and CrossUtilizationAllocation.allocated_amount)
                # Use budget_shortfall if > 0, otherwise use proposal.amount (for cases where shortfall not calculated yet)
                proposal_currency = proposal.currency or 'Lacs'
                amount_to_use = budget_shortfall if budget_shortfall and budget_shortfall > 0 else proposal.amount
                requested_amount_rupees = self._convert_to_absolute_rupees(amount_to_use, proposal_currency)

                logger.info(
                    f"💰 Cross-util amount conversion | "
                    f"amount_display={amount_to_use} {proposal_currency} | "
                    f"amount_rupees={requested_amount_rupees:,.2f} | "
                    f"shortfall_used={budget_shortfall > 0 if budget_shortfall else False}"
                )

                logger.info(
                    f"🔄 Creating CrossUtilizationRequest | "
                    f"proposal={proposal.id} | "
                    f"type={proposal.cross_util_type} | "
                    f"budget_shortfall={budget_shortfall} {proposal_currency} | "
                    f"requested_amount={amount_to_use} {proposal_currency} ({requested_amount_rupees:,.2f} rupees) | "
                    f"department={proposal.department_id} | "
                    f"fiscal_year={proposal.fiscal_year}"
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
                    requested_amount=requested_amount_rupees,  # ✅ Absolute rupees
                    justification=proposal.justification or f"Budget shortfall for proposal {proposal.proposal_no}",
                    initiated_by=proposal.submitted_by,
                    requesting_department_id=proposal.department_id  # Same as requesting_entity_id for department requests
                )
                cross_util_request_id = cross_util_request.id
                logger.info(
                    f"✅ Created CrossUtilizationRequest {cross_util_request_id} | "
                    f"shortfall={budget_shortfall} | type={proposal.cross_util_type}"
                )

        # Step 2: Match approval matrices
        # Simplified: Always match both cross-util (if needed) and regular matrices
        cross_util_matrix = None
        regular_matrix = None

        if needs_cross_util:
            logger.info(f"🔍 CROSS-UTIL DETECTED - Matching matrices...")
            logger.info(f"   Proposal: {proposal.id} | Amount: {proposal.amount} | Category: {proposal.category}")
            logger.info(f"   Cross-util type: {proposal.cross_util_type} | Shortfall: {budget_shortfall}")

            # Match cross-util approval matrix for budget assembly (HOD/SPG/Donor HOD)
            cross_util_matrix = await self._match_approval_matrix(
                proposal,
                is_cross_util=True  # Match cross-util approval matrices
            )

            if cross_util_matrix:
                logger.info(f"✅ CROSS-UTIL matrix matched: {cross_util_matrix.name} (id={cross_util_matrix.id})")
                logger.info(f"   Priority: {cross_util_matrix.priority} | Levels: {len(cross_util_matrix.approval_levels)}")
            else:
                logger.error(f"❌ NO CROSS-UTIL matrix matched! This will cause issues.")

        # Always match regular proposal approval matrix (for both cross-util and regular proposals)
        logger.info(f"🔍 Matching regular approval matrix...")
        regular_matrix = await self._match_approval_matrix(proposal, is_cross_util=False)

        if regular_matrix:
            logger.info(f"✅ REGULAR matrix matched: {regular_matrix.name} (id={regular_matrix.id})")
        else:
            logger.error(f"❌ NO REGULAR matrix matched!")

        logger.info(f"📊 MATRIX MATCHING SUMMARY:")
        logger.info(f"   Cross-util matrix: {'✅ ' + cross_util_matrix.name if cross_util_matrix else '❌ None'}")
        logger.info(f"   Regular matrix: {'✅ ' + regular_matrix.name if regular_matrix else '❌ None'}")

        # Primary matrix for validation (cross-util if exists, otherwise regular)
        matrix = cross_util_matrix if cross_util_matrix else regular_matrix
        approval_steps = []

        logger.info(f"🎯 Primary matrix for validation: {matrix.name if matrix else 'None'}")

        if not matrix:
            # For ANY proposal (external cross-util or not), approval matrix is required
            amount_for_display = budget_shortfall if (needs_cross_util and budget_shortfall > 0) else proposal.amount
            formatted_amount = format_currency(Decimal(str(amount_for_display)), proposal.currency or 'Lacs')
            logger.error(
                f"❌ NO APPROVAL MATRIX MATCHED | "
                f"proposal={proposal.id} | "
                f"amount={formatted_amount} | "
                f"category={proposal.category} | "
                f"is_budgeted={proposal.category == 'budgeted'} | "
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
            amount_for_display = budget_shortfall if (needs_cross_util and budget_shortfall > 0) else proposal.amount
            formatted_amount = format_currency(Decimal(str(amount_for_display)), proposal.currency or 'Lacs')
            logger.info(
                f"✅ APPROVAL MATRIX MATCHED | "
                f"matrix_id={matrix.id} | "
                f"matrix_name={matrix.name} | "
                f"priority={matrix.priority} | "
                f"approval_levels={len(matrix.approval_levels)} | "
                f"amount_matched={formatted_amount}"
            )

            # Step 3: Check approval levels from JSON
            if not matrix.approval_levels or len(matrix.approval_levels) == 0:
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
            cross_util_request_id=cross_util_request_id,
            cross_util_matrix=cross_util_matrix,
            regular_matrix=regular_matrix
        )

        logger.info(f"✅ Workflow resolved | steps={len(approval_steps)} | cross_util={needs_cross_util}")

        return workflow_def

    def _convert_to_absolute_rupees(self, amount: Decimal, currency: str) -> Decimal:
        """
        Convert amount to absolute rupees based on currency unit.

        Proposal amounts are stored in display units (Lacs/Crores).
        Approval matrix conditions store in absolute rupees.

        Args:
            amount: Amount in display unit
            currency: Unit (Lacs, L, Cr, Crores, INR, etc.)

        Returns:
            Amount in absolute rupees
        """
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
            logger.warning(
                f"Unknown currency unit: '{currency}' (normalized: '{normalized}'). "
                f"Assuming amount is already in absolute rupees."
            )
            return amount

    async def _match_approval_matrix(
        self,
        proposal: CapExProposal,
        override_amount: Optional[Decimal] = None,
        is_cross_util: bool = False
    ) -> Optional[ApprovalMatrix]:
        """
        Find the highest-priority matrix that matches proposal conditions.

        IMPORTANT: All amounts are in account's default currency unit (NOT absolute rupees).
        Direct comparison without conversion.

        Conditions checked:
        - amount_min <= proposal.amount (in account currency unit)
        - amount_max >= proposal.amount (in account currency unit)
        - category (budgeted/unbudgeted)
        - requires_cross_util flag
        - Other custom conditions in matrix.conditions JSON

        Args:
            proposal: The proposal to match
            override_amount: Optional amount to use instead of proposal.amount
                             (used for cross-util shortfall matching, in account currency unit)
            is_cross_util: Indicates whether we are matching the cross-util branch

        Returns:
            Matching ApprovalMatrix or None if no match
        """
        # Build proposal conditions dict
        # IMPORTANT: Approval matrices store amounts in account's default currency unit (NOT absolute rupees)
        # Both proposal and matrix use the same currency unit - no conversion needed

        # Use override amount if provided (for cross-util shortfall)
        # Otherwise use proposal amount
        amount_to_match = override_amount if override_amount is not None else proposal.amount

        logger.info(
            f"🔢 Amount for Matrix Matching | "
            f"amount={amount_to_match} {proposal.currency or 'Lacs'} | "
            f"is_cross_util={is_cross_util} | "
            f"is_override={'Yes' if override_amount is not None else 'No'}"
        )

        proposal_conditions = {
            "amount": float(amount_to_match),  # In account currency unit (same as matrix storage)
            "category": proposal.category,
            "is_budgeted": (proposal.category == 'budgeted'),
            "requires_cross_util": is_cross_util,
            "cross_util_type": proposal.cross_util_type,
        }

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

        Args:
            approval_levels: JSON array of approval levels
            proposal: CapEx proposal

        Returns:
            List of approval steps with resolved approvers
        """
        approval_steps = []

        # Sort levels by level number
        sorted_levels = sorted(approval_levels, key=lambda l: l.get('level', 0))

        for level_data in sorted_levels:
            level_num = level_data.get('level', 0)
            role_code = level_data.get('business_role_code')

            logger.info(
                f"Resolving level {level_num} | "
                f"role={role_code}"
            )

            # Lookup business role by code (but DON'T resolve users yet!)
            try:
                # First, lookup business role by code
                business_role = await self.business_role_repo.find_by_code(
                    account_id=proposal.account_id,
                    code=role_code
                )

                if not business_role:
                    raise BusinessException(
                        f"Business role '{role_code}' not found",
                        code="BUSINESS_ROLE_NOT_FOUND"
                    )

                logger.info(
                    f"  ✅ Business role found: {business_role.name} (id={business_role.id}) | "
                    f"scope={business_role.scope}"
                )

                # IMPORTANT: Don't resolve users now - resolve at RUNTIME when step activates!
                # This allows:
                # 1. Workflow definition to be created even if no users assigned yet
                # 2. Dynamic resolution (if users change after submission)
                # 3. Graceful error handling (step waits instead of workflow failing)

                # Create approval step with polymorphic BusinessRoleAssignment
                approval_step = ApprovalStep(
                    id=f"approval_level_{level_num}",
                    name=f"Level {level_num}: {business_role.name}",

                    # ✅ Polymorphic assignment (clean!)
                    assignment=BusinessRoleAssignment(
                        role_code=role_code,
                        role_id=business_role.id,
                        role_name=business_role.name
                    ),

                    # Approval-specific fields
                    level=level_num,
                    level_order=level_data.get('level_order', 1),
                    decision_type=level_data.get('decision_type', 'any'),
                    sla_hours=level_data.get('sla_hours', 72),
                    allows_delegation=level_data.get('can_delegate', True),

                    # Optional metadata
                    metadata={
                        'is_parallel': level_data.get('is_parallel', False)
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
        cross_util_request_id: Optional[UUID] = None,
        cross_util_matrix: Optional[ApprovalMatrix] = None,
        regular_matrix: Optional[ApprovalMatrix] = None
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
        logger.info(f"   cross_util_matrix={'✅ ' + cross_util_matrix.name if cross_util_matrix else '❌ None'}")
        logger.info(f"   regular_matrix={'✅ ' + regular_matrix.name if regular_matrix else '❌ None'}")

        if is_cross_util and cross_util_matrix:
            # For cross-util proposals: Create cross-util approval chain (HOD/SPG/Donor HOD)
            logger.info(f"🔧 Creating Cross-Util Approval Chain...")
            logger.info(f"   Matrix: {cross_util_matrix.name} (id={cross_util_matrix.id})")
            logger.info(f"   Approval levels: {len(cross_util_matrix.approval_levels)}")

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
                    "matrix_id": str(cross_util_matrix.id),
                    "matrix_name": cross_util_matrix.name,
                    "expected_levels": len(cross_util_matrix.approval_levels),
                    "is_cross_util": True,
                    "phase": "budget_assembly"
                }
            )

            cross_util_chain_dict = cross_util_chain_step.model_dump(exclude={'description', 'display_name', 'assignment_type', 'is_assigned_to_user', 'is_runtime_resolution', 'is_auto_complete', 'requires_human_action', 'is_dynamic'})
            cross_util_chain_dict = _ensure_json_serializable(cross_util_chain_dict)
            steps.append(cross_util_chain_dict)
            logger.info(f"✅ Step 2 added: Cross-Util ApprovalChainStep")
            logger.info(f"   - ID: cross_util_approval_chain")
            logger.info(f"   - Matrix ID in metadata: {cross_util_matrix.id}")
        elif is_cross_util and not cross_util_matrix:
            logger.error(f"❌ PROBLEM: is_cross_util=True but cross_util_matrix is None!")
            logger.error(f"   This means cross-util matrix matching failed earlier.")

        # Add regular proposal approval chain/steps
        # Decision based on resolver: if any level has resolver="donors", use ApprovalChainStep (dynamic)
        # Otherwise, create concrete ApprovalStep instances directly
        if regular_matrix:
            logger.info(f"🔧 Processing regular approval matrix...")
            logger.info(f"   Matrix: {regular_matrix.name} (id={regular_matrix.id})")
            logger.info(f"   Approval levels: {len(regular_matrix.approval_levels)}")

            # Check if any approval level has resolver="donors" (needs dynamic expansion)
            has_donor_resolver = any(
                level.get('resolver') == 'donors'
                for level in (regular_matrix.approval_levels or [])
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
                    level=3 if is_cross_util else 2,  # Level 3 if after cross-util, Level 2 if standalone
                    sequence=3 if is_cross_util else 2,
                    metadata={
                        "matrix_id": str(regular_matrix.id),
                        "matrix_name": regular_matrix.name,
                        "expected_levels": len(regular_matrix.approval_levels),
                        "is_cross_util": False,
                        "phase": "proposal_approval",
                        "deferred_resolution": False
                    }
                )

                regular_chain_dict = regular_chain_step.model_dump(exclude={'description', 'display_name', 'assignment_type', 'is_assigned_to_user', 'is_runtime_resolution', 'is_auto_complete', 'requires_human_action', 'is_dynamic'})
                regular_chain_dict = _ensure_json_serializable(regular_chain_dict)
                steps.append(regular_chain_dict)
                step_num = 3 if is_cross_util else 2
                logger.info(f"✅ Step {step_num} added: Regular ApprovalChainStep (dynamic)")
                logger.info(f"   - ID: regular_approval_chain")
                logger.info(f"   - Matrix ID: {regular_matrix.id}")
            else:
                # Create concrete ApprovalStep instances directly (no dynamic resolvers)
                logger.info(f"   No 'donors' resolver - creating concrete ApprovalStep instances directly")

                regular_approval_steps = await self._resolve_approval_steps(
                    regular_matrix.approval_levels,
                    proposal
                )

                # Adjust level/sequence based on whether cross-util chain exists
                base_level = 3 if is_cross_util else 2
                base_sequence = 3 if is_cross_util else 2
                for idx, step_dict in enumerate(regular_approval_steps):
                    step_dict['level'] = base_level + idx
                    step_dict['sequence'] = base_sequence + idx
                    # Note: step_dict is already JSON serializable from _resolve_approval_steps()

                steps.extend(regular_approval_steps)
                logger.info(f"✅ Added {len(regular_approval_steps)} direct approval steps")
                logger.info(f"   - Steps start at level {base_level}, sequence {base_sequence}")
        elif not regular_matrix:
            # No regular matrix matched
            if is_cross_util:
                logger.warning(f"⚠️ No regular matrix matched for cross-util proposal - workflow may be incomplete")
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
        logger.info(f"  Cross-util matrix: {cross_util_matrix.name if cross_util_matrix else '❌ None'}")
        logger.info(f"  Regular matrix: {regular_matrix.name if regular_matrix else '❌ None'}")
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
            "cross_util_matrix_id": str(cross_util_matrix.id) if cross_util_matrix else None,
            "cross_util_matrix_name": cross_util_matrix.name if cross_util_matrix else None,
            "regular_matrix_id": str(regular_matrix.id) if regular_matrix else None,
            "regular_matrix_name": regular_matrix.name if regular_matrix else None,

            # Legacy fields (for backward compatibility)
            "matched_matrix_id": str(cross_util_matrix.id) if cross_util_matrix else (str(regular_matrix.id) if regular_matrix else None),
            "matched_matrix_name": cross_util_matrix.name if cross_util_matrix else (regular_matrix.name if regular_matrix else None),

            # Approval chain expansion metadata
            "approval_expansion_strategy": "approval_matrix",
            "total_workflow_steps": len(steps),
            "cross_util_levels": len(cross_util_matrix.approval_levels) if cross_util_matrix else 0,
            "regular_approval_levels": len(regular_matrix.approval_levels) if regular_matrix else 0,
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

    async def get_cross_util_senior_approval_levels(
        self,
        proposal: CapExProposal,
        shortfall_amount: Decimal
    ) -> List[Dict[str, Any]]:
        """
        Get senior approval levels needed for cross-utilization based on shortfall amount.

        This is called AFTER SPG allocates to inject senior approval steps.
        Uses the same approval matrix but checks against shortfall amount.

        Args:
            proposal: CapEx proposal
            shortfall_amount: Cross-util shortfall amount

        Returns:
            List of approval levels needed for cross-util senior approvals
        """

        logger.info(
            f"Getting cross-util senior approvals for shortfall: ₹{shortfall_amount:,.2f}"
        )

        # Get the approval matrix for this proposal
        matrix = await self._match_approval_matrix(proposal)

        if not matrix or not matrix.approval_levels:
            logger.warning("No approval matrix found for cross-util senior approvals")
            return []

        # Filter approval levels based on amount thresholds
        cross_util_levels = []

        for level in matrix.approval_levels:
            # Check amount_min threshold
            min_amount = level.get('amount_min', 0)

            # Check if shortfall amount meets threshold
            if shortfall_amount >= Decimal(str(min_amount)):
                cross_util_levels.append(level)

        logger.info(
            f"  Found {len(cross_util_levels)} cross-util senior approval levels:\n"
            f"    {[l.get('business_role_code') for l in cross_util_levels]}"
        )

        return cross_util_levels

