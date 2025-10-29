# Internal Cross-Utilization - Complete Flow Design

**Created:** October 28, 2025
**Purpose:** Design discussion and implementation plan for internal cross-utilization
**Related:** CROSS_UTIL_GMR_EXACT_FLOW.md, CROSS_UTIL_SPG_ALLOCATION_INTEGRATION.md

---

## 🎯 What is Internal Cross-Utilization?

**Definition:** Budget reallocation within the SAME department, from one AOP project to another.

**Example:**
- **IT Department** has 3 AOP projects:
  - Project A (Server Upgrade): ₹15L allocated
  - Project B (Network Infra): ₹10L allocated
  - Project C (Cloud Migration): ₹8L allocated
  - **Total Department Budget**: ₹33L

- **New Proposal:** Database Modernization - ₹20L needed
- **Issue:** No single project has ₹20L, but department total (₹33L) > ₹20L
- **Solution:** Pull budget from multiple projects within IT department

---

## 🔄 Complete Internal Cross-Util Flow

### **STEP 1: Initiator Creates Proposal with Shortfall**

**Scenario:**
```
User (IT Manager) creates proposal:
  - Name: "Database Modernization"
  - Amount: ₹20,00,000 (20L)
  - Category: Budgeted
  - AOP Project: (None selected, or selected but insufficient)
  - Department: IT
```

**System Checks Budget:**
```python
# Backend calculates:
required = 20L (proposal.amount)
available = sum(IT dept AOP projects planned - allocated - spent)
available = 15L + 10L + 8L = 33L (total IT budget)

# But wait! This is department TOTAL, not AVAILABLE
# Need to check: How much is UNALLOCATED in each project?

# More accurate:
Project A: Planned 15L, Allocated 12L → Available: 3L
Project B: Planned 10L, Allocated 8L → Available: 2L
Project C: Planned 8L, Allocated 0L → Available: 8L
Total Available: 13L

shortfall = 20L - 13L = 7L

# BUT - if user wants to pull from PLANNED (not just available):
# They can reallocate from any project even if partially allocated
# This is a BUSINESS DECISION
```

**Question 1: What budget can be pulled for internal cross-util?**

**Option A: Only Available (Unallocated) Budget**
```
Can only pull: 3L + 2L + 8L = 13L
Shortfall still exists: Need 7L more
Result: Internal cross-util NOT sufficient, need External
```

**Option B: Any Planned Budget (Even if Allocated)**
```
Can pull from: 15L + 10L + 8L = 33L total
Result: Internal cross-util IS sufficient
Note: Other proposals using those projects would be affected
```

**Option C: Hybrid - Unallocated + Committed but not Spent**
```
Can pull: available + committed (but not yet spent)
More flexible than A, safer than B
```

**👉 DECISION NEEDED: Which option for demo?**

My Recommendation: **Option A for demo** (simpler, safer)

---

### **STEP 2: Initiator Selects Type**

**UI: BudgetShortfallAlert Component** (Already exists!)

```tsx
<BudgetShortfallAlert
  shortfall={7 * 100000}  // 7L in smallest unit
  available={13 * 100000}
  required={20 * 100000}
  selectedType={crossUtilType}
  onTypeChange={(type) => setCrossUtilType(type)}
/>
```

**User Selects:** ○ Internal ● External

**If Internal Selected:** Show InternalProjectSelector

---

### **STEP 3: Initiator Selects Projects (Internal Only)**

**UI: InternalProjectSelector Component** (Already exists!)

```tsx
<InternalProjectSelector
  departmentId={proposal.department_id}
  fiscalYear={proposal.fiscal_year}
  requiredAmount={shortfall}  // 7L
  value={selectedProjects}
  onChange={(selections) => setSelectedProjects(selections)}
/>
```

**Displays:**
```
┌──────────────────────────────────────────────┐
│ Select Budget Sources (Same Department)      │
├──────────────────────────────────────────────┤
│ Total: ₹0 / ₹7L                             │
├──────────────────────────────────────────────┤
│                                              │
│ ☑ Project A (Server Upgrade)                │
│   Available: ₹3L                             │
│   Allocate: [₹3L______] (max: ₹3L)          │
│                                              │
│ ☑ Project B (Network Infra)                 │
│   Available: ₹2L                             │
│   Allocate: [₹2L______] (max: ₹2L)          │
│                                              │
│ ☑ Project C (Cloud Migration)               │
│   Available: ₹8L                             │
│   Allocate: [₹2L______] (max: ₹8L)          │
│                                              │
├──────────────────────────────────────────────┤
│ Total Selected: ₹7L / ₹7L ✅                │
│                                              │
│         [Cancel]  [Continue]                 │
└──────────────────────────────────────────────┘
```

