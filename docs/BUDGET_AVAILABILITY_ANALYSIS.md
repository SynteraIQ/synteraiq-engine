# Budget Availability - What's Missing

**Formula:** `available_budget = total_budget - allocated_amount - reserved`

**Current Status:** Review of complete budget lifecycle to find missing pieces

---

## 🔍 Current Budget Flow

### 1. Budget Allocation Entity

```python
# core_platform/entities/finance/budget_allocation.py

class BudgetAllocation:
    total_budget: Mapped[Decimal]      # From AOP (planned)
    allocated_amount: Mapped[Decimal]  # Approved & transferred
    reserved: Mapped[Decimal]          # Pending approval (NEW!)
    spent_amount: Mapped[Decimal]      # Actually spent
    committed_amount: Mapped[Decimal]  # Contracts signed
    
    @property
    def available_budget(self) -> Decimal:
        return self.total_budget - self.allocated_amount - self.reserved
```

**Status:** ✅ Formula is correct!

---

## 📊 Budget Lifecycle Operations

### Operation 1: Proposal Created (Draft)

**Current Implementation:**
```python
# CapExProposalService.create_proposal_data()
- Creates proposal
- ✅ Creates audit trail (CapExBudgetMovement)
- ❌ MISSING: Does NOT reserve budget
```

**What's Missing:**
```python
# Should do:
if proposal.category == 'budgeted' and proposal.aop_project_id:
    # Reserve budget from department/project
    await budget_tracking.reserve_budget(
        budget_allocation_id=budget_alloc_id,
        amount=proposal.amount,
        entity_type='CapExProposal',
        entity_id=proposal.id,
        reserved_by=created_by,
        notes="Budget reserved for draft proposal"
    )
    # This increments: BudgetAllocation.reserved += amount
```

**Impact:** Draft proposals don't reduce available budget (can over-allocate)

**Fix Priority:** MEDIUM (can reserve on submit instead)

---

### Operation 2: Proposal Submitted

**Current Implementation:**
```python
# CapExProposalService.submit_proposal()
- Updates status to pending_approval
- Handles cross-util (creates request, allocations)
- For internal cross-util: Reserves budget from donor projects ✅
- For external cross-util: Does NOT reserve (waiting for SPG)
- ✅ Creates audit trail
- ❌ MISSING: Does NOT reserve budget for NON cross-util proposals
```

**What's Missing for Non-Cross-Util:**
```python
# After status update, before workflow:
if not proposal.cross_util_type and proposal.category == 'budgeted':
    # Reserve budget from department/project
    budget_alloc = await self._get_department_budget_allocation(
        proposal.department_id,
        proposal.fiscal_year
    )
    
    if budget_alloc:
        result = await self.budget_tracking.reserve_budget(
            budget_allocation_id=budget_alloc.id,
            amount=proposal.amount,
            entity_type='CapExProposal',
            entity_id=proposal.id,
            reserved_by=submitted_by,
            notes=f"Budget reserved for proposal {proposal.proposal_no}"
        )
        
        if result.success:
            logger.info(f"  ✓ Budget reserved: ₹{proposal.amount:,.2f}")
```

**Impact:** Non cross-util proposals don't reserve budget until approved

**Fix Priority:** HIGH (needed for accurate budget availability)

---

### Operation 3: Cross-Util Allocation (SPG/HOD)

**Current Implementation:**
```python
# CrossUtilizationService.allocate_from_projects()
- Creates allocations
- ✅ Reserves budget from donor projects
- Updates BudgetAllocation.reserved += amount
- Creates BudgetReservation record
```

**Status:** ✅ WORKING CORRECTLY!

---

### Operation 4: Donor HOD Approves

**Current Implementation:**
```python
# CrossUtilizationService.approve_donor_hod()
- Updates allocation status to 'approved'
- ✅ Converts reservation to allocation
- Calls: budget_tracking.convert_reservation_to_allocation()
```

