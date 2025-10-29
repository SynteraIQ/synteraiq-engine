# Cross-Utilization: SPG Allocation Integration Design

**Created:** October 28, 2025
**Status:** Design for Post-Demo Implementation
**Related:** CROSS_UTIL_GMR_EXACT_FLOW.md, CROSS_UTIL_BUDGET_ALLOCATION_LONG_TERM_SOLUTION.md

---

## 🎯 Current State (After Demo Implementation)

### ✅ What's Working:
1. **Workflow Step Creation**: SPG step is created with metadata in workflow
2. **UI Display**: Cross-util details shown in workflow steps panel
3. **SPG Allocation Form**: SPG can select AOP projects from all departments
4. **Allocations Saved**: CrossUtilizationAllocation records created
5. **Budget Allocations Created**: Auto-created on-the-fly (temporary)

### ❓ What Happens Next (NOT YET IMPLEMENTED):
After SPG saves allocations, the system needs to:
1. **Complete the SPG workflow step** (mark as completed)
2. **Trigger Source HOD approvals** (if needed)
3. **Transfer budgets** (when all approved)
4. **Resume proposal workflow** (continue to standard approvals)

---

## 🔄 Complete Integration Flow

### **Current Workflow Position:**
```
Proposal Submission
  ↓
Cross-Util Request Created
  ↓
HOD Step (pending/completed)
  ↓
SPG Step (CURRENT - allocations being saved) ← WE ARE HERE
  ↓
??? (NEEDS DESIGN)
  ↓
Standard Approval Chain
  ↓
Approved
```

---

## 📋 Design: What Happens After SPG Allocates

### **Option A: Simplified Flow (For Demo/MVP)**

**Assumption:** SPG allocation is final, no source HOD approvals needed

```
SPG saves allocations
  ↓
System validates: total_allocated >= requested_amount
  ↓
IF YES:
  ✅ Mark SPG step as COMPLETED
  ✅ Update cross-util request status: 'allocated'
  ✅ Trigger budget transfer (or mark for transfer)
  ✅ Resume proposal workflow (proceed to standard approvals)
ELSE:
  ❌ Show error: "Must allocate full amount"
  ⏸️  SPG step remains 'running'
```

**Implementation:**
```python
# In: core_platform/services/finance/cross_utilization_service.py
# Method: allocate_from_projects()

# After creating allocations:
if should_auto_complete_spg:
    # Mark SPG step as completed
    await self._complete_spg_workflow_step(
        request_id=request_id,
        allocated_by=allocated_by
    )

    # Update request status
    request.status = 'allocated'  # Ready for transfer

    # Optionally: Auto-trigger budget transfer
    await self._execute_budget_transfer(request_id)

    # Resume proposal workflow
    await self._resume_proposal_workflow(
        proposal_id=request.triggering_entity_id
    )
```

---

### **Option B: Full Flow (Production-Ready)**

**Includes:** Source HOD approvals, SPG final approval, proper budget transfer

```
SPG saves allocations
  ↓
System creates approval requests for each Source HOD
  ↓
Source HODs review (can edit amounts/projects)
  ↓
All Source HODs respond
  ↓
SPG Final Approval (reviews edits)
  ↓
Budget Transfer Executed
  ↓
Resume Proposal Workflow
```

**Implementation Details Below ↓**

---

## 🏗️ Implementation Design

### **1. Complete SPG Workflow Step**

**When:** After SPG saves allocations AND total >= requested

**What to Update:**
```python
async def _complete_spg_workflow_step(
    self,
    request_id: UUID,
    allocated_by: UUID
) -> None:
    """
    Mark SPG workflow step as completed.

    Updates:
    - Step status: 'running' → 'completed'
    - Step completed_by: allocated_by
    - Step completed_at: now
    - Step result: allocation summary
    """
    from core_platform.repositories.workflow.workflow_step import WorkflowStepRepository

    step_repo = WorkflowStepRepository(self.session)

    # Find SPG step for this cross-util request
    # The step has: context.metadata.cross_util_request_id = request_id
    spg_step = await step_repo.find_by_metadata(
        metadata_key='cross_util_request_id',
        metadata_value=str(request_id)
    )

    if spg_step:
        spg_step.status = 'completed'
        spg_step.completed_by = allocated_by
        spg_step.completed_at = datetime.utcnow()
        spg_step.result = {
            'allocations_count': len(allocations),
            'total_allocated': float(total_allocated),
            'action': 'allocated_budget_sources'
        }

        await self.session.flush()

        logger.info(f"✅ Completed SPG workflow step: {spg_step.id}")
```

