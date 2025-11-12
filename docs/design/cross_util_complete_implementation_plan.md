# Cross-Utilization Complete Implementation Plan

**Date**: 2025-11-07
**Timeline**: 3-4 days
**Approach**: Step-by-step, one feature at a time

---

## Overview

Implement cross-utilization workflow with:
- ✅ Dynamic workflow generation from Approval Matrix
- ✅ Department-based HOD resolution via RoleMap
- ✅ Preview generation at every stage
- ✅ NO hardcoded role codes

---

## Phase 1: Setup - HOD Assignment (Day 1 Morning - 4 hours)

### Goal
Enable admins to assign HOD for each department via UI

### 1.1 Backend API - Create Endpoint

**File**: `api_gateway/routers/core/departments.py`

```python
@router.post("/{department_id}/assign-hod")
async def assign_department_hod(
    department_id: UUID,
    request: AssignHODRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Assign HOD to a department.

    Creates RoleMap entry: business_role=HOD, user=selected_user, department=this_dept
    """
    from core_platform.repositories.core import DepartmentRepository
    from core_platform.repositories.core.business_role import BusinessRoleRepository
    from core_platform.repositories.playbook.role_map import RoleMapRepository
    from core_platform.entities.playbook.role_map import RoleMap

    # 1. Verify department exists
    dept_repo = DepartmentRepository(db)
    department = await dept_repo.get_by_id(department_id)

    if not department:
        raise HTTPException(status_code=404, detail="Department not found")

    # 2. Find HOD business role
    business_role_repo = BusinessRoleRepository(db)
    hod_role = await business_role_repo.find_by_code(
        account_id=current_user.account_id,
        code="HOD"  # This is the only place we reference "HOD"
    )

    if not hod_role:
        raise HTTPException(
            status_code=404,
            detail="HOD business role not found. Please create it in Business Roles settings."
        )

    # 3. Check if HOD already assigned
    role_map_repo = RoleMapRepository(db)
    existing = await role_map_repo.find_one(
        business_role_id=hod_role.id,
        department_id=department_id,
        is_primary=True
    )

    if existing:
        # Update existing assignment
        existing.user_id = request.user_id
        existing.updated_by = current_user.id
        existing.updated_at = datetime.utcnow()
    else:
        # Create new assignment
        role_map = RoleMap(
            id=uuid4(),
            business_role_id=hod_role.id,
            user_id=request.user_id,
            department_id=department_id,
            account_id=current_user.account_id,
            workspace_id=None,  # Department-level, not workspace-specific
            playbook_id=None,   # Applies to all playbooks
            is_primary=True,
            created_by=current_user.id,
            updated_by=current_user.id
        )
        db.add(role_map)

    await db.commit()

    return {
        "success": True,
        "department_id": str(department_id),
        "hod_user_id": str(request.user_id)
    }


@router.get("/{department_id}/hod")
async def get_department_hod(
    department_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get current HOD for a department"""
    from core_platform.services.playbook.role_resolver_service import RoleResolverService

    resolver = RoleResolverService(db)

    hod = await resolver.resolve_role(
        account_id=current_user.account_id,
        role_code="HOD",
        department_id=department_id
    )

    if not hod:
        return {"hod": None}

    return {
        "hod": {
            "user_id": str(hod.id),
            "full_name": hod.full_name,
            "email": hod.email
        }
    }


@router.delete("/{department_id}/hod")
async def remove_department_hod(
    department_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Remove HOD assignment from department"""
    from core_platform.repositories.core.business_role import BusinessRoleRepository
    from core_platform.repositories.playbook.role_map import RoleMapRepository

    # Find HOD role
    business_role_repo = BusinessRoleRepository(db)
    hod_role = await business_role_repo.find_by_code(
        account_id=current_user.account_id,
        code="HOD"
    )

    if not hod_role:
        raise HTTPException(status_code=404, detail="HOD role not found")

    # Find and delete role map
    role_map_repo = RoleMapRepository(db)
    existing = await role_map_repo.find_one(
        business_role_id=hod_role.id,
        department_id=department_id,
        is_primary=True
    )

    if existing:
        await db.delete(existing)
        await db.commit()

    return {"success": True}
```

**Request Schema**:
```python
class AssignHODRequest(BaseModel):
    user_id: UUID
```