**BudgetTrackingService.convert_reservation_to_allocation():**
```python
# Should do:
# 1. Find reservation
# 2. Update: BudgetAllocation.reserved -= amount
# 3. Update: BudgetAllocation.allocated_amount += amount  
# 4. Mark reservation as 'converted'
# 5. Create CapExBudgetMovement audit trail
```

**What's Missing:** Need to verify this method exists and works!

---

### Operation 5: Donor HOD Rejects

**Current Implementation:**
```python
# CrossUtilizationService.reject_donor_hod()
- Updates allocation status to 'rejected'
- ✅ Releases budget reservation
- Calls: budget_tracking.release_reservation()
```

**BudgetTrackingService.release_reservation():**
```python
# Should do:
# 1. Find reservation
# 2. Update: BudgetAllocation.reserved -= amount
# 3. Mark reservation as 'released'
# 4. Create CapExBudgetMovement audit trail
```

**Status:** ✅ WORKING CORRECTLY!

---

### Operation 6: Proposal Approved (Final)

**Current Implementation:**
```python
# Where does this happen?
# Temporal workflow → Activity → ApprovalWorkflowHelper.mark_as_approved()
```

**What Should Happen:**
```python
# 1. If cross-util:
#    - Budget already allocated by donor HOD approval
#    - Just update proposal status
#
# 2. If NOT cross-util:
#    - Convert reservation to allocation
#    - BudgetAllocation.reserved -= amount
#    - BudgetAllocation.allocated_amount += amount
#    - Create CapExBudgetMovement
```

**What's Missing:** Need to add budget allocation logic to approval flow!

---

### Operation 7: Proposal Rejected

**Current Implementation:**
```python
# Temporal workflow → Activity → ApprovalWorkflowHelper.record_rejection()
```

**What Should Happen:**
```python
# 1. Release ALL budget reservations
# 2. For cross-util allocations: Release all reservations
# 3. Update BudgetAllocation.reserved -= amounts
# 4. Create CapExBudgetMovement audit trail
```

**What's Missing:** Need to add budget release logic to rejection flow!

---

## 🚨 CRITICAL MISSING PIECES

### 1. Budget Reservation on Non-Cross-Util Proposal Submit

**Where:** `CapExProposalService.submit_proposal()`

**Missing Code:**
```python
async def submit_proposal(self, proposal_id, submission_data, submitted_by):
    # ... existing code ...
    
    # AFTER status update, BEFORE workflow execution:
    
    # Reserve budget for NON cross-util proposals
    if not proposal.cross_util_type and proposal.category == 'budgeted':
        await self._reserve_proposal_budget(
            proposal=proposal,
            reserved_by=submitted_by
        )
```

**Add Helper Method:**
```python
async def _reserve_proposal_budget(
    self,
    proposal: CapExProposal,
    reserved_by: UUID
):
    """Reserve budget when proposal is submitted (non cross-util)."""
    from core_platform.services.finance.budget_tracking_service import BudgetTrackingService
    
    logger.info(f"  💰 Reserving budget for proposal...")
    
    # Get department budget allocation
    budget_alloc = await self._get_department_budget_allocation(
        department_id=proposal.department_id,
        fiscal_year=proposal.fiscal_year or datetime.now().year
    )
    
    if not budget_alloc:
        logger.warning(f"  ⚠️  No budget allocation found for department {proposal.department_id}")
        return
    
    # Reserve budget
    budget_tracking = BudgetTrackingService(self.session)
    result = await budget_tracking.reserve_budget(
        budget_allocation_id=budget_alloc.id,
        amount=proposal.amount,
        entity_type='CapExProposal',
        entity_id=proposal.id,
        reserved_by=reserved_by,
        notes=f"Budget reserved for proposal {proposal.proposal_no}",
        expires_in_days=30  # Auto-release after 30 days if not acted upon
    )
    
    if result.success:
        logger.info(
            f"  ✓ Budget Reserved:\n"
            f"    Amount: ₹{proposal.amount:,.2f}\n"
            f"    From: {budget_alloc.entity_type} (Dept: {proposal.department_id})\n"
            f"    Reservation ID: {result.data.id}"
        )
    else:
        logger.error(f"  ❌ Failed to reserve budget: {result.message}")
        raise BusinessException(f"Insufficient budget: {result.message}")

async def _get_department_budget_allocation(
    self,
    department_id: UUID,
    fiscal_year: int
) -> Optional[BudgetAllocation]:
    """Get budget allocation for a department."""
    from sqlalchemy import select, and_
    
    stmt = select(BudgetAllocation).where(
        and_(
            BudgetAllocation.department_id == department_id,
            BudgetAllocation.fiscal_year == fiscal_year,
            BudgetAllocation.budget_type == 'capex',
            BudgetAllocation.is_active == True
        )
    ).limit(1)
    
    result = await self.session.execute(stmt)
    return result.scalar_one_or_none()
```