---

### **2. Update Cross-Util Request Status**

**Status Progression:**
```
draft → submitted → allocated → approved → transferred → completed
```

**After SPG allocates:**
```python
request.status = 'allocated'  # Budgets identified and saved
request.updated_by = allocated_by
request.updated_at = datetime.utcnow()
```

**If source HOD approvals needed:**
```python
request.status = 'pending_source_approvals'
```

---

### **3. Budget Transfer Execution**

**Two Approaches:**

#### **Approach A: Immediate Transfer (Simple)**
Transfer happens immediately after SPG allocation (or final approval)

```python
async def execute_budget_transfer(
    self,
    request_id: UUID,
    transferred_by: UUID
) -> Dict[str, Any]:
    """
    Transfer budgets from donor sources to requesting entity.

    For each allocation:
    1. Get donor budget_allocation
    2. Deduct allocated_amount from donor.available_amount
    3. Add to requesting department's budget_allocation
    4. Update allocation status: 'pending' → 'transferred'
    5. Create audit trail (budget_transactions)

    Returns:
        Summary of transfers
    """
    request = await self.request_repo.get_by_id(request_id)
    allocations = await self.allocation_repo.find_by_request(request_id)

    total_transferred = Decimal(0)

    for allocation in allocations:
        # 1. Deduct from donor
        donor_budget = await self.budget_repo.get_by_id(allocation.donor_budget_id)
        donor_budget.available_amount -= allocation.allocated_amount

        # 2. Add to recipient (department or proposal)
        recipient_budget = await self._get_or_create_recipient_budget(
            department_id=request.requesting_entity_id,
            fiscal_year=fiscal_year,
            budget_type='capex'
        )
        recipient_budget.available_amount += allocation.allocated_amount

        # 3. Update allocation status
        allocation.status = 'transferred'
        allocation.transferred_at = datetime.utcnow()

        # 4. Create audit trail
        await self._create_transfer_transaction(
            from_budget_id=donor_budget.id,
            to_budget_id=recipient_budget.id,
            amount=allocation.allocated_amount,
            reference_type='CrossUtilAllocation',
            reference_id=allocation.id,
            transferred_by=transferred_by
        )

        total_transferred += allocation.allocated_amount

    # Update request
    request.status = 'transferred'
    request.transferred_at = datetime.utcnow()

    await self.session.flush()

    logger.info(
        f"✅ Budget transfer completed: "
        f"Request {request_id}, Total: ₹{total_transferred:,.2f}"
    )

    return {
        'total_transferred': float(total_transferred),
        'allocations_count': len(allocations),
        'from_projects': [a.donor_name for a in allocations],
        'to_department': request.requesting_entity_name
    }
```

#### **Approach B: Deferred Transfer (Production)**
Transfer happens only after final approval, mark as "committed" first

```python
# After SPG allocation:
allocation.status = 'committed'  # Budgets reserved but not yet transferred

# After final approval:
allocation.status = 'approved'

# Actual transfer (triggered by workflow or manual action):
allocation.status = 'transferred'
budget.available_amount -= amount  # Actual deduction happens here
```

---

### **4. Resume Proposal Workflow**

**After budget transfer completes:**

```python
async def _resume_proposal_workflow(
    self,
    proposal_id: UUID,
    cross_util_request_id: UUID
) -> None:
    """
    Resume proposal workflow after cross-util completes.

    Steps:
    1. Update proposal budget status
    2. Signal workflow to continue
    3. Trigger standard approval chain
    """
    from core_platform.repositories.finance.capex.capex_proposal import CapExProposalRepository
    from core_platform.repositories.workflow.workflow_run import WorkflowRunRepository

    proposal_repo = CapExProposalRepository(self.session)
    workflow_repo = WorkflowRunRepository(self.session)

    # 1. Update proposal
    proposal = await proposal_repo.get_by_id(proposal_id)
    proposal.budget_status = 'sufficient'  # Budget now available

    # 2. Find workflow run
    workflow_run = await workflow_repo.find_by_entity(
        entity_type='CapExProposal',
        entity_id=proposal_id
    )

    if workflow_run:
        # 3. Signal workflow to continue
        # Option A: Update workflow run status/context
        workflow_run.context['cross_util_completed'] = True
        workflow_run.context['cross_util_request_id'] = str(cross_util_request_id)

        # Option B: Send Temporal signal (if using Temporal workflows)
        from temporalio.client import Client
        client = await Client.connect("localhost:7233")
        await client.get_workflow_handle(workflow_run.id).signal(
            "cross_util_completed",
            {"request_id": str(cross_util_request_id)}
        )

        logger.info(f"✅ Resumed workflow for proposal {proposal_id}")
```

