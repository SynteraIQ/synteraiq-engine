# Cross-Util Implementation Plan (Using Approval Matrix)

**Date**: 2025-11-07
**Approach**: Use Approval Matrix for configuration (NO hardcoding)
**Timeline**: 2 days

---

## Core Principle

**Everything configurable via Approval Matrix** - no hardcoded role codes like "HOD", "SPG", etc.

---

## Phase 1: Extend Approval Matrix Schema (2 hours)

### 1.1 Add cross_util_approval_levels to ApprovalMatrix

**File**: `core_platform/entities/finance/capex/approval_matrix.py`

```python
class ApprovalMatrix(BaseEntity, StandardEntityMixin):
    """Already exists - just document the JSON structure"""

    # Existing field - just use it differently:
    approval_levels: Mapped[Optional[List[Dict]]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Approval levels with cross-util support"
    )
```

**JSON Structure**:
```json
{
  "name": "CapEx Approval Matrix",
  "priority": 1,
  "conditions": {
    "amount_min": 0,
    "amount_max": null,
    "is_budgeted": true
  },

  "approval_levels": [
    {
      "level": 1,
      "business_role_code": "GM",
      "applies_to": "proposal_only",
      "sla_hours": 24
    },
    {
      "level": 2,
      "business_role_code": "VP",
      "applies_to": "both",
      "sla_hours": 48
    }
  ],

  "cross_util_approval_levels": [
    {
      "level": 1,
      "business_role_code": "HOD",
      "step_type": "initiator_hod",
      "resolution_context": "initiator_department",
      "sla_hours": 48,
      "can_edit_allocations": true
    },
    {
      "level": 2,
      "business_role_code": "SPG",
      "step_type": "spg_allocation",
      "conditional": true,
      "condition": "shortfall_exists",
      "sla_hours": 168
    },
    {
      "level": 3,
      "business_role_code": "HOD",
      "step_type": "donor_hod",
      "resolution_context": "donor_departments",
      "parallel_execution": true,
      "dynamic_generation": true,
      "sla_hours": 72
    },
    {
      "level": 4,
      "business_role_code": "VP",
      "step_type": "senior_approval",
      "cross_util_min_amount": 500000,
      "cross_util_max_amount": 1000000,
      "sla_hours": 48
    },
    {
      "level": 5,
      "business_role_code": "EVP",
      "step_type": "senior_approval",
      "cross_util_min_amount": 1000001,
      "cross_util_max_amount": 1500000,
      "sla_hours": 48
    },
    {
      "level": 6,
      "business_role_code": "DY_CEO",
      "step_type": "senior_approval",
      "cross_util_min_amount": 1500001,
      "cross_util_max_amount": 2000000,
      "sla_hours": 48
    },
    {
      "level": 7,
      "business_role_code": "CEO",
      "step_type": "senior_approval",
      "cross_util_min_amount": 2000001,
      "cross_util_max_amount": null,
      "sla_hours": 48
    }
  ]
}
```

### 1.2 Migration

```bash
# No migration needed - JSONB is flexible!
# Just update existing matrix records via SQL or API
```

---

## Phase 2: Fix P0 Bugs (4 hours)

### 2.1 Add Missing Fields to CrossUtilizationRequest

**File**: `core_platform/entities/finance/capex/cross_utilization_request.py`

```python
class CrossUtilizationRequest(BaseEntity, StandardEntityMixin):
    # Add these fields:

    requesting_department_id: Mapped[UUID] = mapped_column(
        ForeignKey("departments.id"),
        nullable=False,
        comment="Initiator's department (for HOD resolution)"
    )

    fiscal_year: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Fiscal year for budget transfer"
    )
```

### 2.2 Add donor_department_id to CrossUtilizationAllocation

**File**: `core_platform/entities/finance/capex/cross_utilization_allocation.py`

```python
class CrossUtilizationAllocation(BaseEntity, StandardEntityMixin):
    # Field already exists, just verify it's populated

    donor_department_id: Mapped[UUID] = mapped_column(
        ForeignKey("departments.id"),
        nullable=False,
        comment="Donor project's department (for HOD resolution)"
    )
```

### 2.3 Fix allocate_from_projects Service

**File**: `core_platform/services/finance/capex/budget/cross_utilization_service.py`