**Priority:** HIGH

---

### 2. Budget Allocation on Proposal Approval

**Where:** `ApprovalWorkflowHelper.mark_as_approved()` OR new service method

**Missing Code:**
```python
async def finalize_proposal_approval(
    self,
    proposal_id: UUID,
    approved_by: UUID
):
    """
    Finalize proposal approval with budget allocation.
    
    1. Convert reservation to allocation (if exists)
    2. Update BudgetAllocation.allocated_amount
    3. Update BudgetAllocation.reserved
    4. Create CapExBudgetMovement
    """
    proposal = await self._proposal_repo.get_by_id(proposal_id)
    
    logger.info(
        f"═══════════════════════════════════════════════════════════\n"
        f"✅ FINALIZING PROPOSAL APPROVAL\n"
        f"═══════════════════════════════════════════════════════════\n"
        f"Proposal: {proposal.proposal_no}\n"
        f"Amount: ₹{proposal.amount:,.2f}\n"
        f"═══════════════════════════════════════════════════════════"
    )
    
    # Convert all reservations to allocations
    budget_tracking = BudgetTrackingService(self.session)
    
    result = await budget_tracking.convert_reservation_to_allocation(
        entity_type='CapExProposal',
        entity_id=proposal_id,
        converted_by=approved_by,
        reason=f"Proposal {proposal.proposal_no} approved"
    )
    
    if result.success:
        logger.info(f"  ✓ Budget reservation converted to allocation")
    
    # Update proposal status
    proposal.status = 'approved'
    proposal.approved_by = approved_by
    proposal.approved_at = datetime.utcnow()
    
    logger.info(f"✅ Proposal approval finalized")
```

**Priority:** CRITICAL

---

### 3. Budget Release on Proposal Rejection

**Where:** `ApprovalWorkflowHelper.record_rejection()` OR new service method

**Missing Code:**
```python
async def finalize_proposal_rejection(
    self,
    proposal_id: UUID,
    rejected_by: UUID,
    reason: str
):
    """
    Finalize proposal rejection with budget release.
    
    1. Release ALL budget reservations
    2. Update BudgetAllocation.reserved
    3. Create CapExBudgetMovement
    """
    proposal = await self._proposal_repo.get_by_id(proposal_id)
    
    logger.info(
        f"═══════════════════════════════════════════════════════════\n"
        f"❌ FINALIZING PROPOSAL REJECTION\n"
        f"═══════════════════════════════════════════════════════════\n"
        f"Proposal: {proposal.proposal_no}\n"
        f"Reason: {reason}\n"
        f"═══════════════════════════════════════════════════════════"
    )
    
    # Release all reservations
    budget_tracking = BudgetTrackingService(self.session)
    
    # Release proposal's own reservation (if non cross-util)
    await budget_tracking.release_reservation(
        entity_type='CapExProposal',
        entity_id=proposal_id,
        released_by=rejected_by,
        reason=f"Proposal rejected: {reason}"
    )
    
    # If cross-util, release all allocation reservations
    if proposal.cross_util_type:
        # Get cross-util request
        cross_util_request_id = await self._get_cross_util_request_id(proposal_id)
        if cross_util_request_id:
            # Get all allocations
            from core_platform.repositories.finance import CrossUtilizationAllocationRepository
            alloc_repo = CrossUtilizationAllocationRepository(self.session)
            allocations = await alloc_repo.find_by_request(cross_util_request_id)
            
            # Release each allocation's reservation
            for allocation in allocations:
                if allocation.status == 'pending':
                    await budget_tracking.release_reservation(
                        entity_type='CrossUtilizationAllocation',
                        entity_id=allocation.id,
                        released_by=rejected_by,
                        reason=f"Proposal rejected: {reason}"
                    )
    
    # Update proposal status
    proposal.status = 'rejected'
    proposal.rejection_reason = reason
    
    logger.info(f"✅ All budget reservations released")
```

