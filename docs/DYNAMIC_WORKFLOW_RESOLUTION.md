# Dynamic Workflow Resolution - Complete Use Cases

**Date:** October 26, 2025  
**Context:** How to dynamically create workflows based on proposal details + approval configuration

---

## 🎯 **The Core Challenge**

When a user submits a CapEx proposal, the system must:
1. Determine which approval chain to use (based on amount, budget status)
2. Resolve approvers (based on business roles + department/workspace)
3. Generate workflow steps dynamically
4. Execute the workflow with correct approvers

---

## 📊 **Input Variables**

### **From Proposal:**
```typescript
{
  id: UUID
  name: string
  amount: number              // ₹12,00,000
  budget_status: string       // "budgeted" | "unbudgeted"
  department_id: UUID         // Marketing Department
  workspace_id: UUID          // Delhi Airport
  account_id: UUID            // GMR Account
  requesting_user_id: UUID    // John (who submitted)
  workflow_run_id: UUID       // Temporal workflow instance
}
```

### **From Approval Configuration:**

**Approval Matrices:**
```typescript
[
  {
    id: "matrix-1",
    name: "₹5-15L Budgeted",
    conditions: {
      amount_min: 500000,
      amount_max: 1500000,
      is_budgeted: true
    },
    priority: 60,
    approval_chain_id: "chain-standard"
  },
  // ... more matrices
]
```

**Approval Chains:**
```typescript
{
  id: "chain-standard",
  name: "Standard Approval",
  levels: [
    { level_order: 1, business_role_id: "role-gm" },
    { level_order: 2, business_role_id: "role-vp" }
  ]
}
```

**Business Roles:**
```typescript
{
  id: "role-gm",
  code: "GM",
  name: "General Manager",
  scope: "department"  // Resolves at department level
}
```

**Role Mappings:**
```typescript
[
  {
    user_id: "user-john",
    business_role_id: "role-gm",
    department_id: "dept-marketing"  // John is GM of Marketing
  },
  {
    user_id: "user-sarah",
    business_role_id: "role-vp",
    department_id: "dept-marketing"  // Sarah is VP of Marketing
  }
]
```

---

## 🔄 **Resolution Algorithm**

### **Step 1: Match Approval Matrix**

```python
def match_approval_matrix(proposal):
    """
    Find the highest-priority matrix that matches proposal conditions.
    
    Returns: ApprovalMatrix | None
    """
    
    # Get all active matrices for account/workspace/playbook
    matrices = await get_active_matrices(
        account_id=proposal.account_id,
        workspace_id=proposal.workspace_id,
        playbook_id=proposal.playbook_id
    )
    
    # Filter by conditions
    matching_matrices = []
    for matrix in matrices:
        if matches_conditions(proposal, matrix.conditions):
            matching_matrices.append(matrix)
    
    # Sort by priority (highest first)
    matching_matrices.sort(key=lambda m: m.priority, reverse=True)
    
    # Return first match (highest priority)
    return matching_matrices[0] if matching_matrices else None


def matches_conditions(proposal, conditions):
    """
    Check if proposal matches matrix conditions.
    """
    # Amount range
    if proposal.amount < conditions.amount_min:
        return False
    
    if conditions.amount_max and proposal.amount > conditions.amount_max:
        return False
    
    # Budget status (if specified)
    if conditions.is_budgeted is not None:
        proposal_is_budgeted = (proposal.budget_status == "budgeted")
        if proposal_is_budgeted != conditions.is_budgeted:
            return False
    
    # All conditions match
    return True
```

---

### **Step 2: Resolve Approval Chain**

```python
def get_approval_chain(matrix):
    """
    Get the approval chain for a matched matrix.
    
    Returns: ApprovalChain with levels
    """
    return matrix.chain  # Already eager-loaded
```

---

### **Step 3: Resolve Approvers for Each Level**

