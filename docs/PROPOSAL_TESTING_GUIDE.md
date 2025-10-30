# CapEx Proposal Testing Guide

**Status:** Ready for end-to-end testing  
**Goal:** Verify complete proposal flow (create → submit → approve)

---

## ✅ What's Been Implemented

### Backend Complete
- ✅ Clean architecture (Router → ServiceHandler → Service)
- ✅ Audit trails (CapExBudgetMovement on create & submit)
- ✅ Cross-util handling (internal & external)
- ✅ Budget tracking (reservations, allocations)
- ✅ Workflow resolution & execution
- ✅ Comprehensive verbose logging
- ✅ HOD approval endpoints (initiator & donor)

### Code Quality
- ✅ No router violations (NO DB queries, NO session.commit)
- ✅ All business logic in service layer
- ✅ ServiceResult pattern throughout
- ✅ Proper error handling
- ✅ Transaction management via ServiceHandler

---

## 🧪 Testing Scenarios

### Scenario 1: Simple Proposal (No Cross-Util)

**Step 1: Create Proposal**
```bash
curl -X POST http://localhost:8000/api/v1/finance/capex/proposals \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: multipart/form-data" \
  -F 'playbook_id=YOUR_PLAYBOOK_ID' \
  -F 'data={
    "name": "Test Proposal - Simple",
    "description": "Testing basic flow",
    "amount": 10000,
    "category": "budgeted",
    "priority": "medium",
    "department_id": "YOUR_DEPARTMENT_ID"
  }'
```

**Expected Response:**
```json
{
  "success": true,
  "data": {
    "proposal": {
      "id": "...",
      "proposal_no": "CAP-XXX",
      "status": "draft",
      "amount": 10000
    }
  }
}
```

**Verify:**
```sql
-- Proposal created
SELECT id, proposal_no, status, amount FROM capex_proposals 
WHERE id = 'PROPOSAL_ID';

-- Audit trail created
SELECT movement_type, reason, amount, context 
FROM capex_budget_movements 
WHERE proposal_id = 'PROPOSAL_ID' AND movement_type = 'create';
```

**Step 2: Submit Proposal**
```bash
curl -X POST http://localhost:8000/api/v1/finance/capex/proposals/PROPOSAL_ID/submit \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{}'
```

**Expected Response:**
```json
{
  "success": true,
  "data": {
    "proposal_id": "...",
    "workflow_run_id": "...",
    "status": "pending_approval",
    "workflow_triggered": true
  }
}
```

**Verify:**
```sql
-- Proposal submitted
SELECT id, status, workflow_run_id, submitted_by, submitted_at 
FROM capex_proposals 
WHERE id = 'PROPOSAL_ID';

-- Audit trail for submission
SELECT movement_type, reason, context 
FROM capex_budget_movements 
WHERE proposal_id = 'PROPOSAL_ID' AND movement_type = 'submit';

-- Workflow created
SELECT id, status FROM workflow_runs WHERE id = 'WORKFLOW_RUN_ID';

-- Workflow steps created
SELECT id, step_name, status, step_type 
FROM workflow_steps 
WHERE workflow_run_id = 'WORKFLOW_RUN_ID'
ORDER BY sequence;
```

---

### Scenario 2: Internal Cross-Utilization

**Step 1: Create Proposal**
```bash
curl -X POST http://localhost:8000/api/v1/finance/capex/proposals \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: multipart/form-data" \
  -F 'playbook_id=YOUR_PLAYBOOK_ID' \
  -F 'data={
    "name": "Test Proposal - Internal Cross-Util",
    "description": "Testing internal cross-util",
    "amount": 100000,
    "category": "budgeted",
    "department_id": "YOUR_DEPARTMENT_ID",
    "aop_project_id": "PROJECT_WITH_LOW_BUDGET",
    "cross_util_type": "internal"
  }'
```

**Step 2: Submit with Selections**
```bash
curl -X POST http://localhost:8000/api/v1/finance/capex/proposals/PROPOSAL_ID/submit \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "cross_util_initiator_selections": [
      {
        "project_id": "DONOR_PROJECT_1",
        "amount": 30000
      },
      {
        "project_id": "DONOR_PROJECT_2",
        "amount": 20000
      }
    ]
  }'
```