### 1.2 Frontend API Hook

**File**: `synteraiq-ui/apps/admin/src/features/shared/departments/api/use-assign-hod.ts`

```typescript
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { apiClient } from '@/src/shared/api/client';

interface AssignHODParams {
  departmentId: string;
  userId: string;
}

export const useAssignDepartmentHOD = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({ departmentId, userId }: AssignHODParams) => {
      const response = await apiClient.post(
        `/departments/${departmentId}/assign-hod`,
        { user_id: userId }
      );
      return response.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['departments'] });
    },
  });
};

export const useFetchDepartmentHOD = (departmentId: string, enabled = true) => {
  return useQuery({
    queryKey: ['department-hod', departmentId],
    queryFn: async () => {
      const response = await apiClient.get(`/departments/${departmentId}/hod`);
      return response.data;
    },
    enabled,
  });
};

export const useRemoveDepartmentHOD = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (departmentId: string) => {
      const response = await apiClient.delete(`/departments/${departmentId}/hod`);
      return response.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['departments'] });
    },
  });
};
```

### 1.3 Frontend UI Component

**File**: `synteraiq-ui/apps/admin/app/[slug]/(governance)/departments/views/AssignHODDialog.tsx`

```typescript
'use client';

import { useState } from 'react';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
  Button,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@synteraiq/design-system';
import { UserCog, Building2 } from 'lucide-react';
import { Department } from '@synteraiq/compliance-iq';
import { useFetchUsers } from '@/src/features/shared/users/api/use-fetch-users';
import { useAssignDepartmentHOD, useFetchDepartmentHOD } from '@/src/features/shared/departments/api/use-assign-hod';
import { toast } from 'sonner';

interface AssignHODDialogProps {
  department: Department | null;
  isOpen: boolean;
  onClose: () => void;
}

export const AssignHODDialog = ({ department, isOpen, onClose }: AssignHODDialogProps) => {
  const [selectedUserId, setSelectedUserId] = useState<string>('');

  // Fetch all users
  const { data: usersResponse } = useFetchUsers({ page_size: 100 });
  const users = usersResponse?.items || [];

  // Fetch current HOD
  const { data: hodData } = useFetchDepartmentHOD(
    department?.id || '',
    !!department && isOpen
  );

  // Mutation
  const assignMutation = useAssignDepartmentHOD();

  const handleAssign = async () => {
    if (!selectedUserId || !department) return;

    try {
      await assignMutation.mutateAsync({
        departmentId: department.id,
        userId: selectedUserId,
      });
      toast.success('HOD assigned successfully');
      onClose();
    } catch (error) {
      toast.error('Failed to assign HOD');
    }
  };

  const handleClose = () => {
    setSelectedUserId('');
    onClose();
  };

  if (!department) return null;

  const currentHOD = hodData?.hod;

  return (
    <Dialog open={isOpen} onOpenChange={handleClose}>
      <DialogContent className="sm:max-w-[420px]">
        <DialogHeader className="pb-3 border-b">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-md bg-blue-100 dark:bg-blue-950">
              <UserCog className="h-4 w-4 text-blue-600 dark:text-blue-400" />
            </div>
            <div className="flex-1">
              <DialogTitle className="text-sm font-semibold">Assign HOD</DialogTitle>
              <p className="text-xs text-muted-foreground mt-0.5">{department.name}</p>
            </div>
          </div>
        </DialogHeader>

        <div className="space-y-4 py-3">
          {/* Current HOD */}
          {currentHOD && (
            <div className="p-3 rounded-lg bg-muted/30 border">
              <p className="text-xs font-medium text-muted-foreground mb-1">Current HOD</p>
              <p className="text-sm font-medium">{currentHOD.full_name}</p>
              <p className="text-xs text-muted-foreground">{currentHOD.email}</p>
            </div>
          )}

          {/* Select New HOD */}
          <div className="space-y-2">
            <label className="text-xs font-medium text-muted-foreground">
              {currentHOD ? 'Change to' : 'Select HOD'}
            </label>
            <Select value={selectedUserId} onValueChange={setSelectedUserId}>
              <SelectTrigger className="h-9 text-sm">
                <SelectValue placeholder="Select user..." />
              </SelectTrigger>
              <SelectContent>
                {users.map((user) => (
                  <SelectItem key={user.id} value={user.id}>
                    <div className="flex flex-col">
                      <span className="text-sm">{user.full_name}</span>
                      <span className="text-xs text-muted-foreground">{user.email}</span>
                    </div>
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {/* Info */}
          <div className="text-xs text-muted-foreground bg-blue-50 dark:bg-blue-950/20 p-3 rounded-lg border border-blue-200 dark:border-blue-900">
            <p className="font-medium mb-1">What is HOD?</p>
            <p>Head of Department - the person who approves cross-utilization requests for this department's projects.</p>
          </div>
        </div>

        <DialogFooter>
          <Button
            variant="outline"
            onClick={handleClose}
            className="h-9 text-sm"
          >
            Cancel
          </Button>
          <Button
            onClick={handleAssign}
            disabled={!selectedUserId || assignMutation.isPending}
            className="h-9 text-sm"
          >
            {assignMutation.isPending ? 'Assigning...' : 'Assign HOD'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};
```