```python
async def allocate_from_projects(self, ...):
    # ...existing code...

    # FIX: Populate donor_department_id
    for source in allocations:
        aop_project = await self._get_aop_project(source.donor_project_id)

        allocation = CrossUtilizationAllocation(
            cross_util_request_id=request.id,
            donor_budget_id=aop_budget.id,
            donor_project_id=aop_budget.project_id,
            donor_department_id=aop_project.department_id,  # ← FIX
            allocated_amount=source.allocated_amount,
            status=AllocationStatus.PENDING_DONOR_HOD_APPROVAL,
            version=1
        )
```

### 2.4 Database Migration

```bash
alembic revision --autogenerate -m "add_cross_util_missing_fields"
alembic upgrade head
```

---

## Phase 3: Cross-Util Workflow Generator (6 hours)

### 3.1 Create WorkflowGenerator Service

**File**: `core_platform/services/finance/capex/workflow/cross_util_workflow_generator.py`

```python
"""
Cross-Util Workflow Generator

Generates dynamic approval workflow from Approval Matrix.
NO hardcoded role codes - everything from matrix configuration.
"""

from typing import List, Dict, Any, Optional
from uuid import UUID
from decimal import Decimal
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.finance.capex import (
    CrossUtilizationRequest,
    CrossUtilizationAllocation,
    ApprovalMatrix
)
from core_platform.repositories.finance.capex import (
    ApprovalMatrixRepository,
    AOPProjectRepository
)
from core_platform.services.playbook.role_resolver_service import RoleResolverService


class CrossUtilWorkflowGenerator:
    """Generate cross-util approval workflow from matrix"""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.matrix_repo = ApprovalMatrixRepository(session)
        self.project_repo = AOPProjectRepository(session)
        self.role_resolver = RoleResolverService(session)

    async def generate_workflow(
        self,
        request: CrossUtilizationRequest,
        allocations: List[CrossUtilizationAllocation]
    ) -> Dict[str, Any]:
        """
        Generate complete workflow from approval matrix.

        Returns workflow definition with all steps.
        """

        # 1. Get cross-util approval matrix
        matrix = await self._get_cross_util_matrix(request)

        if not matrix or not matrix.approval_levels:
            raise Exception(
                "No cross-util approval matrix configured. "
                "Please configure cross_util_approval_levels in approval matrix."
            )

        cross_util_levels = self._extract_cross_util_levels(matrix)

        if not cross_util_levels:
            raise Exception(
                "Approval matrix has no cross_util_approval_levels. "
                "Please add cross-util approval configuration."
            )

        # 2. Generate steps from matrix
        steps = []

        for level_config in cross_util_levels:
            step_type = level_config.get("step_type")

            if step_type == "initiator_hod":
                step = await self._generate_initiator_hod_step(request, level_config)
                steps.append(step)

            elif step_type == "spg_allocation":
                step = self._generate_spg_step(request, level_config)
                steps.append(step)

            elif step_type == "donor_hod":
                donor_steps = await self._generate_donor_hod_steps(
                    request, allocations, level_config
                )
                steps.extend(donor_steps)

            elif step_type == "senior_approval":
                if self._should_include_senior_approval(
                    request.requested_amount, level_config
                ):
                    step = self._generate_senior_approval_step(request, level_config)
                    steps.append(step)

        # 3. Build workflow definition
        return {
            "workflow_type": "cross_util_approval",
            "request_id": str(request.id),
            "total_steps": len(steps),
            "steps": steps,
            "matrix_id": str(matrix.id),
            "matrix_name": matrix.name
        }

    async def _get_cross_util_matrix(
        self,
        request: CrossUtilizationRequest
    ) -> Optional[ApprovalMatrix]:
        """Find approval matrix with cross-util configuration"""

        # Find matrix for this playbook/workspace
        matrix = await self.matrix_repo.find_matching_matrix(
            account_id=request.account_id,
            proposal_conditions={},  # Cross-util uses separate config
            workspace_id=request.workspace_id,
            playbook_id=request.playbook_id
        )

        return matrix

    def _extract_cross_util_levels(
        self,
        matrix: ApprovalMatrix
    ) -> List[Dict[str, Any]]:
        """Extract cross_util_approval_levels from matrix JSON"""

        # Check if matrix has cross_util_approval_levels key
        if isinstance(matrix.approval_levels, dict):
            return matrix.approval_levels.get("cross_util_approval_levels", [])

        # Legacy: filter approval_levels for cross_util_only
        if isinstance(matrix.approval_levels, list):
            return [
                level for level in matrix.approval_levels
                if level.get("applies_to") in ["cross_util_only", "both"]
            ]

        return []

    async def _generate_initiator_hod_step(
        self,
        request: CrossUtilizationRequest,
        level_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Generate step for initiator HOD approval"""

        role_code = level_config["business_role_code"]

        # Resolve initiator HOD
        hod = await self.role_resolver.resolve_role(
            account_id=request.account_id,
            role_code=role_code,
            department_id=request.requesting_department_id,
            playbook_id=request.playbook_id
        )

        return {
            "id": "cross_util_initiator_hod",
            "name": f"Initiator HOD Approval",
            "type": "approval",
            "level": level_config["level"],
            "business_role_code": role_code,
            "approver_user_id": str(hod.id) if hod else None,
            "approver_name": hod.full_name if hod else None,
            "approver_email": hod.email if hod else None,
            "sla_hours": level_config.get("sla_hours", 48),
            "can_edit_allocations": level_config.get("can_edit_allocations", True),
            "resolution_context": {
                "department_id": str(request.requesting_department_id)
            }
        }

    def _generate_spg_step(
        self,
        request: CrossUtilizationRequest,
        level_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Generate SPG allocation step"""

        role_code = level_config["business_role_code"]

        return {
            "id": "cross_util_spg",
            "name": "SPG Budget Allocation",
            "type": "approval",
            "level": level_config["level"],
            "business_role_code": role_code,
            "sla_hours": level_config.get("sla_hours", 168),
            "conditional": level_config.get("conditional", True),
            "condition": level_config.get("condition", "shortfall_exists"),
            "description": "SPG allocates additional budget if HOD allocation is insufficient"
        }

    async def _generate_donor_hod_steps(
        self,
        request: CrossUtilizationRequest,
        allocations: List[CrossUtilizationAllocation],
        level_config: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Generate dynamic donor HOD approval steps"""

        role_code = level_config["business_role_code"]

        # Group allocations by department
        dept_groups = {}
        for allocation in allocations:
            dept_id = allocation.donor_department_id

            if dept_id not in dept_groups:
                dept_groups[dept_id] = []

            dept_groups[dept_id].append(allocation)

        # Generate one step per unique donor department
        donor_steps = []

        for dept_id, dept_allocations in dept_groups.items():
            # Resolve HOD for this department
            hod = await self.role_resolver.resolve_role(
                account_id=request.account_id,
                role_code=role_code,
                department_id=dept_id,
                playbook_id=request.playbook_id
            )

            # Calculate total amount for this HOD
            total_amount = sum(a.allocated_amount for a in dept_allocations)

            donor_steps.append({
                "id": f"donor_hod_{dept_id}",
                "name": f"Donor HOD Approval: {hod.full_name if hod else 'Unknown'}",
                "type": "approval",
                "level": level_config["level"],
                "business_role_code": role_code,
                "approver_user_id": str(hod.id) if hod else None,
                "approver_name": hod.full_name if hod else None,
                "approver_email": hod.email if hod else None,
                "department_id": str(dept_id),
                "allocation_ids": [str(a.id) for a in dept_allocations],
                "total_amount": float(total_amount),
                "sla_hours": level_config.get("sla_hours", 72),
                "parallel_group": "donor_hods",  # All execute in parallel
                "resolution_context": {
                    "department_id": str(dept_id)
                }
            })

        return donor_steps

    def _should_include_senior_approval(
        self,
        cross_util_amount: Decimal,
        level_config: Dict[str, Any]
    ) -> bool:
        """Check if senior approval is needed based on amount"""

        min_amount = level_config.get("cross_util_min_amount")
        max_amount = level_config.get("cross_util_max_amount")

        if min_amount is not None and cross_util_amount < Decimal(str(min_amount)):
            return False

        if max_amount is not None and cross_util_amount > Decimal(str(max_amount)):
            return False

        return True

    def _generate_senior_approval_step(
        self,
        request: CrossUtilizationRequest,
        level_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Generate senior leadership approval step"""

        role_code = level_config["business_role_code"]

        return {
            "id": f"cross_util_senior_{role_code.lower()}",
            "name": f"{role_code} Approval (Cross-Util)",
            "type": "approval",
            "level": level_config["level"],
            "business_role_code": role_code,
            "sla_hours": level_config.get("sla_hours", 48),
            "cross_util_min_amount": level_config.get("cross_util_min_amount"),
            "cross_util_max_amount": level_config.get("cross_util_max_amount"),
            "description": f"{role_code} approval for cross-utilization amount"
        }
```

