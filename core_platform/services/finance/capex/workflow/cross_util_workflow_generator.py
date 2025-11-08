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

        HOD is resolved based on requesting_department_id.
        """
        business_role_code = level_config.get("business_role_code", "HOD")

        # Resolve HOD for requesting department
        approver = None
        approver_email = None

        if request.requesting_department_id:
            # Find HOD business role
            hod_role = await self.business_role_repo.find_by_code(
                account_id=account_id,
                code=business_role_code,
                playbook_id=None  # Global role
            )

            if hod_role:
                # Find HOD for this department
                role_map = await self.role_map_repo.resolve_role(
                    account_id=account_id,
                    business_role_id=hod_role.id,
                    department_id=request.requesting_department_id
                )

                if role_map:
                    user = await self.user_repo.get_by_id(role_map.user_id)
                    if user:
                        approver = user.name or user.email
                        approver_email = user.email

        return {
            "step_number": level_config.get("level", 1),
            "step_type": "initiator_hod",
            "step_name": "Initiator HOD Approval",
            "business_role_code": business_role_code,
            "approver_name": approver or "TBD",
            "approver_email": approver_email,
            "status": "pending",
            "sla_hours": level_config.get("sla_hours", 48),
            "can_edit_allocations": level_config.get("can_edit_allocations", True),
            "description": level_config.get(
                "description",
                "Initiator's HOD reviews and can modify allocations"
            )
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
        """
        return {
            "step_number": level_config.get("level", 2),
            "step_type": "spg_allocation",
            "step_name": "SPG Budget Allocation",
            "business_role_code": level_config.get("business_role_code", "SPG"),
            "status": "pending",
            "conditional": True,
            "condition": level_config.get("condition", "total_allocated < requested_amount"),
            "sla_hours": level_config.get("sla_hours", 336),  # 14 days
            "description": level_config.get(
                "description",
                "SPG allocates remaining budget if HOD allocation is insufficient"
            ),
            "note": "This step only executes if shortfall exists after HOD approval"
        }

    def _generate_donor_hod_placeholder(
        self,
        request: CrossUtilizationRequest,
        level_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Generate placeholder for donor HOD approvals.

        Actual steps will be generated after allocations are finalized.
        """
        return {
            "step_number": level_config.get("level", 3),
            "step_type": "donor_hod",
            "step_name": "Donor HOD Approvals",
            "business_role_code": level_config.get("business_role_code", "HOD"),
            "status": "pending",
            "parallel": True,
            "dynamic": True,
            "sla_hours": level_config.get("sla_hours", 72),
            "description": level_config.get(
                "description",
                "Donor department HODs approve releasing their budgets"
            ),
            "note": "Exact approvers will be determined after HOD/SPG allocates"
        }

    async def _generate_senior_approval_step(
        self,
        request: CrossUtilizationRequest,
        level_config: Dict[str, Any],
        account_id: UUID
    ) -> Dict[str, Any]:
        """
        Generate senior leadership approval step.

        The role (VP/EVP/DY_CEO/CEO) is determined by the approval matrix
        based on cross-util amount.
        """
        business_role_code = level_config.get("business_role_code")

        # Resolve senior approver
        approver = None
        approver_email = None

        if business_role_code:
            # Find business role
            senior_role = await self.business_role_repo.find_by_code(
                account_id=account_id,
                code=business_role_code,
                playbook_id=None
            )

            if senior_role:
                # Find role map (account-level, no department)
                role_map = await self.role_map_repo.resolve_role(
                    account_id=account_id,
                    business_role_id=senior_role.id
                )

                if role_map:
                    user = await self.user_repo.get_by_id(role_map.user_id)
                    if user:
                        approver = user.name or user.email
                        approver_email = user.email

        return {
            "step_number": level_config.get("level", 4),
            "step_type": "senior_approval",
            "step_name": f"Senior Leadership Approval ({business_role_code})",
            "business_role_code": business_role_code,
            "approver_name": approver or "TBD",
            "approver_email": approver_email,
            "status": "pending",
            "sla_hours": level_config.get("sla_hours", 48),
            "description": level_config.get(
                "description",
                f"{business_role_code} approves cross-utilization"
            ),
            "approval_reason": f"Cross-util amount: ₹{request.requested_amount:,.2f} requires {business_role_code} approval"
        }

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

        for dept_id, dept_allocs in dept_allocations.items():
            # Calculate total amount from this department
            total_amount = sum(alloc.allocated_amount for alloc in dept_allocs)

            # Resolve HOD for this department
            hod_role = await self.business_role_repo.find_by_code(
                account_id=account_id,
                code="HOD",
                playbook_id=None
            )

            approver = None
            approver_email = None

            if hod_role:
                role_map = await self.role_map_repo.resolve_role(
                    account_id=account_id,
                    business_role_id=hod_role.id,
                    department_id=dept_id
                )

                if role_map:
                    user = await self.user_repo.get_by_id(role_map.user_id)
                    if user:
                        approver = user.name or user.email
                        approver_email = user.email

            # Get project names for context
            project_names = [alloc.donor_name for alloc in dept_allocs]

            step = {
                "step_id": f"donor_hod_{dept_id}",
                "step_type": "donor_hod_approval",
                "step_name": f"Donor HOD Approval",
                "business_role_code": "HOD",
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
