# Approval Flow & RBAC Review

**Purpose:** Review runtime approval flow and RBAC to ensure proper access control  
**Scope:** Who can approve/reject proposals and how it's enforced

---

## 🔍 Current Approval Flow

### Step 1: User Requests to Approve

**Endpoint:** `POST /api/v1/finance/capex/approvals/{workflow_run_id}/approve`

**Permission Check:**
```python
_: bool = Depends(PermissionChecker("capex.approval.approve"))
```

**Flow:**
1. Router checks permission: `capex.approval.approve`
2. Delegates to: `WorkflowExecutionService.approve_workflow_step()`
3. Service finds current pending step
4. Service sends signal to Temporal
5. Temporal workflow processes approval

**RBAC Layers:**
- ✅ Layer 1: Permission check (`capex.approval.approve`)
- ❌ Layer 2: User assignment check (WHERE IS THIS?)
- ❌ Layer 3: Business role validation (WHERE IS THIS?)

---

## 🚨 CRITICAL GAPS IDENTIFIED

### Gap #1: No User Assignment Validation

**Current:**
```python
# In WorkflowExecutionService.approve_workflow_step()

# Finds pending step
stmt = select(StepRun).where(
    StepRun.workflow_run_id == workflow_run_id,
    StepRun.status.in_(["pending", "running", "waiting"])
).order_by(StepRun.sequence)

# Just gets first pending step - NO check if user is assigned!
```

**Problem:**
- ANY user with `capex.approval.approve` permission can approve ANY step
- No validation that user is assigned to THIS specific step
- No business role validation

**Expected:**
```python
# Should check:
1. Is user assigned to this step? (step.assigned_to contains user_id)
2. Does user have the required business role? (user is HOD/VP/EVP)
3. Is user in correct department? (for dept-specific approvals)
```

---

### Gap #2: No Business Role Validation

**Current:**
- Workflow steps have `business_role_code` (HOD, VP, EVP, etc.)
- Approvers resolved at workflow creation time
- But at RUNTIME: No validation that user actually has that role!

**Problem:**
- User could have lost the business role between workflow creation and approval
- User could approve step meant for different role
- No real-time business role check

**Expected:**
```python
# At approval time, verify:
user_business_roles = await get_user_business_roles(user_id, department_id)
step_required_role = step.business_role_code

if step_required_role not in user_business_roles:
    raise PermissionError("User does not have required business role")
```

---

### Gap #3: No Department-Specific Validation

**Current:**
- HOD approval steps are department-specific
- But no validation that approving user is HOD of THAT department

**Problem:**
- HOD of Dept A could approve step meant for HOD of Dept B
- No department context validation

**Expected:**
```python
# For department-specific roles (HOD):
user_department = await get_user_department(user_id)
step_department = step.context.get('department_id')

if user_department != step_department:
    raise PermissionError("User is not HOD of the required department")
```

---

## 📋 Where Should RBAC Be Enforced?

### Option A: In WorkflowExecutionService (Recommended)

**Location:** `core_platform/services/workflow/execution/execution_service.py`

**Add to `approve_workflow_step()`:**
```python
async def approve_workflow_step(
    self,
    workflow_run_id: UUID,
    user_id: UUID,
    comment: Optional[str] = None
) -> ServiceResult:
    # Get current pending step
    current_step = await self._get_current_pending_step(workflow_run_id)
    
    # ✅ VALIDATE USER CAN APPROVE THIS STEP
    can_approve = await self._validate_user_can_approve_step(
        user_id=user_id,
        step_run=current_step,
        workflow_run_id=workflow_run_id
    )
    
    if not can_approve:
        return ServiceResult.error_result(
            message="You are not authorized to approve this step",
            errors=["NOT_AUTHORIZED"]
        )
    
    # Continue with approval...
```