### 3.2 Integrate with Existing Service

**File**: `core_platform/services/finance/capex/budget/cross_utilization_service.py`

```python
async def allocate_from_projects(self, ...):
    # ... existing code to create allocations ...

    # Generate workflow preview
    from core_platform.services.finance.capex.workflow.cross_util_workflow_generator import (
        CrossUtilWorkflowGenerator
    )

    workflow_generator = CrossUtilWorkflowGenerator(self.db)
    workflow_preview = await workflow_generator.generate_workflow(
        request=request,
        allocations=allocations
    )

    return {
        "request_id": str(request.id),
        "allocations": allocation_results,
        "workflow_preview": workflow_preview  # ← Return preview!
    }
```

---

## Phase 4: Preview Generation (4 hours)

### 4.1 Create Preview Service

**File**: `core_platform/services/finance/capex/workflow/cross_util_preview_service.py`

```python
"""Generate user-friendly workflow preview"""

class CrossUtilPreviewService:

    async def generate_preview(
        self,
        request: CrossUtilizationRequest
    ) -> Dict[str, Any]:
        """Generate preview at any stage"""

        # Get workflow definition
        workflow = await self.workflow_generator.generate_workflow(request, allocations)

        # Transform to user-friendly format
        return {
            "total_steps": workflow["total_steps"],
            "current_step": self._get_current_step(request),
            "estimated_duration_days": self._estimate_duration(workflow),
            "steps": [
                self._format_step_for_preview(step, request)
                for step in workflow["steps"]
            ]
        }
```

