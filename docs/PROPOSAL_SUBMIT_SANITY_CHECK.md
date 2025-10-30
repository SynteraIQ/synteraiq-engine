# Proposal Submit - Complete Sanity Check 🔍

**Date:** 2025-10-30  
**Purpose:** Trace complete flow for proposal submission  
**Status:** Verification in progress

---

## 🎯 Test Scenario

**User:** Rajesh Kumar (Employee, AERO Department)  
**Action:** Creates and submits a CapEx proposal  
**Amount:** ₹50 Lakhs (5000000 absolute)  
**Project:** MLCP (has ₹200L available)  
**Expected:** Simple approval flow (no cross-util needed)

---

## 📊 Step-by-Step Flow

### Step 1: User Fills Proposal Form (Frontend)

**File:** `src/features/proposals/ui/FormProposal.tsx`

**User enters:**
```json
{
  "name": "New Parking Equipment",
  "description": "Equipment for parking facility",
  "department_id": "aero-dept-uuid",
  "aop_project_id": "mlcp-project-uuid",
  "amount": 50,  // In Lakhs
  "amount_unit": "L",
  "fiscal_year": 2025,
  "priority": "Medium",
  "category": "budgeted",
  "justification": "Required for capacity increase"
}
```

**Frontend checks:**
- ✅ Form validation passes
- ✅ Amount converted: 50L → 5000000 absolute
- ✅ Department auto-detected or selected
- ✅ AOP project has ₹200L available
- ✅ No shortfall (50L < 200L)
- ✅ cross_util_type = "none"

---

### Step 2: Save as Draft (Optional)

**API:** `POST /api/v1/finance/capex/proposals`  
**File:** `api_gateway/routers/finance/capex/proposal.py`

**Request:**
```json
{
  "name": "New Parking Equipment",
  "amount": 5000000,
  "department_id": "uuid",
  "aop_project_id": "uuid",
  "fiscal_year": 2025,
  "cross_util_type": "none",
  "status": "draft"
}
```

**What happens:**
1. Router validates request
2. Creates `CapExProposal` entity
3. Status = "draft"
4. **NO workflow created**
5. **NO budget reserved**
6. Saves to database
7. Returns proposal

**Verification Points:**
- [ ] Proposal created with ID
- [ ] Status = "draft"
- [ ] workflow_run_id = null
- [ ] No budget movements
- [ ] No workflow steps

---

### Step 3: Submit Proposal

**API:** `POST /api/v1/finance/capex/proposals/{proposal_id}/submit`  
**File:** `api_gateway/routers/finance/capex/proposal.py` → `CapExProposalService.submit_proposal()`

**Router delegates to service:**
```python
# api_gateway/routers/finance/capex/proposal.py
service_result = await handler.execute_service(
    service_class=CapExProposalService,
    method_name="submit_proposal",
    proposal_id=proposal_id
)
```

---

### Step 4: CapExProposalService.submit_proposal()

**File:** `core_platform/services/finance/capex/proposal_service.py`

**What happens (in order):**

#### 4.1 Load Proposal
```python
proposal = await self._proposal_repo.get_by_id(proposal_id)
if not proposal:
    return ServiceResult.error_result("Proposal not found")
```

**Check:**
- [ ] Proposal loaded
- [ ] Has all required fields

---

#### 4.2 Idempotency Check
```python
if proposal.status == 'pending_approval' and proposal.workflow_run_id:
    logger.info(f"Proposal {proposal_id} already submitted")
    return ServiceResult.success_result(
        message="Proposal already submitted",
        data={"workflow_run_id": str(proposal.workflow_run_id)}
    )
```

**Check:**
- [ ] Prevents duplicate submissions
- [ ] Returns existing workflow if already submitted

---

#### 4.3 Status Transition Validation
```python
is_valid, error = self._validate_status_transition(
    current_status=proposal.status,
    new_status='pending_approval'
)
if not is_valid:
    return ServiceResult.error_result(error)
```