```python
async def resolve_approvers_for_level(
    level: ApprovalLevel,
    proposal: Proposal
) -> List[User]:
    """
    Resolve actual user(s) for an approval level.
    
    Resolution hierarchy:
    1. Department scope → Find role mapping in proposal's department
    2. Workspace scope → Find role mapping in proposal's workspace
    3. Account scope → Find role mapping at account level
    
    Returns: List of User objects who can approve at this level
    """
    
    business_role = level.business_role
    scope = business_role.scope
    
    # Query role_maps based on scope
    if scope == "department":
        role_maps = await find_role_maps(
            business_role_id=business_role.id,
            department_id=proposal.department_id
        )
    elif scope == "workspace":
        role_maps = await find_role_maps(
            business_role_id=business_role.id,
            workspace_id=proposal.workspace_id
        )
    elif scope == "account":
        role_maps = await find_role_maps(
            business_role_id=business_role.id,
            account_id=proposal.account_id
        )
    else:
        raise ValueError(f"Unknown scope: {scope}")
    
    # Get users from role maps
    users = [rm.user for rm in role_maps]
    
    # Handle no approvers found
    if not users:
        raise NoApproverFoundException(
            f"No {business_role.code} found for {scope}: {get_scope_name(proposal, scope)}"
        )
    
    return users
```

---

### **Step 4: Generate Workflow Steps**

```python
async def generate_workflow_steps(proposal: Proposal) -> List[WorkflowStep]:
    """
    Dynamically generate workflow steps based on approval configuration.
    
    Returns: List of workflow steps to execute
    """
    
    # 1. Match approval matrix
    matrix = await match_approval_matrix(proposal)
    
    if not matrix:
        # No approval required (or use default)
        return [
            WorkflowStep(type="auto_approve", reason="No approval threshold matched")
        ]
    
    # 2. Get approval chain
    chain = matrix.chain
    
    # 3. Generate steps for each level
    steps = []
    
    for level in sorted(chain.levels, key=lambda l: l.level_order):
        # Resolve approvers for this level
        approvers = await resolve_approvers_for_level(level, proposal)
        
        # Create approval step
        step = WorkflowStep(
            type="approval",
            level_order=level.level_order,
            business_role_code=level.business_role.code,
            business_role_name=level.business_role.name,
            approver_user_ids=[user.id for user in approvers],
            sla_hours=level.sla_hours,
            can_delegate=level.can_delegate,
            is_parallel=level.is_parallel
        )
        steps.append(step)
    
    return steps
```

---

## 🎭 **Complete Use Cases**

### **Use Case 1: Simple Budgeted Proposal (₹8L)**

**Input:**
```json
{
  "amount": 800000,
  "budget_status": "budgeted",
  "department_id": "dept-marketing"
}
```

**Resolution:**
1. **Match Matrix:** "₹5-10L Budgeted" (priority: 60)
2. **Get Chain:** "GM Only" (1 level: GM)
3. **Resolve Level 1 (GM, department scope):**
   - Find: RoleMap(business_role=GM, department=Marketing)
   - Result: John
4. **Generate Steps:**
   ```json
   [
     {
       "type": "approval",
       "level": 1,
       "role": "GM",
       "approvers": ["john-id"],
       "sla_hours": 24
     }
   ]
   ```

**Workflow:**
```
Submit → John approves → ✅ Approved
```

---

### **Use Case 2: Medium Budgeted Proposal (₹12L)**

**Input:**
```json
{
  "amount": 1200000,
  "budget_status": "budgeted",
  "department_id": "dept-marketing"
}
```

**Resolution:**
1. **Match Matrix:** "₹10-15L Budgeted" (priority: 60)
2. **Get Chain:** "GM + VP" (2 levels)
3. **Resolve Level 1 (GM, department scope):**
   - Result: John
4. **Resolve Level 2 (VP, department scope):**
   - Result: Sarah
