# Proposal Workflow Routing Conditions

**Date**: October 26, 2025  
**Purpose**: Identify ALL conditions for automatic workflow selection

---

## 🎯 **Goal: Smart Workflow Router**

When a proposal is submitted, automatically select the correct workflow based on:
1. Budget status (budgeted vs unbudgeted)
2. Budget availability (sufficient vs insufficient)
3. Amount (approval chain depends on amount)
4. Department (some departments have special flows)
5. Proposal type (CAPEX vs OPEX vs mixed)

---

## 📊 **Decision Tree (Complete)**

```
Proposal Submitted
  │
  ├─ Is it BUDGETED?
  │  │
  │  ├─ YES (Budgeted)
  │  │  │
  │  │  ├─ Requested < Available?
  │  │  │  │
  │  │  │  ├─ YES (Sufficient Budget)
  │  │  │  │  └─→ Workflow: "Standard Approval"
  │  │  │  │      - No cross-util needed
  │  │  │  │      - Direct to approval chain
  │  │  │  │      - Chain based on amount (ApprovalMatrix)
  │  │  │  │
  │  │  │  └─ NO (Insufficient Budget)
  │  │  │     └─→ Workflow: "Budgeted with Cross-Util"
  │  │  │         - Internal cross-util (same dept)
  │  │  │         - HOD selects projects
  │  │  │         - SPG approves if needed
  │  │  │         - Then approval chain
  │  │  │
  │  │  └─ [Future] Special Department Flows?
  │  │     └─ If department = IT AND amount > ₹10L
  │  │        └─→ Workflow: "IT Special Approval"
  │  │
  │  └─ NO (Unbudgeted)
  │     │
  │     └─→ Workflow: "Unbudgeted with Cross-Util"
  │         - External cross-util required
  │         - HOD selects from any department
  │         - SPG approval mandatory
  │         - Then approval chain
  │
  └─ [Future] Emergency/Urgent?
     └─ If priority = "urgent"
        └─→ Workflow: "Expedited Approval"
            - Parallel approvals
            - Reduced SLA
```

---

## 🔑 **Primary Conditions (Must Implement)**

### **Condition 1: Budget Status**
```python
budget_status = proposal.budget_status
# Values: "budgeted" | "unbudgeted"
```

**Logic**:
- `budgeted` → Funded from AOP, may need cross-util if insufficient
- `unbudgeted` → Not in AOP, always needs cross-util (external)

---

### **Condition 2: Budget Availability**
```python
# Only check for budgeted proposals
if budget_status == "budgeted":
    available_budget = await budget_repo.get_department_available_budget(
        department_id=proposal.department_id,
        fiscal_year=proposal.fiscal_year
    )
    
    has_sufficient = (proposal.amount <= available_budget)
```

**Logic**:
- `has_sufficient = True` → No cross-util, direct to approval
- `has_sufficient = False` → Internal cross-util needed

---

### **Condition 3: Requested Amount**
```python
amount = proposal.amount
# Used to determine approval chain via ApprovalMatrix
```

**Logic** (from GMR matrix):
```
≤ ₹5L      → GM only
> ₹5L, ≤ ₹10L  → GM + VP
> ₹10L, ≤ ₹15L → GM + VP + EVP
> ₹15L, ≤ ₹20L → GM + VP + EVP + Dy. CEO
> ₹20L         → GM + VP + EVP + Dy. CEO + CEO
```

**Note**: Approval chain is resolved by `ApprovalMatrixService`, not hardcoded in trigger

---

## 🎨 **Workflow Selection Logic**

### **Implementation: Smart Router in ProposalService**