**Validation:**
- Total selected MUST equal shortfall (₹7L)
- Cannot exceed available budget of any project
- At least 1 project must be selected

**Data Captured:**
```typescript
cross_util_initiator_selections: [
  { project_id: "abc...", project_name: "Project A", amount: 300000 },
  { project_id: "def...", project_name: "Project B", amount: 200000 },
  { project_id: "ghi...", project_name: "Project C", amount: 200000 }
]
```

---

### **STEP 4: Proposal Submission with Internal Cross-Util**

**Frontend Sends:**
```json
{
  "name": "Database Modernization",
  "amount": 2000000,
  "department_id": "...",
  "cross_util_type": "internal",
  "cross_util_initiator_selections": [
    {"project_id": "abc...", "project_name": "Project A", "amount": 300000},
    {"project_id": "def...", "project_name": "Project B", "amount": 200000},
    {"project_id": "ghi...", "project_name": "Project C", "amount": 200000}
  ]
}
```

**Backend Receives and Creates:**

1. **CapEx Proposal**
2. **CrossUtilizationRequest**
3. **CrossUtilizationAllocations** (from initiator selections)
4. **Workflow with HOD step**

**Key Difference from External:**
- **Internal:** Allocations created UPFRONT from initiator's selections
- **External:** Allocations created LATER by SPG

---

### **STEP 5: Backend Processing**

**File:** `api_gateway/routers/finance/capex/proposal.py`
**Current Code (External only):** Lines 874-923

**Need to Add: Internal Cross-Util Handling**

```python
# In submit_proposal(), after proposal creation:

cross_util_request_id = None
if proposal.cross_util_type == 'internal':
    logger.info(f"🔄 Creating CrossUtilizationRequest for INTERNAL cross-util")

    # Get initiator selections from submission_data
    initiator_selections = submission_data.get('cross_util_initiator_selections', [])

    if not initiator_selections:
        raise ValidationException(
            "cross_util_initiator_selections required for internal cross-util"
        )

    # Calculate shortfall
    budget_checker = BudgetCheckHelper(session)
    budget_status = await budget_checker.check_proposal_budget(proposal.id)

    # Create cross-util request
    cross_util_request = CrossUtilizationRequest(
        id=uuid4(),
        account_id=current_user.account_id,
        workspace_id=proposal.workspace_id,
        playbook_id=proposal.playbook_id,
        triggering_entity_type='CapExProposal',
        triggering_entity_id=proposal.id,
        requesting_entity_type='Department',
        requesting_entity_id=proposal.department_id,
        type='internal',
        requested_amount=budget_status.shortfall,
        total_allocated=Decimal('0.00'),
        status='draft',
        justification=f"Internal cross-utilization for proposal: {proposal.name}",
        initiated_by=current_user.id
    )

    session.add(cross_util_request)
    await session.flush()
    cross_util_request_id = cross_util_request.id

    # Create allocations from initiator's selections
    from core_platform.services.finance.cross_utilization_service import CrossUtilizationService
    cross_util_service = CrossUtilizationService(session)

    # Convert selections to allocations format
    allocations = [
        {
            'aop_project_id': sel['project_id'],
            'allocated_amount': sel['amount']
        }
        for sel in initiator_selections
    ]

    # Save allocations (this creates CrossUtilizationAllocation records)
    await cross_util_service.allocate_from_projects(
        request_id=cross_util_request_id,
        account_id=current_user.account_id,
        project_allocations=allocations,
        allocated_by=current_user.id  # Initiator created these
    )

    # Update status to 'submitted' (ready for HOD review)
    cross_util_request.status = 'submitted'

    logger.info(
        f"✅ Created internal cross-util request {cross_util_request_id} "
        f"with {len(allocations)} initiator selections"
    )

elif proposal.cross_util_type == 'external':
    # Existing external flow...
```

---

### **STEP 6: Workflow Creation**

**Workflow Steps for Internal Cross-Util:**