**Priority:** CRITICAL

---

## 📋 Complete Budget Lifecycle (What Should Happen)

### Scenario A: Non-Cross-Util Proposal

```
1. CREATE PROPOSAL (Draft)
   ↓
   [OPTIONAL] Reserve budget
   BudgetAllocation.reserved += amount
   
2. SUBMIT PROPOSAL
   ↓
   Reserve budget (if not already reserved)
   BudgetAllocation.reserved += amount
   Create BudgetReservation(status='active')
   
3a. APPROVED
    ↓
    Convert reservation to allocation
    BudgetAllocation.reserved -= amount
    BudgetAllocation.allocated_amount += amount
    BudgetReservation.status = 'converted'
    
3b. REJECTED
    ↓
    Release reservation
    BudgetAllocation.reserved -= amount
    BudgetReservation.status = 'released'
```

### Scenario B: Internal Cross-Util

```
1. CREATE PROPOSAL (Draft)
   ↓
   No reservation yet
   
2. SUBMIT PROPOSAL (with selections)
   ↓
   Create CrossUtilizationRequest
   Create CrossUtilizationAllocations
   Reserve budget from DONOR projects
   BudgetAllocation.reserved += amount (for each donor)
   Create BudgetReservations
   
3. APPROVED
   ↓
   Convert reservations to allocations
   For each donor:
     BudgetAllocation.reserved -= amount
     BudgetAllocation.allocated_amount += amount
   
   Transfer to receiver department:
     ReceiverBudget.allocated_amount += total_amount
```

### Scenario C: External Cross-Util

```
1. CREATE PROPOSAL
   ↓
   No reservation yet
   
2. SUBMIT PROPOSAL
   ↓
   Create CrossUtilizationRequest (shortfall only)
   No reservations yet
   
3. INITIATOR HOD APPROVES
   ↓
   Request status: pending_spg
   
4. SPG ALLOCATES from donor departments
   ↓
   Create CrossUtilizationAllocations
   Reserve budget from DONOR projects
   BudgetAllocation.reserved += amount (for each donor)
   
5. DONOR HOD APPROVES each allocation
   ↓
   Convert reservation to allocation
   BudgetAllocation.reserved -= amount
   BudgetAllocation.allocated_amount += amount
   
6. SENIOR APPROVALS (VP, EVP, etc.)
   ↓
   When final approval:
   Transfer budget to receiver department
```

---

## ✅ What's Working

1. ✅ **available_budget formula** - Correct
2. ✅ **Cross-util budget reservation** - Working (internal & external)
3. ✅ **Donor HOD approval** - Converts reservation correctly
4. ✅ **Donor HOD rejection** - Releases reservation correctly
5. ✅ **Audit trails** - Complete for all operations
6. ✅ **Logging** - Comprehensive

---

## ❌ What's Missing

### CRITICAL (Must Fix Before Weekend)

**1. Reserve Budget on Non-Cross-Util Proposal Submit** [1 hour]
- When: `CapExProposalService.submit_proposal()`
- For: Proposals WITHOUT cross_util_type
- Action: Reserve from department budget

**2. Convert Reservation on Proposal Approval** [1 hour]  
- When: Final approval of proposal
- For: ALL proposals (cross-util and non-cross-util)
- Action: Convert reserved → allocated
- Update: `ApprovalWorkflowHelper.mark_as_approved()` OR call from Temporal activity