**Add validation method:**
```python
async def _validate_user_can_approve_step(
    self,
    user_id: UUID,
    step_run: StepRun,
    workflow_run_id: UUID
) -> bool:
    """
    Validate if user can approve this specific step.
    
    Checks:
    1. User is assigned to this step
    2. User has required business role
    3. User is in correct department (if applicable)
    4. Previous steps are completed
    """
    logger.info(
        f"Validating approval permission:\n"
        f"  User: {user_id}\n"
        f"  Step: {step_run.step_name}\n"
        f"  Required Role: {step_run.context.get('business_role_code')}"
    )
    
    # Check 1: User assigned to step
    assigned_users = step_run.context.get('metadata', {}).get('approver_user_ids', [])
    if assigned_users and str(user_id) not in assigned_users:
        logger.warning(
            f"  ❌ User {user_id} not in assigned users: {assigned_users}"
        )
        return False
    
    # Check 2: User has required business role
    required_role = step_run.context.get('metadata', {}).get('business_role_code')
    if required_role:
        has_role = await self._check_user_has_business_role(
            user_id=user_id,
            business_role_code=required_role,
            department_id=step_run.context.get('metadata', {}).get('department_id')
        )
        if not has_role:
            logger.warning(
                f"  ❌ User {user_id} does not have role {required_role}"
            )
            return False
    
    # Check 3: Previous steps completed
    all_previous_completed = await self._check_previous_steps_completed(
        workflow_run_id=workflow_run_id,
        current_step_sequence=step_run.sequence
    )
    if not all_previous_completed:
        logger.warning(f"  ❌ Previous steps not completed")
        return False
    
    logger.info(f"  ✅ User authorized to approve")
    return True

async def _check_user_has_business_role(
    self,
    user_id: UUID,
    business_role_code: str,
    department_id: Optional[UUID] = None
) -> bool:
    """
    Check if user has the required business role.
    
    For department-specific roles (HOD), also validates department.
    """
    from core_platform.repositories.core.user_business_role import UserBusinessRoleRepository
    
    ubr_repo = UserBusinessRoleRepository(self.session)
    
    # Get user's business roles
    user_roles = await ubr_repo.find_by_user_id(user_id)
    
    for role_assignment in user_roles:
        # Check role code matches
        if role_assignment.business_role.code != business_role_code:
            continue
        
        # For department-specific roles, check department
        if business_role_code == 'HOD' and department_id:
            if role_assignment.department_id != department_id:
                continue
        
        # Match found!
        return True
    
    return False
```

---

### Option B: In ApprovalService (Current, but incomplete)

**Location:** `core_platform/services/finance/capex/approval_service.py`

**Current Implementation:**
```python
async def _validate_user_can_approve(
    self,
    user_id: UUID,
    step_id: str,
    account_id: UUID
) -> bool:
    # Current implementation exists but may be incomplete
    # Need to review and enhance
```

---

## 🎯 Business Role Resolution Flow

### 1. Workflow Creation (Design Time)

```python
# In WorkflowResolutionService._resolve_approval_steps():

for level in approval_levels:
    role_code = level['business_role_code']  # e.g., 'HOD'
    
    # Find business role entity
    business_role = await business_role_repo.find_by_code(
        account_id=proposal.account_id,
        code=role_code
    )
    
    # Resolve WHO has this role
    approvers = await approver_service.resolve_approvers_for_role(
        business_role_id=business_role.id,
        account_id=proposal.account_id,
        department_id=proposal.department_id,  # For HOD
        workspace_id=proposal.workspace_id
    )
    
    # Store in step
    step = {
        "business_role_code": role_code,
        "approver_user_ids": [str(u.id) for u in approvers],
        "approver_emails": [u.email for u in approvers]
    }
```

**Issues:**
- ✅ Resolves approvers at creation time
- ❌ No re-validation at approval time
- ❌ If user loses role, can still approve
- ❌ If new user gets role, can't approve

---

### 2. Runtime Approval (Execution Time)

**Current:**
```python
# User clicks "Approve"
POST /approvals/{workflow_run_id}/approve

# Router checks permission
PermissionChecker("capex.approval.approve")

# Service approves
WorkflowExecutionService.approve_workflow_step(workflow_run_id, user_id)

# ❌ NO CHECK if user is assigned to step
# ❌ NO CHECK if user has business role
# ❌ NO CHECK if user is in correct department
```