```
1. HOD Approval (Review Initiator's Selections)
   - Can edit amounts
   - Can change projects
   - Can approve/reject

2. (Optional) SPG Approval - IF HOD's total < requested
   - SPG adds more sources
   - Submits for approval

3. Standard Approval Chain (GM/VP/EVP/CEO based on amount)
   - After cross-util completes
```

**Workflow Metadata:**
```python
# HOD Step metadata
{
    "step_id": "cross_util_hod",
    "step_name": "HOD: Review Budget Sources",
    "type": "approval",
    "level_order": 0,
    "business_role_code": "HOD",
    "business_role_name": "Head of Department",
    "is_cross_util_step": True,
    "cross_util_action": "review_internal_allocations",
    "cross_util_request_id": str(cross_util_request_id),
    "cross_util_type": "internal",
    "initiator_selections_count": len(initiator_selections),
    "required_amount": float(shortfall),
    "description": "HOD reviews initiator's project selections for internal cross-utilization"
}

# SPG Step metadata (conditional - only if HOD total < requested)
{
    "step_id": "cross_util_spg",
    "step_name": "SPG: Allocate Remaining Budget",
    "type": "approval",
    "level_order": 1,
    "business_role_code": "SPG",
    "is_cross_util_step": True,
    "cross_util_action": "allocate_remaining_sources",
    "cross_util_request_id": str(cross_util_request_id),
    "required_amount": float(shortfall),
    "allocated_by_hod": float(hod_allocated),
    "remaining_shortfall": float(remaining),
    "description": "SPG allocates remaining budget from other projects"
}
```

---

## 🎨 UI/UX Flow (Step by Step)

### **Screen 1: Proposal Form - Budget Check**

**When:** User enters amount and blurs the amount field

**Action:**
```typescript
// Check budget availability
const checkBudget = async () => {
  const response = await fetchClient(
    `/finance/budget-check/proposal?department_id=${departmentId}&amount=${amount}&fiscal_year=${fiscalYear}`
  );

  const { available, shortfall } = response.data;

  if (shortfall > 0) {
    setShowBudgetAlert(true);
    setShortfallAmount(shortfall);
  }
};
```

**Displays:**
```tsx
{shortfall > 0 && (
  <BudgetShortfallAlert
    shortfall={shortfall}
    available={available}
    required={amount}
    selectedType={crossUtilType}
    onTypeChange={setCrossUtilType}
  />
)}
```

---

### **Screen 2: Internal Project Selection (if selected)**

**When:** User selects "Internal" cross-utilization

**Shows:**
```tsx
{crossUtilType === 'internal' && (
  <InternalProjectSelector
    departmentId={departmentId}
    fiscalYear={fiscalYear}
    requiredAmount={shortfall}
    value={initiatorSelections}
    onChange={setInitiatorSelections}
  />
)}
```

**Validation Before Submit:**
```typescript
if (crossUtilType === 'internal') {
  const totalSelected = initiatorSelections.reduce((sum, s) => sum + s.amount, 0);

  if (Math.abs(totalSelected - shortfall) > 0.01) {
    showError("You must allocate exactly the shortfall amount");
    return;
  }

  if (initiatorSelections.length === 0) {
    showError("Please select at least one project");
    return;
  }
}
```

---

### **Screen 3: HOD Approval (Workflow Step)**

**When:** HOD receives the proposal in their approvals queue

**What HOD Sees:**

```
┌─────────────────────────────────────────────────────────┐
│ Proposal: Database Modernization                        │
│ Amount: ₹20L                                            │
│ Status: Pending HOD Approval (Cross-Utilization)        │
├─────────────────────────────────────────────────────────┤
│ 🔄 INTERNAL CROSS-UTILIZATION REQUIRED                  │
├─────────────────────────────────────────────────────────┤
│ Department Budget Check:                                │
│   Required:   ₹20L                                      │
│   Available:  ₹13L (from unallocated budgets)          │
│   Shortfall:  ₹7L                                       │
│                                                         │
│ Initiator's Budget Allocation:                         │
│                                                         │
│ ✓ Project A (Server Upgrade)                           │
│   Available: ₹3L                                        │
│   Allocated: [₹3L______] ← HOD can edit                │
│   [Change Project ▼]                                    │
│                                                         │
│ ✓ Project B (Network Infra)                            │
│   Available: ₹2L                                        │
│   Allocated: [₹2L______] ← HOD can edit                │
│   [Change Project ▼]                                    │
│                                                         │
│ ✓ Project C (Cloud Migration)                          │
│   Available: ₹8L                                        │
│   Allocated: [₹2L______] ← HOD can edit                │
│   [Change Project ▼]  [Remove ×]                        │
│                                                         │
│ [+ Add Another Project]                                 │
│                                                         │
├─────────────────────────────────────────────────────────┤
│ Total: ₹7L / ₹7L ✅                                     │
│                                                         │
│ Comments (Optional):                                    │
│ ┌─────────────────────────────────────────────────────┐ │
│ │ Approving budget reallocation as justified...      │ │
│ └─────────────────────────────────────────────────────┘ │
│                                                         │
│                    [Reject]  [Approve]                  │
└─────────────────────────────────────────────────────────┘
```