5. **Generate Steps:**
   ```json
   [
     {
       "type": "approval",
       "level": 1,
       "role": "GM",
       "approvers": ["john-id"]
     },
     {
       "type": "approval",
       "level": 2,
       "role": "VP",
       "approvers": ["sarah-id"]
     }
   ]
   ```

**Workflow:**
```
Submit → John approves → Sarah approves → ✅ Approved
```

---

### **Use Case 3: High Value (₹25L) - Multi-Scope**

**Input:**
```json
{
  "amount": 2500000,
  "budget_status": "budgeted",
  "department_id": "dept-marketing",
  "workspace_id": "workspace-delhi"
}
```

**Resolution:**
1. **Match Matrix:** "₹20L+ Budgeted" (priority: 80)
2. **Get Chain:** "Full Executive" (4 levels: GM, VP, EVP, CEO)
3. **Resolve:**
   - **Level 1 (GM, department scope):** John (Marketing GM)
   - **Level 2 (VP, department scope):** Sarah (Marketing VP)
   - **Level 3 (EVP, workspace scope):** Mike (Delhi Airport EVP)
   - **Level 4 (CEO, account scope):** Alex (GMR CEO)

**Workflow:**
```
Submit → John → Sarah → Mike → Alex → ✅ Approved
```

---

### **Use Case 4: Unbudgeted Proposal (₹12L)**

**Input:**
```json
{
  "amount": 1200000,
  "budget_status": "unbudgeted",
  "department_id": "dept-marketing"
}
```

**Resolution:**
1. **Match Matrix:** "₹10-15L Unbudgeted" (priority: 60)
2. **Get Chain:** "GM + VP + EVP" (3 levels - stricter for unbudgeted)
3. **Resolve:**
   - Level 1 (GM, dept): John
   - Level 2 (VP, dept): Sarah
   - Level 3 (EVP, workspace): Mike
4. **Generate Steps:** 3 approval steps

**Workflow:**
```
Submit → John → Sarah → Mike → ✅ Approved
```

**Note:** Unbudgeted typically has more levels than budgeted for same amount.

---

### **Use Case 5: Emergency Fast-Track (₹3L)**

**Input:**
```json
{
  "amount": 300000,
  "budget_status": "budgeted",
  "department_id": "dept-marketing",
  "urgency": "emergency"  // Future: emergency flag
}
```

**Resolution:**
1. **Match Matrix:** "Emergency Fast-Track" (priority: 90 - higher than normal)
2. **Get Chain:** "CEO Only" (1 level - skip lower levels for speed)
3. **Resolve:**
   - Level 1 (CEO, account): Alex
4. **Generate Steps:** 1 approval step (CEO directly)

**Workflow:**
```
Submit → Alex (CEO) → ✅ Approved (fast-track)
```

---

### **Use Case 6: Budget Shortfall - Triggers Cross-Util**

**Input:**
```json
{
  "amount": 1200000,
  "budget_status": "budgeted",
  "department_id": "dept-marketing",
  "available_budget": 500000  // Only ₹5L available!
}
```

**Resolution:**
1. **Check Budget:** Available (₹5L) < Required (₹12L)
2. **Shortfall:** ₹7L
3. **Trigger:** Show "Request Cross-Utilization" button
4. **Pause:** Workflow enters WAIT state
5. **User Action:** Create Cross-Util Request for ₹7L
6. **Admin Action:** Allocate ₹7L from other projects
7. **Resume:** Once allocated, workflow continues to approval
8. **Normal Flow:** Now proceed with approval chain

**Workflow:**
```
Submit → Budget Check → Shortfall! → ⏸️ WAIT
  ↓
Cross-Util Request Created
  ↓
Admin Allocates ₹7L
  ↓
▶️ RESUME → John (GM) → Sarah (VP) → ✅ Approved
```

---

### **Use Case 7: No Approver Found**