**Expected:**
- CrossUtilizationRequest created
- CrossUtilizationAllocations created (2)
- Budget reserved from donor projects
- Workflow includes cross-util steps

**Verify:**
```sql
-- Cross-util request created
SELECT id, type, requested_amount, total_allocated, status 
FROM cross_utilization_requests 
WHERE triggering_entity_id = 'PROPOSAL_ID';

-- Allocations created
SELECT id, donor_name, allocated_amount, status 
FROM cross_utilization_allocations 
WHERE request_id = 'CROSS_UTIL_REQUEST_ID';

-- Budget reserved
SELECT id, amount, status, entity_type, entity_id 
FROM budget_reservations 
WHERE entity_type = 'CrossUtilizationAllocation';

-- Workflow includes cross-util step
SELECT id, step_name, step_type, context 
FROM workflow_steps 
WHERE workflow_run_id = 'WORKFLOW_RUN_ID' 
  AND context::text LIKE '%cross_util%';
```

---

### Scenario 3: External Cross-Utilization

**Step 1: Create Proposal**
```bash
curl -X POST http://localhost:8000/api/v1/finance/capex/proposals \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: multipart/form-data" \
  -F 'playbook_id=YOUR_PLAYBOOK_ID' \
  -F 'data={
    "name": "Test Proposal - External Cross-Util",
    "description": "Testing external cross-util",
    "amount": 200000,
    "category": "budgeted",
    "department_id": "YOUR_DEPARTMENT_ID",
    "aop_project_id": "PROJECT_WITH_LOW_BUDGET"
  }'
```

**Step 2: Submit (External Auto-Detected)**
```bash
curl -X POST http://localhost:8000/api/v1/finance/capex/proposals/PROPOSAL_ID/submit \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{}'
```

**Expected:**
- CrossUtilizationRequest created with shortfall amount
- Workflow includes:
  - Initiator Submit (auto-complete)
  - Initiator HOD approval
  - SPG allocation (placeholder)
  - Donor HOD approvals (placeholder)
  - Senior approvals (VP, EVP, etc.)

**Step 3: Initiator HOD Approves**
```bash
curl -X POST http://localhost:8000/api/v1/finance/cross-utilization/REQUEST_ID/approve-initiator-hod \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "notes": "Approved for cross-utilization",
    "business_role": "HOD"
  }'
```

**Step 4: SPG Allocates**
```bash
curl -X POST http://localhost:8000/api/v1/finance/cross-utilization/REQUEST_ID/allocate-from-projects \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '[
    {
      "aop_project_id": "DONOR_DEPT_PROJECT_1",
      "allocated_amount": 100000
    },
    {
      "aop_project_id": "DONOR_DEPT_PROJECT_2",
      "allocated_amount": 100000
    }
  ]'
```

**Expected:**
- Allocations created
- Budget reserved from donor departments
- Donor HOD approval steps activated

**Step 5: Donor HOD Approves**
```bash
# For each allocation
curl -X POST http://localhost:8000/api/v1/finance/cross-utilization/allocations/ALLOCATION_ID/approve-donor-hod \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "notes": "Budget approved for transfer",
    "business_role": "HOD"
  }'
```

**Expected:**
- Reservation converted to allocation
- When all donors approve → Request status: 'approved_by_donors'
- Senior approvals proceed

**Verify:**
```sql
-- All allocations approved
SELECT id, donor_name, status, approved_by_donor_hod, approved_by_donor_hod_at 
FROM cross_utilization_allocations 
WHERE request_id = 'CROSS_UTIL_REQUEST_ID';

-- Reservations converted
SELECT id, status, converted_to_allocation_at 
FROM budget_reservations 
WHERE entity_type = 'CrossUtilizationAllocation';

-- Request ready for senior approvals
SELECT id, status, total_allocated 
FROM cross_utilization_requests 
WHERE id = 'CROSS_UTIL_REQUEST_ID';
```

---

## 🔍 Key Things to Verify

### 1. Architecture Compliance

**Check logs for violations:**
```bash
# Should see NO lines like this:
grep "CapExProposalRepository" api_gateway/routers/finance/capex/proposal.py
grep "session.commit()" api_gateway/routers/finance/capex/proposal.py
grep "session.execute()" api_gateway/routers/finance/capex/proposal.py
```