**Valid transitions:**
```python
VALID_STATUS_TRANSITIONS = {
    'draft': ['pending_approval', 'cancelled'],
    'pending_approval': ['approved', 'rejected', 'cancelled'],
    'approved': ['closed', 'cancelled'],
    'rejected': ['draft'],  # Can resubmit
    'cancelled': [],
    'closed': []
}
```

**Check:**
- [ ] draft → pending_approval is valid
- [ ] Prevents invalid transitions

---

#### 4.4 Auto-Generate Proposal Number
```python
if not proposal.proposal_no or proposal.proposal_no.startswith('TEMP-'):
    proposal.proposal_no = await self._generate_proposal_number(
        department_id=proposal.department_id,
        fiscal_year=proposal.fiscal_year
    )
```

**Format:** `{DEPT_CODE}-{YYYY}-{XXX}`  
**Example:** `AERO-2025-001`

**Logic:**
```python
# Get department code
dept = await dept_repo.get_by_id(department_id)
dept_code = dept.code.upper()  # "AERO"

# Count existing proposals for this dept + year
pattern = f"{dept_code}-{year}-%"
count = await session.execute(
    select(func.count(CapExProposal.id)).where(
        CapExProposal.proposal_no.like(pattern)
    )
)
sequence = count + 1  # Next number

proposal_no = f"{dept_code}-{year}-{sequence:03d}"  # AERO-2025-001
```

**Check:**
- [ ] Department has code field populated
- [ ] Proposal number generated correctly
- [ ] Format: DEPT-YYYY-NNN
- [ ] No duplicates

---

#### 4.5 Handle Cross-Utilization (if needed)

**For our test:** cross_util_type = "none", so this is **SKIPPED**

**Check:**
- [ ] No cross-util request created
- [ ] No initiator selections saved

---

#### 4.6 Reserve Budget (Non Cross-Util Proposals)

**File:** `proposal_service.py` → `_reserve_proposal_budget()`

**Logic:**
```python
# Get department budget allocation for this fiscal year
budget_alloc = await self._get_department_budget_allocation(
    department_id=proposal.department_id,
    fiscal_year=proposal.fiscal_year
)

if not budget_alloc:
    logger.error("No budget allocation found")
    return ServiceResult.error_result("Budget allocation not found")

# Reserve budget using BudgetTrackingService
budget_service = BudgetTrackingService(self.session)
reserve_result = await budget_service.reserve_budget(
    budget_allocation_id=budget_alloc.id,
    entity_type='CapExProposal',
    entity_id=proposal.id,
    amount=proposal.amount,
    reserved_by=proposal.created_by,
    reason=f"Budget reserved for proposal {proposal.proposal_no}"
)
```

**BudgetTrackingService.reserve_budget():**
```python
# Check availability
if budget_allocation.available_budget < amount:
    return ServiceResult.error_result("Insufficient budget")

# Create reservation
reservation = BudgetReservation(
    budget_allocation_id=budget_allocation_id,
    reservation_type='proposal',
    entity_type=entity_type,
    entity_id=entity_id,
    amount=amount,
    status='active',
    reserved_by=reserved_by
)
session.add(reservation)

# Update budget allocation
budget_allocation.reserved += amount
# available_budget is calculated: total - allocated - reserved

# Create audit trail
movement = CapExBudgetMovement(
    proposal_id=entity_id,
    movement_type='reserve',
    amount=amount,
    before_reserved=old_reserved,
    after_reserved=new_reserved,
    before_available=old_available,
    after_available=new_available,
    performed_by=reserved_by,
    reason=reason
)
session.add(movement)
```

**Check:**
- [ ] Budget allocation exists for AERO dept, FY 2025
- [ ] Available budget >= ₹50L
- [ ] BudgetReservation record created
  - reservation_type = 'proposal'
  - entity_type = 'CapExProposal'
  - entity_id = proposal.id
  - amount = 5000000
  - status = 'active'
- [ ] budget_allocation.reserved += 5000000
- [ ] budget_allocation.available_budget = 200L - 50L = 150L
- [ ] CapExBudgetMovement created:
  - movement_type = 'reserve'
  - before_reserved = 0
  - after_reserved = 5000000
  - before_available = 20000000
  - after_available = 15000000