### 1.4 Update DepartmentsIQView.tsx

**Add button next to "Manage Members"**:

```typescript
// Add state
const [isAssignHODDialogOpen, setIsAssignHODDialogOpen] = useState(false);
const [departmentForHOD, setDepartmentForHOD] = useState<Department | null>(null);

// Add handler
const handleAssignHOD = (department: Department) => {
  setDepartmentForHOD(department);
  setIsAssignHODDialogOpen(true);
};

// Update renderRowActions
renderRowActions={(department) => (
  <div className="flex items-center gap-1">
    {/* Assign HOD Button - NEW */}
    <Button
      variant="ghost"
      size="sm"
      onClick={(e) => {
        e.stopPropagation();
        handleAssignHOD(department);
      }}
      className="h-7 px-2.5 text-xs font-medium text-blue-600 hover:bg-blue-50"
      title="Assign HOD"
    >
      <UserCog className="h-3.5 w-3.5 mr-1.5" />
      HOD
    </Button>

    {/* Existing Manage Members Button */}
    <Button ... >
      Members
    </Button>

    {/* Existing Dropdown Menu */}
    <DropdownMenu>...</DropdownMenu>
  </div>
)}

// Add dialog at bottom
<AssignHODDialog
  department={departmentForHOD}
  isOpen={isAssignHODDialogOpen}
  onClose={() => {
    setIsAssignHODDialogOpen(false);
    setDepartmentForHOD(null);
  }}
/>
```

### 1.5 Testing

```bash
# Test flow:
1. Go to Departments page
2. Click "HOD" button for HR department
3. Select user "Suresh Menon"
4. Click "Assign HOD"
5. Verify:
   - RoleMap entry created in database
   - Department shows HOD assigned
   - Can change HOD
```

**SQL to verify**:
```sql
SELECT
    rm.id,
    br.code as role_code,
    u.email as user_email,
    d.name as department_name
FROM role_maps rm
JOIN business_roles br ON rm.business_role_id = br.id
JOIN users u ON rm.user_id = u.id
JOIN departments d ON rm.department_id = d.id
WHERE br.code = 'HOD';
```

---

## Phase 2: Fix P0 Bugs in Backend (Day 1 Afternoon - 4 hours)

### 2.1 Add Missing Fields to CrossUtilizationRequest

**File**: `core_platform/entities/finance/capex/cross_utilization_request.py`

```python
class CrossUtilizationRequest(BaseEntity, StandardEntityMixin):
    # ... existing fields ...

    # ADD THESE FIELDS:
    requesting_department_id: Mapped[UUID] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="Initiator's department (for HOD resolution)"
    )

    fiscal_year: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Fiscal year for budget transfer"
    )
```

### 2.2 Ensure donor_department_id in CrossUtilizationAllocation

**File**: `core_platform/entities/finance/capex/cross_utilization_allocation.py`

```python
class CrossUtilizationAllocation(BaseEntity, StandardEntityMixin):
    # ... existing fields ...

    # VERIFY THIS FIELD EXISTS (should already be there):
    donor_department_id: Mapped[UUID] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="Donor project's department (for HOD resolution)"
    )
```

### 2.3 Database Migration