---

## 🔗 Workflow Integration Points

### **Point 1: After SPG Saves Allocations**

**Current Code Location:**
- `core_platform/services/finance/cross_utilization_service.py:allocate_from_projects()`
- Lines: ~493-503

**What to Add:**
```python
# After return ServiceResult.success_result(...):

# Check if fully allocated
if should_auto_complete_spg:
    # Complete SPG workflow step
    await self._complete_spg_workflow_step(request_id, allocated_by)

    # Update request status
    request.status = 'allocated'

    # Execute budget transfer (Option A: Immediate)
    await self.execute_budget_transfer(request_id, allocated_by)

    # Resume proposal workflow
    proposal_id = request.triggering_entity_id
    await self._resume_proposal_workflow(proposal_id, request_id)
```

---

### **Point 2: Workflow Step Completion Hook**

**Create Helper Method:**
```python
# In: core_platform/services/finance/helpers/cross_util_workflow_helper.py

async def handle_spg_allocation_complete(
    session: AsyncSession,
    request_id: UUID,
    allocated_by: UUID
) -> Dict[str, Any]:
    """
    Handle SPG allocation completion - orchestrates all post-allocation tasks.

    Called after SPG successfully saves allocations.

    Steps:
    1. Validate allocations match requested amount
    2. Mark SPG workflow step as completed
    3. Update cross-util request status
    4. Execute budget transfer
    5. Resume proposal workflow
    6. Send notifications

    Returns:
        Status and next steps info
    """
    cross_util_service = CrossUtilizationService(session)

    # Get request and validate
    request = await cross_util_service.get_request(request_id)

    if request.total_allocated < request.requested_amount:
        return {
            'status': 'incomplete',
            'message': f'Still need ₹{request.requested_amount - request.total_allocated:,.2f}',
            'next_step': 'add_more_allocations'
        }

    # Complete SPG step
    await complete_workflow_step(
        step_type='cross_util_spg',
        request_id=request_id,
        completed_by=allocated_by,
        result={'action': 'allocated', 'count': allocations_count}
    )

    # Transfer budgets
    transfer_result = await cross_util_service.execute_budget_transfer(
        request_id=request_id,
        transferred_by=allocated_by
    )

    # Resume proposal workflow
    await resume_proposal_workflow_after_cross_util(
        proposal_id=request.triggering_entity_id,
        cross_util_completed=True
    )

    # Send notifications
    await notify_proposal_submitter(
        proposal_id=request.triggering_entity_id,
        message="Cross-utilization completed, proposal proceeding to approval"
    )

    return {
        'status': 'completed',
        'transferred': transfer_result['total_transferred'],
        'next_step': 'standard_approval_chain'
    }
```

---

## 🎯 Integration Architecture

### **Service Layer Updates**

#### **1. CrossUtilizationService**
**File:** `core_platform/services/finance/cross_utilization_service.py`

**New Methods to Add:**
```python
class CrossUtilizationService:

    async def allocate_from_projects(self, ...) -> ServiceResult:
        """CURRENT METHOD - Already implemented"""
        # At the end, add:
        if should_auto_complete_spg:
            await self.complete_spg_allocation(request_id, allocated_by)

    async def complete_spg_allocation(
        self,
        request_id: UUID,
        allocated_by: UUID
    ) -> ServiceResult:
        """
        Complete SPG allocation process.

        Called after allocations are saved and validated.
        Orchestrates: step completion → transfer → resume workflow
        """
        # 1. Complete workflow step
        await self._complete_spg_step(request_id, allocated_by)

        # 2. Update request status
        request = await self.request_repo.get_by_id(request_id)
        request.status = 'allocated'

        # 3. Execute transfer
        transfer_result = await self.execute_budget_transfer(request_id, allocated_by)

        # 4. Resume proposal workflow
        await self._resume_proposal_workflow(
            proposal_id=request.triggering_entity_id,
            request_id=request_id
        )

        return ServiceResult.success_result(
            data=transfer_result,
            message="SPG allocation completed and budgets transferred"
        )

    async def execute_budget_transfer(
        self,
        request_id: UUID,
        transferred_by: UUID
    ) -> Dict[str, Any]:
        """
        Execute actual budget transfers.

        For each allocation:
        - Deduct from donor budget
        - Add to recipient budget
        - Create audit trail
        - Update allocation status
        """
        # Implementation (see detailed design above)

    async def _complete_spg_step(
        self,
        request_id: UUID,
        completed_by: UUID
    ) -> None:
        """Find and complete the SPG workflow step"""
        # Implementation (see detailed design above)

    async def _resume_proposal_workflow(
        self,
        proposal_id: UUID,
        request_id: UUID
    ) -> None:
        """Resume proposal workflow after cross-util completion"""
        # Implementation (see detailed design above)
```