---

#### 4.7 Resolve Workflow Definition

**File:** `proposal_service.py` → `_resolve_and_create_workflow()`  
**Delegates to:** `WorkflowResolutionService.resolve_capex_workflow()`

**File:** `core_platform/services/finance/capex/workflow_resolution_service.py`

**Logic:**
```python
# Get approval matrix
matrix = await self._get_approval_matrix(
    department_id=proposal.department_id,
    fiscal_year=proposal.fiscal_year
)

# Generate steps based on proposal amount and cross-util
steps = []

# 1. Initiator Submit (auto-complete)
steps.append({
    "id": "initiator_submit",
    "name": "Initiator: Submit Proposal",
    "type": "system",
    "agent_type": "entity",
    "inputs": {
        "operation": "validate",
        "entity_type": "CapExProposal",
        "entity_id": str(proposal.id),
        "auto_complete": True
    },
    "status": "completed",
    "metadata": { "auto_completed": True }
})

# 2. For non-cross-util: Standard approval steps based on amount
# Amount = ₹50L (5000000)

for level in matrix.approval_levels:
    # Filter levels that apply
    if level.get('applies_to') == 'cross_util_only':
        continue  # Skip cross-util only levels
    
    if proposal.amount >= level['min_amount']:
        if level['max_amount'] is None or proposal.amount <= level['max_amount']:
            steps.append({
                "id": f"approval_level_{level['level']}",
                "name": f"{level['business_role_code']}: Approve Proposal",
                "type": "approval",
                "agent_type": "approval",
                "inputs": {
                    "entity_type": "CapExProposal",
                    "entity_id": str(proposal.id),
                    "business_role_code": level['business_role_code'],
                    "action": "approve_proposal",
                    "amount_threshold": proposal.amount
                },
                "status": "not_started",
                "metadata": {
                    "level_order": level['level'],
                    "business_role_name": level.get('business_role_name'),
                    "amount_threshold": float(proposal.amount),
                    "sla_hours": level.get('sla_hours')
                }
            })

# Renumber steps
for idx, step in enumerate(steps, start=1):
    step['sequence'] = idx
```

**For ₹50L proposal with standard matrix:**
```
Level 1: HOD (0 - 5Cr) → ✓ Applies
Level 2: GM (0 - 10Cr) → ✓ Applies  
Level 3: VP (50L - 15Cr) → ✓ Applies (50L is exactly at min)
Level 4: CEO (>15Cr) → ✗ Doesn't apply
```

**Expected Steps:**
```
1. Initiator Submit (completed)
2. HOD Approval (pending)
3. GM Approval (pending)
4. VP Approval (pending)
```

**Check:**
- [ ] Approval matrix fetched
- [ ] Steps generated correctly
- [ ] Each step has: agent_type, inputs
- [ ] Sequence numbers correct
- [ ] No duplicate steps

---

#### 4.8 Create WorkflowDefinition

```python
workflow_def = WorkflowDefinition(
    account_id=account_id,
    workspace_id=workspace_id,
    playbook_id=playbook_id,
    name=f"CapEx Proposal: {proposal.proposal_no}",
    description=f"Approval workflow for {proposal.name}",
    workflow_type='capex_proposal',
    workflow_flavor='programmatic',  # Not visual
    ui_definition=None,  # No React Flow JSON
    definition_json={"steps": steps},
    entity_type='CapExProposal',
    entity_id=proposal.id,
    created_by=proposal.created_by
)
session.add(workflow_def)
await session.flush()
```

**Check:**
- [ ] WorkflowDefinition created
- [ ] workflow_type = 'capex_proposal'
- [ ] workflow_flavor = 'programmatic'
- [ ] ui_definition = null
- [ ] definition_json has all steps
- [ ] entity_type/entity_id link to proposal

---

#### 4.9 Execute Workflow (Temporal)