**HOD Actions:**
1. **Review** initiator's selections
2. **Edit amounts** (e.g., take ₹5L from Project C instead of ₹2L)
3. **Change projects** (e.g., use Project D instead of Project A)
4. **Add/remove** projects
5. **Approve** or **Reject**

**Validation:**
```typescript
// HOD must allocate exactly the shortfall
if (totalHodAllocated === shortfall) {
  // ✅ Can approve
  // No SPG needed (unless configured)
  nextStep = "standard_approval_chain"
} else if (totalHodAllocated < shortfall) {
  // ⚠️ Still short
  // Forward to SPG to handle remaining
  nextStep = "spg_allocate_remaining"
} else {
  // ❌ Error
  showError("Cannot exceed shortfall amount")
}
```

---

### **STEP 7: What Happens After HOD Approves?**

**Scenario A: HOD Allocated Full Amount (₹7L)**
```
HOD Action: Approve with allocations = ₹7L
System Response:
  ✅ Mark HOD step as completed
  ✅ Update cross-util request status: 'approved'
  ✅ Execute budget transfer
  ✅ Update proposal budget status: 'sufficient'
  ✅ Continue to standard approval chain (GM/VP/etc)
```

**Scenario B: HOD Allocated Partial (₹5L, still need ₹2L)**
```
HOD Action: Approve with allocations = ₹5L
System Response:
  ✅ Mark HOD step as completed
  ✅ Create SPG step: "Allocate remaining ₹2L"
  ⏸️  Workflow pauses, waiting for SPG
```

**Scenario C: HOD Rejects**
```
HOD Action: Reject
System Response:
  ❌ Mark HOD step as failed
  ❌ Update cross-util request status: 'rejected'
  ❌ Update proposal status: 'rejected' (or 'on_hold')
  📧 Notify initiator
```

---

## 🏗️ Implementation Tasks

### **Backend Tasks**

#### **Task 1: Handle Internal Cross-Util in Proposal Submission** (2h)

**File:** `api_gateway/routers/finance/capex/proposal.py`
**Method:** `submit_proposal()`

**Current:** Only handles external cross-util (lines 874-923)

**Add:**
```python
# Before the external cross-util block:
if proposal.cross_util_type == 'internal':
    # Create request
    # Create allocations from initiator selections
    # Update status to 'submitted'
```