**Input:**
```json
{
  "amount": 1200000,
  "budget_status": "budgeted",
  "department_id": "dept-it"  // IT dept has no GM assigned!
}
```

**Resolution:**
1. **Match Matrix:** "₹10-15L Budgeted"
2. **Get Chain:** "GM + VP"
3. **Resolve Level 1 (GM, department=IT):**
   - Query: RoleMap WHERE role=GM AND department=IT
   - Result: **None found!** 🚨
4. **Error:** Cannot proceed

**Workflow:**
```
Submit → ❌ ERROR: "No GM found for IT Department"
→ Proposal remains in DRAFT
→ Admin must assign GM to IT dept first
```

---

### **Use Case 8: Multiple Approvers at Same Level (Parallel)**

**Input:**
```json
{
  "amount": 1200000,
  "budget_status": "budgeted",
  "department_id": "dept-marketing"
}
```

**Scenario:** Marketing has **2 GMs** (shared responsibility)

**Role Mappings:**
```typescript
[
  { user: John, business_role: GM, department: Marketing },
  { user: Jane, business_role: GM, department: Marketing }  // 2nd GM
]
```

**Resolution:**
1. **Match Matrix:** "₹10-15L Budgeted"
2. **Get Chain:** "GM + VP"
3. **Resolve Level 1 (GM, department=Marketing):**
   - Result: [John, Jane] (2 approvers!)
4. **Decision Needed:**
   - Option A: **Any-of** (either John OR Jane can approve)
   - Option B: **All-of** (both John AND Jane must approve)
   - Controlled by `level.is_parallel` flag

**Workflow (Any-of):**
```
Submit → John OR Jane approves → Sarah (VP) → ✅ Approved
```

**Workflow (All-of):**
```
Submit → John AND Jane approve → Sarah (VP) → ✅ Approved
```

---

### **Use Case 9: Cross-Scope Resolution**

**Input:**
```json
{
  "amount": 1800000,
  "budget_status": "budgeted",
  "department_id": "dept-marketing",
  "workspace_id": "workspace-delhi"
}
```

**Configuration:**
- Matrix: "₹15-20L Budgeted"
- Chain: "GM + VP + EVP" (3 levels, different scopes)

**Resolution:**
```
Level 1 (GM, department scope):
  → department_id = dept-marketing
  → Find RoleMap(GM, dept-marketing)
  → Result: John

Level 2 (VP, department scope):
  → department_id = dept-marketing
  → Find RoleMap(VP, dept-marketing)
  → Result: Sarah

Level 3 (EVP, workspace scope):
  → workspace_id = workspace-delhi
  → Find RoleMap(EVP, workspace-delhi)
  → Result: Mike
```

**Workflow:**
```
Submit → John (Dept GM) → Sarah (Dept VP) → Mike (Workspace EVP) → ✅ Approved
```

---

### **Use Case 10: No Matrix Match (Fallback)**

**Input:**
```json
{
  "amount": 50000,  // ₹50K (very low)
  "budget_status": "budgeted"
}
```

**Scenario:** No matrix configured for amounts < ₹5L

**Resolution Options:**

**Option A: Auto-Approve**
```python
if not matched_matrix:
    return auto_approve(proposal, reason="Below approval threshold")
```

**Option B: Use Default Chain**
```python
if not matched_matrix:
    default_matrix = await get_default_matrix(account_id)
    if default_matrix:
        return resolve_chain(default_matrix.chain)
    else:
        return auto_approve(proposal, reason="No approval required")
```

**Option C: Reject**
```python
if not matched_matrix:
    raise ValidationError("No approval matrix configured for this proposal")
```

**Recommendation:** **Option B** (use default/fallback matrix with priority=1)

---

## 🏗️ **Complete Resolution Flow**