**File:** `proposal_service.py` → `_execute_workflow()`  
**Delegates to:** `WorkflowExecutionService.execute_workflow()`

**File:** `core_platform/services/workflow/execution/workflow_executor.py`

**Logic:**
```python
# Start Temporal workflow
workflow_handle = await temporal_client.start_workflow(
    workflow='UniversalWorkflow.run',
    workflow_id=f"capex-proposal-{proposal_id}",
    task_queue=WORKFLOW_TASK_QUEUE,
    args=[{
        "workflow_definition_id": str(workflow_def.id),
        "workflow_type": "capex_proposal",
        "entity_type": "CapExProposal",
        "entity_id": str(proposal.id),
        "steps": steps,
        "context": {
            "proposal_id": str(proposal.id),
            "amount": float(proposal.amount),
            "department_id": str(proposal.department_id)
        }
    }]
)

# Create WorkflowRun
workflow_run = WorkflowRun(
    workflow_definition_id=workflow_def.id,
    workflow_id=workflow_handle.id,
    run_id=workflow_handle.run_id,
    status='running',
    entity_type='CapExProposal',
    entity_id=proposal.id
)
session.add(workflow_run)
await session.flush()

# Create StepRun for each step
for step in steps:
    step_run = StepRun(
        workflow_run_id=workflow_run.id,
        step_id=step['id'],
        step_name=step['name'],
        step_type=step['type'],
        sequence=step['sequence'],
        status=step.get('status', 'not_started'),
        context=step
    )
    session.add(step_run)
```

**Temporal Workflow (UniversalWorkflow):**
```python
# flow/temporal/workflows/universal_workflow.py

async def run(self, workflow_input: Dict[str, Any]):
    workflow_id = workflow.info().workflow_id
    steps = workflow_input['steps']
    
    for step in steps:
        # Step 1: Initiator Submit (auto-complete)
        if step.get('status') == 'completed':
            logger.info(f"Step {step['id']} already completed")
            continue
        
        # Step 2+: Approval steps
        if step['type'] == 'approval':
            # Wait for approval signal
            decision = await workflow.wait_condition(
                lambda: approval_received_for_step(step['id'])
            )
            
            if decision == 'approved':
                # Execute approval activity
                await workflow.execute_activity(
                    'handle_approval_decision_activity',
                    args=[{
                        "entity_type": "CapExProposal",
                        "entity_id": proposal_id,
                        "step_id": step['id'],
                        "business_role_code": step['inputs']['business_role_code']
                    }]
                )
            elif decision == 'rejected':
                # Execute rejection activity
                await workflow.execute_activity(
                    'handle_rejection_decision_activity',
                    args=[...]
                )
                break  # Stop workflow
```

**Check:**
- [ ] Temporal workflow started
- [ ] workflow_id = "capex-proposal-{uuid}"
- [ ] WorkflowRun created
- [ ] workflow_run.workflow_id = Temporal workflow ID
- [ ] workflow_run.status = 'running'
- [ ] StepRun created for each step
- [ ] Step 1 status = 'completed'
- [ ] Steps 2-4 status = 'not_started'

---

#### 4.10 Update Proposal

```python
proposal.status = 'pending_approval'
proposal.workflow_run_id = workflow_run.id
proposal.submitted_at = datetime.utcnow()
proposal.submitted_by = current_user.id
```

**Check:**
- [ ] proposal.status = 'pending_approval'
- [ ] proposal.workflow_run_id set
- [ ] proposal.submitted_at set
- [ ] proposal.submitted_by set

---

#### 4.11 Create Audit Trail

```python
movement = CapExBudgetMovement(
    proposal_id=proposal.id,
    movement_type='create',
    to_entity_type='CapExProposal',
    to_entity_id=proposal.id,
    amount=proposal.amount,
    currency='Lacs',  # Should be absolute value
    fiscal_year=proposal.fiscal_year,
    performed_by=current_user.id,
    reason="Proposal submitted",
    context={
        "proposal_no": proposal.proposal_no,
        "proposal_name": proposal.name,
        "amount": float(proposal.amount)
    }
)
session.add(movement)
```

