# Today's Implementation Plan: External Cross-Util with Placeholder

**Date:** October 29, 2024  
**Estimated Time:** 5-6 hours  
**Goal:** Working external cross-util with dynamic donor HOD approvals

---

## 🎯 What We're Building

### User Flow (with Placeholder "Dry Run"):

```
1. Initiator submits 200L proposal with 150L available (50L shortfall)
   → Workflow created with PLACEHOLDER step

2. User sees skeleton workflow:
   Step 1: SPG allocates ⏳
   Step 2: [Placeholder: Donor approvals pending...] ⏸️
   Step 3-7: Main approval chain ⏸️

3. SPG allocates 50L from Engineering (20L) + IT (30L)
   → PLACEHOLDER replaced with REAL steps

4. User sees expanded workflow:
   Step 1: SPG ✅
   Step 2: Engineering HOD ⏳
   Step 3: IT HOD ⏸️
   Step 4-7: Cross-util senior approvals ⏸️
   Step 8-12: Main approval chain ⏸️

5. Donor HODs approve sequentially
6. Cross-util senior approvals (from approval matrix)
7. Main proposal approval chain
```

---

## 📋 Implementation Checklist

### Hour 1: Backend - Placeholder Step (9:00-10:00)

#### File: `core_platform/services/finance/capex/workflow_resolution_service.py`

**Task 1.1: Add placeholder step to initial workflow**

```python
def _generate_workflow_definition(self, proposal, needs_cross_util, ...):
    """Generate workflow with placeholder for dynamic steps"""
    
    steps = []
    sequence = 1
    
    if needs_cross_util and proposal.cross_util_type == 'external':
        
        # Step 1: SPG allocates
        steps.append({
            "id": "cross_util_spg",
            "name": "SPG: Allocate Budget Sources",
            "type": "approval",
            "sequence": sequence,
            "status": "in_progress",
            "business_role_code": "SPG",
            "is_cross_util_step": True,
            "cross_util_action": "allocate_budget_sources",
            "cross_util_request_id": str(cross_util_request_id),
            "shortfall_amount": float(budget_shortfall),
            "required_amount": float(proposal.amount),
            "description": "SPG selects AOP projects to cover budget shortfall"
        })
        sequence += 1
        
        # Step 2: PLACEHOLDER for dynamic donor/senior steps
        steps.append({
            "id": "cross_util_dynamic_placeholder",
            "name": "Pending: Donor Department Approvals",
            "type": "placeholder",
            "sequence": sequence,
            "status": "not_started",
            "is_placeholder": True,
            "is_cross_util_step": True,
            "description": (
                "After SPG allocates budget from other departments, "
                "those departments' HODs must approve the budget transfer. "
                "Senior leadership approval may also be required based on "
                "the cross-utilization amount. These approval steps will be "
                "added automatically after SPG completes allocation."
            ),
            "metadata": {
                "will_be_replaced": True,
                "estimated_steps": "2-8 steps",
                "depends_on": "cross_util_spg"
            }
        })
        sequence += 1
    
    # Add main approval chain
    approval_chain = self._get_approval_chain(
        amount=proposal.amount,
        department_id=proposal.department_id
    )
    
    for level in approval_chain:
        steps.append({
            "id": f"approval_{level.level}",
            "name": f"{level.role}: Approve Proposal",
            "type": "approval",
            "sequence": sequence,
            "status": "not_started",
            "business_role_code": level.role,
            "level": level.level,
            "amount": float(proposal.amount),
            "description": f"{level.role} approval for {proposal.amount}L proposal"
        })
        sequence += 1
    
    return {"steps": steps}
```

**Test:** Create proposal with shortfall → Verify placeholder appears

---

### Hour 2: Backend - Dynamic Step Injection (10:00-11:00)

#### File: `core_platform/services/finance/cross_utilization_service.py`

**Task 2.1: Modify allocate_from_projects() to inject steps**