```python
async def _determine_workflow_for_proposal(
    self,
    proposal: CapExProposal
) -> str:
    """
    Determine which workflow to start based on proposal conditions.
    
    Returns:
        Workflow definition name to start
    """
    
    # ========== CONDITION 1: Budget Status ==========
    budget_status = proposal.budget_status
    
    if budget_status == "unbudgeted":
        # ALWAYS needs external cross-util
        logger.info("Unbudgeted proposal → Cross-util workflow (external)")
        return "CapEx Unbudgeted with Cross-Util"
    
    # ========== CONDITION 2: Budget Availability (for budgeted) ==========
    if budget_status == "budgeted":
        # Check if department has sufficient budget
        available_budget = await self._budget_repo.get_department_available_budget(
            department_id=proposal.department_id,
            fiscal_year=proposal.fiscal_year
        )
        
        has_sufficient = (proposal.amount <= available_budget)
        
        logger.info(
            f"Budget check | "
            f"requested=₹{proposal.amount} | "
            f"available=₹{available_budget} | "
            f"sufficient={has_sufficient}"
        )
        
        if has_sufficient:
            # Sufficient budget → Direct to approval
            logger.info("Sufficient budget → Standard approval workflow")
            return "CapEx Standard Approval"
        else:
            # Insufficient budget → Internal cross-util
            logger.info("Insufficient budget → Internal cross-util workflow")
            return "CapEx Budgeted with Cross-Util (Internal)"
    
    # ========== DEFAULT ==========
    logger.warning(f"Unknown budget status: {budget_status}, defaulting to standard")
    return "CapEx Standard Approval"
```

---

## 📋 **Required Workflows (3 Workflows)**

### **Workflow 1: CapEx Standard Approval**
**When**: Budgeted + Sufficient Budget

**Steps**:
1. Start
2. Validate Proposal
3. Resolve Approval Chain (based on amount) → Uses ApprovalMatrixService
4. Loop through approval levels:
   - Resolve Approvers (GM, VP, EVP, etc.)
   - Send Notification
   - Wait for Approval Signal
   - Record Approval
5. Mark Proposal as Approved
6. Send Completion Notification
7. End

**No cross-util steps** - Budget already available

---

### **Workflow 2: CapEx Budgeted with Cross-Util (Internal)**
**When**: Budgeted + Insufficient Budget

**Steps**:
1. Start
2. Validate Proposal
3. Check Budget Availability → Returns shortfall
4. **Create Cross-Util Request (Internal)**
5. **Resolve HOD** (requesting department)
6. **Wait for HOD to Select Projects** (same department)
   - HOD receives notification
   - HOD opens source selector
   - HOD picks projects from same dept
   - HOD sends signal
7. **Save HOD Selections**
8. **Check if SPG Approval Needed**
   - If total_requested < available: Skip SPG
   - If total_requested >= available: SPG approves
9. **[If SPG needed] Resolve SPG**
10. **[If SPG needed] Wait for SPG Approval**
11. **Transfer Budgets** (internal reallocation)
12. **Resolve Approval Chain** (based on amount)
13. Loop through approval levels (GM, VP, etc.)
14. Mark Proposal as Approved
15. End

---

### **Workflow 3: CapEx Unbudgeted with Cross-Util (External)**
**When**: Unbudgeted (always needs external cross-util)

**Steps**:
1. Start
2. Validate Proposal
3. **Create Cross-Util Request (External)**
4. **Resolve HOD** (requesting department)
5. **Wait for HOD to Select Projects** (can be from ANY department)
   - HOD picks projects across departments
   - HOD sends signal
6. **Save HOD Selections**
7. **Resolve SPG** (mandatory for external)
8. **Wait for SPG Approval** (mandatory)
   - SPG can approve all, reject all, or partial
   - SPG sends signal
9. **Transfer Budgets** (cross-department)
10. **Resolve Approval Chain** (based on amount)
11. Loop through approval levels
12. Mark Proposal as Approved
13. End

---

## 🎯 **All Conditions Summary**