**Check:**
- [ ] CapExBudgetMovement created
- [ ] movement_type = 'create'
- [ ] Amount correct
- [ ] Performed by set

---

### Step 5: Database Commit

**ServiceHandler commits transaction:**
```python
# api_gateway/dependencies/service_handler.py
await self.session.commit()
```

**Check:**
- [ ] All entities committed
- [ ] No rollback
- [ ] No database errors

---

### Step 6: Frontend Receives Response

**Response:**
```json
{
  "success": true,
  "message": "Proposal submitted successfully",
  "data": {
    "proposal_id": "uuid",
    "proposal_no": "AERO-2025-001",
    "status": "pending_approval",
    "workflow_run_id": "uuid",
    "workflow_id": "capex-proposal-uuid"
  }
}
```

**Frontend actions:**
```typescript
// Navigate to workflow view
router.push(`/${slug}/workflows/${workflow_run_id}`);

// Or show success message
toast.success('Proposal submitted successfully!');
```

**Check:**
- [ ] Success response received
- [ ] Contains workflow_run_id
- [ ] Frontend navigates or shows message

---

## 🗄️ Database State After Submit

### Tables Updated:

**1. capex_proposals:**
```sql
UPDATE capex_proposals SET
  proposal_no = 'AERO-2025-001',
  status = 'pending_approval',
  workflow_run_id = '{workflow_run_uuid}',
  submitted_at = NOW(),
  submitted_by = '{user_uuid}'
WHERE id = '{proposal_uuid}';
```

**2. budget_reservations:**
```sql
INSERT INTO budget_reservations (
  budget_allocation_id,
  reservation_type,
  entity_type,
  entity_id,
  amount,
  status,
  reserved_by
) VALUES (
  '{budget_alloc_uuid}',
  'proposal',
  'CapExProposal',
  '{proposal_uuid}',
  5000000,
  'active',
  '{user_uuid}'
);
```

**3. budget_allocations:**
```sql
UPDATE budget_allocations SET
  reserved = reserved + 5000000
WHERE id = '{budget_alloc_uuid}';

-- available_budget is computed: total - allocated_amount - reserved
-- Before: 20000000 - 0 - 0 = 20000000 (₹200L)
-- After:  20000000 - 0 - 5000000 = 15000000 (₹150L)
```

**4. capex_budget_movements:**
```sql
INSERT INTO capex_budget_movements (
  proposal_id,
  movement_type,
  amount,
  currency,
  performed_by,
  reason
) VALUES (
  '{proposal_uuid}',
  'reserve',
  5000000,
  'Lacs',
  '{user_uuid}',
  'Budget reserved for proposal AERO-2025-001'
);
```

**5. workflow_definitions:**
```sql
INSERT INTO workflow_definitions (
  name,
  workflow_type,
  workflow_flavor,
  entity_type,
  entity_id,
  definition_json
) VALUES (
  'CapEx Proposal: AERO-2025-001',
  'capex_proposal',
  'programmatic',
  'CapExProposal',
  '{proposal_uuid}',
  '{"steps": [...]}'
);
```

**6. workflow_runs:**
```sql
INSERT INTO workflow_runs (
  workflow_definition_id,
  workflow_id,
  run_id,
  status,
  entity_type,
  entity_id
) VALUES (
  '{workflow_def_uuid}',
  'capex-proposal-{uuid}',
  '{temporal_run_id}',
  'running',
  'CapExProposal',
  '{proposal_uuid}'
);
```

**7. step_runs:**
```sql
-- Step 1: Initiator Submit
INSERT INTO step_runs (
  workflow_run_id,
  step_id,
  step_name,
  step_type,
  sequence,
  status,
  context
) VALUES (
  '{workflow_run_uuid}',
  'initiator_submit',
  'Initiator: Submit Proposal',
  'system',
  1,
  'completed',
  '{...}'
);

-- Step 2: HOD Approval
INSERT INTO step_runs (
  workflow_run_id,
  step_id,
  step_name,
  step_type,
  sequence,
  status,
  context
) VALUES (
  '{workflow_run_uuid}',
  'approval_level_1',
  'HOD: Approve Proposal',
  'approval',
  2,
  'not_started',
  '{...}'
);

-- Step 3: GM Approval
-- Step 4: VP Approval
-- etc.
```