```python
async def allocate_from_projects(
    self,
    request_id: UUID,
    account_id: UUID,
    project_allocations: List[Dict[str, Any]],
    allocated_by: UUID
) -> ServiceResult:
    """
    SPG allocates budget + dynamically inject donor HOD steps
    """
    
    # ... existing allocation logic ...
    
    # NEW: After allocations saved, inject workflow steps
    logger.info("🔄 Injecting dynamic donor HOD approval steps...")
    
    # 1. Get the workflow
    proposal_id = request.triggering_entity_id
    from core_platform.repositories.workflow import WorkflowRepository
    workflow_repo = WorkflowRepository(self.session)
    workflow = await workflow_repo.find_by_proposal_id(proposal_id)
    
    if not workflow:
        logger.warning(f"No workflow found for proposal {proposal_id}")
        return ServiceResult.success_result({...})  # Continue without injection
    
    # 2. Identify unique donor departments
    donor_depts = {}
    for alloc in created_allocations:
        dept_id = alloc.donor_department_id  # Need to add this field
        if dept_id not in donor_depts:
            donor_depts[dept_id] = {
                'allocations': [],
                'total': Decimal('0')
            }
        donor_depts[dept_id]['allocations'].append(alloc)
        donor_depts[dept_id]['total'] += alloc.allocated_amount
    
    logger.info(f"  Found {len(donor_depts)} unique donor departments")
    
    # 3. Find and remove placeholder step
    from core_platform.entities.workflow import WorkflowStep
    
    placeholder = None
    for step in workflow.steps:
        if step.step_id == "cross_util_dynamic_placeholder":
            placeholder = step
            break
    
    if not placeholder:
        logger.warning("Placeholder step not found")
        return ServiceResult.success_result({...})
    
    placeholder_sequence = placeholder.sequence
    logger.info(f"  Removing placeholder at sequence {placeholder_sequence}")
    
    await self.session.delete(placeholder)
    await self.session.flush()
    
    # 4. Create donor HOD steps
    dynamic_steps = []
    sequence = placeholder_sequence
    
    for dept_id, dept_data in donor_depts.items():
        # Get department and HOD
        from core_platform.repositories.organization import DepartmentRepository
        dept_repo = DepartmentRepository(self.session)
        department = await dept_repo.get_by_id(dept_id)
        
        if not department:
            logger.warning(f"Department {dept_id} not found")
            continue
        
        # Get HOD user
        hod = await self._get_department_hod(dept_id)
        
        # Create step
        step = WorkflowStep(
            id=uuid4(),
            workflow_id=workflow.id,
            step_id=f"donor_hod_{dept_id}",
            step_name=f"{department.name} HOD: Approve Budget Transfer",
            step_type="approval",
            sequence=sequence,
            status="pending",  # First one will be set to in_progress
            assigned_to_id=hod.id if hod else None,
            context={
                "metadata": {
                    "is_cross_util_donor_approval": True,
                    "donor_department_id": str(dept_id),
                    "donor_department_name": department.name,
                    "allocations": [
                        {
                            "allocation_id": str(a.id),
                            "project_id": str(a.donor_project_id),
                            "project_name": a.donor_name,
                            "amount": float(a.allocated_amount)
                        }
                        for a in dept_data['allocations']
                    ],
                    "total_amount": float(dept_data['total']),
                    "cross_util_request_id": str(request_id)
                }
            }
        )
        
        dynamic_steps.append(step)
        self.session.add(step)
        sequence += 1
        
        logger.info(f"    ✓ Created donor HOD step for {department.name}")
    
    # 5. Get cross-util senior approval steps from approval matrix
    from core_platform.services.finance.capex.approval_matrix_service import ApprovalMatrixService
    
    matrix_service = ApprovalMatrixService(self.session)
    cross_util_chain = await matrix_service.get_approval_chain_for_amount(
        department_id=request.requesting_entity_id,
        amount=request.requested_amount  # Use shortfall amount
    )
    
    logger.info(f"  Cross-util approval chain: {len(cross_util_chain)} levels")
    
    for level in cross_util_chain:
        step = WorkflowStep(
            id=uuid4(),
            workflow_id=workflow.id,
            step_id=f"cross_util_senior_{level.level}",
            step_name=f"{level.role}: Approve Cross-Utilization",
            step_type="approval",
            sequence=sequence,
            status="pending",
            context={
                "metadata": {
                    "is_cross_util_senior_approval": True,
                    "approval_level": level.level,
                    "business_role_code": level.role,
                    "amount": float(request.requested_amount),
                    "cross_util_request_id": str(request_id)
                }
            }
        )
        
        dynamic_steps.append(step)
        self.session.add(step)
        sequence += 1
        
        logger.info(f"    ✓ Created cross-util senior step: {level.role}")
    
    # 6. Renumber subsequent steps
    subsequent_steps = [s for s in workflow.steps if s.sequence > placeholder_sequence]
    offset = len(dynamic_steps)
    
    logger.info(f"  Renumbering {len(subsequent_steps)} subsequent steps (+{offset})")
    
    for step in subsequent_steps:
        step.sequence += offset
    
    # 7. Activate first donor HOD step
    if dynamic_steps:
        dynamic_steps[0].status = "in_progress"
        dynamic_steps[0].started_at = datetime.now()
        
        # TODO: Send notification to first donor HOD
        logger.info(f"  ✓ Activated first donor HOD step")
    
    await self.session.flush()
    
    logger.info(
        f"┌─────────────────────────────────────────────────────────┐\n"
        f"│ ✅ DYNAMIC STEPS INJECTED                               │\n"
        f"├─────────────────────────────────────────────────────────┤\n"
        f"│ Placeholder removed                                      │\n"
        f"│ Donor HOD steps: {len(donor_depts):2d}                  │\n"
        f"│ Senior approval steps: {len(cross_util_chain):2d}       │\n"
        f"│ Total injected: {len(dynamic_steps):2d}                 │\n"
        f"└─────────────────────────────────────────────────────────┘"
    )
    
    # Return existing result with injection info
    return ServiceResult.success_result({
        'request_id': str(request_id),
        'total_allocated': float(total_allocated),
        'requested_amount': float(request.requested_amount),
        'shortfall': float(shortfall) if shortfall > 0 else 0.0,
        'should_auto_complete_spg': should_auto_complete_spg,
        'allocations_count': len(created_allocations),
        'dynamic_steps_injected': len(dynamic_steps),
        'donor_departments': len(donor_depts)
    })
```