```python
async def resolve_and_create_workflow(proposal: Proposal):
    """
    Complete workflow resolution and creation.
    
    Steps:
    1. Match approval matrix
    2. Get approval chain
    3. Resolve approvers for each level
    4. Generate workflow definition
    5. Create Temporal workflow
    6. Start workflow execution
    """
    
    # ========== Step 1: Match Matrix ==========
    matrix = await match_approval_matrix(proposal)
    
    if not matrix:
        # No approval required or use default
        return await auto_approve_or_default(proposal)
    
    # ========== Step 2: Get Chain ==========
    chain = matrix.chain
    
    logger.info(f"Matched matrix: {matrix.name} → Chain: {chain.name}")
    
    # ========== Step 3: Resolve Approvers ==========
    approval_steps = []
    
    for level in sorted(chain.levels, key=lambda l: l.level_order):
        approvers = await resolve_approvers_for_level(level, proposal)
        
        if not approvers:
            raise NoApproverException(
                f"No {level.business_role.code} found for "
                f"{level.business_role.scope}: {get_scope_name(proposal, level.business_role.scope)}"
            )
        
        approval_steps.append({
            "level_order": level.level_order,
            "business_role_id": level.business_role.id,
            "business_role_code": level.business_role.code,
            "approver_user_ids": [user.id for user in approvers],
            "approver_names": [user.full_name for user in approvers],
            "sla_hours": level.sla_hours,
            "can_delegate": level.can_delegate,
            "is_parallel": level.is_parallel
        })
    
    # ========== Step 4: Check Budget ==========
    budget_status = await check_budget_availability(proposal)
    
    if budget_status.shortfall > 0:
        # Insert cross-utilization wait step BEFORE approvals
        approval_steps.insert(0, {
            "type": "cross_utilization_wait",
            "shortfall_amount": budget_status.shortfall,
            "required_amount": proposal.amount,
            "available_amount": budget_status.available
        })
    
    # ========== Step 5: Generate Workflow Definition ==========
    workflow_def = {
        "proposal_id": proposal.id,
        "proposal_name": proposal.name,
        "proposal_amount": proposal.amount,
        "matched_matrix_id": matrix.id,
        "matched_matrix_name": matrix.name,
        "approval_chain_id": chain.id,
        "approval_chain_name": chain.name,
        "steps": approval_steps,
        "total_approval_levels": len(approval_steps),
        "estimated_duration_hours": sum(step.get("sla_hours", 24) for step in approval_steps)
    }
    
    # ========== Step 6: Create Temporal Workflow ==========
    workflow_run_id = await create_temporal_workflow(
        workflow_type="capex_approval",
        workflow_input=workflow_def
    )
    
    # ========== Step 7: Link to Proposal ==========
    await update_proposal(
        proposal_id=proposal.id,
        workflow_run_id=workflow_run_id,
        status="pending_approval",
        matched_matrix_id=matrix.id
    )
    
    # ========== Step 8: Start Workflow ==========
    await start_workflow(workflow_run_id)
    
    logger.info(f"✅ Workflow created | run_id={workflow_run_id} | steps={len(approval_steps)}")
    
    return {
        "workflow_run_id": workflow_run_id,
        "approval_steps": approval_steps,
        "first_approver": approval_steps[0]["approver_names"][0] if approval_steps else None
    }
```

---

## 📊 **All Combinations Matrix**

### **Variables:**
- **Amount:** Low (0-5L), Medium (5-15L), High (15-20L), Very High (20L+)
- **Budget Status:** Budgeted, Unbudgeted
- **Department:** Has approvers, No approvers
- **Budget:** Available, Shortfall
- **Urgency:** Normal, Emergency

### **Total Combinations:** ~64 (4 × 2 × 2 × 2 × 2)

### **Key Scenarios (8 most common):**

