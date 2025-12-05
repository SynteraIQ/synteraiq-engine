"""
Approval Matrix Strategy

Expands ApprovalChainStep templates into N approval steps based on resolver.
Simple template cloning - no matrix loading, all info in the template.
"""

from typing import List, Dict, Any, Optional
from decimal import Decimal
from uuid import UUID
import logging

from core_platform.entities.workflow.steps import ApprovalStep, ApprovalChainStep
from core_platform.services.workflow.adapters import get_adapter_registry
from .base import ApprovalChainStrategy, StrategyContext

logger = logging.getLogger(__name__)


class ApprovalMatrixStrategy(ApprovalChainStrategy):
    """
    Approval chain strategy - clones ApprovalChainStep template based on resolver.

    SIMPLE TEMPLATE CLONING:
    1. Reads ApprovalChainStep template (has assignment with role UUID)
    2. Reads resolver ('donors', 'source', 'strategic', 'account')
    3. Clones template N times based on resolver

    NO matrix loading - all info is in the template.
    NO database calls - uses role UUID from template.

    Example:
        # ApprovalChainStep template:
        # - assignment: BusinessRoleAssignment(role_id=uuid, role_code="HOD")
        # - resolver: "donors"
        # - sla_hours: 72
        #
        # Strategy expands to:
        # [HR HOD Approval, IT HOD Approval, Finance HOD Approval]
        # (one clone per donor department)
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
        Expand ApprovalChainStep template into N approval steps based on resolver.

        The ApprovalChainStep is an approval step TEMPLATE with:
        - assignment: BusinessRoleAssignment with role UUID
        - resolver: 'donors', 'source', 'strategic', 'account'
        - sla_hours, allows_delegation, etc.

        We clone this template N times based on resolver.

        Args:
            context: Strategy context with ApprovalChainStep template

        Returns:
            List of approval steps (clones of the template)
        """
        # Validate context
        await self.validate_context(context)

        # Get template from approval_chain_step
        template = context.approval_chain_step
        if not template:
            raise ValueError("ApprovalChainStep template is required")

        # Read template properties
        template_assignment = template.assignment  # Has role UUID
        resolver = template.resolver
        base_level = template.level

        logger.info(
            f"📋 Expanding approval chain: resolver={resolver}, "
            f"role_id={template_assignment.role_id}, role_code={template_assignment.role_code}"
        )

        # Load entity for amount extraction
        adapter_registry = get_adapter_registry()
        adapter = adapter_registry.get_adapter(context.entity_type)
        entity = await adapter.load_entity(context.entity_id, context.session)
        attributes = adapter.extract_attributes(entity)
        amount = Decimal(str(attributes.get("amount", 0)))

        # Create steps by cloning template based on resolver
        if resolver == 'donors':
            # Get donor departments from current_selections
            donor_departments = await self._get_donor_departments(context)

            if not donor_departments:
                logger.warning("⚠️ No donor departments found - returning empty steps")
                return []

            # Clone template for each donor department
            steps = []
            for idx, dept in enumerate(donor_departments):
                dept_id = dept.get('id')
                dept_code = dept.get('code', 'DEPT')
                dept_name = dept.get('name', 'Department')

                # Clone the template
                step = ApprovalStep(
                    id=f"approval_{template_assignment.role_code.lower()}_{dept_code.lower()}_{dept_id}",
                    name=f"{dept_name} {template_assignment.role_name} Approval",
                    type="approval",
                    assignment=template_assignment,  # Clone template assignment
                    level=base_level + idx,  # Sequential levels
                    level_order=1,
                    sla_hours=template.sla_hours,
                    decision_type=template.decision_type,
                    allows_delegation=template.allows_delegation,
                    requires_comments=template.requires_comments,
                    metadata=self._build_step_metadata(
                        template=template,
                        resolver='donors',
                        amount=amount,
                        extra_metadata={
                            'department_id': str(dept_id),
                            'department_code': dept_code,
                            'department_name': dept_name
                        },
                        workflow_context=context.workflow_context
                    )
                )
                steps.append(step)

            logger.info(f"✅ Created {len(steps)} approval steps for 'donors' resolver")
            return steps

        elif resolver == 'source':
            # Single step for requesting department
            requesting_dept_id = context.workflow_context.get('requesting_department_id')
            if not requesting_dept_id:
                raise ValueError("requesting_department_id required for 'source' resolver")

            # Get department name for display
            from core_platform.repositories.core.department import DepartmentRepository
            dept_repo = DepartmentRepository(context.session)
            department = await dept_repo.get_by_id(UUID(requesting_dept_id) if isinstance(requesting_dept_id, str) else requesting_dept_id)
            dept_name = department.name if department else "Department"
            dept_code = department.code if department else "DEPT"

            # Clone the template
            step = ApprovalStep(
                id=f"approval_{template_assignment.role_code.lower()}_requesting",
                name=template.metadata.get('description') or f"Source {template_assignment.role_name} Approval",
                type="approval",
                assignment=template_assignment,  # Clone template assignment
                level=base_level,
                level_order=1,
                sla_hours=template.sla_hours,
                decision_type=template.decision_type,
                allows_delegation=template.allows_delegation,
                requires_comments=template.requires_comments,
                metadata=self._build_step_metadata(
                    template=template,
                    resolver='source',
                    amount=amount,
                    extra_metadata={
                        'department_id': str(requesting_dept_id),
                        'department_code': dept_code,
                        'department_name': dept_name
                    },
                    workflow_context=context.workflow_context
                )
            )

            logger.info(f"✅ Created approval step for 'source' resolver ({dept_name})")
            return [step]

        elif resolver in ('strategic', 'account'):
            # Single step for account-level role
            # Clone the template
            step = ApprovalStep(
                id=f"approval_{template_assignment.role_code.lower()}",
                name=template.metadata.get('description') or f"{template_assignment.role_name} Approval",
                type="approval",
                assignment=template_assignment,  # Clone template assignment
                level=base_level,
                level_order=1,
                sla_hours=template.sla_hours,
                decision_type=template.decision_type,
                allows_delegation=template.allows_delegation,
                requires_comments=template.requires_comments,
                metadata=self._build_step_metadata(
                    template=template,
                    resolver=resolver,  # 'strategic' or 'account'
                    amount=amount,
                    workflow_context=context.workflow_context
                )
            )

            logger.info(f"✅ Created approval step for '{resolver}' resolver")
            return [step]

        else:
            raise ValueError(f"Unknown resolver type: {resolver}")

    def _build_step_metadata(
        self,
        template: ApprovalChainStep,
        resolver: str,
        amount: Decimal,
        extra_metadata: Optional[Dict[str, Any]] = None,
        workflow_context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Build metadata for expanded ApprovalStep, inheriting conditional logic and cross-util fields from template.

        Args:
            template: ApprovalChainStep template
            resolver: Resolver type
            amount: Entity amount
            extra_metadata: Resolver-specific metadata (department_id, etc.)
            workflow_context: Workflow context for dynamic values (shortfall, etc.)

        Returns:
            Complete metadata dict with conditional and cross-util fields
        """
        # Inherit cross-util and conditional metadata from template
        template_metadata = template.metadata or {}

        # Determine if step allows allocation editing based on resolver and cross-util type
        # - SPG (strategic): Can ALWAYS edit allocations (regardless of workflow type)
        # - Source HOD: Can edit allocations ONLY for INTERNAL cross-util (initiator already selected projects)
        # - Donor HODs: Can NEVER edit allocations (they just approve/reject)
        can_edit = False
        is_cross_util_step = template_metadata.get('is_cross_util_step', False)

        if resolver == 'strategic':
            # SPG can always edit allocations (regardless of cross-util or regular workflow)
            can_edit = True
        elif is_cross_util_step and resolver == 'source':
            # Source HOD can only edit allocations for INTERNAL cross-util
            # For EXTERNAL, they just approve the request (no allocations exist yet)
            request_type = template_metadata.get('cross_util_type') or template_metadata.get('request_type')
            can_edit = (request_type == 'internal')

        metadata = {
            'resolver': resolver,
            'amount': float(amount),
            # Inherit conditional logic from template (configuration-driven)
            'conditional': template_metadata.get('conditional', False),
            'when': template_metadata.get('when'),
            # Inherit cross-util metadata from template (for UI Approve & Allocate dialog)
            'is_cross_util_step': template_metadata.get('is_cross_util_step', False),
            'cross_util_request_id': template_metadata.get('cross_util_request_id'),
            'cross_util_type': template_metadata.get('cross_util_type'),
            'fiscal_year': template_metadata.get('fiscal_year'),
            'currency_unit': template_metadata.get('amount_display_unit'),
            # Conditional allocation editing based on resolver and cross_util_type
            'can_edit_allocations': can_edit,
        }

        if extra_metadata:
            metadata.update(extra_metadata)

        return metadata

    async def _get_donor_departments(self, context: StrategyContext) -> List[Dict[str, Any]]:
        """
        Get donor departments from CrossUtilizationRequest.current_selections.

        Uses CrossUtilizationRequest.current_selections as the single source of truth.
        This ensures we get the current state that was updated by previous steps
        (Source HOD, SPG) via save_cross_util_allocations.

        Args:
            context: Strategy context

        Returns:
            List of donor department dicts with 'id', 'code', 'name' keys
        """
        # Get cross_util_request_id from step metadata (primary source)
        cross_util_request_id = None
        if context.approval_chain_step and context.approval_chain_step.metadata:
            cross_util_request_id = context.approval_chain_step.metadata.get('cross_util_request_id')
            if cross_util_request_id:
                logger.info(f"📋 Found cross_util_request_id in step metadata: {cross_util_request_id}")

        # Fallback to workflow context (for backward compatibility)
        if not cross_util_request_id:
            cross_util_request_id = context.workflow_context.get('cross_util_request_id')
            if cross_util_request_id:
                logger.info(f"📋 Found cross_util_request_id in workflow context: {cross_util_request_id}")

        if not cross_util_request_id:
            logger.warning("No cross_util_request_id in step metadata or workflow context - cannot get donor departments")
            return []

        try:
            from uuid import UUID
            from sqlalchemy import select
            from core_platform.repositories.finance.capex.budget import (
                CrossUtilizationRequestRepository
            )
            from core_platform.entities.core.department import Department

            request_id = UUID(str(cross_util_request_id))

            # Load CrossUtilizationRequest
            request_repo = CrossUtilizationRequestRepository(context.session)
            request = await request_repo.get_by_id(request_id)

            if not request:
                logger.warning(f"CrossUtilizationRequest {request_id} not found - cannot get donor departments")
                return []

            # Read from current_selections (single source of truth)
            if not request.current_selections or not request.current_selections.get('selections'):
                logger.warning(
                    f"No current_selections found in CrossUtilizationRequest {request_id} - "
                    f"cannot get donor departments"
                )
                return []

            selections = request.current_selections.get('selections', [])
            logger.info(
                f"📋 Reading from current_selections: "
                f"Found {len(selections)} selections for request {request_id}"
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

            if not donor_dept_ids:
                logger.warning(
                    f"⚠️ current_selections has {len(selections)} selections but no valid department_id found. "
                    f"Selections: {[s.get('project_name', 'Unknown') for s in selections]}"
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

            # Convert to list of dicts
            donor_departments = []
            for dept in departments:
                donor_departments.append({
                    'id': str(dept.id),
                    'code': dept.code or 'DEPT',
                    'name': dept.name or 'Department'
                })

            logger.info(
                f"✅ Found {len(donor_departments)} unique donor departments from {len(selections)} selections"
            )

            return donor_departments

        except Exception as e:
            logger.error(f"Error getting donor departments: {e}", exc_info=True)
            return []