| # | Condition | Values | Impact |
|---|-----------|--------|--------|
| 1 | `budget_status` | budgeted, unbudgeted | Primary routing |
| 2 | `amount <= available_budget` | true, false | Cross-util needed? |
| 3 | `amount` | Any number | Approval chain (via ApprovalMatrix) |
| 4 | `department_id` | UUID | Determines HOD, budget source |
| 5 | `fiscal_year` | Year | Budget allocation year |
| 6 | `playbook_id` | UUID | (Future) Playbook-specific workflows |
| 7 | `priority` | low, medium, high, urgent | (Future) SLA adjustments |
| 8 | `proposal_type` | capex, opex, mixed | (Future) Type-specific flows |

---

## 🔀 **Routing Logic (Complete)**

```python
async def route_to_workflow(proposal: CapExProposal) -> str:
    """
    Route proposal to correct workflow.
    
    Decision tree:
    1. Unbudgeted → "Unbudgeted Cross-Util" (external, SPG mandatory)
    2. Budgeted + Sufficient → "Standard Approval" (no cross-util)
    3. Budgeted + Insufficient → "Budgeted Cross-Util" (internal, SPG conditional)
    """
    
    # CONDITION 1: Budget Status
    if proposal.budget_status == "unbudgeted":
        return "CapEx Unbudgeted with Cross-Util"
    
    # CONDITION 2: Budget Availability (for budgeted only)
    if proposal.budget_status == "budgeted":
        available = await get_department_budget(
            proposal.department_id,
            proposal.fiscal_year
        )
        
        if proposal.amount <= available:
            # Sufficient
            return "CapEx Standard Approval"
        else:
            # Insufficient
            return "CapEx Budgeted with Cross-Util (Internal)"
    
    # DEFAULT
    return "CapEx Standard Approval"
```

---

## 💾 **Implementation in ProposalService**

```python
# Add to ProposalService

async def submit_proposal(
    self,
    proposal_id: UUID,
    submitter_id: UUID
) -> ServiceResult[CapExProposal]:
    """
    Submit proposal for approval.
    
    NEW: Auto-starts workflow based on conditions.
    """
    
    # 1. Get proposal
    proposal = await self._proposal_repo.get_by_id(proposal_id)
    
    if not proposal:
        return ServiceResult.error_result("Proposal not found")
    
    # 2. Validate state
    if proposal.status != "draft":
        return ServiceResult.error_result(
            f"Cannot submit proposal in status '{proposal.status}'"
        )
    
    # 3. Update status
    proposal.status = "submitted"
    proposal.submitted_by = submitter_id
    proposal.submitted_at = datetime.now(timezone.utc)
    proposal.updated_by = submitter_id
    
    await self._proposal_repo.update(proposal)
    await self.session.commit()
    
    # 4. ✅ AUTO-START WORKFLOW
    workflow_run_id = await self._auto_start_workflow(proposal)
    
    if workflow_run_id:
        proposal.workflow_run_id = workflow_run_id
        await self._proposal_repo.update(proposal)
        await self.session.commit()
    
    logger.info(f"✅ Proposal submitted with workflow {workflow_run_id}")
    
    return ServiceResult.success_result(
        data=proposal,
        message="Proposal submitted and workflow started"
    )
```

---

## 📝 **Questions for You**

To finalize the routing logic, I need to confirm:

1. **Budgeted + Sufficient Budget**:
   - Goes straight to approval chain? ✅
   - No cross-util at all? ✅

2. **Budgeted + Insufficient Budget**:
   - Internal cross-util (same dept)? ✅
   - HOD picks from same dept projects? ✅
   - SPG approval: Only if insufficient even after HOD picks? ✅

3. **Unbudgeted**:
   - Always external cross-util? ✅
   - HOD can pick from ANY dept? ✅
   - SPG approval: Always mandatory? ✅

4. **Amount-based approval chain**:
   - Handled by ApprovalMatrix (not workflow routing)? ✅
   - Same chain for all 3 workflow types? ✅

5. **Edge cases**:
   - What if proposal has no department? → Account-level budget?
   - What if budget check fails (DB error)? → Default to which workflow?

---

**Ready to implement Option A (KISS) with these conditions once you confirm!** 🚀

Take your time with your dog - when you return, just confirm these assumptions and I'll implement the smart router immediately.