---

### **2. Workflow Integration**

#### **Update Workflow Step via Repository**

```python
# In: core_platform/repositories/workflow/workflow_step.py

async def find_by_cross_util_request(
    self,
    cross_util_request_id: UUID
) -> Optional[WorkflowStep]:
    """
    Find workflow step associated with a cross-util request.

    Looks for: context.metadata.cross_util_request_id = request_id
    """
    from sqlalchemy import select
    from sqlalchemy.dialects.postgresql import JSONB

    stmt = select(WorkflowStep).where(
        WorkflowStep.context['metadata']['cross_util_request_id'].astext == str(cross_util_request_id)
    )

    result = await self.session.execute(stmt)
    return result.scalar_one_or_none()

async def complete_step(
    self,
    step_id: UUID,
    completed_by: UUID,
    result: Dict[str, Any]
) -> WorkflowStep:
    """
    Mark a workflow step as completed.
    """
    step = await self.get_by_id(step_id)

    step.status = 'completed'
    step.completed_by = completed_by
    step.completed_at = datetime.utcnow()
    step.result = result

    await self.session.flush()
    return step
```

---

### **3. Budget Transfer Service**

**File:** `core_platform/services/finance/budget/budget_transfer_service.py` (NEW)

```python
"""
Budget Transfer Service

Handles actual movement of budgets between allocations.
Provides audit trail and validation.
"""

from uuid import UUID
from decimal import Decimal
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession

class BudgetTransferService:
    """Service for transferring budgets between allocations."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.budget_repo = BudgetAllocationRepository(session)

    async def transfer_for_cross_util(
        self,
        request_id: UUID,
        transferred_by: UUID
    ) -> Dict[str, Any]:
        """
        Execute all budget transfers for a cross-util request.

        Steps:
        1. Get all allocations for this request
        2. For each allocation:
           a. Validate donor has sufficient budget
           b. Deduct from donor
           c. Add to recipient
           d. Create transaction records
           e. Update allocation status
        3. Update request status to 'transferred'

        Returns:
            Summary of transfers
        """
        from core_platform.repositories.finance import (
            CrossUtilizationRequestRepository,
            CrossUtilizationAllocationRepository
        )

        request_repo = CrossUtilizationRequestRepository(self.session)
        alloc_repo = CrossUtilizationAllocationRepository(self.session)

        # Get request and allocations
        request = await request_repo.get_by_id(request_id)
        allocations = await alloc_repo.find_by_request(request_id)

        if not allocations:
            raise ValidationException("No allocations found for transfer")

        # Determine recipient
        recipient_budget = await self._get_or_create_recipient_budget(
            department_id=request.requesting_entity_id,
            fiscal_year=datetime.now().year,
            budget_type='capex',
            created_by=transferred_by
        )

        total_transferred = Decimal(0)
        transfer_details = []

        for allocation in allocations:
            # Get donor budget
            donor_budget = await self.budget_repo.get_by_id(allocation.donor_budget_id)

            # Validate (optional - might already be validated)
            if donor_budget.available_amount < allocation.allocated_amount:
                logger.warning(
                    f"⚠️  Insufficient budget in {donor_budget.description}: "
                    f"Available={donor_budget.available_amount}, "
                    f"Needed={allocation.allocated_amount}. "
                    f"Proceeding anyway (validation should happen earlier)"
                )

            # Execute transfer
            donor_budget.available_amount -= allocation.allocated_amount
            donor_budget.spent_amount += allocation.allocated_amount
            donor_budget.updated_by = transferred_by
            donor_budget.updated_at = datetime.utcnow()

            recipient_budget.total_budget += allocation.allocated_amount
            recipient_budget.available_amount += allocation.allocated_amount
            recipient_budget.updated_by = transferred_by
            recipient_budget.updated_at = datetime.utcnow()

            # Update allocation
            allocation.status = 'transferred'
            allocation.updated_by = transferred_by
            allocation.updated_at = datetime.utcnow()

            # Record transaction
            await self._record_transaction(
                donor_budget=donor_budget,
                recipient_budget=recipient_budget,
                amount=allocation.allocated_amount,
                allocation_id=allocation.id,
                transferred_by=transferred_by
            )

            total_transferred += allocation.allocated_amount
            transfer_details.append({
                'from': donor_budget.description or f"Budget {donor_budget.id}",
                'to': recipient_budget.description or f"Dept {request.requesting_entity_id}",
                'amount': float(allocation.allocated_amount)
            })

        # Update request
        request.status = 'transferred'
        request.transferred_at = datetime.utcnow()
        request.updated_by = transferred_by

        await self.session.flush()

        logger.info(
            f"💰 Budget Transfer Summary: "
            f"Request={request_id}, "
            f"Total=₹{total_transferred:,.2f}, "
            f"Transfers={len(transfer_details)}"
        )

        return {
            'request_id': str(request_id),
            'total_transferred': float(total_transferred),
            'transfer_count': len(transfer_details),
            'details': transfer_details
        }

    async def _get_or_create_recipient_budget(
        self,
        department_id: UUID,
        fiscal_year: int,
        budget_type: str,
        created_by: UUID
    ) -> BudgetAllocation:
        """Get or create budget allocation for recipient department."""
        # Try to find existing
        budget = await self.budget_repo.find_by_department_and_year(
            department_id=department_id,
            fiscal_year=fiscal_year,
            budget_type=budget_type
        )

        if not budget:
            # Create new
            budget = BudgetAllocation(
                account_id=...,  # Get from request
                department_id=department_id,
                fiscal_year=fiscal_year,
                budget_type=budget_type,
                total_budget=Decimal(0),
                allocated_amount=Decimal(0),
                spent_amount=Decimal(0),
                category='cross_util_received',
                description=f"Cross-utilization received - FY{fiscal_year}",
                is_active=True,
                created_by=created_by,
                updated_by=created_by
            )
            self.session.add(budget)
            await self.session.flush()

        return budget

    async def _record_transaction(
        self,
        donor_budget: BudgetAllocation,
        recipient_budget: BudgetAllocation,
        amount: Decimal,
        allocation_id: UUID,
        transferred_by: UUID
    ) -> None:
        """Record budget transfer in audit trail (future: budget_transactions table)"""
        logger.info(
            f"📝 Budget Transfer: "
            f"From={donor_budget.id} ({donor_budget.description}), "
            f"To={recipient_budget.id} ({recipient_budget.description}), "
            f"Amount=₹{amount:,.2f}, "
            f"By={transferred_by}"
        )

        # TODO: Create budget_transaction records when table exists
        # See: CROSS_UTIL_BUDGET_ALLOCATION_LONG_TERM_SOLUTION.md
```