---

## Phase 5: Admin UI for Matrix Configuration (4 hours)

### 5.1 API Endpoint to Update Matrix

**File**: `api_gateway/routers/finance/capex/approval_matrix.py`

```python
@router.put("/{matrix_id}/cross-util-levels")
async def update_cross_util_levels(
    matrix_id: UUID,
    levels: List[Dict[str, Any]],
    db: AsyncSession = Depends(get_db)
):
    """Update cross-util approval levels in matrix"""

    matrix = await matrix_repo.get(matrix_id)

    # Update cross_util_approval_levels in JSON
    if isinstance(matrix.approval_levels, dict):
        matrix.approval_levels["cross_util_approval_levels"] = levels
    else:
        matrix.approval_levels = {
            "standard_levels": matrix.approval_levels or [],
            "cross_util_approval_levels": levels
        }

    await db.commit()

    return {"success": True, "matrix_id": str(matrix_id)}
```

---

## Testing Strategy

### Test 1: Matrix Configuration
```python
# Configure matrix via API
POST /approval-matrices/{id}/cross-util-levels
{
  "cross_util_approval_levels": [
    {"level": 1, "business_role_code": "HOD", "step_type": "initiator_hod"},
    {"level": 2, "business_role_code": "SPG", "step_type": "spg_allocation"},
    {"level": 3, "business_role_code": "HOD", "step_type": "donor_hod"},
    {"level": 4, "business_role_code": "CEO", "step_type": "senior_approval"}
  ]
}
```

### Test 2: Workflow Generation
```python
# Create request → Allocate → Check preview
POST /cross-utilization
POST /{request_id}/allocate-from-projects

# Verify preview shows:
# - Initiator HOD (from matrix level 1)
# - SPG (from matrix level 2)
# - Donor HODs (dynamically generated from level 3)
# - CEO (from matrix level 4)
```

### Test 3: Change Matrix
```python
# Change CEO to CFO in matrix
PUT /approval-matrices/{id}/cross-util-levels
{
  "cross_util_approval_levels": [
    ...
    {"level": 4, "business_role_code": "CFO", "step_type": "senior_approval"}
  ]
}

# Create new request → Verify CFO shows up instead of CEO
```

---

## Implementation Timeline

**Day 1**:
- Morning (4h): Phase 2 - Fix P0 bugs + migration
- Afternoon (4h): Phase 3 - Workflow generator (60%)

**Day 2**:
- Morning (2h): Phase 3 - Complete workflow generator
- Afternoon (6h): Phase 4 - Preview + Phase 5 - Admin API

---

## Summary

✅ **NO hardcoded roles** - Everything from Approval Matrix
✅ **Customer configurable** - Change roles via UI/API
✅ **Dynamic workflow** - Adapts to allocation count
✅ **Preview at initiation** - Shows expected approval chain
✅ **Reuses existing infrastructure** - Role resolver, approval matrix

**Ready to start implementation?**