**Expected:** 0 matches (all moved to service)

### 2. Audit Trail

**Every operation should create CapExBudgetMovement:**
```sql
SELECT 
    movement_type,
    COUNT(*) as count,
    SUM(amount) as total_amount
FROM capex_budget_movements
GROUP BY movement_type
ORDER BY count DESC;
```

**Expected types:**
- `create` - Proposal creation
- `submit` - Proposal submission
- `reserve` - Budget reservation
- `allocate` - Budget allocation
- `transfer` - Budget transfer

### 3. Logging Quality

**Check logs for box-style logging:**
```bash
tail -100 server.log | grep "═══"
```

**Expected:** Box-style logs for all major operations

### 4. Transaction Integrity

**No partial commits:**
```sql
-- All proposals should have audit trails
SELECT 
    p.id,
    p.proposal_no,
    COUNT(bm.id) as audit_count
FROM capex_proposals p
LEFT JOIN capex_budget_movements bm ON bm.proposal_id = p.id
GROUP BY p.id, p.proposal_no
HAVING COUNT(bm.id) = 0;
```

**Expected:** 0 rows (all proposals have audit trails)

---

## 📊 Database Verification Queries

**1. Check proposal with all details:**
```sql
SELECT 
    p.id,
    p.proposal_no,
    p.name,
    p.amount,
    p.status,
    p.cross_util_type,
    p.workflow_run_id,
    p.submitted_by,
    p.submitted_at,
    COUNT(DISTINCT bm.id) as audit_count,
    COUNT(DISTINCT cur.id) as cross_util_count
FROM capex_proposals p
LEFT JOIN capex_budget_movements bm ON bm.proposal_id = p.id
LEFT JOIN cross_utilization_requests cur 
    ON cur.triggering_entity_id = p.id 
    AND cur.triggering_entity_type = 'CapExProposal'
WHERE p.id = 'PROPOSAL_ID'
GROUP BY p.id;
```

**2. Check cross-util with allocations:**
```sql
SELECT 
    cur.id as request_id,
    cur.type,
    cur.requested_amount,
    cur.total_allocated,
    cur.total_reserved,
    cur.status,
    COUNT(DISTINCT cua.id) as allocation_count,
    COUNT(DISTINCT br.id) as reservation_count
FROM cross_utilization_requests cur
LEFT JOIN cross_utilization_allocations cua ON cua.request_id = cur.id
LEFT JOIN budget_reservations br 
    ON br.entity_type = 'CrossUtilizationAllocation' 
    AND br.entity_id = cua.id
WHERE cur.triggering_entity_id = 'PROPOSAL_ID'
GROUP BY cur.id;
```

**3. Check workflow steps:**
```sql
SELECT 
    ws.id,
    ws.step_name,
    ws.step_type,
    ws.status,
    ws.sequence,
    ws.context->'metadata'->>'is_cross_util_step' as is_cross_util,
    ws.context->'metadata'->>'cross_util_action' as cross_util_action
FROM workflow_steps ws
JOIN workflow_runs wr ON wr.id = ws.workflow_run_id
JOIN capex_proposals p ON p.workflow_run_id = wr.id
WHERE p.id = 'PROPOSAL_ID'
ORDER BY ws.sequence;
```

**4. Check complete audit trail:**
```sql
SELECT 
    id,
    movement_type,
    amount,
    reason,
    context->>'proposal_no' as proposal_no,
    context->>'workflow_run_id' as workflow_run_id,
    context->>'cross_util_request_id' as cross_util_request_id,
    performed_by,
    created_at
FROM capex_budget_movements
WHERE proposal_id = 'PROPOSAL_ID'
ORDER BY created_at;
```

---

## 🚀 Quick Test Commands

### Start Backend
```bash
cd /Users/sudha/GMR/CapEX/synteraiq-engine
python run_api_gateway.py
```

### Watch Logs (In Another Terminal)
```bash
cd /Users/sudha/GMR/CapEX/synteraiq-engine
tail -f server.log | grep "═══"
```

### Quick Health Check
```bash
curl http://localhost:8000/api/v1/health
```