**Helper method:**

```python
async def _get_department_hod(self, department_id: UUID) -> Optional[User]:
    """Get HOD user for a department"""
    from core_platform.repositories.organization import UserRepository
    user_repo = UserRepository(self.session)
    
    # TODO: Implement proper HOD lookup
    # For now, find user with HOD role in this department
    stmt = select(User).where(
        User.department_id == department_id,
        User.roles.contains(["HOD"])  # Adjust based on your role structure
    ).limit(1)
    
    result = await self.session.execute(stmt)
    return result.scalar_one_or_none()
```

**Test:** SPG allocates → Verify placeholder removed, donor steps created

---

### Hour 3: Backend - Donor HOD Approval Endpoints (11:00-12:00)

#### File: `api_gateway/routers/finance/capex/workflow.py`

**Task 3.1: Add donor HOD approval endpoints**

```python
@router.post(
    "/workflow/steps/{step_id}/approve-donor-allocation",
    response_model=WorkflowStepResponse,
    dependencies=[Depends(PermissionChecker("workflow.approve"))]
)
async def approve_donor_allocation(
    step_id: UUID,
    notes: str = "",
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user)
):
    """
    Donor HOD approves budget transfer from their department
    """
    
    logger.info(f"Donor HOD approval: step={step_id}, user={current_user.id}")
    
    # 1. Get workflow step
    step_repo = WorkflowStepRepository(session)
    step = await step_repo.get_by_id(step_id)
    
    if not step:
        raise HTTPException(404, "Workflow step not found")
    
    # 2. Verify this is a donor HOD step
    if not step.context.get("metadata", {}).get("is_cross_util_donor_approval"):
        raise HTTPException(400, "This is not a donor HOD approval step")
    
    # 3. Verify user is assigned
    if step.assigned_to_id != current_user.id:
        raise HTTPException(403, "You are not assigned to this approval")
    
    # 4. Mark step as completed
    step.status = "completed"
    step.completed_by_id = current_user.id
    step.completed_at = datetime.now()
    if notes:
        step.context["approval_notes"] = notes
    
    # 5. Mark allocations as approved
    cross_util_request_id = step.context["metadata"]["cross_util_request_id"]
    dept_id = step.context["metadata"]["donor_department_id"]
    
    from core_platform.services.finance.cross_utilization_service import CrossUtilizationService
    cross_util_service = CrossUtilizationService(session)
    
    await cross_util_service.mark_department_allocations_approved(
        request_id=UUID(cross_util_request_id),
        department_id=UUID(dept_id)
    )
    
    # 6. Progress workflow
    await _progress_workflow_after_donor_approval(step, session)
    
    await session.commit()
    
    logger.info(f"✅ Donor HOD approval completed for step {step_id}")
    
    return map_to_response(step)


async def _progress_workflow_after_donor_approval(step: WorkflowStep, session):
    """Progress workflow after donor HOD approves"""
    
    workflow = step.workflow
    
    # Find next donor HOD step (if any)
    next_donor_steps = [
        s for s in workflow.steps
        if s.sequence > step.sequence
        and s.context.get("metadata", {}).get("is_cross_util_donor_approval")
        and s.status == "pending"
    ]
    
    if next_donor_steps:
        # Activate next donor HOD
        next_step = next_donor_steps[0]
        next_step.status = "in_progress"
        next_step.started_at = datetime.now()
        
        # TODO: Notify next donor HOD
        logger.info(f"  ⏭️  Activated next donor HOD step: {next_step.step_name}")
        
    else:
        # All donor HODs approved, activate first cross-util senior step
        next_senior_steps = [
            s for s in workflow.steps
            if s.sequence > step.sequence
            and s.context.get("metadata", {}).get("is_cross_util_senior_approval")
            and s.status == "pending"
        ]
        
        if next_senior_steps:
            next_step = next_senior_steps[0]
            next_step.status = "in_progress"
            next_step.started_at = datetime.now()
            
            # TODO: Notify senior approver
            logger.info(f"  ⏭️  Activated cross-util senior approval: {next_step.step_name}")
```