| # | Amount | Budget | Shortfall | Chain | Levels | Notes |
|---|--------|--------|-----------|-------|--------|-------|
| 1 | ₹3L | Budgeted | No | GM Only | 1 | Simple, fast |
| 2 | ₹8L | Budgeted | No | GM + VP | 2 | Standard |
| 3 | ₹12L | Budgeted | No | GM + VP + EVP | 3 | Medium-high |
| 4 | ₹25L | Budgeted | No | Full Executive | 4 | High value |
| 5 | ₹8L | Unbudgeted | No | GM + VP + EVP | 3 | Stricter for unbudgeted |
| 6 | ₹12L | Budgeted | Yes (₹7L) | Cross-Util → GM + VP | Wait + 2 | Budget shortfall |
| 7 | ₹3L | Budgeted | No (Emergency) | CEO Only | 1 | Fast-track |
| 8 | ₹8L | Budgeted | No (No GM) | ERROR | - | Missing approver |

---

## 🔧 **Implementation Tasks**

### **Backend Tasks:**

1. **Create Matrix Matching Service** (2h)
   - `match_approval_matrix(proposal)` function
   - Sort by priority
   - Condition evaluation
   - Fallback handling

2. **Create Approver Resolution Service** (3h)
   - `resolve_approvers_for_level(level, proposal)` function
   - Scope-based resolution (department, workspace, account)
   - Handle no approvers found
   - Handle multiple approvers

3. **Create Workflow Generator** (3h)
   - `generate_workflow_steps(proposal)` function
   - Integrate matrix matching
   - Integrate approver resolution
   - Generate Temporal workflow definition
   - Handle cross-util wait step

4. **Update Proposal Service** (2h)
   - Add `submit_for_approval()` method
   - Integrate workflow generation
   - Create Temporal workflow
   - Update proposal status

---

### **Frontend Tasks:**

1. **Proposal Detail - Budget Status** (2h)
   - Show required vs available budget
   - Calculate shortfall
   - Visual indicator (green=OK, red=shortfall)

2. **Proposal Detail - Approval Status** (2h)
   - Show current status badge
   - Show current approver (resolved)
   - Show approval timeline
   - Show next step

3. **Proposal Detail - Actions** (2h)
   - Submit button (if draft)
   - Approve/Reject buttons (if user is approver)
   - Request Cross-Util button (if shortfall)

4. **Workflow Visualization** (2h - optional)
   - Show approval chain visually
   - Highlight current step
   - Show completed steps

---

## 🎯 **Recommended Next Steps**

### **Phase 1: Backend Resolution (Today - 6-8h)**

1. **Create `ApprovalResolutionService`**
   - Matrix matching logic
   - Approver resolution logic
   - Workflow step generation
   - Unit tests for all combinations

2. **Update `CapExProposalService`**
   - Add `submit_for_approval()` method
   - Integrate resolution service
   - Create Temporal workflow
   - Handle errors gracefully

3. **API Endpoint**
   - `POST /proposals/{id}/submit` - Submit for approval
   - Returns: workflow_run_id, first_approver, estimated_duration

---

### **Phase 2: Frontend Integration (Tomorrow - 4-6h)**

1. **Update Proposal Detail Page**
   - Add budget status section
   - Add approval status section
   - Add action buttons

2. **Test End-to-End**
   - Create business roles
   - Create approval chains
   - Create approval matrices
   - Submit proposal
   - Verify correct approver resolution
   - Verify workflow created

---

### **Phase 3: Cross-Util Integration (Day 3 - 6-8h)**

1. **Cross-Util as Wait Step**
   - Workflow pauses at budget check
   - User creates cross-util request
   - Admin allocates budgets
   - Workflow resumes

---

## ❓ **Your Decision**

**What should we tackle first?**

**A) Create ApprovalResolutionService** (backend logic for matching + resolution)  
**B) Update Proposal Detail Page** (frontend UI first, mock backend)  
**C) Review existing proposal approval flow** (see what's in place)  
**D) Create complete test scenarios** (document all edge cases)  

**My recommendation:** **Option C** - Let's review what's already in place for proposal approval, then decide what needs to be added.

What do you prefer? 🎯