```bash
cd /Users/sudha/GMR/CapEX/windsurf/synteraiq-engine

# Generate migration
alembic revision --autogenerate -m "add_cross_util_missing_fields_requesting_dept_fiscal_year"

# Review generated migration file
# Should add:
# - requesting_department_id to cross_utilization_requests
# - fiscal_year to cross_utilization_requests

# Run migration
alembic upgrade head
```

### 2.4 Fix allocate_from_projects Service

**File**: `core_platform/services/finance/capex/budget/cross_utilization_service.py`

```python
async def allocate_from_projects(
    self,
    request_id: UUID,
    allocations: List[AllocationSource],
    allocated_by: UUID,
    allocated_by_role: str = "HOD"
):
    # ... existing validation code ...

    # FIX: When creating allocations, populate donor_department_id
    for source in allocations:
        # Get AOP project
        aop_project = await self.aop_project_repo.get(source.donor_project_id)

        if not aop_project:
            raise ValueError(f"Project {source.donor_project_id} not found")

        # Get budget
        aop_budget = await self.budget_tracking.get_aop_budget(
            project_id=source.donor_project_id,
            fiscal_year=request.fiscal_year  # Use request's fiscal_year
        )

        # Create allocation
        allocation = CrossUtilizationAllocation(
            cross_util_request_id=request.id,
            donor_budget_id=aop_budget.id,
            donor_project_id=aop_project.id,
            donor_department_id=aop_project.department_id,  # ← FIX: Populate this!
            allocated_amount=source.allocated_amount,
            status=AllocationStatus.PENDING_DONOR_HOD_APPROVAL,
            version=1
        )

        # ... rest of code ...
```

### 2.5 Fix execute_budget_transfers

**File**: `core_platform/services/finance/capex/budget/cross_utilization_service.py`

```python
async def execute_budget_transfers(self, request_id: UUID):
    request = await self.get_request(request_id)
    allocations = await self.allocation_repo.find_by_request(request_id)

    # FIX: Use correct field names
    for allocation in allocations:
        # Transfer budget
        await self.budget_tracking.transfer_budget(
            from_budget_id=allocation.donor_budget_id,
            to_budget_id=request.requesting_budget_id,
            amount=allocation.allocated_amount,
            fiscal_year=request.fiscal_year,  # ← FIX: Use request.fiscal_year
            reason=f"Cross-util transfer from {allocation.donor_project_id}",
            performed_by=request.created_by
        )

        # Update allocation status
        allocation.status = AllocationStatus.TRANSFERRED
        allocation.transferred_at = datetime.utcnow()

    # Update request status
    request.status = CrossUtilRequestStatus.COMPLETED
    await self.db.commit()
```

### 2.6 Testing

```bash
# Test end-to-end:
1. Create cross-util request
2. Allocate from projects
3. Verify allocations have donor_department_id populated
4. Approve all steps
5. Execute transfers
6. Verify no crashes
```

---

## Phase 3: Approval Matrix Configuration (Day 2 Morning - 4 hours)

### 3.1 Configure Matrix via SQL (Temporary)

**Execute in database**:

```sql
-- Update existing approval matrix to include cross-util levels
UPDATE approval_matrices
SET approval_levels = jsonb_set(
    approval_levels,
    '{cross_util_approval_levels}',
    '[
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
    ]'::jsonb
)
WHERE playbook_id = (SELECT id FROM playbooks WHERE name = 'CapEx' LIMIT 1);
```

### 3.2 Verify Matrix

```sql
SELECT
    id,
    name,
    jsonb_pretty(approval_levels->'cross_util_approval_levels') as cross_util_config
FROM approval_matrices
WHERE playbook_id = (SELECT id FROM playbooks WHERE name = 'CapEx' LIMIT 1);
```

---

## Phase 4: Workflow Generator Implementation (Day 2 Afternoon - 6 hours)

### 4.1 Create WorkflowGenerator Service

**File**: `core_platform/services/finance/capex/workflow/cross_util_workflow_generator.py`

*See detailed implementation in previous `cross_util_implementation_plan.md`*

Key methods:
- `generate_workflow()` - Main entry point
- `_generate_initiator_hod_step()` - Fixed step
- `_generate_spg_step()` - Conditional step
- `_generate_donor_hod_steps()` - Dynamic steps
- `_generate_senior_approval_step()` - Amount-based step

### 4.2 Integrate with allocate_from_projects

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
        "workflow_preview": workflow_preview  # ← NEW!
    }