---

## ✅ Complete Verification Checklist

### Database Records:
- [ ] capex_proposals: status = 'pending_approval', workflow_run_id set
- [ ] budget_reservations: 1 record, status = 'active', amount = 5000000
- [ ] budget_allocations: reserved += 5000000, available reduced
- [ ] capex_budget_movements: 1 'reserve' record
- [ ] workflow_definitions: 1 record, type = 'capex_proposal'
- [ ] workflow_runs: 1 record, status = 'running'
- [ ] step_runs: 4 records (1 completed, 3 pending)

### Temporal:
- [ ] Workflow started in Temporal
- [ ] Workflow ID matches workflow_run.workflow_id
- [ ] Workflow is waiting on first approval step

### Business Logic:
- [ ] Proposal number auto-generated correctly
- [ ] Budget reserved (not allocated yet)
- [ ] Available budget reduced
- [ ] Workflow steps match approval matrix
- [ ] No cross-util steps (type = "none")
- [ ] Audit trail created

---

## 🔍 SQL Verification Queries

```sql
-- 1. Check proposal
SELECT 
  id, proposal_no, status, workflow_run_id, 
  amount, submitted_at, submitted_by
FROM capex_proposals 
WHERE id = '{proposal_uuid}';

-- Expected:
-- proposal_no = 'AERO-2025-001'
-- status = 'pending_approval'
-- workflow_run_id = not null
-- submitted_at = recent timestamp

-- 2. Check budget reservation
SELECT 
  br.reservation_type, br.entity_type, br.amount, br.status
FROM budget_reservations br
WHERE br.entity_id = '{proposal_uuid}';

-- Expected:
-- 1 row
-- reservation_type = 'proposal'
-- entity_type = 'CapExProposal'
-- amount = 5000000
-- status = 'active'

-- 3. Check budget allocation updated
SELECT 
  ba.total, ba.allocated_amount, ba.reserved, ba.available_budget
FROM budget_allocations ba
JOIN aop_projects ap ON ap.id = ba.aop_project_id
WHERE ap.project_no = 'MLCP';

-- Expected:
-- total = 20000000 (₹200L)
-- allocated_amount = 0
-- reserved = 5000000 (₹50L)
-- available_budget = 15000000 (₹150L)

-- 4. Check budget movement
SELECT 
  movement_type, amount, before_reserved, after_reserved,
  before_available, after_available, reason
FROM capex_budget_movements
WHERE proposal_id = '{proposal_uuid}'
ORDER BY performed_at;

-- Expected:
-- 1 row
-- movement_type = 'reserve'
-- amount = 5000000
-- before_reserved = 0
-- after_reserved = 5000000
-- before_available = 20000000
-- after_available = 15000000

-- 5. Check workflow definition
SELECT 
  id, name, workflow_type, workflow_flavor, 
  entity_type, entity_id, definition_json
FROM workflow_definitions
WHERE entity_id = '{proposal_uuid}';

-- Expected:
-- name = 'CapEx Proposal: AERO-2025-001'
-- workflow_type = 'capex_proposal'
-- workflow_flavor = 'programmatic'
-- definition_json has 4 steps

-- 6. Check workflow run
SELECT 
  workflow_id, run_id, status, entity_type, entity_id
FROM workflow_runs
WHERE entity_id = '{proposal_uuid}';

-- Expected:
-- workflow_id = 'capex-proposal-{uuid}'
-- status = 'running'
-- entity_type = 'CapExProposal'

-- 7. Check step runs
SELECT 
  step_id, step_name, step_type, sequence, status
FROM step_runs
WHERE workflow_run_id = '{workflow_run_uuid}'
ORDER BY sequence;

-- Expected:
-- 4 rows
-- Row 1: initiator_submit, status = 'completed'
-- Row 2: approval_level_1 (HOD), status = 'not_started'
-- Row 3: approval_level_2 (GM), status = 'not_started'
-- Row 4: approval_level_3 (VP), status = 'not_started'
```

