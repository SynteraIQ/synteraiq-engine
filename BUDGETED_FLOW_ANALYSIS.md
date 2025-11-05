# Budgeted Proposal Flow Analysis

## Flow Comparison

### Unbudgeted Flow (Working ✅)
```
1. Create Proposal
   - category: "unbudgeted"
   - aop_project_id: null
   - No budget checks

2. Submit Proposal
   - Matches "Unbudgeted" approval matrix
   - Creates workflow with standard approval steps
   - No budget reservation needed

3. Approval Flow
   - Standard approval steps
   - No budget transfers
   - Simple approve/reject
```

### Budgeted Flow (To Analyze)
```
1. Create Proposal
   - category: "budgeted"
   - aop_project_id: required
   - Budget validation: amount <= available budget
   - Budget reservation: reserves amount in aop_project_years

2. Submit Proposal
   - Matches amount-based approval matrix:
     • 0-5L → "Budgeted Small"
     • 5L-10L → "Budgeted - Between 5L and 10L"
     • 10L-15L → "Budgeted - Between 10L and 15L"
     • 15L-20L → "Budgeted 15 to 20L"
     • > 20L → "Budgeted - Greater than 20L"
   - Creates workflow with approval steps
   - Budget already reserved (from draft creation)

3. Approval Flow
   - Standard approval steps
   - On final approval: reserved → allocated
   - On rejection: reserved → released
```

## Key Differences

| Aspect | Unbudgeted | Budgeted |
|--------|------------|----------|
| AOP Project | Not required | Required |
| Budget Check | None | Validates available budget |
| Budget Reservation | None | Reserves on draft creation |
| Approval Matrix | Single "Unbudgeted" matrix | Amount-based matrices (5) |
| Approval Steps | Standard | May vary by amount |
| On Approval | Simple status update | Budget: reserved → allocated |
| On Rejection | Simple status update | Budget: reserved → released |

## Areas to Check

### 1. Budget Validation During Creation
```python
# File: proposal_service.py (lines 769-802)
if category == "budgeted" and aop_project_id:
    aop_project = await self._aop_repo.get_by_id(aop_project_id)
    available_budget = aop_project.total_allocated - aop_project.total_current_plan
    
    if amount > available_budget:
        raise ValidationException("Amount exceeds available AOP budget")
```

**Potential Issues:**
- □ Are we using the correct available budget calculation?
- □ Should we check `available_amount` from `aop_project_years`?
- □ What if budget was reserved by another draft proposal?

### 2. Budget Reservation During Draft Creation
```python
# File: proposal_service.py
# Should reserve budget in aop_project_years.reserved_amount
```

**Potential Issues:**
- □ Is budget being reserved for budgeted drafts?
- □ Is `reserved_amount` being updated correctly?
- □ Can we create multiple drafts that over-reserve?

### 3. Approval Matrix Matching
```python
# File: capex_workflow_resolution_service.py (lines 248-258)
proposal_conditions = {
    "amount": float(amount_in_rupees),  # Absolute rupees
    "is_budgeted": (proposal.category == 'budgeted'),
}
```

**Potential Issues:**
- □ Is amount conversion working correctly?
- □ Are matrix conditions using absolute rupees?
- □ Is is_budgeted check happening first (optimization)?

### 4. Workflow Step Generation
```python
# Different approval steps based on amount?
# - Small amounts: HOD only
# - Medium amounts: HOD → VP
# - Large amounts: HOD → VP → CFO
```

**Potential Issues:**
- □ Are different matrices configured with different approval levels?
- □ Are approval steps being generated correctly?
- □ Are approver assignments working?

### 5. Budget Finalization on Approval
```python
# On final approval:
# reserved_amount → allocated_amount
# reserved_amount = 0
```

**Potential Issues:**
- □ Is this handled by Temporal activity?
- □ Is `handle_approval_decision_activity` updating budgets?
- □ Are budget movements being created?

## Testing Steps for Budgeted Flow

### Test 1: Small Budgeted Proposal (0-5L)
```bash
# 1. Create budgeted proposal
POST /api/v1/playbooks/capex/proposals
{
  "name": "Small Budget Test",
  "amount": 3,
  "currency": "LACS",
  "category": "budgeted",
  "aop_project_id": "..."
}

# Check:
□ Budget validation passes
□ aop_project_years.reserved_amount += 3 Lacs
□ aop_project_years.available_amount -= 3 Lacs

# 2. Submit proposal
POST /api/v1/playbooks/capex/proposals/{id}/submit

# Check:
□ Matches "Budgeted Small - 0 to 5L" matrix
□ Workflow created
□ Correct approval steps (e.g., HOD only)

# 3. Get approval list
GET /api/v1/playbooks/capex/approvals/search?my_approvals=true

# Check:
□ Proposal appears in list
□ workflow.workflow_run_id present
□ workflow.current_step_id present

# 4. Approve
POST /api/v1/workflows/runs/{run_id}/steps/{step_id}/approve

# Check:
□ Signal sent successfully
□ Activity updates proposal.status
□ Budget: reserved → allocated
□ Budget movement created
```

### Test 2: Large Budgeted Proposal (> 20L)
```bash
# Same as above but with amount: 25 Lacs
# Should match "Budgeted - Greater than 20L" matrix
# May have more approval levels (HOD → VP → CFO)
```

### Test 3: Insufficient Budget
```bash
# Create proposal with amount > available budget
# Should fail validation
# Should suggest cross-utilization
```

## Investigation Needed

Run these commands to check current state:

```sql
-- Check approval matrices for budgeted
SELECT name, priority, conditions, approval_levels
FROM approval_matrices
WHERE conditions->>'is_budgeted' = 'true'
ORDER BY priority;

-- Check if budgeted proposals exist
SELECT id, proposal_no, category, amount, aop_project_id, status
FROM capex_proposals
WHERE category = 'budgeted'
LIMIT 5;

-- Check budget reservation
SELECT p.proposal_no, p.amount, py.reserved_amount, py.allocated_amount, py.available_amount
FROM capex_proposals p
JOIN aop_project_years py ON p.aop_project_id = py.aop_project_id
WHERE p.category = 'budgeted';
```

Please test and let me know what you find!