**Should Be:**
```python
# 1. Permission check (global)
PermissionChecker("capex.approval.approve")

# 2. Step assignment check (specific)
if user_id not in step.approver_user_ids:
    raise Unauthorized

# 3. Business role check (real-time)
if not user.has_role(step.business_role_code, step.department_id):
    raise Unauthorized

# 4. Previous steps check
if not all_previous_steps_completed:
    raise BusinessRule("Previous steps must be completed first")
```

---

## 📊 Complete RBAC Matrix

| Check | When | Where | Status |
|-------|------|-------|--------|
| Permission (`capex.approval.approve`) | Always | Router | ✅ Implemented |
| User assigned to step | Approval time | Service | ❌ MISSING |
| User has business role | Approval time | Service | ❌ MISSING |
| User in correct department | Approval time | Service | ❌ MISSING |
| Previous steps completed | Approval time | Service | ⚠️ Partial |
| Step is pending/running | Approval time | Service | ✅ Implemented |

---

## 🚨 Security Implications

**Without proper RBAC:**
- ❌ Any user with approval permission can approve ANY proposal
- ❌ VP can approve HOD-level step
- ❌ HOD of Dept A can approve step for Dept B
- ❌ User who lost role can still approve
- ❌ Workflow steps bypass intended approval hierarchy

**With proper RBAC:**
- ✅ Only assigned users can approve
- ✅ Only users with correct business role can approve
- ✅ Department-specific validation enforced
- ✅ Real-time role validation
- ✅ Proper approval hierarchy maintained

---

## 🔧 Required Implementations

### CRITICAL - Must Have Before Production

**1. Add User Assignment Validation** [1 hour]
- Where: `WorkflowExecutionService.approve_workflow_step()`
- Check: `user_id in step.approver_user_ids`
- Error: "You are not assigned to approve this step"

**2. Add Business Role Validation** [1.5 hours]
- Where: `WorkflowExecutionService._check_user_has_business_role()`
- Check: User has required business role in UserBusinessRole table
- For HOD: Also check department_id matches

**3. Add Department Context Validation** [30 min]
- Where: Business role check
- For HOD steps: Verify user is HOD of proposal's department
- For donor HOD steps: Verify user is HOD of donor department

---

## 📝 Implementation Plan

### Step 1: Add to WorkflowExecutionService [2 hours]

```python
# Add new method
async def _validate_user_can_approve_step(...):
    # All validation logic here
    pass

# Add to approve_workflow_step()
can_approve = await self._validate_user_can_approve_step(
    user_id, current_step, workflow_run_id
)
if not can_approve:
    return ServiceResult.error_result(...)
```

### Step 2: Add Business Role Check [1 hour]

```python
async def _check_user_has_business_role(...):
    # Query UserBusinessRole
    # Validate role code + department
    pass
```

### Step 3: Test RBAC [1 hour]

```python
# Test scenarios:
# 1. Correct user approves → Success
# 2. Wrong user tries → Rejected
# 3. User without role tries → Rejected
# 4. HOD of wrong dept tries → Rejected
```

**Total Time:** 4 hours

**Priority:** CRITICAL for production security!

---

## 🎯 What's Currently Working

1. ✅ **Permission-based access** - Global `capex.approval.approve` checked
2. ✅ **Step status validation** - Only pending/running/waiting steps can be approved
3. ✅ **Approver resolution** - Users resolved based on business roles at workflow creation
4. ✅ **Workflow progression** - Temporal handles step sequencing

---

## ❌ What's Missing

1. ❌ **User assignment validation** - No check if user is assigned to step
2. ❌ **Real-time business role check** - No validation user still has role
3. ❌ **Department-specific validation** - No check for HOD department match
4. ❌ **Delegation support** - No handling of delegated approvals

---

## 📋 Recommended Architecture

### Layered RBAC Approach