**Test:** Donor HOD approves → Verify next step activated

---

### LUNCH BREAK (12:00-13:00) 🍕

---

### Hour 4: Frontend - Placeholder UI (13:00-14:00)

#### File: `apps/admin/src/features/workflow/ui/WorkflowStepCard.tsx`

**Task 4.1: Render placeholder step**

```typescript
// Add to WorkflowStepCard.tsx

if (step.is_placeholder) {
  return (
    <div className="relative">
      <div className="border-2 border-dashed border-amber-300 rounded-lg p-6 bg-amber-50/50">
        {/* Header */}
        <div className="flex items-start gap-3 mb-4">
          <div className="flex-shrink-0 w-10 h-10 rounded-full bg-amber-100 flex items-center justify-center">
            <ClockIcon className="h-5 w-5 text-amber-600" />
          </div>
          
          <div className="flex-1">
            <div className="flex items-center gap-2 mb-1">
              <h3 className="font-semibold text-gray-900">{step.step_name}</h3>
              <Badge variant="outline" className="text-xs">
                Pending
              </Badge>
            </div>
            
            <p className="text-sm text-gray-600 leading-relaxed">
              {step.description}
            </p>
          </div>
        </div>
        
        {/* Info Alert */}
        <Alert className="bg-amber-100/50 border-amber-200">
          <InfoIcon className="h-4 w-4 text-amber-700" />
          <AlertDescription className="text-sm text-amber-800">
            <strong>Dynamic Workflow Steps</strong>
            <br />
            Additional approval steps will be added here after SPG completes 
            budget allocation. The number of steps depends on which departments 
            are selected.
          </AlertDescription>
        </Alert>
        
        {/* Expected Info */}
        {step.metadata?.estimated_steps && (
          <div className="mt-4 text-xs text-gray-500 flex items-center gap-2">
            <span className="font-mono bg-gray-100 px-2 py-1 rounded">
              Expected: {step.metadata.estimated_steps}
            </span>
            <span>•</span>
            <span>Depends on: SPG allocation</span>
          </div>
        )}
      </div>
      
      {/* Connecting line to next step */}
      <div className="absolute left-5 top-full w-0.5 h-8 bg-gradient-to-b from-amber-300 to-gray-200" />
    </div>
  );
}
```