---

## 🎨 UI Updates Required

### **1. After Allocation Save - Show Success**

**File:** `apps/admin/app/[slug]/finance/capex/cross-utilization/[id]/CrossUtilRequestDetail.tsx`

**Current:** Just shows "✓ Saved X allocations"

**Enhanced:**
```tsx
{allocations.length > 0 && (
  <div className="p-4 rounded-lg border border-green-200 bg-green-50 space-y-2">
    <div className="flex items-center gap-2">
      <CheckCircle className="h-5 w-5 text-green-600" />
      <span className="text-sm font-semibold text-green-800">
        Allocations Saved Successfully
      </span>
    </div>

    <div className="text-sm text-green-700">
      ✓ {allocations.length} source(s) allocated
      <br />
      ✓ Total: {request.total_allocated} L
      <br />
      ✓ Status: {request.status === 'transferred' ? 'Budgets Transferred ✅' : 'Pending Transfer'}
    </div>

    {request.status === 'transferred' && (
      <div className="text-xs text-muted-foreground pt-2 border-t border-green-200">
        Budget has been transferred to the requesting department.
        Proposal workflow will now continue to standard approvals.
      </div>
    )}
  </div>
)}
```

---

### **2. Workflow Steps Panel - Show Transfer Status**

**File:** `apps/admin/src/features/workflow/ui/WorkflowVerticalStepsPanel.tsx`