```
Layer 1: Permission Check (Router)
  ↓
  PermissionChecker("capex.approval.approve")
  ↓
Layer 2: Step Assignment Check (Service)
  ↓
  user_id in step.approver_user_ids?
  ↓
Layer 3: Business Role Check (Service)
  ↓
  user has business_role_code in UserBusinessRole?
  ↓
Layer 4: Context Validation (Service)
  ↓
  department_id matches? (for HOD)
  ↓
Layer 5: Workflow State Check (Service)
  ↓
  Previous steps completed?
  ↓
✅ APPROVE
```

---

## 🔍 Cross-Utilization Specific RBAC

### Initiator HOD Approval

**Step:** `cross_util_initiator_hod`

**Who Can Approve:**
- User with business role = HOD
- In department = initiator's department (proposal.department_id)

**Validation Needed:**
```python
required_role = "HOD"
required_department = proposal.department_id

user_is_hod_of_dept = await check_user_business_role(
    user_id=user_id,
    role_code="HOD",
    department_id=required_department
)

if not user_is_hod_of_dept:
    raise Unauthorized
```

---

### SPG Allocation

**Step:** `cross_util_spg`

**Who Can Act:**
- User with business role = SPG (Strategic Planning Group)
- At account level (no department restriction)

**Validation Needed:**
```python
required_role = "SPG"

user_is_spg = await check_user_business_role(
    user_id=user_id,
    role_code="SPG",
    department_id=None  # Account-level role
)
```

---

### Donor HOD Approval

**Step:** `cross_util_donor_hod_{dept_id}`

**Who Can Approve:**
- User with business role = HOD
- In department = donor department (from allocation.donor_department_id)

**Validation Needed:**
```python
donor_department_id = step.context['metadata']['donor_department_id']

user_is_donor_hod = await check_user_business_role(
    user_id=user_id,
    role_code="HOD",
    department_id=donor_department_id
)

if not user_is_donor_hod:
    raise Unauthorized("Only donor department HOD can approve this allocation")
```

---

## 🎯 Action Items for Weekend Delivery

### CRITICAL (Must Fix)

1. **Add User Assignment Validation** [1 hour]
   - Prevent unauthorized approvals
   - Check assigned_to list

2. **Add Business Role Runtime Check** [1.5 hours]
   - Query UserBusinessRole table
   - Validate role code matches

3. **Add Department Context Validation** [30 min]
   - For HOD steps
   - For donor HOD steps

### HIGH (Should Have)

4. **Add Delegation Support** [2 hours]
   - Allow HOD to delegate
   - Track delegation in audit trail

5. **Add Override Permission** [30 min]
   - Admin can approve any step
   - Track override in audit

---

## 🧪 Testing Scenarios

### Scenario 1: Valid Approval

```
User: John (HOD of IT Dept)
Step: Initiator HOD Approval (IT Dept)
Expected: ✅ Approved
```

### Scenario 2: Wrong Department

```
User: Jane (HOD of HR Dept)
Step: Initiator HOD Approval (IT Dept)
Expected: ❌ Rejected - "You are not HOD of IT department"
```

### Scenario 3: Wrong Role

```
User: Bob (VP)
Step: HOD Approval
Expected: ❌ Rejected - "This step requires HOD role"
```

### Scenario 4: Not Assigned

```
User: Alice (HOD of IT)
Step: HOD Approval (assigned to John, not Alice)
Expected: ❌ Rejected - "You are not assigned to this step"
```

### Scenario 5: Lost Role

```
User: John (was HOD, role removed yesterday)
Step: HOD Approval (created when John was HOD)
Expected: ❌ Rejected - "You no longer have required business role"
```

---

## ⏰ Time Estimate

- Review current implementation: 30 min (DONE)
- Add assignment validation: 1 hour
- Add business role check: 1.5 hours  
- Add department validation: 30 min
- Testing: 1 hour

**Total:** 4.5 hours

**Priority:** CRITICAL for production security

---

**RECOMMENDATION:** Implement these RBAC checks before weekend delivery to ensure proper access control! 🔒