---

## 🚨 Potential Issues to Check

### Issue 1: Department Code Missing
**Problem:** Department doesn't have code field  
**Impact:** Proposal number generation fails  
**Fix:** Ensure all departments have codes (AERO, IT, ENGG, etc.)

**SQL Check:**
```sql
SELECT id, name, code FROM departments WHERE code IS NULL OR code = '';
```

**Fix:**
```sql
UPDATE departments SET code = 'AERO' WHERE name = 'Aeronautical';
UPDATE departments SET code = 'IT' WHERE name = 'Information Technology';
-- etc.
```

---

### Issue 2: Budget Allocation Doesn't Exist
**Problem:** No budget allocation for AERO dept, FY 2025  
**Impact:** Budget reservation fails  
**Fix:** Upload AOP to auto-create budget allocations

**SQL Check:**
```sql
SELECT 
  ba.id, ap.name, ba.total, ba.available_budget
FROM budget_allocations ba
JOIN aop_projects ap ON ap.id = ba.aop_project_id
WHERE ba.fiscal_year = 2025 AND ba.budget_type = 'capex';
```

**Expected:** 1 row per AOP project uploaded

---

### Issue 3: Approval Matrix Missing
**Problem:** No approval matrix for FY 2025  
**Impact:** Workflow resolution fails  
**Fix:** Create approval matrix

**SQL Check:**
```sql
SELECT id, name, fiscal_year, approval_levels
FROM approval_matrices
WHERE fiscal_year = 2025;
```

**Fix:** See `docs/APPROVAL_MATRIX_SETUP_GUIDE.md`

---

### Issue 4: Temporal Worker Not Running
**Problem:** Temporal worker offline  
**Impact:** Workflow doesn't execute  
**Fix:** Start Temporal worker

**Check:**
```bash
ps aux | grep temporal_worker
```

**Fix:**
```bash
python -m flow.temporal.workers.main_worker
```

---

### Issue 5: created_by/updated_by Missing in CapExBudgetMovement
**Problem:** Migration didn't add columns  
**Impact:** Insert fails with "column does not exist"  
**Fix:** Already fixed! Database reset applied migration.

**SQL Verify:**
```sql
SELECT column_name FROM information_schema.columns 
WHERE table_name = 'capex_budget_movements' 
AND column_name IN ('created_by', 'updated_by');
```

**Expected:** 2 rows

---

## 🧪 End-to-End Test Plan

### Test 1: Simple Proposal (No Cross-Util)

**Setup:**
1. Department: AERO (code = 'AERO')
2. AOP uploaded: MLCP project (₹200L)
3. Budget allocation exists
4. Approval matrix configured
5. Temporal worker running

**Steps:**
1. Login as Rajesh Kumar
2. Create proposal:
   - Amount: ₹50L
   - Project: MLCP
3. Save as draft
4. Verify draft saved
5. Submit proposal
6. Verify:
   - Proposal number: AERO-2025-001
   - Status: pending_approval
   - Budget reserved: ₹50L
   - Available reduced: ₹200L → ₹150L
   - Workflow created
   - 4 steps visible
   - Step 1 completed
   - Steps 2-4 pending

**SQL Verification:**
Run all 7 queries above

**Expected Results:**
- ✅ Proposal submitted
- ✅ Budget reserved
- ✅ Workflow running
- ✅ Waiting for HOD approval

---

## 🎯 Next Steps After Verification

**If all checks pass:**
1. Test approval flow (HOD approves)
2. Test rejection flow (HOD rejects)
3. Test cross-util flows
4. Document any issues found

**If issues found:**
1. Document exact error
2. Share SQL query results
3. Share backend logs
4. I'll help debug immediately!

---

**READY FOR SANITY CHECK!** 🧪

Run the test and share results! 🚀