**Add to Cross-Util Metadata Display:**
```tsx
{step.context.metadata.is_cross_util_step && (
  <div className="bg-amber-50 ...">
    {/* Existing content */}

    {/* Add Transfer Status */}
    {step.status === 'completed' && step.result?.transfer_status && (
      <div className="col-span-2 pt-2 border-t border-amber-200">
        <div className="flex items-center gap-2">
          <CheckCircle className="h-4 w-4 text-green-600" />
          <span className="text-sm font-medium text-green-700">
            Budget Transferred: {step.result.total_transferred} L
          </span>
        </div>
        <div className="text-xs text-muted-foreground mt-1">
          From {step.result.transfer_count} source(s) to requesting department
        </div>
      </div>
    )}
  </div>
)}
```

---

## 📊 Data Flow Diagram

```
┌─────────────────────────────────────────────────────────────┐
│ SPG Allocates from AOP Projects                             │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│ INPUT:                                                      │
│  - request_id: e2f93bf7-...                                │
│  - allocations: [                                           │
│      { aop_project_id: "abc...", allocated_amount: 500 },  │
│      { aop_project_id: "def...", allocated_amount: 100 }   │
│    ]                                                        │
│                                                             │
│ PROCESS:                                                    │
│  1. Find/Create BudgetAllocation for each AOP project      │
│  2. Create CrossUtilizationAllocation records              │
│  3. Update request.total_allocated = 600                   │
│  4. Validate: 600 >= requested_amount?                     │
│                                                             │
│ IF VALID (600 >= 600):                                     │
│  5. ✅ Complete SPG workflow step                          │
│  6. ✅ Execute budget transfer:                            │
│      a. Deduct 500 from donor1.available_amount            │
│      b. Deduct 100 from donor2.available_amount            │
│      c. Add 600 to recipient.available_amount              │
│      d. Update allocation.status → 'transferred'           │
│  7. ✅ Update request.status → 'transferred'               │
│  8. ✅ Resume proposal workflow                            │
│      a. Update proposal.budget_status → 'sufficient'       │
│      b. Signal workflow to continue                        │
│      c. Trigger standard approval chain                    │
│                                                             │
│ OUTPUT:                                                     │
│  - SPG step: completed                                     │
│  - Cross-util request: transferred                         │
│  - Budgets: moved                                          │
│  - Proposal workflow: proceeding to CEO/GM approval        │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

---

## 🚀 Implementation Phases

### **Phase 1: Minimal (Demo-Ready) - 2 hours**
**Goal:** SPG allocation completes the step and shows success

1. ✅ After `allocate_from_projects`, complete SPG workflow step
2. ✅ Update request status to 'allocated'
3. ✅ Show success message in UI
4. ⏸️  NO actual budget transfer (manual/later)
5. ⏸️  NO automatic workflow resume (manual)

**Code:**
```python
# In allocate_from_projects(), at the end:
if should_auto_complete_spg:
    # Find SPG step
    from core_platform.repositories.workflow.workflow_step import WorkflowStepRepository
    step_repo = WorkflowStepRepository(self.session)

    # Simple query: find step by step_id pattern
    from sqlalchemy import select, and_
    from core_platform.entities.workflow.workflow_step import WorkflowStep

    stmt = select(WorkflowStep).where(
        and_(
            WorkflowStep.step_id == 'cross_util_spg',
            WorkflowStep.context['metadata']['cross_util_request_id'].astext == str(request_id)
        )
    )
    result = await self.session.execute(stmt)
    spg_step = result.scalar_one_or_none()

    if spg_step:
        spg_step.status = 'completed'
        spg_step.completed_by = allocated_by
        spg_step.completed_at = datetime.utcnow()
        spg_step.result = {
            'allocations_count': len(created_allocations),
            'total_allocated': float(total_allocated)
        }
        logger.info(f"✅ Completed SPG workflow step")