**Test:** View proposal workflow → Verify placeholder renders nicely

---

### Hour 5: Frontend - Donor HOD Approval Card (14:00-15:00)

#### File: `apps/admin/src/features/workflow/ui/DonorHODApprovalCard.tsx` (NEW)

```typescript
import React from 'react';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { CheckCircle, XCircle, AlertCircle, InfoIcon } from 'lucide-react';
import { WorkflowStep } from '../model/types';

interface DonorHODApprovalCardProps {
  step: WorkflowStep;
  onApprove: () => void;
  onReject: () => void;
  isLoading?: boolean;
}

export const DonorHODApprovalCard: React.FC<DonorHODApprovalCardProps> = ({
  step,
  onApprove,
  onReject,
  isLoading = false
}) => {
  const metadata = step.context?.metadata;
  const allocations = metadata?.allocations || [];
  const totalAmount = metadata?.total_amount || 0;
  const deptName = metadata?.donor_department_name || 'Unknown';
  
  return (
    <Card className="border-orange-200 bg-orange-50">
      <CardHeader>
        <div className="flex items-center justify-between">
          <CardTitle className="flex items-center gap-2">
            <AlertCircle className="h-5 w-5 text-orange-600" />
            Budget Transfer Approval Required
          </CardTitle>
          <Badge variant="outline" className="bg-orange-100 text-orange-700">
            Cross-Utilization
          </Badge>
        </div>
      </CardHeader>
      
      <CardContent className="space-y-4">
        {/* Context Alert */}
        <Alert className="bg-orange-100 border-orange-200">
          <InfoIcon className="h-4 w-4 text-orange-700" />
          <AlertDescription className="text-sm text-orange-800">
            Another department is requesting to use budget from your AOP 
            projects for their capital expenditure. Please review and 
            approve or reject this budget transfer.
          </AlertDescription>
        </Alert>
        
        {/* Allocations List */}
        <div>
          <h4 className="font-semibold text-sm mb-3 text-gray-700">
            Projects to Transfer Budget From:
          </h4>
          
          <div className="space-y-2">
            {allocations.map((alloc: any) => (
              <div
                key={alloc.allocation_id}
                className="flex justify-between items-center p-3 bg-white rounded-lg border border-orange-100"
              >
                <div>
                  <div className="font-medium text-gray-900">
                    {alloc.project_name}
                  </div>
                  <div className="text-xs text-gray-500 mt-0.5">
                    AOP Project
                  </div>
                </div>
                <div className="text-right">
                  <div className="font-bold text-orange-600">
                    ₹{parseFloat(alloc.amount).toFixed(1)}L
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
        
        {/* Total */}
        <div className="p-4 bg-orange-100 rounded-lg">
          <div className="flex justify-between items-center">
            <span className="font-semibold text-gray-800">
              Total Budget to Transfer:
            </span>
            <span className="text-2xl font-bold text-orange-700">
              ₹{totalAmount.toFixed(1)}L
            </span>
          </div>
        </div>
        
        {/* Action Buttons */}
        {step.status === 'in_progress' && (
          <div className="flex gap-3 pt-2">
            <Button
              onClick={onApprove}
              disabled={isLoading}
              className="flex-1 bg-green-600 hover:bg-green-700"
            >
              <CheckCircle className="mr-2 h-4 w-4" />
              Approve Transfer
            </Button>
            
            <Button
              onClick={onReject}
              disabled={isLoading}
              variant="destructive"
              className="flex-1"
            >
              <XCircle className="mr-2 h-4 w-4" />
              Reject
            </Button>
          </div>
        )}
        
        {/* Additional Info */}
        <div className="text-xs text-gray-500 pt-2 border-t border-orange-200">
          <div>Your Department: <strong>{deptName}</strong></div>
          <div className="mt-1">
            This budget will be transferred to support another department's 
            capital expenditure project.
          </div>
        </div>
      </CardContent>
    </Card>
  );
};
```

