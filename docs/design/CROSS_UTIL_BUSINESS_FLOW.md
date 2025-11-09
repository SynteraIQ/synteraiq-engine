# Cross-Utilization Business Flow

**Last Updated**: 2025-11-08

---

## What is Cross-Utilization?

**Cross-Utilization = Budget Reallocation Between Projects**

When a proposal needs more budget than available:
- Instead of requesting NEW budget
- Request EXISTING budget from other projects
- Those projects give up their allocated budget

---

## Two Types

### INTERNAL Cross-Utilization
- Budget request from projects **within same department**
- Source HOD = Donor HOD (same person)
- Donor HOD approval only needed if SPG intervenes

### EXTERNAL Cross-Utilization
- Budget request from projects **across different departments**
- Source HOD ≠ Donor HODs (different people)
- Donor HOD approval ALWAYS required

---

## Complete Workflow

### INTERNAL Flow

**Scenario: No Shortfall**
1. **Initiator**: Selects projects from same department + amounts (wish list)
2. **Source HOD**: Reviews and ADJUSTS selections (can override initiator)
   - Total allocation = Requested amount
3. ✅ **Complete** - Budget transferred

**Scenario: Shortfall Exists**
1. **Initiator**: Selects projects from same department + amounts
2. **Source HOD**: Reviews and ADJUSTS selections
   - Total allocation < Requested amount (shortfall)
3. **SPG Intervention**:
   - SPG selects additional projects to cover shortfall
   - SPG can also adjust amounts
4. **Donor HODs**: Approve SPG's selections (from other departments if SPG went external)
   - If ANY donor HOD rejects → **Proposal rejected**
5. ✅ **Complete** - Budget transferred

---

### EXTERNAL Flow

**Scenario: No Shortfall**
1. **Initiator**: Selects projects from OTHER departments + amounts (wish list)
2. **Source HOD**: Reviews and ADJUSTS selections (can override initiator)
   - Total allocation = Requested amount
3. **Donor HODs**: Approve Source HOD's allocations
   - If ANY donor HOD rejects → **Proposal rejected**
4. ✅ **Complete** - Budget transferred

**Scenario: Shortfall Exists**
1. **Initiator**: Selects projects from OTHER departments + amounts
2. **Source HOD**: Reviews and ADJUSTS selections
   - Total allocation < Requested amount (shortfall)
3. **Donor HODs**: Approve Source HOD's allocations
   - If ANY donor HOD rejects → **Proposal rejected**
4. **SPG Intervention**:
   - SPG selects additional projects to cover remaining shortfall
   - SPG can also adjust amounts
5. **Donor HODs**: Approve SPG's selections
   - If ANY donor HOD rejects → **Proposal rejected**
6. ✅ **Complete** - Budget transferred

---

## Approval Levels Summary

### Level 1: Source HOD (Always)
- **Role**: Requesting department's HOD
- **Action**: Review and ADJUST initiator's project selections
- **Authority**: Full override power - can change projects and amounts
- **Applies to**: INTERNAL and EXTERNAL

### Level 2: Donor HODs (Conditional)
- **Role**: HODs of departments whose projects are selected
- **Action**: Approve/Reject giving up their budget
- **Authority**: Can reject entire proposal
- **Applies to**:
  - EXTERNAL: Always (for Source HOD's allocations)
  - INTERNAL: Only if SPG intervenes

### Level 3: SPG (Conditional)
- **Role**: Strategic Planning Group
- **Trigger**: `IF (Source HOD's total allocation < Requested amount)`
- **Action**: Select additional projects to cover shortfall + adjust amounts
- **Authority**: Full selection and adjustment power
- **Applies to**: INTERNAL and EXTERNAL (when shortfall exists)

### Level 4: Donor HODs (Conditional)
- **Role**: HODs of departments whose projects SPG selected
- **Action**: Approve/Reject SPG's selections
- **Authority**: Can reject entire proposal
- **Applies to**: Only when SPG intervenes

---

## Key Business Rules

### 1. Source HOD is Primary Decision Maker
- Initiator provides "wish list"
- **Source HOD has final say** on initial allocations
- Can completely override initiator's choices

### 2. SPG Trigger Condition
```
IF (Source HOD's total allocation < Requested amount)
THEN SPG intervention required
ELSE proceed to next step
```

### 3. Rejection Behavior
- **Any donor HOD rejects** → Entire proposal rejected
- No partial approvals

### 4. Internal vs External Key Difference
- **INTERNAL**: Donor HOD approval only if SPG intervenes
  - Reason: Source HOD = Donor HOD (same person already approved)
- **EXTERNAL**: Donor HOD approval ALWAYS required
  - Reason: Taking budget from other departments

---

## Cross-Utilization vs Regular Approval

**Cross-Utilization Workflow**: WHERE the budget comes from
- Initiator → Source HOD → [Donor HODs] → [SPG] → [Donor HODs]
- Result: Budget allocated to proposal

**Regular Proposal Approval Workflow**: Permission to SPEND the budget
- Amount-based approval chain:
  - 5L - 10L: VP
  - 10L - 15L: EVP
  - 15L - 20L: Dy. CEO
  - >20L: CEO

These are **TWO SEPARATE workflows**:
1. First get budget (cross-util)
2. Then get approval to spend it (regular approval)

---

## Data Model Implications

### Cross-Utilization Request
- `type`: "internal" | "external"
- `requested_amount`: Total amount needed
- `requesting_entity_type`: "CapExProposal"
- `requesting_entity_id`: Proposal ID
- `status`: Tracks workflow progress

### Cross-Utilization Allocations
- Each allocation = one project's budget being requested
- Created by: Initiator (wish list)
- Modified by: Source HOD, SPG (adjustments)
- Approved by: Donor HODs
- Fields:
  - `donor_project_id`: Which project to take from
  - `amount`: How much to take
  - `status`: "pending" | "approved" | "rejected"
  - `created_by_role`: "initiator" | "hod" | "spg"

---

## Workflow State Machine

```
DRAFT
  ↓ (Initiator submits)
SUBMITTED
  ↓ (Source HOD adjusts)
PENDING_ALLOCATION (waiting for Source HOD approval)
  ↓ (Source HOD approves)
ALLOCATED
  ↓
  ├─→ [EXTERNAL only] PENDING_DONOR_HOD → APPROVED_BY_DONORS
  │
  ├─→ Check shortfall?
  │   ├─→ NO → COMPLETED
  │   └─→ YES → PENDING_SPG
  │              ↓ (SPG allocates)
  │           SPG_ALLOCATED
  │              ↓ (Donor HODs approve)
  │           APPROVED
  │              ↓
  │           COMPLETED
  │
  └─→ [Any rejection] → REJECTED
```

---

## Account-Level Only (Current Scope)

- All roles (HOD, SPG, VP, EVP, Dy.CEO, CEO) assigned at **account level**
- No department-level role assignments
- Cross-department = Same account, different departments

**Future**: May add department-level assignments

---

**Document Status**: ✅ Business flow validated and documented