```

---

### **Phase 2: Budget Transfer - 4 hours**
**Goal:** Actually move budgets between allocations

1. Implement `BudgetTransferService.transfer_for_cross_util()`
2. Deduct from donor budgets
3. Add to recipient budget
4. Update allocation statuses
5. Create audit logs

---

### **Phase 3: Workflow Resume - 3 hours**
**Goal:** Automatically continue to standard approvals

1. Update proposal.budget_status = 'sufficient'
2. Signal/trigger workflow continuation
3. Create standard approval steps (CEO/GM/etc)
4. Send notifications

---

### **Phase 4: Full Integration - 2 hours**
**Goal:** End-to-end automated flow

1. Connect all pieces
2. Handle edge cases
3. Error recovery
4. Testing

---

## ⚙️ Configuration

### **Feature Flags**
```python
# In playbook configuration or environment
CROSS_UTIL_AUTO_TRANSFER = True/False
CROSS_UTIL_AUTO_RESUME_WORKFLOW = True/False
CROSS_UTIL_REQUIRE_SOURCE_HOD_APPROVAL = True/False
```

### **For Demo:**
```python
CROSS_UTIL_AUTO_TRANSFER = False  # Manual for now
CROSS_UTIL_AUTO_RESUME_WORKFLOW = False  # Manual for now
CROSS_UTIL_REQUIRE_SOURCE_HOD_APPROVAL = False  # Skip complexity
```

### **For Production:**
```python
CROSS_UTIL_AUTO_TRANSFER = True
CROSS_UTIL_AUTO_RESUME_WORKFLOW = True
CROSS_UTIL_REQUIRE_SOURCE_HOD_APPROVAL = True  # Full flow
```

---

## 🧪 Testing Strategy

### **Manual Test for Demo:**
1. Create proposal with shortfall
2. Submit (creates cross-util request)
3. HOD step (skip or auto-complete)
4. SPG allocates from AOP projects
5. **Manually check:**
   - SPG step marked completed?
   - Allocations visible in UI?
   - Request status updated?
6. **Manually trigger** next workflow step

### **Automated Tests (Post-Demo):**
```python
async def test_spg_allocation_completes_step():
    """Test that SPG allocation completes the workflow step"""
    # Create request, allocations
    # Call allocate_from_projects
    # Assert: step.status == 'completed'

async def test_budget_transfer_execution():
    """Test budget transfer deducts and adds correctly"""
    # Setup budgets
    # Execute transfer
    # Assert: donor decreased, recipient increased

async def test_workflow_resumes_after_transfer():
    """Test proposal workflow continues after cross-util"""
    # Complete cross-util
    # Assert: next workflow step created
    # Assert: proposal status updated
```

---

## 📝 TODO Checklist

### Immediate (For Next Demo Session)
- [ ] Implement Phase 1: Auto-complete SPG step when allocations saved
- [ ] Update UI to show "Step Completed" status
- [ ] Add basic logging for tracking

### Short-term (Next Sprint)
- [ ] Implement Phase 2: Budget transfer service
- [ ] Add budget transfer UI display
- [ ] Create audit trail logging

### Medium-term (Within Month)
- [ ] Implement Phase 3: Workflow resume automation
- [ ] Add proposal status updates
- [ ] Create notification system

### Long-term (See CROSS_UTIL_BUDGET_ALLOCATION_LONG_TERM_SOLUTION.md)
- [ ] Full budget allocation system
- [ ] Budget reservations
- [ ] Transaction ledger
- [ ] Source HOD approvals (full flow)

---

## 🎯 Decision Points

### **Question 1: Auto-Transfer or Manual?**
**Options:**
- **Auto**: Transfer immediately after SPG allocation
- **Manual**: Admin/SPG triggers transfer separately

**Recommendation for Demo:** Auto-transfer (simpler UX)
**Recommendation for Production:** Manual with approval (safer)

### **Question 2: Workflow Resume - Auto or Manual?**
**Options:**
- **Auto**: Automatically create next approval step
- **Manual**: User manually submits for approval after cross-util

**Recommendation for Demo:** Auto (seamless flow)
**Recommendation for Production:** Auto with notification

### **Question 3: Source HOD Approvals?**
**Options:**
- **Skip (Demo)**: SPG allocation is final
- **Full Flow (Production)**: Each source HOD must approve

**Recommendation for Demo:** Skip
**Recommendation for Production:** Implement full flow

---

## 📚 Related Documentation

- `CROSS_UTIL_GMR_EXACT_FLOW.md` - Complete business flow
- `CROSS_UTIL_BUDGET_ALLOCATION_LONG_TERM_SOLUTION.md` - Budget system design
- `CROSS_UTIL_ACTUAL_FLOW.md` - Detailed workflow steps

---

**End of Document**