**Detailed Code:**
```python
cross_util_request_id = None

# Handle INTERNAL cross-utilization
if proposal.cross_util_type == 'internal':
    logger.info(f"🔄 Creating CrossUtilizationRequest for INTERNAL cross-util")

    from core_platform.entities.finance.cross_utilization_request import CrossUtilizationRequest
    from core_platform.services.finance.cross_utilization_service import CrossUtilizationService
    from core_platform.services.finance.capex.helpers.budget_check_helper import BudgetCheckHelper
    from uuid import uuid4
    from decimal import Decimal

    # Get initiator selections
    initiator_selections = submission_data.get('cross_util_initiator_selections', [])

    if not initiator_selections or len(initiator_selections) == 0:
        handler.error_response(
            message="cross_util_initiator_selections required for internal cross-utilization",
            code="MISSING_SELECTIONS",
            status_code=400
        )

    # Calculate shortfall
    budget_checker = BudgetCheckHelper(session)
    budget_status = await budget_checker.check_proposal_budget(proposal.id)

    # Validate selections total matches shortfall
    total_selected = sum(Decimal(str(sel.get('amount', 0))) for sel in initiator_selections)

    if abs(total_selected - budget_status.shortfall) > Decimal('0.01'):
        handler.error_response(
            message=(
                f"Selection total (₹{total_selected:,.2f}) must equal "
                f"shortfall (₹{budget_status.shortfall:,.2f})"
            ),
            code="ALLOCATION_MISMATCH",
            status_code=400
        )

    # Create cross-util request
    cross_util_request = CrossUtilizationRequest(
        id=uuid4(),
        account_id=current_user.account_id,
        workspace_id=proposal.workspace_id,
        playbook_id=proposal.playbook_id,
        triggering_entity_type='CapExProposal',
        triggering_entity_id=proposal.id,
        requesting_entity_type='Department',
        requesting_entity_id=proposal.department_id,
        type='internal',
        requested_amount=budget_status.shortfall,
        total_allocated=Decimal('0.00'),
        status='draft',
        justification=f"Internal cross-utilization for proposal: {proposal.name}",
        initiated_by=current_user.id
    )

    session.add(cross_util_request)
    await session.flush()
    cross_util_request_id = cross_util_request.id

    # Create allocations from initiator's selections
    cross_util_service = CrossUtilizationService(session)

    # Convert to format expected by allocate_from_projects
    project_allocations = [
        {
            'aop_project_id': sel['project_id'],
            'allocated_amount': sel['amount']
        }
        for sel in initiator_selections
    ]

    # Create allocation records
    await cross_util_service.allocate_from_projects(
        request_id=cross_util_request_id,
        account_id=current_user.account_id,
        project_allocations=project_allocations,
        allocated_by=current_user.id
    )

    # Update status to 'submitted' (ready for HOD review)
    cross_util_request.status = 'submitted'

    logger.info(
        f"✅ Created internal cross-util request {cross_util_request_id} "
        f"with {len(initiator_selections)} initiator selections, "
        f"Total: ₹{total_selected:,.2f}"
    )

# Handle EXTERNAL cross-utilization
elif proposal.cross_util_type == 'external':
    # Existing code...
```

---

#### **Task 2: Create HOD Workflow Step for Internal** (1h)

**File:** `core_platform/services/finance/capex/workflow_resolution_service.py`

**Current:** Only creates HOD + SPG steps for external (lines 340-370)

**Add: Internal Cross-Util Steps**

```python
# In _build_workflow_definition_for_temporal():

if is_internal_cross_util:
    # Step 1: HOD reviews initiator's selections
    approval_steps.insert(0, {
        "step_id": "cross_util_hod_review",
        "step_name": "HOD: Review Internal Budget Allocation",
        "type": "approval",
        "level_order": 0,
        "business_role_code": "HOD",
        "business_role_name": "Head of Department",
        "is_cross_util_step": True,
        "cross_util_action": "review_internal_allocations",
        "cross_util_type": "internal",
        "cross_util_request_id": str(cross_util_request_id),
        "required_amount": float(budget_shortfall),
        "initiator_selections": initiator_selections_summary,
        "description": "HOD reviews and can edit initiator's budget source selections"
    })

    # Step 2: SPG (conditional - only if HOD allocated < required)
    # This will be dynamically added based on HOD's decision
```

---

#### **Task 3: HOD Approval Action - Review & Edit** (3h)

**File:** `core_platform/services/finance/cross_utilization_service.py` (NEW METHOD)

