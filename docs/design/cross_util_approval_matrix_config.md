# Cross-Utilization Approval Matrix Configuration Guide

**Purpose**: Guide for configuring cross-utilization approval workflows using the Approval Matrix UI

**Date**: 2025-11-08

---

## Overview

Cross-utilization requires a **separate approval matrix** from standard proposal approvals. This matrix defines:

1. **Initiator HOD Approval** - HOD reviews and edits allocations
2. **SPG Notification/Allocation** - SPG handles shortfalls (conditional)
3. **Donor HOD Approvals** - Each donor department's HOD approves (dynamic, parallel)
4. **Senior Leadership Approval** - Amount-based tier (VP/EVP/Dy.CEO/CEO)

After cross-util approvals complete, the proposal continues with standard approval chain.

---

## Required Approval Matrices

### Matrix 1: Cross-Utilization - Small Amounts (₹5L - ₹10L)

**Name**: `Cross-Util: ₹5L - ₹10L`

**Conditions**:
```json
{
  "workflow_type": "cross_utilization",
  "amount_min": 500000,
  "amount_max": 1000000
}
```

**Approval Levels**:
```json
[
  {
    "level": 1,
    "business_role_code": "HOD",
    "step_type": "initiator_hod",
    "sla_hours": 48,
    "can_edit_allocations": true,
    "description": "Initiator's HOD reviews and can modify allocations"
  },
  {
    "level": 2,
    "business_role_code": "SPG",
    "step_type": "spg_allocation",
    "sla_hours": 336,
    "conditional": true,
    "condition": "total_allocated < requested_amount",
    "description": "SPG allocates remaining budget if HOD allocation is insufficient"
  },
  {
    "level": 3,
    "business_role_code": "HOD",
    "step_type": "donor_hod",
    "parallel": true,
    "dynamic": true,
    "sla_hours": 72,
    "description": "Donor department HODs approve releasing their budgets (parallel execution)"
  },
  {
    "level": 4,
    "business_role_code": "VP",
    "step_type": "senior_approval",
    "sla_hours": 48,
    "description": "VP approves cross-utilization for amounts ₹5L-₹10L"
  }
]
```

---

### Matrix 2: Cross-Utilization - Medium Amounts (₹10L - ₹15L)

**Name**: `Cross-Util: ₹10L - ₹15L`

**Conditions**:
```json
{
  "workflow_type": "cross_utilization",
  "amount_min": 1000001,
  "amount_max": 1500000
}
```

**Approval Levels**:
```json
[
  {
    "level": 1,
    "business_role_code": "HOD",
    "step_type": "initiator_hod",
    "sla_hours": 48,
    "can_edit_allocations": true
  },
  {
    "level": 2,
    "business_role_code": "SPG",
    "step_type": "spg_allocation",
    "sla_hours": 336,
    "conditional": true,
    "condition": "total_allocated < requested_amount"
  },
  {
    "level": 3,
    "business_role_code": "HOD",
    "step_type": "donor_hod",
    "parallel": true,
    "dynamic": true,
    "sla_hours": 72
  },
  {
    "level": 4,
    "business_role_code": "EVP",
    "step_type": "senior_approval",
    "sla_hours": 48,
    "description": "EVP approves cross-utilization for amounts ₹10L-₹15L"
  }
]
```

---

### Matrix 3: Cross-Utilization - Large Amounts (₹15L - ₹20L)

**Name**: `Cross-Util: ₹15L - ₹20L`

**Conditions**:
```json
{
  "workflow_type": "cross_utilization",
  "amount_min": 1500001,
  "amount_max": 2000000
}
```

**Approval Levels**:
```json
[
  {
    "level": 1,
    "business_role_code": "HOD",
    "step_type": "initiator_hod",
    "sla_hours": 48,
    "can_edit_allocations": true
  },
  {
    "level": 2,
    "business_role_code": "SPG",
    "step_type": "spg_allocation",
    "sla_hours": 336,
    "conditional": true,
    "condition": "total_allocated < requested_amount"
  },
  {
    "level": 3,
    "business_role_code": "HOD",
    "step_type": "donor_hod",
    "parallel": true,
    "dynamic": true,
    "sla_hours": 72
  },
  {
    "level": 4,
    "business_role_code": "DY_CEO",
    "step_type": "senior_approval",
    "sla_hours": 48,
    "description": "Deputy CEO approves cross-utilization for amounts ₹15L-₹20L"
  }
]
```

---

### Matrix 4: Cross-Utilization - Very Large Amounts (>₹20L)

**Name**: `Cross-Util: >₹20L`

**Conditions**:
```json
{
  "workflow_type": "cross_utilization",
  "amount_min": 2000001,
  "amount_max": null
}
```

**Approval Levels**:
```json
[
  {
    "level": 1,
    "business_role_code": "HOD",
    "step_type": "initiator_hod",
    "sla_hours": 48,
    "can_edit_allocations": true
  },
  {
    "level": 2,
    "business_role_code": "SPG",
    "step_type": "spg_allocation",
    "sla_hours": 336,
    "conditional": true,
    "condition": "total_allocated < requested_amount"
  },
  {
    "level": 3,
    "business_role_code": "HOD",
    "step_type": "donor_hod",
    "parallel": true,
    "dynamic": true,
    "sla_hours": 72
  },
  {
    "level": 4,
    "business_role_code": "CEO",
    "step_type": "senior_approval",
    "sla_hours": 72,
    "description": "CEO approves cross-utilization for amounts exceeding ₹20L"
  }
]
```

---

## Key Configuration Fields

### New Fields Introduced

These fields are specific to cross-utilization and should be added to the approval matrix UI:

1. **`step_type`** (string): Type of approval step
   - `"initiator_hod"` - Initiator's HOD approval
   - `"spg_allocation"` - SPG budget allocation
   - `"donor_hod"` - Donor department HOD approval
   - `"senior_approval"` - Senior leadership approval

2. **`parallel`** (boolean): Execute in parallel with other steps at same level
   - Used for donor HOD approvals (all execute simultaneously)

3. **`dynamic`** (boolean): Generate steps dynamically at runtime
   - Used for donor HODs (number depends on selected projects)

4. **`conditional`** (boolean): Only execute if condition is met
   - Used for SPG step (only if shortfall exists)

5. **`condition`** (string): Condition expression to evaluate
   - Example: `"total_allocated < requested_amount"`

6. **`can_edit_allocations`** (boolean): Approver can modify amounts
   - True for initiator HOD (can reduce/redistribute amounts)

---

## Business Role Requirements

The following business roles must be configured in the system:

| Role Code | Role Name | Scope | Required For |
|-----------|-----------|-------|--------------|
| `HOD` | Head of Department | Department | Initiator HOD & Donor HOD approvals |
| `SPG` | Strategic Planning Group | Account | Budget allocation when shortfall exists |
| `VP` | Vice President | Account | Senior approval (₹5L-₹10L) |
| `EVP` | Executive Vice President | Account | Senior approval (₹10L-₹15L) |
| `DY_CEO` | Deputy CEO | Account | Senior approval (₹15L-₹20L) |
| `CEO` | Chief Executive Officer | Account | Senior approval (>₹20L) |

---

## Workflow Type Flag

For the workflow engine to identify cross-utilization requests, the condition must include:

```json
{
  "workflow_type": "cross_utilization"
}
```

This distinguishes cross-util workflows from standard proposal workflows.

---

## Configuration Steps (UI)

### Step 1: Create Business Roles

Navigate to: **Governance > Business Roles**

Create each required role if not already present:
- HOD (code: `HOD`, scope: `department`)
- SPG (code: `SPG`, scope: `account`)
- VP (code: `VP`, scope: `account`)
- EVP (code: `EVP`, scope: `account`)
- DY_CEO (code: `DY_CEO`, scope: `account`)
- CEO (code: `CEO`, scope: `account`)

### Step 2: Assign Users to Roles

Navigate to: **Governance > Departments**

For each department:
1. Click "HOD" button
2. Select the user who is HOD for that department
3. Save

For account-level roles (SPG, VP, EVP, DY_CEO, CEO):
Navigate to: **Governance > Role Mappings**
1. Select business role
2. Assign user(s)
3. Save

### Step 3: Create Approval Matrices

Navigate to: **Playbooks > [Your Playbook] > Approval Matrix**

Create 4 matrices as documented above:
1. Cross-Util: ₹5L - ₹10L
2. Cross-Util: ₹10L - ₹15L
3. Cross-Util: ₹15L - ₹20L
4. Cross-Util: >₹20L

For each matrix:
1. Click "Create Matrix"
2. Enter name and description
3. Set priority (higher for more specific ranges)
4. Configure conditions JSON
5. Add approval levels (one by one)
6. Mark as active
7. Save

---

## Validation

After configuration, verify:

1. ✅ All 6 business roles exist
2. ✅ HOD assigned to each department
3. ✅ SPG, VP, EVP, DY_CEO, CEO assigned to users
4. ✅ 4 cross-util matrices created and active
5. ✅ Amount ranges don't overlap
6. ✅ All matrices include all 4 step types

---

## Example: Full Configuration for ₹25L Cross-Util Request

**Request Details**:
- Shortfall: ₹25L
- Initiator department: IT
- Selected donor projects: HR (₹10L), Finance (₹15L)

**Matched Matrix**: `Cross-Util: >₹20L` (amount ₹25L matches min=₹20L+)

**Generated Workflow**:

1. **Initiator HOD Approval** (Level 1)
   - Role: HOD
   - Context: IT Department
   - Resolved to: Ramesh Kumar (IT HOD)
   - Can edit: Yes

2. **SPG Allocation** (Level 2) - *Conditional*
   - Role: SPG
   - Executed if: HOD allocates < ₹25L
   - Resolved to: Manish Agarwal (SPG SPOC)

3. **Donor HOD Approvals** (Level 3) - *Parallel, Dynamic*
   - Role: HOD (multiple instances)
   - Generated at runtime after HOD/SPG allocations finalize
   - Resolved to:
     - Suresh Menon (HR HOD) - ₹10L approval
     - Priya Sharma (Finance HOD) - ₹15L approval
   - All execute in parallel

4. **Senior Approval** (Level 4)
   - Role: CEO (because amount > ₹20L)
   - Resolved to: Vikram Singh (CEO)

5. **Standard Proposal Approvals** (After cross-util completes)
   - Continue with standard proposal matrix
   - Based on proposal amount (not cross-util amount)

---

## Notes

1. **Two Separate Chains**: Cross-util approvals run first, then proposal approvals
2. **Dynamic Generation**: Donor HOD steps are generated after allocations are known
3. **Parallel Execution**: All donor HODs approve simultaneously (any rejection cancels entire request)
4. **Conditional SPG**: SPG only involved if HOD can't/won't allocate full amount
5. **Amount-Based Routing**: Senior approval tier determined by total cross-util amount

---

## Troubleshooting

**Issue**: "HOD not found for department"
- **Solution**: Use Departments > HOD button to assign HOD to that department

**Issue**: "Approval matrix not matched"
- **Solution**: Check conditions JSON includes `"workflow_type": "cross_utilization"` and amount is within range

**Issue**: "Business role not found"
- **Solution**: Create the business role via Governance > Business Roles with exact code (case-sensitive)

**Issue**: "SPG step executes when not needed"
- **Solution**: Verify conditional flag is true and condition is `"total_allocated < requested_amount"`