```

### 4.3 Testing

```bash
# Test workflow generation:
1. Assign HOD to HR, Finance, IT departments
2. Create cross-util request (₹30L)
3. Allocate from HR (₹15L) + Finance (₹15L)
4. Check response - should include workflow_preview with:
   - Step 1: Initiator HOD (resolved from requesting_department_id)
   - Step 2: SPG (conditional)
   - Step 3: Donor HOD - HR (resolved from HR dept)
   - Step 4: Donor HOD - Finance (resolved from Finance dept)
   - Step 5: Dy. CEO (₹30L > ₹15L threshold)
```

---

## Phase 5: Preview Generation (Day 3 Morning - 4 hours)

### 5.1 Create Preview Service

**File**: `core_platform/services/finance/capex/workflow/cross_util_preview_service.py`

```python
class CrossUtilPreviewService:
    """Generate user-friendly preview"""

    async def generate_initial_preview(
        self,
        request: CrossUtilizationRequest
    ) -> Dict[str, Any]:
        """Preview shown at request creation (before allocations)"""

        return {
            "status": "pending_allocation",
            "steps": [
                {
                    "step_number": 1,
                    "step_name": "Your Submission",
                    "status": "completed"
                },
                {
                    "step_number": 2,
                    "step_name": "Initiator HOD Approval",
                    "status": "pending",
                    "note": "Will be determined based on your department"
                },
                {
                    "step_number": 3,
                    "step_name": "Donor HOD Approvals",
                    "status": "pending",
                    "note": "Will be determined after you select projects"
                },
                {
                    "step_number": 4,
                    "step_name": "Senior Approval",
                    "status": "pending",
                    "note": "Based on cross-util amount"
                }
            ]
        }

    async def generate_full_preview(
        self,
        request: CrossUtilizationRequest,
        workflow: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Preview shown after allocations (full workflow)"""

        return {
            "status": request.status,
            "current_step": self._get_current_step(request),
            "total_steps": len(workflow["steps"]),
            "steps": [
                self._format_step(step, request)
                for step in workflow["steps"]
            ]
        }
```

### 5.2 Add Preview Endpoint

**File**: `api_gateway/routers/finance/capex/cross_utilization.py`

```python
@router.get("/{request_id}/workflow-preview")
async def get_workflow_preview(
    request_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get workflow preview for cross-util request"""

    from core_platform.services.finance.capex.workflow.cross_util_preview_service import (
        CrossUtilPreviewService
    )

    preview_service = CrossUtilPreviewService(db)
    preview = await preview_service.generate_preview(request_id)

    return preview
```

---

## Phase 6: Frontend Preview UI (Day 3 Afternoon - 4 hours)

### 6.1 Create Preview Component

**File**: `synteraiq-ui/apps/admin/src/features/cross-util/components/WorkflowPreview.tsx`

```typescript
interface WorkflowPreviewProps {
  preview: WorkflowPreview;
}

export const WorkflowPreview = ({ preview }: WorkflowPreviewProps) => {
  return (
    <Card className="p-4">
      <h3 className="text-sm font-semibold mb-3">Approval Workflow</h3>

      <div className="space-y-2">
        {preview.steps.map((step, index) => (
          <div key={index} className="flex items-start gap-3">
            {/* Step Number */}
            <div className={`
              flex-shrink-0 w-6 h-6 rounded-full flex items-center justify-center text-xs font-medium
              ${step.status === 'completed' ? 'bg-green-100 text-green-700' :
                step.status === 'in_progress' ? 'bg-blue-100 text-blue-700' :
                'bg-gray-100 text-gray-500'}
            `}>
              {step.status === 'completed' ? '✓' : index + 1}
            </div>

            {/* Step Details */}
            <div className="flex-1">
              <p className="text-sm font-medium">{step.step_name}</p>
              {step.approver_name && (
                <p className="text-xs text-muted-foreground">
                  {step.approver_name} ({step.approver_email})
                </p>
              )}
              {step.note && (
                <p className="text-xs text-muted-foreground italic mt-0.5">
                  {step.note}
                </p>
              )}
            </div>

            {/* Status Badge */}
            <Badge variant={
              step.status === 'completed' ? 'success' :
              step.status === 'in_progress' ? 'default' :
              'secondary'
            }>
              {step.status}
            </Badge>
          </div>
        ))}
      </div>
    </Card>
  );
};
```

---

## Phase 7: Integration & Testing (Day 4 - 8 hours)

### 7.1 End-to-End Testing

**Test Case 1: Simple Flow (2 Donors, Same HODs)**
```
1. Setup:
   - Assign Suresh as HOD for HR
   - Assign Priya as HOD for Finance

2. Create Request:
   - Amount: ₹30L
   - Budget available: ₹0
   - Shortfall: ₹30L

3. Allocate:
   - HR Project: ₹15L
   - Finance Project: ₹15L

4. Verify Preview:
   - Step 1: Initiator HOD (from requesting dept)
   - Step 2: SPG (skipped - full allocation)
   - Step 3: Suresh (HR HOD)
   - Step 4: Priya (Finance HOD)
   - Step 5: Dy. CEO (₹30L threshold)

5. Approve:
   - Initiator HOD approves
   - Suresh approves
   - Priya approves
   - Dy. CEO approves

6. Verify Transfer:
   - Budget transferred
   - Request status = completed
```

**Test Case 2: Complex Flow (SPG + 3 Donors)**
```
1. Create Request: ₹50L (shortfall)

2. Allocate (partial):
   - HR: ₹20L

3. Initiator HOD approves

4. SPG allocates remaining:
   - Finance: ₹15L
   - Operations: ₹15L

5. Verify 3 donor HODs approve in parallel

6. Verify CEO approval (₹50L > ₹20L)
```

### 7.2 Error Handling Tests

```
Test: HOD not assigned to department
- Allocate from project in dept with no HOD
- Expect clear error: "No HOD assigned for department. Please assign HOD in Departments page."

Test: Missing approval matrix
- Remove cross_util_approval_levels from matrix
- Expect error: "No cross-util approval configuration found"

Test: Role resolution fails
- Delete HOD business role
- Expect error: "HOD business role not found"
```

---

## Summary Checklist

### Phase 1: Setup ☐
- [ ] Backend API for HOD assignment
- [ ] Frontend API hooks
- [ ] AssignHODDialog component
- [ ] Update DepartmentsIQView with button
- [ ] Test HOD assignment flow

### Phase 2: Bug Fixes ☐
- [ ] Add requesting_department_id field
- [ ] Add fiscal_year field
- [ ] Database migration
- [ ] Fix allocate_from_projects
- [ ] Fix execute_budget_transfers
- [ ] Test no crashes

### Phase 3: Approval Matrix ☐
- [ ] Configure cross_util_approval_levels in database
- [ ] Verify matrix JSON structure
- [ ] Test matrix retrieval

### Phase 4: Workflow Generator ☐
- [ ] Create CrossUtilWorkflowGenerator service
- [ ] Implement initiator HOD step
- [ ] Implement SPG step
- [ ] Implement dynamic donor HOD steps
- [ ] Implement senior approval steps
- [ ] Integrate with allocate_from_projects
- [ ] Test workflow generation

### Phase 5: Preview ☐
- [ ] Create CrossUtilPreviewService
- [ ] Add preview endpoint
- [ ] Test preview at different stages

### Phase 6: Frontend Preview ☐
- [ ] Create WorkflowPreview component
- [ ] Integrate in cross-util pages
- [ ] Test preview display

### Phase 7: Integration ☐
- [ ] End-to-end test (simple flow)
- [ ] End-to-end test (complex flow)
- [ ] Error handling tests
- [ ] Performance tests

---

## Timeline Summary

| Day | Phase | Hours | Deliverable |
|-----|-------|-------|-------------|
| 1 AM | Phase 1 | 4h | HOD assignment UI working |
| 1 PM | Phase 2 | 4h | Bugs fixed, migrations done |
| 2 AM | Phase 3 | 4h | Approval matrix configured |
| 2 PM | Phase 4 | 6h | Workflow generator working |
| 3 AM | Phase 5 | 4h | Preview service complete |
| 3 PM | Phase 6 | 4h | Frontend preview UI |
| 4 | Phase 7 | 8h | Testing & polish |

**Total: ~34 hours (~4 working days)**

---

## Next Steps

1. Review this plan
2. Decide which phases to implement first
3. Start with Phase 1 (HOD assignment) - foundational requirement
4. Test each phase before moving to next

**Ready to start Phase 1?**