```python
async def hod_review_internal_allocations(
    self,
    request_id: UUID,
    hod_reviewed_allocations: List[Dict[str, Any]],
    action: str,  # 'approve' or 'reject'
    hod_user_id: UUID,
    comments: Optional[str] = None
) -> ServiceResult:
    """
    HOD reviews internal cross-util allocations (created by initiator).

    Can:
    - Approve as-is
    - Edit amounts
    - Change projects
    - Add/remove projects
    - Reject

    Args:
        request_id: CrossUtilizationRequest ID
        hod_reviewed_allocations: HOD's edited allocations
        action: 'approve' or 'reject'
        hod_user_id: HOD making the decision
        comments: Optional comments

    Returns:
        ServiceResult with next steps
    """
    request = await self.request_repo.get_by_id(request_id)

    if not request:
        raise ResourceNotFoundException(f"Request {request_id} not found")

    if action == 'reject':
        # Reject the cross-util request
        request.status = 'rejected'
        request.rejected_by = hod_user_id
        request.rejected_at = datetime.utcnow()
        request.rejection_reason = comments

        # Delete existing allocations (initiator's selections)
        await self.allocation_repo.delete_by_request(request_id)

        # Mark workflow step as failed
        await self._fail_hod_step(request_id, hod_user_id, comments)

        # Update proposal status
        proposal = await self._get_proposal(request.triggering_entity_id)
        proposal.status = 'rejected'

        logger.info(f"❌ HOD rejected internal cross-util request {request_id}")

        return ServiceResult.success_result(
            data={'status': 'rejected'},
            message="Cross-utilization request rejected"
        )

    # APPROVE - with possible edits

    # Delete old allocations (initiator's)
    await self.allocation_repo.delete_by_request(request_id)

    # Create new allocations (HOD's reviewed version)
    total_allocated = Decimal(0)
    created_allocations = []

    for alloc_data in hod_reviewed_allocations:
        # Same logic as allocate_from_projects
        # Create CrossUtilizationAllocation records
        allocation = await self._create_allocation(
            request_id=request_id,
            aop_project_id=alloc_data['aop_project_id'],
            allocated_amount=alloc_data['allocated_amount'],
            allocated_by=hod_user_id
        )
        created_allocations.append(allocation)
        total_allocated += allocation.allocated_amount

    # Update request
    request.total_allocated = total_allocated
    request.hod_approved_by = hod_user_id
    request.hod_approved_at = datetime.utcnow()

    # Calculate remaining shortfall
    shortfall = max(Decimal(0), request.requested_amount - total_allocated)

    # Determine next step
    if shortfall == 0:
        # ✅ Fully allocated by HOD
        request.status = 'allocated'

        # Complete HOD step
        await self._complete_hod_step(request_id, hod_user_id)

        # Execute budget transfer
        await self.execute_budget_transfer(request_id, hod_user_id)

        # Resume proposal workflow (to standard approvals)
        await self._resume_proposal_workflow(
            proposal_id=request.triggering_entity_id,
            request_id=request_id
        )

        next_step = "standard_approval_chain"

    else:
        # ⚠️ Still short - need SPG
        request.status = 'pending_spg_allocation'

        # Complete HOD step (partial allocation)
        await self._complete_hod_step(request_id, hod_user_id, partial=True)

        # Create SPG step dynamically
        await self._create_spg_step(
            request_id=request_id,
            remaining_shortfall=shortfall
        )

        next_step = "spg_allocation"

    await self.session.flush()

    logger.info(
        f"✅ HOD approved internal cross-util: "
        f"Allocated={total_allocated}, Shortfall={shortfall}, "
        f"Next={next_step}"
    )

    return ServiceResult.success_result(
        data={
            'request_id': str(request_id),
            'total_allocated': float(total_allocated),
            'shortfall': float(shortfall),
            'next_step': next_step,
            'status': request.status
        },
        message="HOD approval processed"
    )
```

---

## 🔀 Flow Comparison: Internal vs External

### **Internal Cross-Utilization:**
```
1. Initiator creates proposal (shortfall detected)
2. Initiator selects type: Internal
3. ✅ Initiator selects projects from SAME department
4. Proposal submitted with selections
5. Backend creates request + allocations
6. HOD reviews (can edit selections)
7. IF HOD approves full amount:
     → Transfer budgets
     → Continue to standard approvals
   ELSE IF HOD approves partial:
     → SPG handles remaining
     → Then continue
   ELSE:
     → Reject proposal
```

### **External Cross-Utilization:**
```
1. Initiator creates proposal (shortfall detected)
2. Initiator selects type: External
3. ❌ NO project selection by initiator
4. Proposal submitted with justification only
5. Backend creates request (no allocations yet)
6. HOD reviews and approves (just approves concept)
7. ✅ SPG selects projects from ALL departments
8. SPG submits selections
9. Source HODs approve (optional)
10. SPG final approval
11. Transfer budgets
12. Continue to standard approvals
```

---

## 🎯 Key Differences

| Aspect | Internal | External |
|--------|----------|----------|
| **Initiator Role** | Selects specific projects | Provides justification only |
| **Project Source** | Same department only | Any department |
| **HOD Role** | Reviews & can edit selections | Approves concept, doesn't select |
| **SPG Role** | Only if HOD partial allocation | Always handles project selection |
| **Complexity** | Lower (1 department) | Higher (multiple departments) |
| **Approval Levels** | HOD → (SPG if needed) → Standard | HOD → SPG → Source HODs → SPG Final → Standard |

---

## 💡 Design Decisions Needed

### **Decision 1: Can HOD select from different departments?**

**For Internal Cross-Util:**
- ✅ Option A: HOD can only select from SAME department (follows definition)
- ❌ Option B: HOD can select from any department (becomes like external)

