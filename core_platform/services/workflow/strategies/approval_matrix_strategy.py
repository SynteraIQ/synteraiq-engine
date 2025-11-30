"""
Approval Matrix Strategy

Entity-aware approval chain expansion based on approval matrix configuration.
Uses EntityAdapter pattern to extract attributes from any entity type.
Supports advanced ApprovalLevel features: resolver, strategy, when, approval_requirement.
"""

from typing import List, Optional, Dict, Any
from decimal import Decimal
from uuid import UUID
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.workflow.steps import ApprovalStep, BusinessRoleAssignment, DynamicAssignment
from core_platform.services.workflow.adapters import get_adapter_registry
from .base import ApprovalChainStrategy, StrategyContext

logger = logging.getLogger(__name__)


class ApprovalMatrixStrategy(ApprovalChainStrategy):
    """
    Approval chain strategy based on approval matrix configuration.

    CLEAN ARCHITECTURE WITH ENTITY ADAPTERS:
    1. Uses EntityAdapter to load entity and extract attributes (no domain logic in strategy)
    2. Queries approval matrix with entity attributes + workflow_type
    3. Generates approval steps from matrix.approval_levels
    4. Supports advanced ApprovalLevel features:
       - resolver: source, donors, strategic
       - strategy: parallel execution for multi-entity approvals
       - when: conditional approvals (shortfall_exists, etc.)
       - approval_requirement: any/all for multi-approver steps

    Works for any entity type via EntityAdapter pattern.
    No domain-specific logic in workflow engine.

    Example:
        # Cross-util approval matrix with donor HoDs:
        # approval_level = {
        #   "business_role_code": "HOD",
        #   "resolver": "donors",
        #   "strategy": {"mode": "parallel", "for_each": "donors"}
        # }
        # Returns: [HR HOD Approval, IT HOD Approval, Finance HOD Approval]
    """

    @property
    def name(self) -> str:
        return "approval_matrix"

    @property
    def description(self) -> str:
        return "Approval chain based on approval matrix configuration"

    async def validate_context(self, context: StrategyContext) -> None:
        """
        Validate that required context values are present.

        Raises:
            ValueError: If required fields missing or invalid
        """
        # Validate entity reference
        if not context.entity_id:
            raise ValueError("entity_id required for approval matrix strategy")

        if not context.entity_type:
            raise ValueError("entity_type required for approval matrix strategy")

        # Validate account_id is provided
        if not context.account_id:
            raise ValueError("account_id required for approval matrix query")

    async def expand(self, context: StrategyContext) -> List[ApprovalStep]:
        """
        Expand into approval steps based on approval matrix.

        IMPROVED FLOW:
        1. Check if matrix_id is pre-selected in approval_chain_step metadata
        2. If YES: Load that specific matrix directly (skip querying)
        3. If NO: Fall back to dynamic matching using entity attributes

        This prevents mismatches at runtime where entity attributes might differ
        from the workflow definition (e.g., cross-util proposals with category='budgeted'
        need to use cross-util matrices, not regular budgeted matrices).

        Args:
            context: Strategy context with entity reference and workflow data

        Returns:
            List of approval steps based on matched matrix

        Raises:
            ValueError: If entity not found or approval matrix not found
        """
        # Validate context
        await self.validate_context(context)

        # Load entity first (needed for step generation even if we have matrix_id)
        adapter_registry = get_adapter_registry()
        adapter = adapter_registry.get_adapter(context.entity_type)
        entity = await adapter.load_entity(context.entity_id, context.session)

        # Extract entity attributes (needed for step generation regardless of matrix selection method)
        attributes = adapter.extract_attributes(entity)

        # Add workflow_type from entity or workflow context
        if "workflow_type" in context.workflow_context:
            attributes["workflow_type"] = context.workflow_context["workflow_type"]
        else:
            attributes["workflow_type"] = adapter.extract_workflow_type(entity)

        # Check if matrix was pre-selected during workflow definition creation
        matrix_id = context.approval_chain_step.metadata.get("matrix_id") if context.approval_chain_step and context.approval_chain_step.metadata else None

        if matrix_id:
            # Use pre-selected matrix (already determined during workflow definition)
            logger.info(f"🎯 Using pre-selected approval matrix from workflow definition: matrix_id={matrix_id}")

            from core_platform.repositories.finance.capex.approval.approval_matrix_repository import ApprovalMatrixRepository

            matrix_repo = ApprovalMatrixRepository(context.session)
            approval_matrix = await matrix_repo.get_by_id(UUID(matrix_id))

            if not approval_matrix:
                raise ValueError(f"Pre-selected approval matrix {matrix_id} not found")

            logger.info(f"✅ Loaded pre-selected matrix: {approval_matrix.name} (priority={approval_matrix.priority})")
        else:
            # Fall back to dynamic matching (matrix_id not provided in metadata)
            logger.info(f"🔍 No pre-selected matrix_id - falling back to dynamic matching")

            # Query approval matrix
            approval_matrix = await self._fetch_approval_matrix(
                context=context,
                attributes=attributes
            )

            if not approval_matrix:
                # No matching matrix found - return empty (no approvals needed)
                logger.warning(f"⚠️ No approval matrix matched for entity {context.entity_id}")
                logger.warning(f"   Attributes used: {attributes}")
                return []

        # Extract approval levels from matrix
        approval_levels = approval_matrix.approval_levels or []

        if not approval_levels:
            # Matrix has no approval levels configured
            return []

        # 4. Generate approval steps from matrix (with resolver support)
        steps = await self._generate_steps_from_matrix(
            approval_levels=approval_levels,
            amount=Decimal(str(attributes["amount"])),
            context=context
        )

        return steps


    async def _fetch_approval_matrix(
        self,
        context: StrategyContext,
        attributes: Dict[str, Any]
    ):
        """
        Query approval matrix using entity attributes.

        Args:
            context: Strategy context
            attributes: Entity attributes for matching (amount, is_budgeted, workflow_type, etc.)

        Returns:
            Matching ApprovalMatrix or None
        """
        from core_platform.repositories.finance.capex.approval.approval_matrix_repository import ApprovalMatrixRepository

        matrix_repo = ApprovalMatrixRepository(context.session)

        # Find matching matrix using entity attributes
        matrix = await matrix_repo.find_matching_matrix(
            account_id=context.account_id,
            proposal_conditions=attributes,
            workspace_id=context.workspace_id,
            playbook_id=None  # TODO: Add playbook support if needed
        )

        return matrix

    async def _generate_steps_from_matrix(
        self,
        approval_levels: List[Dict[str, Any]],
        amount: Decimal,
        context: StrategyContext
    ) -> List[ApprovalStep]:
        """
        Generate approval steps from approval matrix levels.

        Supports advanced ApprovalLevel features:
        - resolver: source, donors, strategic
        - strategy: parallel execution for multi-entity approvals
        - when: conditional approvals
        - approval_requirement: any/all

        Args:
            approval_levels: List of approval level configs from matrix
            amount: Entity amount (for threshold filtering)
            context: Strategy context

        Returns:
            List of ApprovalStep objects
        """
        # Filter levels that apply based on amount thresholds and conditions
        applicable_levels = await self._filter_applicable_levels(
            approval_levels=approval_levels,
            amount=amount,
            context=context
        )

        if not applicable_levels:
            return []

        # Fetch business roles for all applicable levels
        role_codes = [level['business_role_code'] for level in applicable_levels]
        role_entities = await self._fetch_business_roles(
            session=context.session,
            role_codes=role_codes,
            account_id=context.account_id,
            playbook_id=None  # Use global roles for now, can be enhanced later
        )

        # Generate approval steps (with resolver support for multi-entity)
        steps = []
        level_offset = context.step_config.get('level_offset', 0)

        for idx, level_config in enumerate(applicable_levels):
            # Generate steps based on resolver type
            level_steps = await self._generate_steps_for_level(
                level_config=level_config,
                level_offset=level_offset,
                level_index=idx,
                amount=amount,
                role_entities=role_entities,
                context=context
            )

            steps.extend(level_steps)

        return steps

    async def _filter_applicable_levels(
        self,
        approval_levels: List[Dict[str, Any]],
        amount: Decimal,
        context: StrategyContext
    ) -> List[Dict[str, Any]]:
        """
        Filter approval levels based on amount thresholds and conditions.

        Args:
            approval_levels: List of approval level configs
            amount: Entity amount
            context: Strategy context

        Returns:
            List of applicable approval levels
        """
        applicable_levels = []

        for level_config in approval_levels:
            # Check amount_min threshold
            if 'amount_min' in level_config:
                if amount < Decimal(str(level_config['amount_min'])):
                    continue

            # Check when condition (if specified)
            when_condition = level_config.get('when', 'always')
            if not await self._evaluate_when_condition(when_condition, context):
                continue  # Condition not met

            applicable_levels.append(level_config)

        return applicable_levels

    async def _evaluate_when_condition(
        self,
        condition: str,
        context: StrategyContext
    ) -> bool:
        """
        Evaluate when condition for approval level.

        Args:
            condition: Condition string (e.g., 'always', 'shortfall_exists')
            context: Strategy context

        Returns:
            True if condition is met
        """
        if condition == 'always':
            return True

        if condition == 'shortfall_exists':
            # Check if shortfall exists in workflow context
            shortfall = context.workflow_context.get('cross_util', {}).get('shortfall', 0)
            return shortfall > 0

        # Add more conditions as needed
        return False

    async def _generate_steps_for_level(
        self,
        level_config: Dict[str, Any],
        level_offset: int,
        level_index: int,
        amount: Decimal,
        role_entities: Dict[str, Any],
        context: StrategyContext
    ) -> List[ApprovalStep]:
        """
        Generate approval steps for a single approval level.

        Handles resolver types:
        - source: Single step for proposal department HOD
        - donors: Multiple steps (one per donor department)
        - account: Single step for account-level role

        Args:
            level_config: Approval level configuration
            level_offset: Level offset from approval_chain step
            level_index: Index of this level
            amount: Entity amount
            role_entities: Business role entities
            context: Strategy context

        Returns:
            List of approval steps (1 or more)
        """
        resolver = level_config.get('resolver', 'account')
        role_code = level_config['business_role_code']
        role_entity = role_entities.get(role_code)

        if not role_entity:
            raise ValueError(
                f"Business role '{role_code}' not found in workspace {context.workspace_id}"
            )

        # Get strategy config for parallel execution
        strategy_config = level_config.get('strategy', {})
        is_parallel = strategy_config.get('mode') == 'parallel'

        base_level = level_offset + level_config.get('level', level_index + 1)

        if resolver == 'source':
            # Single step for requesting department HOD
            return [self._create_approval_step(
                step_id=f"approval_{role_code.lower()}_requesting",
                name=level_config.get('name', f"Source {role_code} Approval"),
                role_entity=role_entity,
                level=base_level,
                level_order=1,
                assignment_path=f"departments.{context.workflow_context.get('requesting_department_id')}.head",
                level_config=level_config,
                amount=amount,
                metadata={'resolver': 'source'}
            )]

        elif resolver == 'donors':
            # Multiple steps (one per donor department)
            donor_departments = await self._get_donor_departments(context)

            if not donor_departments:
                return []

            steps = []
            for idx, dept in enumerate(donor_departments):
                dept_id = dept.get('id')
                dept_code = dept.get('code', 'DEPT')
                dept_name = dept.get('name', 'Department')

                # For parallel: all at same level, different level_order
                # For sequential: each at increasing level
                if is_parallel:
                    step_level = base_level
                    step_level_order = idx + 1
                else:
                    step_level = base_level + idx
                    step_level_order = 1

                step = self._create_approval_step(
                    step_id=f"approval_{role_code.lower()}_{dept_code.lower()}_{dept_id}",
                    name=f"{dept_name} {role_code} Approval",
                    role_entity=role_entity,
                    level=step_level,
                    level_order=step_level_order,
                    assignment_path=f"departments.{dept_id}.head",
                    level_config=level_config,
                    amount=amount,
                    metadata={
                        'resolver': 'donors',
                        'department_id': str(dept_id),
                        'department_code': dept_code,
                        'department_name': dept_name,
                        'is_parallel': is_parallel
                    }
                )
                steps.append(step)

            return steps

        elif resolver == 'account':
            # Single step for account-level role
            return [self._create_approval_step(
                step_id=f"approval_{role_code.lower()}",
                name=level_config.get('name', f"{role_code} Approval"),
                role_entity=role_entity,
                level=base_level,
                level_order=level_config.get('level_order', 1),
                assignment_path=None,  # Account-level business role
                level_config=level_config,
                amount=amount,
                metadata={'resolver': 'account'}
            )]

        else:
            raise ValueError(f"Unknown resolver type: {resolver}")

    def _create_approval_step(
        self,
        step_id: str,
        name: str,
        role_entity: Any,
        level: int,
        level_order: int,
        assignment_path: Optional[str],
        level_config: Dict[str, Any],
        amount: Decimal,
        metadata: Dict[str, Any]
    ) -> ApprovalStep:
        """
        Create a single approval step.

        Args:
            step_id: Step identifier
            name: Step name
            role_entity: BusinessRole entity
            level: Approval level
            level_order: Order within level
            assignment_path: Dynamic assignment path (if dept-specific)
            level_config: Approval level configuration
            amount: Entity amount
            metadata: Additional metadata

        Returns:
            ApprovalStep instance
        """
        # Determine assignment type
        if assignment_path:
            # Department-specific: use dynamic assignment
            assignment = DynamicAssignment(
                type="dynamic",
                path=assignment_path
            )
        else:
            # Account-level: use business role assignment
            assignment = BusinessRoleAssignment(
                type="business_role",
                role_code=role_entity.code,
                role_id=role_entity.id,
                role_name=role_entity.name
            )

        # Build metadata
        step_metadata = {
            "approval_type": "matrix_based",
            "amount": float(amount),
            "matrix_level": level_config.get('level'),
            "business_role_code": role_entity.code,
            "can_delegate": level_config.get('can_delegate', True),
            **metadata  # Merge resolver-specific metadata
        }

        if 'description' in level_config:
            step_metadata['description'] = level_config['description']

        return ApprovalStep(
            id=step_id,
            name=name,
            type="approval",
            assignment=assignment,
            level=level,
            level_order=level_order,
            sla_hours=level_config.get('sla_hours', 72),
            icon=level_config.get('icon', "✅"),
            color=level_config.get('color', "blue"),
            metadata=step_metadata
        )

    async def _get_donor_departments(self, context: StrategyContext) -> List[Dict[str, Any]]:
        """
        Get donor departments from CrossUtilizationRequest allocations.

        Uses CrossUtilizationRequest as the single source of truth, reading from
        request.allocations relationship. This ensures we get the current state
        that was updated by previous steps (Source HOD, SPG) via save_cross_util_allocations.

        Args:
            context: Strategy context

        Returns:
            List of donor department dicts with 'id', 'code', 'name' keys
        """
        # Get cross_util_request_id from workflow context
        cross_util_request_id = context.workflow_context.get('cross_util_request_id')

        if not cross_util_request_id:
            # Fallback: try to get from cross_util nested dict
            cross_util = context.workflow_context.get('cross_util', {})
            cross_util_request_id = cross_util.get('cross_util_request_id')

        if not cross_util_request_id:
            logger.warning("No cross_util_request_id in workflow context - cannot get donor departments")
            return []

        try:
            from uuid import UUID
            from sqlalchemy import select
            from core_platform.repositories.finance.capex.budget import (
                CrossUtilizationRequestRepository
            )
            from core_platform.entities.core.department import Department

            request_id = UUID(str(cross_util_request_id))

            # Load CrossUtilizationRequest as single source of truth
            # The allocations relationship is loaded via lazy="selectin"
            request_repo = CrossUtilizationRequestRepository(context.session)
            request = await request_repo.get_by_id(request_id)

            if not request:
                logger.warning(f"CrossUtilizationRequest {request_id} not found - cannot get donor departments")
                return []

            # Access allocations from request relationship (single source of truth)
            allocations = request.allocations or []

            # Filter out superseded allocations (only consider current active allocations)
            # Use is_current flag to identify active allocations (not superseded)
            active_allocations = [
                alloc for alloc in allocations
                if alloc.is_current and alloc.donor_department_id
            ] if allocations else []

            # If no active allocations exist, fall back to current_selections (before Source HOD/SPG approval)
            if not active_allocations:
                logger.info(
                    f"No active allocations found in CrossUtilizationRequest {request_id} - "
                    f"falling back to current_selections for donor departments"
                )

                # Try to get donor departments from current_selections
                if request.current_selections and request.current_selections.get('selections'):
                    selections = request.current_selections.get('selections', [])
                    logger.info(
                        f"📋 Found {len(selections)} selections in current_selections for request {request_id}"
                    )
                    donor_dept_ids = set()

                    for selection in selections:
                        dept_id = selection.get('department_id')
                        if dept_id:
                            try:
                                donor_dept_ids.add(UUID(str(dept_id)))
                            except (ValueError, TypeError):
                                logger.warning(f"Invalid department_id in selection: {dept_id}")
                        else:
                            logger.warning(
                                f"Selection missing department_id: {selection.get('project_name', 'Unknown')}"
                            )

                    if donor_dept_ids:
                        # Query departments to get full details
                        dept_ids_list = list(donor_dept_ids)
                        stmt = select(Department).where(
                            Department.id.in_(dept_ids_list),
                            Department.deleted_at.is_(None)
                        )
                        result = await context.session.execute(stmt)
                        departments = list(result.scalars().all())

                        # Convert to list of dicts
                        donor_departments = []
                        for dept in departments:
                            donor_departments.append({
                                'id': str(dept.id),
                                'code': dept.code or 'DEPT',
                                'name': dept.name or 'Department'
                            })

                        logger.info(
                            f"✅ Using current_selections as source of truth: "
                            f"Found {len(donor_departments)} unique donor departments from {len(selections)} selections "
                            f"(no active allocations exist yet)"
                        )

                        return donor_departments
                    else:
                        logger.warning(
                            f"⚠️ current_selections has {len(selections)} selections but no valid department_id found. "
                            f"Selections: {[s.get('project_name', 'Unknown') for s in selections]}"
                        )
                else:
                    logger.warning(
                        f"⚠️ No current_selections found in CrossUtilizationRequest {request_id}. "
                        f"current_selections={request.current_selections}"
                    )

                logger.info(
                    f"No active allocations or selections found in CrossUtilizationRequest {request_id} - "
                    f"no donor departments available"
                )
                return []

            # Extract unique donor department IDs from active allocations
            donor_dept_ids = set()
            allocations_without_dept = []
            for allocation in active_allocations:
                if allocation.donor_department_id:
                    donor_dept_ids.add(allocation.donor_department_id)
                else:
                    allocations_without_dept.append(allocation.id)

            if allocations_without_dept:
                logger.error(
                    f"Found {len(allocations_without_dept)} active allocation(s) without donor_department_id: "
                    f"{allocations_without_dept}. This should not happen - allocations must have donor_department_id set."
                )

            if not donor_dept_ids:
                logger.warning(
                    f"Active allocations found but no donor_department_id set - cannot get departments. "
                    f"Allocation IDs: {[str(a.id) for a in active_allocations]}"
                )
                return []

            # Query departments to get full details
            dept_ids_list = list(donor_dept_ids)
            stmt = select(Department).where(
                Department.id.in_(dept_ids_list),
                Department.deleted_at.is_(None)
            )
            result = await context.session.execute(stmt)
            departments = list(result.scalars().all())

            # Convert to list of dicts with id, code, name
            donor_departments = []
            for dept in departments:
                donor_departments.append({
                    'id': str(dept.id),
                    'code': dept.code or 'DEPT',
                    'name': dept.name or 'Department'
                })

            logger.info(
                f"✅ Using CrossUtilizationRequest {request_id} as single source of truth: "
                f"Found {len(donor_departments)} unique donor departments from {len(active_allocations)} active allocations "
                f"(total allocations: {len(allocations)})"
            )

            return donor_departments

        except Exception as e:
            logger.error(f"Error getting donor departments: {e}", exc_info=True)
            return []

    async def _fetch_business_roles(
        self,
        session: AsyncSession,
        role_codes: List[str],
        account_id: UUID,
        playbook_id: Optional[UUID] = None
    ) -> Dict[str, Any]:
        """
        Fetch business role entities from database using repository pattern.

        Args:
            session: Database session
            role_codes: List of role codes to fetch
            account_id: Account ID to scope the search
            playbook_id: Optional playbook ID for playbook-specific roles

        Returns:
            Dict mapping role_code -> BusinessRole entity
        """
        from core_platform.repositories.core.business_role import BusinessRoleRepository

        repo = BusinessRoleRepository(session)
        return await repo.find_by_codes(
            role_codes=role_codes,
            account_id=account_id,
            playbook_id=playbook_id
        )