**Task 5.2: Integrate in WorkflowStepCard**

```typescript
// In WorkflowStepCard.tsx

// Check if this is a donor HOD approval step
if (step.context?.metadata?.is_cross_util_donor_approval) {
  return (
    <DonorHODApprovalCard
      step={step}
      onApprove={handleDonorApprove}
      onReject={handleDonorReject}
      isLoading={isApproving}
    />
  );
}

// Handler functions
const handleDonorApprove = async () => {
  setIsApproving(true);
  try {
    await approveDonorAllocation(step.id);
    toast.success('Budget transfer approved');
    onRefresh?.();
  } catch (error) {
    toast.error('Failed to approve');
  } finally {
    setIsApproving(false);
  }
};
```

**Test:** View donor HOD step → Verify approval card renders

---

### Hour 6: Testing & Bug Fixes (15:00-17:00)

**Task 6.1: End-to-end test**

```
1. Create proposal with shortfall
2. Verify placeholder appears
3. SPG allocates from 2 departments
4. Verify placeholder replaced with donor HOD steps
5. First donor HOD approves
6. Verify second donor HOD activated
7. Second donor HOD approves
8. Verify cross-util senior steps activated
9. Complete workflow
```

**Task 6.2: Fix any bugs found**

**Task 6.3: Add error handling**

**Task 6.4: Polish UI**

---

## ✅ Success Criteria

By end of day, we should have:

- [ ] Placeholder step shows in initial workflow
- [ ] SPG allocation removes placeholder
- [ ] Donor HOD steps injected dynamically
- [ ] Donor HODs can approve sequentially
- [ ] Cross-util senior approvals from approval matrix
- [ ] Main workflow continues after cross-util complete
- [ ] Verbose logging throughout
- [ ] Basic error handling

---

## 📝 Quick Reference

### Key Files:
- Backend workflow: `workflow_resolution_service.py`
- Backend injection: `cross_utilization_service.py`
- Backend API: `routers/finance/capex/workflow.py`
- Frontend placeholder: `WorkflowStepCard.tsx`
- Frontend donor HOD: `DonorHODApprovalCard.tsx`

### Database Changes Needed:
```sql
-- Add to workflow_steps
ALTER TABLE workflow_steps 
ADD COLUMN is_placeholder BOOLEAN DEFAULT FALSE;

-- Add to cross_utilization_allocations
ALTER TABLE cross_utilization_allocations
ADD COLUMN donor_department_id UUID REFERENCES departments(id);
```

---

**Ready to start? Let's begin with Hour 1!** 🚀