**Recommendation:** Option A - Keep internal truly internal

---

### **Decision 2: What if HOD can't fulfill even partially?**

**Options:**
1. **Force reject** - HOD must reject if can't fulfill
2. **Auto-convert to external** - System converts to external cross-util
3. **Allow ₹0 approval** - HOD approves with ₹0, all goes to SPG

**Recommendation:** Option 1 for demo (cleaner)

---

### **Decision 3: SPG involvement in internal?**

**Scenarios where SPG needed:**
1. HOD allocated less than shortfall
2. HOD wants second opinion
3. Amount threshold (e.g., > ₹10L needs SPG even for internal)

**For Demo:**
- ✅ Simple: Only if HOD allocated < shortfall
- ❌ Complex: Always require SPG approval

**Recommendation:** Simple for demo

---

### **Decision 4: Budget transfer timing?**

**Options:**
1. **Immediate after HOD approval** (if full amount)
2. **After SPG approval** (if SPG involved)
3. **Manual trigger** (safer for demo)

**Recommendation:** Immediate if full, after SPG if partial

---

## 📋 Implementation Checklist

### **Phase 1: Basic Internal Flow** (4-5 hours)

#### Backend:
- [ ] Handle `cross_util_type='internal'` in proposal submission
- [ ] Create cross-util request for internal type
- [ ] Save initiator selections as allocations
- [ ] Create HOD workflow step with internal metadata
- [ ] Implement `hod_review_internal_allocations` service method
- [ ] Add API endpoint: `/cross-utilization/{id}/hod-review`
- [ ] Handle full vs partial allocation logic
- [ ] Auto-transfer if HOD approves full amount

#### Frontend:
- [ ] Budget check when amount changes (already exists?)
- [ ] Show BudgetShortfallAlert (already exists)
- [ ] InternalProjectSelector integration in proposal form
- [ ] Save selections in form state
- [ ] Submit selections with proposal
- [ ] HOD review UI (new page/component)
- [ ] Show initiator selections to HOD
- [ ] Allow HOD to edit/change projects
- [ ] Approve/reject actions

---

### **Phase 2: HOD Review UI** (3-4 hours)

**New Component:** `apps/admin/src/features/finance/cross-utilization/ui/HodReviewInternal.tsx`

```tsx
interface HodReviewInternalProps {
  requestId: string;
  workflowStepId: string;
}

export const HodReviewInternal = ({ requestId, workflowStepId }: HodReviewInternalProps) => {
  const { data } = useFetchCrossUtilRequest(requestId);
  const [allocations, setAllocations] = useState([]);
  const hodReviewMutation = useHodReviewInternal();

  // Load initiator's selections
  useEffect(() => {
    if (data?.allocations) {
      setAllocations(data.allocations);
    }
  }, [data]);

  const handleApprove = async () => {
    await hodReviewMutation.mutateAsync({
      requestId,
      allocations,
      action: 'approve'
    });
  };

  return (
    <div>
      {/* Show initiator selections */}
      {/* Allow editing */}
      {/* Show totals */}
      {/* Approve/Reject buttons */}
    </div>
  );
};
```

---

### **Phase 3: SPG Handling Partial** (2-3 hours)

- [ ] Detect when HOD allocated < requested
- [ ] Create SPG step dynamically
- [ ] SPG UI to handle remaining amount
- [ ] Combine HOD allocations + SPG allocations
- [ ] Final approval and transfer

---

## 🚀 Recommended Implementation Approach

### **For Today's Session:**

Let's implement **Phase 1 - Backend Only** to get the data flow working:

1. **Backend: Handle internal in proposal submission** (1.5h)
2. **Backend: Create HOD review method** (1.5h)
3. **Test with API calls** (Postman/curl)
4. **Frontend tomorrow** (or next session)

### **Next Session:**

1. **Frontend: Integrate components in proposal form**
2. **Frontend: Create HOD review UI**
3. **End-to-end testing**

---

## ❓ Questions for Discussion

1. **Should we implement internal cross-util now, or after demo?**
2. **Do you want full flow (with SPG fallback) or simple flow (HOD only)?**
3. **Should HOD be able to change projects, or only amounts?**
4. **Auto-transfer after HOD approval, or manual?**
5. **What validation should happen for HOD edits?**

**Let me know your preferences and I'll start implementing!** 🚀