---

## 🔍 What to Look For in Logs

### On Proposal Creation:
```
═══════════════════════════════════════════════════════════
📝 PROPOSAL CREATED
═══════════════════════════════════════════════════════════
Proposal ID: ...
Proposal No: CAP-XXX
Amount: ₹10,000.00
...
  ✓ Creation audit trail created: ...
```

### On Proposal Submission:
```
═══════════════════════════════════════════════════════════
📤 SUBMITTING PROPOSAL
═══════════════════════════════════════════════════════════
...
┌─────────────────────────────────────────────────────────┐
│ 🔄 HANDLING CROSS-UTILIZATION                           │
└─────────────────────────────────────────────────────────┘
...
┌─────────────────────────────────────────────────────────┐
│ 🔍 RESOLVING WORKFLOW                                   │
└─────────────────────────────────────────────────────────┘
...
┌─────────────────────────────────────────────────────────┐
│ 🚀 EXECUTING WORKFLOW                                   │
└─────────────────────────────────────────────────────────┘
...
  ✓ Submission audit trail created: ...
═══════════════════════════════════════════════════════════
✅ PROPOSAL SUBMITTED SUCCESSFULLY
═══════════════════════════════════════════════════════════
```

### On Cross-Util Allocation:
```
═══════════════════════════════════════════════════════════
📦 ALLOCATE FROM PROJECTS
═══════════════════════════════════════════════════════════
...
    ✓ Budget reserved:
      Reservation ID: ...
      Budget now reserved: ₹XX,XXX.XX
```

---

## ⚠️ Common Issues & Solutions

### Issue 1: "No approval matrix found"
**Solution:** Create approval matrix first
```bash
python scripts/setup_approval_matrix.py
```

### Issue 2: "Budget allocation not found"
**Solution:** Temporary fix creates on-the-fly (safe for now)

### Issue 3: "Workflow execution failed"
**Check:**
- Temporal is running
- Approval matrix exists
- Approvers configured for business roles

### Issue 4: Router violations detected
**Check:**
```bash
grep -n "session.commit()" api_gateway/routers/finance/capex/proposal.py
grep -n "Repository(session)" api_gateway/routers/finance/capex/proposal.py
```

**Expected:** 0 matches

---

## ✅ Success Criteria

- [ ] Proposal created successfully
- [ ] Audit trail created on creation
- [ ] Proposal submitted successfully
- [ ] Audit trail created on submission
- [ ] Cross-util request created (if needed)
- [ ] Budget reserved (if needed)
- [ ] Workflow triggered
- [ ] Workflow steps created
- [ ] Logs are verbose and helpful
- [ ] No architectural violations
- [ ] No partial commits
- [ ] ServiceHandler manages all transactions

---

## 📝 Test Results Template

```markdown
## Test Run: [Date/Time]

### Scenario 1: Simple Proposal
- [✅/❌] Created: Proposal ID = ...
- [✅/❌] Audit trail: ...
- [✅/❌] Submitted: Workflow Run ID = ...
- [✅/❌] Audit trail: ...
- [✅/❌] Workflow triggered: ...
- [✅/❌] Steps created: ...

### Scenario 2: Internal Cross-Util
- [✅/❌] Created: Proposal ID = ...
- [✅/❌] Submitted with selections: ...
- [✅/❌] Cross-util request: ...
- [✅/❌] Allocations: ...
- [✅/❌] Budget reserved: ...
- [✅/❌] Workflow triggered: ...

### Scenario 3: External Cross-Util
- [✅/❌] Created: Proposal ID = ...
- [✅/❌] Submitted: ...
- [✅/❌] Cross-util request with shortfall: ...
- [✅/❌] Initiator HOD approval: ...
- [✅/❌] SPG allocation: ...
- [✅/❌] Donor HOD approval: ...

### Architecture Verification
- [✅/❌] No router violations
- [✅/❌] All logs box-style
- [✅/❌] All audit trails created
- [✅/❌] Single transaction per operation

### Issues Found
[List any issues and their resolutions]

### Performance
- Create time: XX ms
- Submit time: XX ms
- Total time: XX ms
```

---

**Ready to test!** Start with Scenario 1 (simple proposal) and work your way up. 🧪