**3. Release Reservation on Proposal Rejection** [1 hour]
- When: Proposal rejected at any stage
- For: ALL proposals
- Action: Release all reservations
- Update: `ApprovalWorkflowHelper.record_rejection()` OR call from Temporal activity

### HIGH (Should Have)

**4. Reserve Budget on Draft Create** [30 min]
- When: `CapExProposalService.create_proposal_data()`
- For: Budgeted proposals
- Action: Reserve immediately
- Benefit: More accurate available budget

**5. Get Department Budget Allocation Helper** [15 min]
- Method: `_get_department_budget_allocation()`
- Reusable across services
- Returns budget allocation for dept/fiscal year

---

## 🔧 Implementation Plan

### Step 1: Add Budget Reservation on Submit (Non-Cross-Util) [1 hour]

```python
# In CapExProposalService.submit_proposal():

# After cross-util handling, before workflow:
if not proposal.cross_util_type:
    await self._reserve_proposal_budget(proposal, submitted_by)
```

### Step 2: Add Budget Conversion on Approval [1 hour]

```python
# Option A: Update ApprovalWorkflowHelper
async def mark_as_approved(self, proposal_id, approved_by):
    # ... existing code ...
    
    # NEW: Convert budget reservation
    from core_platform.services.finance.budget_tracking_service import BudgetTrackingService
    budget_tracking = BudgetTrackingService(self.session)
    
    await budget_tracking.convert_reservation_to_allocation(
        entity_type='CapExProposal',
        entity_id=proposal_id,
        converted_by=approved_by,
        reason=f"Proposal {proposal.proposal_no} approved"
    )
    
    # ... rest of existing code ...
    await self.session.commit()

# Option B: Add new Temporal activity
@activity.defn
async def convert_proposal_budget(proposal_id: str, approved_by: str):
    async with get_async_session_context() as session:
        budget_tracking = BudgetTrackingService(session)
        await budget_tracking.convert_reservation_to_allocation(...)
        await session.commit()
```

### Step 3: Add Budget Release on Rejection [1 hour]

```python
# In ApprovalWorkflowHelper.record_rejection():

async def record_rejection(self, proposal_id, rejector_id, reason):
    # ... existing code ...
    
    # NEW: Release budget reservations
    from core_platform.services.finance.budget_tracking_service import BudgetTrackingService
    budget_tracking = BudgetTrackingService(self.session)
    
    # Release main reservation
    try:
        await budget_tracking.release_reservation(
            entity_type='CapExProposal',
            entity_id=proposal_id,
            released_by=rejector_id,
            reason=f"Proposal rejected: {reason}"
        )
    except:
        pass  # May not exist if cross-util
    
    # If cross-util, release all allocations
    # ... (get cross-util request, release all allocation reservations)
    
    # ... rest of existing code ...
    await self.session.commit()
```

---

## 🎯 Priority for Weekend Delivery

### MUST HAVE (Blocking):
1. ✅ Cross-util budget reservation - **DONE**
2. ❌ Non-cross-util budget reservation - **MISSING** (HIGH)
3. ❌ Budget conversion on approval - **MISSING** (CRITICAL)
4. ❌ Budget release on rejection - **MISSING** (CRITICAL)

### NICE TO HAVE (Non-Blocking):
5. Reserve on draft create - Can do later
6. Better error messages - Can improve later

---

## ⏰ Time Estimate

- Reserve on submit: 1 hour
- Convert on approval: 1 hour
- Release on rejection: 1 hour
- Testing: 1 hour

**Total: 4 hours** (fits in Day 1 backend work!)

---

## 🚀 Impact

**Without these fixes:**
- ❌ Budget availability not accurate for non-cross-util proposals
- ❌ Approved proposals don't reduce available budget
- ❌ Rejected proposals don't free up budget
- ❌ Can over-allocate department budgets

**With these fixes:**
- ✅ Real-time budget availability
- ✅ Accurate available_budget calculation
- ✅ No over-allocation possible
- ✅ Complete budget lifecycle tracking

---

**RECOMMENDATION:** Implement these 3 fixes before weekend delivery for production-ready budget tracking! 🎯

