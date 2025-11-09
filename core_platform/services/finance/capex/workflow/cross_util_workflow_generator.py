"""
Cross-Utilization Workflow Generator Service

Generates dynamic workflow steps for cross-utilization requests based on:
- Approval matrix configuration
- Selected donor projects/departments
- Cross-util amount (for senior approval tier)
- Initiator department (for HOD resolution)
"""

from typing import Dict, List, Optional, Any
from uuid import UUID
from decimal import Decimal
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.finance.capex import (
    ApprovalMatrixRepository,
    CrossUtilizationRequestRepository,
    CrossUtilizationAllocationRepository
)
from core_platform.repositories.core.business_role import BusinessRoleRepository
from core_platform.repositories.playbook.role_map import RoleMapRepository
from core_platform.repositories.core.user import UserRepository
from core_platform.entities.finance.capex.cross_utilization_request import CrossUtilizationRequest
from core_platform.entities.finance.capex.approval_matrix import ApprovalMatrix
from core_platform.exceptions import BusinessException, ResourceNotFoundException
from core_platform.utils.logging import get_logger
from core_platform.services.finance.capex.workflow.resolver_registry import ResolverRegistry

logger = get_logger(__name__)


class CrossUtilWorkflowGenerator:
    """
    Generates workflow steps for cross-utilization requests.

    Key responsibilities:
    1. Match approval matrix for cross-utilization
    2. Generate initiator HOD approval step
    3. Generate conditional SPG allocation step
    4. Generate dynamic donor HOD approval steps (after allocations known)
    5. Select senior approval tier based on amount
    6. Return workflow definition for Temporal
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.matrix_repo = ApprovalMatrixRepository(session)
        self.request_repo = CrossUtilizationRequestRepository(session)
        self.allocation_repo = CrossUtilizationAllocationRepository(session)
        self.business_role_repo = BusinessRoleRepository(session)
        self.role_map_repo = RoleMapRepository(session)
        self.user_repo = UserRepository(session)

    async def generate_workflow(
        self,
        request_id: UUID,
        account_id: UUID
    ) -> Dict[str, Any]:
        """
        Generate complete workflow definition for cross-util request.

        Args:
            request_id: CrossUtilizationRequest ID
            account_id: Account ID

        Returns:
            Workflow definition with steps and estimated approvers
        """
        logger.info(f"🔄 Generating cross-util workflow for request {request_id}")

        # 1. Get request
        request = await self.request_repo.get_by_id(request_id)
        if not request:
            raise ResourceNotFoundException(f"CrossUtilizationRequest {request_id} not found")

        # 2. Match approval matrix
        matrix = await self._match_approval_matrix(
            account_id=account_id,
            playbook_id=request.playbook_id,
            amount=request.requested_amount
        )

        if not matrix:
            raise BusinessException(
                "No approval matrix found for cross-utilization. "
                "Please configure cross-util approval matrix first."
            )

        logger.info(f"✅ Matched matrix: {matrix.name}")

        # 3. Generate workflow steps
        steps = await self._generate_steps(
            request=request,
            matrix=matrix,
            account_id=account_id
        )

        return {
            "workflow_type": "cross_utilization",
            "request_id": str(request_id),
            "matrix_id": str(matrix.id),
            "matrix_name": matrix.name,
            "total_steps": len(steps),
            "steps": steps
        }

    async def generate_preview_workflow(
        self,
        request_id: UUID,
        account_id: UUID
    ) -> Dict[str, Any]:
        """
        Generate preview workflow showing ALL possible steps.

        This shows the user what the workflow COULD look like, including:
        - Always steps: Always execute
        - Conditional steps: Execute if condition met (e.g., shortfall exists)
        - Dynamic steps: Steps generated later (donor HODs after allocation)

        This preview is shown BEFORE workflow starts, so user knows what to expect.

        Args:
            request_id: CrossUtilizationRequest ID
            account_id: Account ID

        Returns:
            Preview workflow with all possible steps marked
        """
        logger.info(f"🔍 Generating preview workflow for request {request_id}")

        # 1. Get request
        request = await self.request_repo.get_by_id(request_id)
        if not request:
            raise ResourceNotFoundException(f"CrossUtilizationRequest {request_id} not found")

        # 2. Match approval matrix
        matrix = await self._match_approval_matrix(
            account_id=account_id,
            playbook_id=request.playbook_id,
            amount=request.requested_amount
        )

        if not matrix:
            raise BusinessException(
                "No approval matrix found for cross-utilization. "
                "Please configure cross-util approval matrix first."
            )

        logger.info(f"✅ Matched matrix: {matrix.name} (showing ALL possible steps)")

        # 3. Generate preview steps (all steps, including conditional)
        preview_steps = []
        approval_levels = matrix.approval_levels or []

        for idx, level_config in enumerate(approval_levels, 1):
            step_type = level_config.get("step_type", "approval")
            step_name = level_config.get("name", "Approval Step")
            business_role_code = level_config.get("business_role_code", "")
            when_condition = level_config.get("when", "always")

            # Determine if step is conditional or dynamic
            is_conditional = when_condition != "always"
            is_dynamic = step_type in ["donor_hod"]

            # Get resolver info
            resolver_code = level_config.get("resolver", "")

            # Base preview step
            preview_step = {
                "step_number": level_config.get("level", idx),
                "step_type": step_type,
                "step_name": step_name,
                "business_role_code": business_role_code,
                "resolver": resolver_code,
                "description": level_config.get("description", ""),
                "sla_hours": level_config.get("sla_hours", 48),

                # Preview metadata
                "execution_type": self._get_execution_type(is_conditional, is_dynamic),
                "when_condition": when_condition,
                "is_conditional": is_conditional,
                "is_dynamic": is_dynamic,
                "condition_description": self._get_condition_description(when_condition),

                # For dynamic steps, indicate count is unknown
                "approver_count": "Multiple (determined after allocation)" if is_dynamic else "1",
                "note": level_config.get("note", "")
            }

            # Add specific info for different step types
            if step_type == "initiator_hod":
                preview_step["approver_type"] = "Requesting Department HOD"
                preview_step["department"] = "Requesting Department"

            elif step_type == "spg_allocation":
                preview_step["approver_type"] = "Strategic Planning Group (SPG)"
                preview_step["department"] = "Account Level"

            elif step_type == "donor_hod":
                preview_step["approver_type"] = "Donor Department HOD(s)"
                preview_step["department"] = "Donor Departments (determined after allocation)"
                preview_step["parallel_execution"] = True

            elif step_type == "senior_approval":
                preview_step["approver_type"] = f"Senior Leadership ({business_role_code})"
                preview_step["department"] = "Account Level"

            preview_steps.append(preview_step)

        logger.info(
            f"✅ Generated preview with {len(preview_steps)} possible steps:\n"
            + "\n".join([
                f"  [{s['step_number']}] {s['step_name']} ({s['execution_type']})"
                for s in preview_steps
            ])
        )

        return {
            "workflow_type": "cross_utilization",
            "request_id": str(request_id),
            "request_type": request.type,
            "requested_amount": float(request.requested_amount),
            "matrix_id": str(matrix.id),
            "matrix_name": matrix.name,
            "total_possible_steps": len(preview_steps),
            "has_conditional_steps": any(s["is_conditional"] for s in preview_steps),
            "has_dynamic_steps": any(s["is_dynamic"] for s in preview_steps),
            "steps": preview_steps
        }

    def _get_execution_type(self, is_conditional: bool, is_dynamic: bool) -> str:
        """Get human-readable execution type for preview."""
        if is_dynamic:
            return "Dynamic (generated after allocation)"
        elif is_conditional:
            return "Conditional (may be skipped)"
        else:
            return "Always"

    def _get_condition_description(self, condition: str) -> str:
        """Get human-readable description for condition."""
        condition_descriptions = {
            "always": "This step always executes",
            "shortfall_exists": "Executes only if HOD cannot fulfill full request",
            "no_shortfall": "Executes only if HOD fulfills full request",
            "external_request": "Executes only for external requests",
            "internal_request": "Executes only for internal requests",
        }

        # Check if it's a built-in condition
        if condition in condition_descriptions:
            return condition_descriptions[condition]

        # Check for expression patterns
        if "==" in condition:
            return f"Executes if {condition}"
        if "!=" in condition:
            return f"Executes if {condition}"
        if ">" in condition or "<" in condition:
            return f"Executes if {condition}"

        # Default
        return f"Executes based on: {condition}"

    async def _match_approval_matrix(
        self,
        account_id: UUID,
        playbook_id: UUID,
        amount: Decimal
    ) -> Optional[ApprovalMatrix]:
        """
        Find matching approval matrix for cross-utilization.

        Args:
            account_id: Account ID
            playbook_id: Playbook ID
            amount: Cross-util amount (requested_amount)

        Returns:
            Matched ApprovalMatrix or None
        """
        # Get all active matrices for this playbook
        matrices = await self.matrix_repo.find_by_playbook(
            playbook_id=playbook_id,
            account_id=account_id,
            active_only=True
        )

        # Filter for cross-util matrices and match amount
        matched = None
        highest_priority = -1

        for matrix in matrices:
            conditions = matrix.conditions or {}

            # Must be cross-util workflow type
            if conditions.get("workflow_type") != "cross_utilization":
                continue

            # Check amount range
            amount_min = Decimal(str(conditions.get("amount_min", 0)))
            amount_max_val = conditions.get("amount_max")
            amount_max = Decimal(str(amount_max_val)) if amount_max_val is not None else None

            # Check if amount matches
            if amount < amount_min:
                continue

            if amount_max is not None and amount > amount_max:
                continue

            # Use highest priority match
            if matrix.priority > highest_priority:
                matched = matrix
                highest_priority = matrix.priority

        return matched

    async def _generate_steps(
        self,
        request: CrossUtilizationRequest,
        matrix: ApprovalMatrix,
        account_id: UUID
    ) -> List[Dict[str, Any]]:
        """
        Generate workflow steps from approval matrix levels.

        Args:
            request: CrossUtilizationRequest entity
            matrix: Matched ApprovalMatrix
            account_id: Account ID

        Returns:
            List of workflow step definitions
        """
        steps = []
        approval_levels = matrix.approval_levels or []

        for level_config in approval_levels:
            step_type = level_config.get("step_type", "approval")

            if step_type == "initiator_hod":
                step = await self._generate_initiator_hod_step(
                    request=request,
                    level_config=level_config,
                    account_id=account_id
                )
                steps.append(step)

            elif step_type == "spg_allocation":
                step = self._generate_spg_step(
                    request=request,
                    level_config=level_config,
                    account_id=account_id
                )
                steps.append(step)

            elif step_type == "donor_hod":
                # Placeholder - will be generated dynamically after allocations finalized
                step = self._generate_donor_hod_placeholder(
                    request=request,
                    level_config=level_config
                )
                steps.append(step)

            elif step_type == "senior_approval":
                step = await self._generate_senior_approval_step(
                    request=request,
                    level_config=level_config,
                    account_id=account_id
                )
                steps.append(step)

        return steps

    async def _generate_initiator_hod_step(
        self,
        request: CrossUtilizationRequest,
        level_config: Dict[str, Any],
        account_id: UUID
    ) -> Dict[str, Any]:
        """
        Generate initiator HOD approval step.

        HOD is resolved using the resolver from ApprovalMatrix config.
        """
        business_role_code = level_config.get("business_role_code", "HOD")
        resolver_code = level_config.get("resolver", "requesting_department")

        # Resolve approver using resolver registry
        approver = None
        approver_email = None

        resolver = ResolverRegistry.get(resolver_code)
        if resolver and request.requesting_department_id:
            context = {
                "account_id": account_id,
                "business_role_code": business_role_code,
                "department_id": request.requesting_department_id
            }

            users = await resolver.resolve(self.session, context)
            if users and len(users) > 0:
                user = users[0]
                approver = user.name or user.email
                approver_email = user.email

        return {
            "step_number": level_config.get("level", 1),
            "step_type": "initiator_hod",
            "step_name": level_config.get("name", "Approval Step"),  # From matrix config
            "business_role_code": business_role_code,
            "resolver": resolver_code,
            "approver_name": approver or "TBD",
            "approver_email": approver_email,
            "status": "pending",
            "sla_hours": level_config.get("sla_hours", 48),
            "can_edit_allocations": level_config.get("can_edit_allocations", True),
            "description": level_config.get("description", "")  # From matrix config
        }

    def _generate_spg_step(
        self,
        request: CrossUtilizationRequest,
        level_config: Dict[str, Any],
        account_id: UUID
    ) -> Dict[str, Any]:
        """
        Generate SPG allocation step (conditional).

        This step only executes if HOD allocates less than requested amount.
        Condition is evaluated at runtime using ConditionEvaluator.
        """
        # Get condition from matrix config (defaults to "shortfall_exists")
        condition = level_config.get("when", "shortfall_exists")

        return {
            "step_number": level_config.get("level", 2),
            "step_type": "spg_allocation",
            "step_name": level_config.get("name", "Approval Step"),  # From matrix config
            "business_role_code": level_config.get("business_role_code", "SPG"),
            "resolver": level_config.get("resolver", "account"),  # SPG is account-level
            "status": "pending",
            "conditional": True,
            "when": condition,  # Evaluated by ConditionEvaluator at runtime
            "sla_hours": level_config.get("sla_hours", 336),  # 14 days
            "description": level_config.get("description", ""),  # From matrix config
            "note": level_config.get("note", "")  # From matrix config
        }

    def _generate_donor_hod_placeholder(
        self,
        request: CrossUtilizationRequest,
        level_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Generate placeholder for donor HOD approvals.

        Actual steps will be generated after allocations are finalized.
        Uses donor_departments resolver for parallel HOD resolution.
        """
        step_data = {
            "step_number": level_config.get("level", 3),
            "step_type": "donor_hod",
            "step_name": level_config.get("name", "Approval Step"),  # From matrix config
            "business_role_code": level_config.get("business_role_code", "HOD"),
            "resolver": level_config.get("resolver", "donor_departments"),
            "status": "pending",
            "parallel": True,
            "dynamic": True,
            "sla_hours": level_config.get("sla_hours", 72),
            "description": level_config.get("description", ""),  # From matrix config
            "note": level_config.get("note", "")  # From matrix config
        }

        # Add conditional execution if specified
        if "when" in level_config:
            step_data["conditional"] = True
            step_data["when"] = level_config["when"]

        return step_data

    async def _generate_senior_approval_step(
        self,
        request: CrossUtilizationRequest,
        level_config: Dict[str, Any],
        account_id: UUID
    ) -> Dict[str, Any]:
        """
        Generate senior leadership approval step.

        The role (VP/EVP/DY_CEO/CEO) is determined by the approval matrix
        and resolved using the account resolver.
        """
        business_role_code = level_config.get("business_role_code")
        resolver_code = level_config.get("resolver", "account")

        # Resolve senior approver using resolver registry
        approver = None
        approver_email = None

        resolver = ResolverRegistry.get(resolver_code)
        if resolver and business_role_code:
            context = {
                "account_id": account_id,
                "business_role_code": business_role_code
            }

            users = await resolver.resolve(self.session, context)
            if users and len(users) > 0:
                user = users[0]
                approver = user.name or user.email
                approver_email = user.email

        step_data = {
            "step_number": level_config.get("level", 4),
            "step_type": "senior_approval",
            "step_name": level_config.get("name", "Approval Step"),  # From matrix config
            "business_role_code": business_role_code,
            "resolver": resolver_code,
            "approver_name": approver or "TBD",
            "approver_email": approver_email,
            "status": "pending",
            "sla_hours": level_config.get("sla_hours", 48),
            "description": level_config.get("description", ""),  # From matrix config
            "approval_reason": f"Cross-util amount: ₹{request.requested_amount:,.2f} requires {business_role_code} approval"
        }

        # Add conditional execution if specified
        if "when" in level_config:
            step_data["conditional"] = True
            step_data["when"] = level_config["when"]

        return step_data

    async def generate_donor_hod_steps(
        self,
        request_id: UUID,
        account_id: UUID
    ) -> List[Dict[str, Any]]:
        """
        Generate donor HOD approval steps after allocations are finalized.

        This is called after:
        - Initiator HOD approves (with or without edits)
        - SPG allocates (if applicable)

        Args:
            request_id: CrossUtilizationRequest ID
            account_id: Account ID

        Returns:
            List of donor HOD approval steps (one per unique department)
        """
        logger.info(f"🔄 Generating donor HOD steps for request {request_id}")

        # 1. Get all allocations for this request
        allocations = await self.allocation_repo.find_by_request(request_id)

        if not allocations:
            logger.warning(f"No allocations found for request {request_id}")
            return []

        # 2. Group allocations by donor department
        dept_allocations: Dict[UUID, List] = {}
        for allocation in allocations:
            dept_id = allocation.donor_department_id
            if dept_id not in dept_allocations:
                dept_allocations[dept_id] = []
            dept_allocations[dept_id].append(allocation)

        logger.info(f"✅ Found {len(dept_allocations)} unique donor departments")

        # 3. Generate one step per unique department
        steps = []

        # Use resolver to get all donor HODs at once
        dept_ids = list(dept_allocations.keys())
        resolver = ResolverRegistry.get("donor_departments")

        # Resolve all donor HODs
        donor_hods = []
        if resolver:
            context = {
                "account_id": account_id,
                "business_role_code": "HOD",
                "department_ids": dept_ids
            }
            donor_hods = await resolver.resolve(self.session, context)

        # Create HOD lookup by department (if user has department_id in context)
        # For now, map by position - this works if resolver returns in same order as dept_ids
        hod_by_dept = {}
        for idx, dept_id in enumerate(dept_ids):
            if idx < len(donor_hods):
                hod_by_dept[dept_id] = donor_hods[idx]

        # Generate step for each department
        for dept_id, dept_allocs in dept_allocations.items():
            # Calculate total amount from this department
            total_amount = sum(alloc.allocated_amount for alloc in dept_allocs)

            # Get approver from resolved HODs
            approver = None
            approver_email = None

            hod_user = hod_by_dept.get(dept_id)
            if hod_user:
                approver = hod_user.name or hod_user.email
                approver_email = hod_user.email

            # Get project names for context
            project_names = [alloc.donor_name for alloc in dept_allocs]

            step = {
                "step_id": f"donor_hod_{dept_id}",
                "step_type": "donor_hod_approval",
                "step_name": f"Donor HOD Approval",
                "business_role_code": "HOD",
                "resolver": "donor_departments",
                "department_id": str(dept_id),
                "approver_name": approver or "TBD",
                "approver_email": approver_email,
                "status": "pending",
                "amount": float(total_amount),
                "projects": project_names,
                "allocation_ids": [str(alloc.id) for alloc in dept_allocs],
                "parallel_group": "donor_hods",  # All donor HODs execute in parallel
                "sla_hours": 72,
                "description": f"Approve releasing ₹{total_amount:,.2f} from {len(dept_allocs)} project(s)"
            }

            steps.append(step)

        logger.info(f"✅ Generated {len(steps)} donor HOD approval steps")
        return steps
