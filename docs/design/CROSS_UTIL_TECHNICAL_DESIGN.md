# Cross-Utilization Technical Design

**Version**: 2.0
**Date**: 2025-11-08
**Status**: Draft - In Review

---

## Design Principles

1. **Data-Driven**: Workflow driven by configuration, not code
2. **No Hard Coding**: No `if type == "external"` logic
3. **Dynamic**: Workflow adapts to actual data (amounts, departments, roles)
4. **Single Source of Truth**: Approval matrix defines everything
5. **Declarative**: Express WHAT, not HOW

---

## 1. Foundational Structure

### 1.1 Organizational Hierarchy

```
Account
  └── Workspaces
        └── Departments (can be hierarchical with parent_id)
              └── Projects
                    └── Budget Allocations
```

### 1.2 User Memberships (Many-to-Many)

**Three Membership Types**:
- **AccountMembership**: User ↔ Account
- **WorkspaceMembership**: User ↔ Workspace
- **DepartmentMembership**: User ↔ Department
  - Includes `role`: "member", "lead", "coordinator", "viewer"
  - This is for **team collaboration**, NOT approval authority

### 1.3 Department Entity

```python
Department:
  - id: UUID
  - account_id: UUID
  - workspace_id: Optional[UUID]
  - name: str
  - code: str
  - parent_id: Optional[UUID]  # Hierarchical structure
  - manager_id: Optional[UUID]  # Informational (org chart)
  - cost_center: str
  - currency: str
  - is_active: bool
```

**Key Point**:
- `manager_id` is **informational only** (org chart, reporting structure)
- NOT used for workflow approvals
- Approval authority comes from Business Roles (Section 2)

---

## 2. Business Roles (Approval Authority)

### 2.1 Design Decision

**✅ AGREED: Business Roles = Single Source of Truth for ALL Approvals**

This means:
- `department.manager_id` → Informational only (org chart)
- `DepartmentMembership.role` → Team collaboration only
- **`RoleMap`** → **THE authority for workflow approvals** ✅

### 2.2 BusinessRole Entity

**Purpose**: Define approval roles that exist in the organization

```python
BusinessRole:
  - id: UUID
  - account_id: UUID
  - playbook_id: Optional[UUID]  # NULL = global role
  - code: str  # "HOD", "SPG", "VP", "EVP", "DY_CEO", "CEO"
  - name: str  # "Head of Department", "Strategic Planning Group"
  - scope: str  # "account", "workspace", "department", "project"
  - category: str  # "approval", "operational"
  - description: str
```

**Standard Approval Roles**:
- **HOD**: Head of Department
- **ACTING_HOD**: Acting/Temporary HOD
- **SPG**: Strategic Planning Group
- **VP**: Vice President
- **EVP**: Executive Vice President
- **DY_CEO**: Deputy CEO
- **CEO**: Chief Executive Officer

**Scope Constraint (Current)**:
- All roles scoped to **account level only** for now
- No workspace/department-level role definitions yet
- Future: May add department-level role definitions

### 2.3 RoleMap Entity

**Purpose**: Assign users to business roles in specific contexts

```python
RoleMap:
  - id: UUID
  - account_id: UUID
  - workspace_id: Optional[UUID]  # NULL = all workspaces
  - department_id: Optional[UUID]  # NULL = all departments
  - playbook_id: Optional[UUID]  # NULL = all playbooks
  - business_role_id: UUID  # FK to business_roles
  - user_id: UUID  # FK to users
  - valid_from: Optional[datetime]  # Time-bound assignments
  - valid_to: Optional[datetime]
  - is_primary: bool  # Primary assignment for fallback
  - notes: str
```

**Assignment Hierarchy** (most specific → least specific):
1. account + workspace + department + playbook + role
2. account + workspace + playbook + role
3. account + playbook + role
4. account + role (global)

**Examples**:

```python
# Neha is HOD for IT Department in Airports Workspace
RoleMap:
  account_id: gmr_account
  workspace_id: airports_workspace
  department_id: it_dept
  business_role_id: hod_role  # BusinessRole with code="HOD"
  user_id: neha_id

# Manish is SPG at Account Level (all workspaces)
RoleMap:
  account_id: gmr_account
  workspace_id: NULL
  department_id: NULL
  business_role_id: spg_role  # BusinessRole with code="SPG"
  user_id: manish_id

# John is VP at Account Level
RoleMap:
  account_id: gmr_account
  workspace_id: NULL
  department_id: NULL
  business_role_id: vp_role  # BusinessRole with code="VP"
  user_id: john_id
```

### 2.4 Role Resolution

**Single Pattern for ALL Approvals**:

```python
def resolve_approver(
    role_code: str,  # "HOD", "SPG", "VP"
    account_id: UUID,
    department_id: Optional[UUID] = None,
    workspace_id: Optional[UUID] = None,
    playbook_id: Optional[UUID] = None
) -> User:
    """
    Resolve approver from RoleMap.

    Works for ALL roles using the same pattern.
    """
    # Get BusinessRole
    business_role = BusinessRole.query.filter(
        account_id == account_id,
        code == role_code
    ).first()

    # Get RoleMap (most specific match)
    role_map = RoleMap.query.filter(
        account_id == account_id,
        business_role_id == business_role.id,
        department_id == department_id,  # Can be NULL
        workspace_id == workspace_id,  # Can be NULL
        playbook_id == playbook_id,  # Can be NULL
        is_active == True
    ).order_by(
        # Most specific match first
        department_id.desc().nullslast(),
        workspace_id.desc().nullslast()
    ).first()

    return role_map.user
```

**Benefits**:
- One lookup pattern for all roles
- Supports time-bound assignments
- Supports delegation/temporary assignments
- Clean separation: org structure vs approval authority

---

## 3. Approval Matrix

### 3.1 Design Decision

**Extend Existing ApprovalMatrix for All Workflow Types**

- ONE `approval_matrices` table
- Flexible JSONB structure
- Works for: cross_utilization, proposal, hiring, procurement, etc.

### 3.2 ApprovalMatrix Entity

```python
ApprovalMatrix:
  - id: UUID
  - account_id: UUID  # Inherited from StandardEntityMixin
  - workspace_id: Optional[UUID]  # NULL = account-level
  - playbook_id: Optional[UUID]  # NULL = all playbooks
  - workflow_type: str  # "cross_utilization", "proposal", "hiring"
  - name: str  # "Cross-Util Standard", "5-10L Budgeted"
  - description: str
  - conditions: JSONB  # WHEN to apply this matrix
  - approval_levels: JSONB  # WHO approves (array)
  - priority: int  # Resolution order (1-100)
  - is_active: bool
```

### 3.3 Approval Matrix Structure

#### 3.3.1 Conditions (WHEN to apply)

**For Regular Proposals**:
```json
{
  "amount_min": 500001,
  "amount_max": 1000000,
  "is_budgeted": true,
  "category": "IT",
  "priority": "high"
}
```

**For Cross-Utilization**:
```json
{
  "always": true  // Always apply (only one cross-util matrix for now)
}
```

#### 3.3.2 Approval Levels (WHO approves)

**Extended Structure** (backward compatible):

```typescript
interface ApprovalLevel {
  // Core fields
  level: number;  // Sequence: 1, 2, 3...
  business_role_code: string;  // "HOD", "SPG", "VP"

  // Resolution (NEW - for cross-util)
  resolver?: string;  // "requesting_department", "donor_departments", "account"

  // Conditional execution (NEW)
  when?: string;  // "always", "shortfall_exists", "request.type == 'external'"

  // Approval groups (NEW)
  strategy?: {
    mode: "parallel" | "sequential";
    for_each?: string;  // "donor_departments", "spg_donor_departments"
    require?: "all" | "any" | number;  // All must approve, any one, or N required
  };

  // Existing fields
  sla_hours?: number;
  can_delegate?: boolean;
  applies_to?: "both" | "proposal_only" | "cross_util_only";
}
```

### 3.4 Example: Cross-Utilization Approval Matrix

```json
{
  "id": "uuid-cross-util-matrix",
  "workflow_type": "cross_utilization",
  "name": "Cross-Util Standard Flow",
  "description": "Standard approval flow for budget cross-utilization",
  "conditions": {
    "always": true
  },
  "approval_levels": [
    {
      "level": 1,
      "business_role_code": "HOD",
      "resolver": "requesting_department",
      "when": "always",
      "sla_hours": 24,
      "can_delegate": true
    },
    {
      "level": 2,
      "business_role_code": "HOD",
      "resolver": "donor_departments",
      "when": "request.type == 'external'",
      "strategy": {
        "mode": "parallel",
        "for_each": "donor_departments",
        "require": "all"
      },
      "sla_hours": 24
    },
    {
      "level": 3,
      "business_role_code": "SPG",
      "resolver": "account",
      "when": "shortfall_exists",
      "sla_hours": 24,
      "can_delegate": false
    },
    {
      "level": 4,
      "business_role_code": "HOD",
      "resolver": "donor_departments",
      "when": "spg_allocated",
      "strategy": {
        "mode": "parallel",
        "for_each": "spg_donor_departments",
        "require": "all"
      },
      "sla_hours": 24
    }
  ],
  "priority": 50,
  "is_active": true
}
```

### 3.5 Example: Regular Proposal Approval Matrix

```json
{
  "id": "uuid-proposal-5-10L",
  "workflow_type": "proposal",
  "name": "5-10L Budgeted Proposals",
  "description": "Approval flow for budgeted proposals between 5-10 Lakhs",
  "conditions": {
    "amount_min": 500001,
    "amount_max": 1000000,
    "is_budgeted": true
  },
  "approval_levels": [
    {
      "level": 1,
      "business_role_code": "GM",
      "sla_hours": 24
    },
    {
      "level": 2,
      "business_role_code": "VP",
      "sla_hours": 48
    }
  ],
  "priority": 50,
  "is_active": true
}
```

**Note**: Regular proposals don't need `resolver` (defaults to account-level role lookup) or `when` (always execute sequentially).

---

## 4. Resolvers

### 4.1 What is a Resolver?

**Resolver answers**: "WHERE do I find the person with this role?"

```
Given: role="HOD", resolver="requesting_department"
Question: Which HOD?
Answer: The HOD of the requesting department
```

### 4.2 Standard Resolver Types

#### 4.2.1 `requesting_department`

**Purpose**: Get role from the department making the request

**Context Required**:
```python
{
  "requesting_department_id": "engineering_dept_id"
}
```

**Resolution**:
```python
RoleMap.filter(
  business_role.code == role_code,  # "HOD"
  department_id == context["requesting_department_id"]
).first().user
```

**Returns**: Single user

**Used For**: Source HOD approval

---

#### 4.2.2 `donor_departments`

**Purpose**: Get role from EACH donor department (multiple users)

**Context Required**:
```python
{
  "donor_department_ids": ["dept_A_id", "dept_B_id", "dept_C_id"]
}
```

**Resolution**:
```python
approvers = []
for dept_id in context["donor_department_ids"]:
    role_map = RoleMap.filter(
        business_role.code == role_code,  # "HOD"
        department_id == dept_id
    ).first()
    approvers.append(role_map.user)
return approvers
```

**Returns**: Multiple users (one per department)

**Used For**: Donor HOD approvals (approval_group)

**Strategy**: Requires `for_each: "donor_departments"` in approval level

---

#### 4.2.3 `account`

**Purpose**: Get role at account level (no department/workspace scope)

**Context Required**:
```python
{
  "account_id": "gmr_account_id"
}
```

**Resolution**:
```python
RoleMap.filter(
  business_role.code == role_code,  # "SPG", "VP", "CEO"
  account_id == context["account_id"],
  department_id == None,  # Account-level only
  workspace_id == None
).first().user
```

**Returns**: Single user

**Used For**: SPG, VP, EVP, Dy.CEO, CEO approvals

---

### 4.3 Resolver Registry Pattern

**Implementation**:

```python
class ResolverRegistry:
    """
    Registry of resolver implementations.
    Provides metadata for Admin UI configuration.
    """

    _resolvers = {}

    @classmethod
    def register(cls, code: str, resolver_func, metadata: dict):
        """Register a resolver with metadata."""
        cls._resolvers[code] = {
            "func": resolver_func,
            "metadata": metadata
        }

    @classmethod
    def resolve(cls, code: str, role_code: str, context: dict):
        """Execute resolver."""
        if code not in cls._resolvers:
            raise ValueError(f"Unknown resolver: {code}")
        return cls._resolvers[code]["func"](role_code, context)

    @classmethod
    def get_available_resolvers(cls) -> List[dict]:
        """Get metadata for all resolvers (for Admin UI)."""
        return [
            {
                "code": code,
                **data["metadata"]
            }
            for code, data in cls._resolvers.items()
        ]

# Register resolvers with metadata
ResolverRegistry.register(
    "requesting_department",
    resolve_requesting_dept,
    metadata={
        "name": "Requesting Department",
        "description": "Resolve role from the department making the request",
        "scope": "department",
        "returns": "single_user"
    }
)

ResolverRegistry.register(
    "donor_departments",
    resolve_donor_depts,
    metadata={
        "name": "Donor Departments",
        "description": "Resolve role from each donor department",
        "scope": "departments",
        "returns": "multiple_users",
        "requires_strategy": true
    }
)

ResolverRegistry.register(
    "account",
    resolve_account,
    metadata={
        "name": "Account Level",
        "description": "Resolve role at account level (no department scope)",
        "scope": "account",
        "returns": "single_user"
    }
)
```

### 4.4 Admin UI Integration

**API Endpoint**: `GET /api/v1/capex/approval-config/metadata`

**Response**:
```json
{
  "resolvers": [
    {
      "code": "requesting_department",
      "name": "Requesting Department",
      "description": "Resolve role from the department making the request",
      "scope": "department",
      "returns": "single_user"
    },
    {
      "code": "donor_departments",
      "name": "Donor Departments",
      "description": "Resolve role from each donor department",
      "scope": "departments",
      "returns": "multiple_users",
      "requires_strategy": true
    },
    {
      "code": "account",
      "name": "Account Level",
      "description": "Resolve role at account level",
      "scope": "account",
      "returns": "single_user"
    }
  ],
  "business_roles": [
    {"code": "HOD", "name": "Head of Department", "scope": "account"},
    {"code": "SPG", "name": "Strategic Planning Group", "scope": "account"},
    {"code": "VP", "name": "Vice President", "scope": "account"},
    {"code": "EVP", "name": "Executive Vice President", "scope": "account"},
    {"code": "DY_CEO", "name": "Deputy CEO", "scope": "account"},
    {"code": "CEO", "name": "Chief Executive Officer", "scope": "account"}
  ],
  "workflow_types": [
    {"code": "cross_utilization", "name": "Cross-Utilization"},
    {"code": "proposal", "name": "Proposal Approval"}
  ],
  "condition_types": [
    {"code": "always", "name": "Always", "type": "boolean"},
    {"code": "shortfall_exists", "name": "Shortfall Exists", "type": "boolean"},
    {"code": "spg_allocated", "name": "SPG Allocated", "type": "boolean"},
    {"code": "request.type", "name": "Request Type", "type": "expression"}
  ]
}
```

**UI Usage** (CapEx Approval Matrix Configuration):

```jsx
// Approval Level Configuration Form
<Form>
  <Select label="Workflow Type">
    <Option value="cross_utilization">Cross-Utilization</Option>
    <Option value="proposal">Proposal Approval</Option>
  </Select>

  <Input label="Level" type="number" />

  <Select label="Role">
    {businessRoles.map(role => (
      <Option value={role.code}>{role.name}</Option>
    ))}
  </Select>

  <Select label="Resolver">
    {resolvers.map(resolver => (
      <Option value={resolver.code}>
        {resolver.name} - {resolver.description}
      </Option>
    ))}
  </Select>

  <Input label="When" placeholder="always, shortfall_exists, etc." />

  <Input label="SLA Hours" type="number" />
</Form>
```

---

## 5. Workflow Generation (Template to Execution)

### 5.1 Two-Layer Architecture

**Layer 1: Approval Matrix** (Template)
- Defines WHO approves WHEN
- Pure configuration
- No execution logic

**Layer 2: Workflow Run** (Actual Execution)
- Generated from approval matrix + context
- Includes approval steps + activities
- Executed by workflow engine

### 5.2 Approval Matrix as Template

```
Approval Matrix (cross_utilization)
  ↓
  [approval_levels]
    1. Source HOD (requesting_department)
    2. Donor HODs (donor_departments, when: external)
    3. SPG (account, when: shortfall_exists)
    4. Donor HODs for SPG (donor_departments, when: spg_allocated)
```

### 5.3 Generated Workflow

```
WorkflowRun (actual execution):
  Step 1: Reserve Budget (activity)
  Step 2: Source HOD Approval ← FROM MATRIX level 1
  Step 3: Update Allocations (activity)
  Step 4: Donor HODs Approval ← FROM MATRIX level 2 (if external)
  Step 5: Check Shortfall (activity)
  Step 6: SPG Allocation ← FROM MATRIX level 3 (if shortfall)
  Step 7: Donor HODs for SPG ← FROM MATRIX level 4 (if SPG allocated)
  Step 8: Transfer Budget (activity)
  Step 9: Notify SPG (notification)
  Step 10: Complete Request (activity)
```

### 5.4 Workflow Generator Pattern

```python
class WorkflowGenerator:
    """
    Generate workflow from approval matrix.
    Approval matrix provides approval steps only.
    Generator adds activities, notifications, etc.
    """

    def generate_cross_util_workflow(
        self,
        request: CrossUtilRequest,
        approval_matrix: ApprovalMatrix
    ) -> List[WorkflowStep]:
        """Generate complete workflow for cross-util request."""

        steps = []
        context = self._build_context(request)

        # 1. Pre-approval activities
        steps.append(self._create_activity_step("reserve_budget"))

        # 2. Generate approval steps from matrix
        for level_config in approval_matrix.approval_levels:
            # Evaluate condition
            if not self._evaluate_condition(level_config.get("when", "always"), context):
                continue

            # Resolve approvers
            resolver = level_config.get("resolver")
            role_code = level_config["business_role_code"]

            if level_config.get("strategy"):
                # Approval group
                approvers = ResolverRegistry.resolve(resolver, role_code, context)
                for approver in approvers:
                    steps.append(self._create_approval_step(level_config, approver))
            else:
                # Single approval
                approver = ResolverRegistry.resolve(resolver, role_code, context)
                steps.append(self._create_approval_step(level_config, approver))

        # 3. Post-approval activities
        steps.append(self._create_activity_step("transfer_budget"))
        steps.append(self._create_notification_step("notify_spg"))
        steps.append(self._create_activity_step("complete_request"))

        return steps
```

---

## 6. Condition Evaluation

### 6.1 Standard Conditions

**Simple Conditions**:
- `always`: Always execute (default)
- `never`: Never execute
- `shortfall_exists`: Execute if `total_allocated < requested_amount`
- `spg_allocated`: Execute if SPG created allocations

**Expression Conditions**:
- `request.type == 'external'`: Check request type
- `amount > 500000 AND amount <= 1000000`: Amount range
- `request.type == 'external' OR shortfall_exists`: Boolean logic

### 6.2 Condition Evaluator

```python
class ConditionEvaluator:
    """Evaluate 'when' conditions against context."""

    # Simple named conditions
    SIMPLE_CONDITIONS = {
        "always": lambda ctx: True,
        "never": lambda ctx: False,
        "shortfall_exists": lambda ctx: ctx["total_allocated"] < ctx["requested_amount"],
        "spg_allocated": lambda ctx: ctx.get("spg_allocation_count", 0) > 0,
    }

    def evaluate(self, condition: str, context: dict) -> bool:
        """
        Evaluate condition string against context.

        Supports:
        - Simple: "always", "shortfall_exists"
        - Expressions: "request.type == 'external'"
        - Boolean logic: "amount > 500000 AND amount <= 1000000"
        """
        # Simple named condition
        if condition in self.SIMPLE_CONDITIONS:
            return self.SIMPLE_CONDITIONS[condition](context)

        # Expression-based condition
        return self._evaluate_expression(condition, context)

    def _evaluate_expression(self, expr: str, context: dict) -> bool:
        """Safely evaluate boolean expressions."""
        # Parse expression
        # Build safe namespace from context
        # Evaluate using ast.literal_eval or similar
        # Return boolean result
        pass
```

---

## 7. Context Building

### 7.1 What is Context?

**Context = All data needed for workflow decisions**

Generated when:
- Creating preview workflow (initiator submits)
- Generating actual workflow (HOD approves)
- Regenerating workflow (SPG allocates)

### 7.2 Context Structure

```python
def build_cross_util_context(request: CrossUtilRequest) -> dict:
    """Build context for cross-util workflow generation."""

    # Get all allocations
    allocations = get_allocations(request.id)

    # Source HOD allocations (created by initiator/HOD)
    source_allocations = [
        a for a in allocations
        if a.created_by_role in ["initiator", "hod"]
    ]

    # SPG allocations
    spg_allocations = [
        a for a in allocations
        if a.created_by_role == "spg"
    ]

    # Calculate totals
    total_allocated = sum(a.amount for a in source_allocations)
    spg_allocated = sum(a.amount for a in spg_allocations)

    # Get unique donor departments
    donor_dept_ids = list(set(
        a.donor_department_id for a in source_allocations
    ))

    spg_donor_dept_ids = list(set(
        a.donor_department_id for a in spg_allocations
    ))

    return {
        # Request data
        "request": request,
        "account_id": request.account_id,
        "requesting_department_id": request.requesting_department_id,
        "requested_amount": request.requested_amount,

        # Allocation data
        "total_allocated": total_allocated,
        "spg_allocated": spg_allocated,
        "allocation_count": len(source_allocations),
        "spg_allocation_count": len(spg_allocations),

        # Donor department lists (for resolvers)
        "donor_department_ids": donor_dept_ids,
        "spg_donor_department_ids": spg_donor_dept_ids,

        # Request type
        "request_type": request.type,  # "internal" | "external"
    }
```

---

## 8. Proposal Submission Flow

### 8.1 User Creates Proposal

```
User creates CapEx Proposal
  ↓
System checks: Requested amount > Budget available?
  ↓
YES → Trigger cross-utilization
NO → Skip to proposal approval workflow
```

### 8.2 Cross-Utilization Triggered

```
1. Create CrossUtilizationRequest
   - type: User selects "internal" or "external"
   - requested_amount: Shortfall amount
   - requesting_entity: Link to proposal

2. Show Projects with Budget > 0
   - Filter by department (if internal)
   - Filter by account (if external)

3. Initiator Selects Projects
   - Create CrossUtilizationAllocation records
   - created_by_role: "initiator"
   - Status: Draft

4. Generate Preview Workflow
   - Use approval matrix
   - Show expected approval chain
   - Display in UI (read-only)

5. Initiator Submits
   - Reserve budget on donor projects
   - Notify Source HOD
```

### 8.3 Source HOD Reviews

```
1. HOD receives notification

2. HOD reviews allocations
   - Can DELETE allocations
   - Can ADD new allocations
   - Can ADJUST amounts

3. HOD saves adjustments
   - Update existing allocations
   - Create new allocations (created_by_role: "hod")

4. HOD approves
   - Build context (with HOD's final allocations)
   - Generate ACTUAL workflow
   - Create WorkflowRun
   - Execute first step
```

### 8.4 Workflow Execution

```
IF (type == "external" AND no shortfall):
  → Donor HODs approve
  → Transfer budget
  → Complete

IF (type == "external" AND shortfall):
  → Donor HODs approve Source HOD allocations
  → SPG allocates additional budget
  → Donor HODs approve SPG allocations
  → Transfer budget
  → Complete

IF (type == "internal" AND no shortfall):
  → Transfer budget
  → Complete

IF (type == "internal" AND shortfall):
  → SPG allocates additional budget
  → Donor HODs approve SPG allocations (if cross-dept)
  → Transfer budget
  → Complete
```

### 8.5 After Cross-Util Completes

```
Cross-Util workflow completes
  ↓
Budget allocated to proposal
  ↓
Trigger regular proposal approval workflow
  ↓
Get proposal approval matrix (based on amount)
  ↓
Generate proposal workflow (VP/EVP/Dy.CEO/CEO)
  ↓
Execute proposal approvals
  ↓
Proposal approved/rejected
```

**Two separate workflows**:
1. Cross-Utilization: Get the budget (Source HOD → Donor HODs → SPG)
2. Proposal Approval: Permission to spend (VP/EVP/Dy.CEO/CEO based on amount)

---

## 9. Data Model

### 9.1 Core Entities

```python
class CrossUtilizationRequest:
    """Budget reallocation request."""
    id: UUID
    account_id: UUID
    requesting_entity_type: str  # "CapExProposal"
    requesting_entity_id: UUID   # Proposal ID
    requesting_department_id: UUID
    type: str  # "internal" | "external"
    requested_amount: Decimal
    currency: str
    fiscal_year: str
    workflow_run_id: Optional[UUID]  # Link to workflow execution
    created_by: UUID
    created_at: datetime


class CrossUtilizationAllocation:
    """Single budget allocation from one project."""
    id: UUID
    request_id: UUID
    donor_project_id: UUID
    donor_department_id: UUID  # Denormalized for queries
    amount: Decimal
    created_by_role: str  # "initiator" | "hod" | "spg"
    created_by_user_id: UUID
    created_at: datetime
```

**No status fields** - Status derived from workflow state

### 9.2 Workflow Entities

```python
class WorkflowRun:
    """Workflow execution instance."""
    id: UUID
    workflow_type: str  # "cross_utilization" | "proposal"
    entity_type: str  # "CrossUtilRequest" | "CapExProposal"
    entity_id: UUID
    approval_matrix_id: UUID  # FK to approval_matrices
    status: str  # "pending" | "running" | "completed" | "failed"
    context: JSONB  # Snapshot of context at creation
    started_at: datetime
    completed_at: Optional[datetime]


class WorkflowStep:
    """Individual step in workflow."""
    id: UUID
    workflow_run_id: UUID
    step_type: str  # "approval" | "activity" | "notification"
    level_id: Optional[str]  # References approval_matrix.approval_levels[].id
    assigned_to_user_id: Optional[UUID]
    status: str  # "pending" | "running" | "completed" | "failed"
    data: JSONB  # Step-specific data
    created_at: datetime
    completed_at: Optional[datetime]
```

---

## 10. Budget Tracking

### 10.1 Budget Transaction Model

```python
class BudgetTransaction:
    """Track all budget movements."""
    id: UUID
    account_id: UUID
    project_id: UUID
    transaction_type: str  # "allocation", "reservation", "transfer", "release"
    amount: Decimal
    currency: str
    fiscal_year: str
    reference_type: str  # "CrossUtilRequest", "Proposal"
    reference_id: UUID
    created_at: datetime
    created_by: UUID
```

### 10.2 Budget States

**No status fields** - Track via transaction type:

1. **ALLOCATION**: Initial budget assigned to project
2. **RESERVATION**: Budget soft-locked (cross-util submitted)
3. **TRANSFER**: Budget moved to another project
4. **RELEASE**: Reservation rolled back (rejection)

### 10.3 Budget Calculation

```python
def get_available_budget(project_id: UUID, fiscal_year: str) -> Decimal:
    """Calculate available budget dynamically."""

    allocated = sum(
        transactions
        where type="allocation"
        and project_id=project_id
    )

    transferred_in = sum(
        transactions
        where type="transfer"
        and project_id=project_id
    )

    transferred_out = sum(
        transactions
        where type="transfer"
        and reference_type="CrossUtilRequest"
        and donor_project_id=project_id
    )

    reserved = sum(
        transactions
        where type="reservation"
        and project_id=project_id
    )

    available = allocated + transferred_in - transferred_out - reserved
    return available
```

**Key**: Always calculated, never stored.

---

## 11. API Design

### 11.1 No State-Specific Service Methods

**❌ Bad (Old Pattern)**:
```python
cross_util_service.approve_initiator_hod()
cross_util_service.approve_donor_hod()
cross_util_service.spg_allocate()
```

**✅ Good (Generic Pattern)**:
```python
workflow_service.complete_step(
    step_id=step_id,
    action="approve",
    user_id=user_id,
    data={"adjustments": [...]}
)
```

### 11.2 Generic Workflow Service

```python
class WorkflowService:
    """Generic workflow execution - works for ANY workflow."""

    def complete_step(
        self,
        step_id: UUID,
        action: str,  # "approve", "reject", "adjust_allocations"
        user_id: UUID,
        data: dict = None
    ):
        """Complete a workflow step."""

        step = self._get_step(step_id)

        # Validate user permission
        self._validate_permission(step, user_id)

        # Execute action
        if action == "approve":
            self._approve_step(step, data)
        elif action == "reject":
            self._reject_step(step, data)
        elif action == "adjust_allocations":
            self._adjust_allocations(step, data)

        # Update step
        step.status = "completed"
        step.completed_at = now()

        # Progress workflow
        self._progress_workflow(step.workflow_run_id)
```

---

## 12. Key Design Patterns

### 12.1 Zero Hardcoding

- No `if type == "external"` checks
- No specialized methods per state
- Everything driven by approval matrix

### 12.2 Condition-Based Execution

- Steps execute based on `when` conditions
- Conditions evaluated against runtime context
- Supports complex boolean expressions

### 12.3 Dynamic Approver Resolution

- Approvers resolved via `resolver` + `role`
- No hardcoded user lookups
- Supports multi-department approvals via `for_each`

### 12.4 Two-Phase Workflow

- **Preview**: Generated on request creation (for UI)
- **Actual**: Generated on HOD approval (executed)
- Can regenerate as context changes

### 12.5 Derived State

- No status fields on entities
- State derived from workflow steps
- Single source of truth: workflow engine

---

## 13. Decisions Made

### ✅ #1 - Dynamic Step Generation (SPG Donor HODs)

**Decision**: Generate donor HOD approval steps **dynamically AFTER** SPG completes allocation.

**Rationale**:
- Cannot preview which departments SPG will select
- Steps generated at runtime when SPG allocates
- Appended to existing workflow (not regenerated)

**Implementation**:
- Preview shows Step 4 as "Dynamic - will be generated after SPG allocates"
- When SPG completes: Build new context → Generate donor HOD steps → Execute

---

### ✅ #2 - Budget Rollback

**Decision**: **All-or-Nothing** - If ANY approver rejects, entire request fails and ALL budget reservations are rolled back.

**Rationale**:
- Clean, simple logic
- No partial approvals to manage
- Either get full requested amount or nothing

**Implementation**:
```
Initiator submits
  ↓ RESERVE budget on all donor projects (soft lock)

Approvals happen (HOD → Donor HODs → SPG)
  ↓

IF ALL approve:
  → TRANSFER budget (convert reservations to transfers)
  → Cross-util completes
  → Trigger proposal approval workflow

IF ANY reject:
  → RELEASE ALL reservations (rollback)
  → Cross-util request = REJECTED
  → Notify initiator
  → Proposal cannot proceed (insufficient budget)
```

**Budget States**:
1. **ALLOCATION**: Initial budget assigned to project
2. **RESERVATION**: Soft-locked when cross-util submitted (reversible)
3. **TRANSFER**: Hard move when all approve (permanent)
4. **RELEASE**: Rollback reservation when rejected

---

### ✅ #3 - SPG Constraints

**Decision**: Same account only

**Rationale**:
- Business operates within account boundaries
- Cross-account budget transfers out of scope

---

### ✅ #4 - Multiple SPG Members

**Decision**: **Any one** SPG member can approve

**Implementation**:
- Extend approval matrix with `approval_requirement` field:
  ```json
  {
    "level": 3,
    "business_role_code": "SPG",
    "approval_requirement": "any"  // or "all"
  }
  ```
- When multiple users have SPG role:
  - `"any"`: First to respond completes the step
  - `"all"`: All must approve (for future use)

---

### ✅ #5 - Condition Complexity

**Decision**: Simple expressions only

**Supported**:
- Named conditions: `"always"`, `"shortfall_exists"`, `"spg_allocated"`
- Simple comparisons: `"request.type == 'external'"`
- Not supported (future): Complex boolean logic, functions

---

## 14. Workflow Preview vs Actual Execution

### 14.1 Preview Workflow (Shown to Initiator)

**Purpose**: Show initiator the expected approval path

**Characteristics**:
- Generated when initiator submits
- Shows ALL possible steps (including conditional)
- Conditional steps marked as "Conditional" or "Dynamic"
- **Not executed** - for display only
- Step names from `approval_matrix.approval_levels[].name`

**Example - INTERNAL Request**:
```
Cross-Utilization Workflow (Preview)
──────────────────────────────────────
Step 1: Proposal Submitted ✓
  └─ Type: Trigger
  └─ Status: Completed

Step 2: [approval_levels[0].name]
  └─ Example: "Source HOD Review and Adjust"
  └─ Assigned: Engineering HOD
  └─ Status: Pending

Step 3: [approval_levels[1].name]
  └─ Example: "SPG Budget Allocation"
  └─ Assigned: SPG
  └─ Status: Conditional (if shortfall exists)
  └─ Note: Will execute if HOD's allocation < requested amount

Step 4: [approval_levels[2].name]
  └─ Example: "Donor HOD Approvals"
  └─ Assigned: [To be determined by SPG]
  └─ Status: Dynamic
  └─ Note: Will be generated after SPG allocates

Step 5: Budget Transfer
  └─ Type: Activity
  └─ Status: Pending

──────────────────────────────────────
Then: Proposal Approval Workflow
  └─ Steps based on Proposal Approval Matrix
  └─ VP/EVP/Dy.CEO/CEO (based on amount)
```

### 14.2 Actual Workflow Execution

**Generated when**: Source HOD approves (Step 2 completes)

**Characteristics**:
- Uses HOD's **adjusted** allocations
- Context rebuilt with actual data
- Evaluates `when` conditions
- Only includes steps that will execute
- Stored in `workflow_runs` table

**Example - INTERNAL, No Shortfall**:
```
Actual Workflow Execution
──────────────────────────────────────
Step 1: Trigger ✓ Completed
Step 2: Source HOD Review ✓ Completed (HOD approved)
Step 3: SPG Allocation ⊘ SKIPPED (no shortfall)
Step 4: Donor HOD Approvals ⊘ SKIPPED (no SPG allocation)
Step 5: Budget Transfer → Executing...
```

**Example - INTERNAL, Shortfall Exists**:
```
Actual Workflow Execution
──────────────────────────────────────
Step 1: Trigger ✓ Completed
Step 2: Source HOD Review ✓ Completed (HOD allocated 80K, need 100K)
Step 3: SPG Allocation → Pending (shortfall: 20K)
  └─ SPG selects: Dept A Project X (10K), Dept B Project Y (10K)
  └─ SPG approves
Step 4: [GENERATED DYNAMICALLY]
  └─ 4a. Dept A HOD Approval → Pending
  └─ 4b. Dept B HOD Approval → Pending
Step 5: Budget Transfer → Pending (after donor HODs approve)
```

### 14.3 Key Principle: No Hardcoding

**❌ Wrong**:
```python
# Hardcoded step names and logic
if step_name == "HOD Approval":
    assign_to_hod()
elif step_name == "SPG Allocation":
    assign_to_spg()
```

**✅ Correct**:
```python
# Data-driven from approval matrix
for level in approval_matrix.approval_levels:
    step_name = level["name"]  # From matrix
    role_code = level["business_role_code"]  # From matrix
    resolver = level["resolver"]  # From matrix

    # Generic resolution
    approver = ResolverRegistry.resolve(resolver, role_code, context)
    create_step(name=step_name, assigned_to=approver)
```

**All step names, roles, and logic come from approval matrix data.**

---

## 15. Complete Workflow Example: INTERNAL Request

### Scenario
- **Department**: Engineering
- **Request**: Need 100K more budget
- **Type**: INTERNAL (same department)
- **Initiator Selections**:
  - Project A: 50K
  - Project B: 50K
  - Total: 100K

---

### Phase 1: Preview (What Initiator Sees)

**Cross-Utilization Approval Matrix** evaluated:

```json
{
  "approval_levels": [
    {
      "id": "source_hod",
      "name": "Source HOD Review and Adjust",
      "business_role_code": "HOD",
      "resolver": "requesting_department",
      "when": "always"
    },
    {
      "id": "spg_allocation",
      "name": "SPG Budget Allocation",
      "business_role_code": "SPG",
      "resolver": "account",
      "when": "shortfall_exists"
    },
    {
      "id": "donor_hods_spg",
      "name": "Donor HOD Approvals",
      "business_role_code": "HOD",
      "resolver": "donor_departments",
      "when": "spg_allocated",
      "strategy": {"mode": "parallel", "for_each": "spg_donor_departments"}
    }
  ]
}
```

**Preview Workflow Displayed**:
```
Cross-Utilization
├─ Step 1: Proposal Submitted ✓
├─ Step 2: Source HOD Review and Adjust (Pending)
├─ Step 3: SPG Budget Allocation (Conditional)
├─ Step 4: Donor HOD Approvals (Dynamic)
└─ Step 5: Budget Transfer (Pending)

Proposal Approval (after cross-util completes)
└─ Step 6: VP Approval (if 5-10L)
```

---

### Phase 2A: Execution (No Shortfall Scenario)

**Source HOD Actions**:
- Reviews: Project A (50K), Project B (50K)
- Adjusts: Project A (60K), Project B (40K)
- Total: 100K (matches requested)
- **Approves**

**Context After HOD Approval**:
```python
{
  "requested_amount": 100000,
  "total_allocated": 100000,  # HOD allocated 100K
  "donor_department_ids": ["engineering_id"],
  "spg_allocation_count": 0
}
```

**Actual Workflow Generated**:
```
Step 1: Trigger ✓ Completed
Step 2: Source HOD Review ✓ Completed
Step 3: SPG Allocation ⊘ SKIPPED (shortfall_exists = False)
Step 4: Donor HOD Approvals ⊘ SKIPPED (spg_allocated = False)
Step 5: Budget Transfer ✓ Executing → Completed
```

**Result**: Cross-util completes → Budget transferred → Proposal approval workflow starts

---

### Phase 2B: Execution (Shortfall Scenario)

**Source HOD Actions**:
- Reviews: Project A (50K), Project B (50K)
- Adjusts: Project A (30K), Project B (30K)
- Total: 60K (shortfall: 40K)
- **Approves**

**Context After HOD Approval**:
```python
{
  "requested_amount": 100000,
  "total_allocated": 60000,  # HOD allocated only 60K
  "shortfall": 40000,
  "donor_department_ids": ["engineering_id"],
  "spg_allocation_count": 0
}
```

**Actual Workflow Generated**:
```
Step 1: Trigger ✓ Completed
Step 2: Source HOD Review ✓ Completed
Step 3: SPG Allocation → Pending (shortfall_exists = True)
```

**SPG Actions**:
- Sees shortfall: 40K needed
- Selects:
  - Marketing Dept, Project X: 20K
  - Sales Dept, Project Y: 20K
- **Approves allocation**

**Dynamic Step Generation After SPG**:

New context:
```python
{
  "requested_amount": 100000,
  "total_allocated": 60000,  # HOD's allocation
  "spg_allocated": 40000,
  "spg_allocation_count": 2,
  "spg_donor_department_ids": ["marketing_id", "sales_id"]
}
```

**System generates new steps**:
```
Step 4a: Marketing HOD Approval → Pending
Step 4b: Sales HOD Approval → Pending
```

Both HODs approve → Step 5 executes:
```
Step 5: Budget Transfer ✓ Executing → Completed
```

**Result**: Cross-util completes → Budget transferred → Proposal approval workflow starts

---

## 16. INTERNAL vs EXTERNAL: Key Differences

### 16.1 Fundamental Distinction

The key difference is **project selection visibility**:

| Aspect | INTERNAL | EXTERNAL |
|--------|----------|----------|
| **Initiator sees budgets?** | ✅ YES (same department) | ❌ NO (other departments) |
| **Initiator selects projects?** | ✅ YES | ❌ NO |
| **Who allocates?** | Initiator + HOD | SPG only |
| **SPG involvement** | Conditional (if shortfall) | Always (required) |
| **Donor HOD approvals** | Only if SPG cross-dept | Always (SPG selections) |

---

### 16.2 INTERNAL Workflow Summary

**User Journey**:
```
1. Initiator creates request (type: INTERNAL)
   └─ System shows projects in SAME department with budget > 0
   └─ Initiator selects: Project A (50K), Project B (50K)
   └─ Submits

2. Source HOD reviews
   └─ Can adjust project selections and amounts
   └─ Approves

3. IF shortfall exists:
   └─ SPG allocates from other departments
   └─ Donor HODs approve SPG's selections

4. Budget transfers
```

**Approval Matrix Applied**:
- Level 1: Source HOD (always)
- Level 2: Donor HODs for Source HOD allocations (skipped - internal, no cross-dept)
- Level 3: SPG (conditional - only if shortfall)
- Level 4: Donor HODs for SPG allocations (conditional - only if SPG cross-dept)

---

### 16.3 EXTERNAL Workflow Summary

**User Journey**:
```
1. Initiator creates request (type: EXTERNAL)
   └─ Does NOT see projects from other departments
   └─ Just states: "Need 100K from other departments"
   └─ Submits

2. Source HOD reviews
   └─ Reviews request for 100K
   └─ Approves REQUEST (not specific allocations)

3. SPG allocates (ALWAYS for EXTERNAL)
   └─ SPG has visibility across ALL departments
   └─ SPG selects: Marketing Project A (40K), Sales Project B (60K)
   └─ Approves allocation

4. Donor HODs approve
   └─ Marketing HOD: Approve/Reject 40K
   └─ Sales HOD: Approve/Reject 60K
   └─ All must approve (all-or-nothing)

5. Budget transfers
```

**Approval Matrix Applied**:
- Level 1: Source HOD (always)
- Level 2: Donor HODs for Source HOD (skipped - no Source HOD allocations for external)
- Level 3: SPG (always executes for external - not conditional)
- Level 4: Donor HODs for SPG (always executes - SPG selected depts)

---

## 17. Complete Workflow Example: EXTERNAL Request

### Scenario
- **Department**: Engineering
- **Request**: Need 100K more budget
- **Type**: EXTERNAL (from other departments)
- **Initiator Action**: Submits request for 100K (NO project selection)

---

### Phase 1: Preview (What Initiator Sees)

**Cross-Utilization Approval Matrix** evaluated:

```json
{
  "approval_levels": [
    {
      "id": "source_hod",
      "name": "Source HOD Approval",
      "business_role_code": "HOD",
      "resolver": "requesting_department",
      "when": "always"
    },
    {
      "id": "spg_allocation",
      "name": "SPG Budget Allocation",
      "business_role_code": "SPG",
      "resolver": "account",
      "when": "request.type == 'external' OR shortfall_exists"
    },
    {
      "id": "donor_hods_spg",
      "name": "Donor HOD Approvals",
      "business_role_code": "HOD",
      "resolver": "donor_departments",
      "when": "spg_allocated",
      "strategy": {"mode": "parallel", "for_each": "spg_donor_departments"}
    }
  ]
}
```

**Preview Workflow Displayed**:
```
Cross-Utilization (EXTERNAL)
├─ Step 1: Proposal Submitted ✓
├─ Step 2: Source HOD Approval (Pending)
├─ Step 3: SPG Budget Allocation (Will Execute)
├─ Step 4: Donor HOD Approvals (Dynamic)
└─ Step 5: Budget Transfer (Pending)

Note: For EXTERNAL requests, SPG will allocate which
departments/projects to use. You will not select projects.

Proposal Approval (after cross-util completes)
└─ Step 6: VP Approval (if 5-10L)
```

---

### Phase 2: Execution

**Step 1: Initiator Submits**
- Type: EXTERNAL
- Amount needed: 100K
- No project selections (initiator doesn't see other dept budgets)

**Context at Submission**:
```python
{
  "request_type": "external",
  "requesting_department_id": "engineering_id",
  "requested_amount": 100000,
  "total_allocated": 0,  # No allocations yet
  "donor_department_ids": [],  # Unknown yet
  "spg_allocation_count": 0
}
```

---

**Step 2: Source HOD (Engineering HOD) Reviews**
- Reviews request: "Engineering needs 100K from other departments"
- No allocations to adjust (nothing selected yet)
- Approves the REQUEST

**Context After HOD Approval** (unchanged):
```python
{
  "request_type": "external",
  "requesting_department_id": "engineering_id",
  "requested_amount": 100000,
  "total_allocated": 0,  # Still no allocations
  "spg_allocation_count": 0
}
```

**Actual Workflow Generated After HOD**:
```
Step 1: Trigger ✓ Completed
Step 2: Source HOD Approval ✓ Completed
Step 3: SPG Allocation → Pending (request.type == 'external' = True)
```

---

**Step 3: SPG Allocates**

SPG receives request:
- Engineering needs 100K
- SPG has visibility to ALL department budgets
- SPG selects:
  - Marketing Dept, Project Alpha: 40K (available: 80K)
  - Sales Dept, Project Beta: 60K (available: 100K)
- Total allocated: 100K
- SPG approves allocation

**Budget Reservations Created**:
```
Marketing Project Alpha: RESERVE 40K
Sales Project Beta: RESERVE 60K
```

**Allocations Created**:
```python
CrossUtilizationAllocation:
  - donor_project_id: marketing_project_alpha
  - donor_department_id: marketing_dept
  - amount: 40000
  - created_by_role: "spg"

CrossUtilizationAllocation:
  - donor_project_id: sales_project_beta
  - donor_department_id: sales_dept
  - amount: 60000
  - created_by_role: "spg"
```

---

**Step 4: Dynamic Donor HOD Steps Generated**

**New Context After SPG**:
```python
{
  "request_type": "external",
  "requesting_department_id": "engineering_id",
  "requested_amount": 100000,
  "total_allocated": 0,  # No Source HOD allocations
  "spg_allocated": 100000,
  "spg_allocation_count": 2,
  "spg_donor_department_ids": ["marketing_id", "sales_id"]
}
```

**System Generates Donor HOD Steps**:
```
Step 4a: Marketing HOD Approval → Pending
  └─ Review: Give 40K from Project Alpha to Engineering

Step 4b: Sales HOD Approval → Pending
  └─ Review: Give 60K from Project Beta to Engineering
```

---

**Step 4a: Marketing HOD Responds**
- ✅ APPROVES giving 40K

**Step 4b: Sales HOD Responds**
- ✅ APPROVES giving 60K

**All donor HODs approved → Step 5 executes**

---

**Step 5: Budget Transfer**
```
Convert Reservations to Transfers:
  Marketing Project Alpha: 40K → TRANSFER to Engineering Proposal
  Sales Project Beta: 60K → TRANSFER to Engineering Proposal

Total transferred: 100K
```

**Cross-Utilization Request = COMPLETED**

---

**Step 6: Proposal Approval Workflow Starts**
- Engineering proposal now has 100K budget
- Trigger regular proposal approval based on amount
- VP/EVP/Dy.CEO/CEO approval (based on Proposal Approval Matrix)

---

### Rejection Scenario (All-or-Nothing)

**If Sales HOD REJECTS**:
```
Step 4a: Marketing HOD ✓ Approved (40K)
Step 4b: Sales HOD ✗ REJECTED (60K)

→ System detects rejection
→ RELEASE ALL reservations:
   - Marketing Project Alpha: 40K → RELEASED
   - Sales Project Beta: 60K → RELEASED

→ Cross-Utilization Request = REJECTED
→ Notify:
   - Initiator (Engineering)
   - Source HOD (Engineering HOD)
   - SPG
   - All donor HODs

→ Proposal CANNOT proceed (insufficient budget)
```

---

## Section 18: Budget Allocation and Tracking

### Overview

Cross-utilization budget flow involves **three-phase budget lifecycle**:
1. **RESERVE**: Lock budget when HOD allocates (pending approval)
2. **TRANSFER**: Move budget when all approvals complete
3. **RELEASE**: Free budget on rejection

Budget is tracked in **two places** (kept in sync):
- **BudgetAllocation**: Central tracking entity (account-level)
- **AOPProjectYear**: Source of truth for planned budget (project-level)

---

### Core Entities

#### 1. AOPProject (Annual Operating Plan Project)
```python
class AOPProject:
    # Identity
    project_no: str          # "P-001"
    name: str               # "Marketing Automation Platform"
    department_id: UUID     # Engineering Department
    fiscal_year: int        # 2024

    # Relationships
    years: List[AOPProjectYear]  # Multi-year allocations
    capex_proposals: List[CapExProposal]  # Linked proposals
```

#### 2. AOPProjectYear (Fiscal Year Budget)
```python
class AOPProjectYear:
    project_id: UUID
    fiscal_year: int

    # Financial Fields
    planned: Decimal              # Planned budget from AOP
    actuals_till_date: Decimal   # Already spent
    estimate: Decimal            # Estimated total spend
    likely: Decimal             # Likely total spend
    approved: Decimal           # Approved amount

    # Budget Tracking (for proposals)
    allocated_amount: Decimal    # Allocated to approved proposals
    reserved_amount: Decimal     # Reserved by pending proposals/cross-util

    @property
    def available_amount(self) -> Decimal:
        """planned - allocated - reserved - actuals"""
        return (
            self.planned
            - self.allocated_amount
            - self.reserved_amount
            - self.actuals_till_date
        )
```

**Key Insight**: `allocated_amount` and `reserved_amount` are maintained separately to track:
- What's committed (allocated)
- What's locked but not yet committed (reserved)

---

#### 3. BudgetAllocation (Central Budget Tracking)
```python
class BudgetAllocation:
    # Scope
    account_id: UUID
    workspace_id: UUID
    department_id: UUID
    fiscal_year: int

    # Classification
    budget_type: str  # "capex", "opex"
    category: str     # "IT", "Infrastructure"

    # Polymorphic Entity Link
    entity_type: str  # "Department", "AOPProject", "Workspace", "CapExProposal"
    entity_id: UUID   # ID of the entity

    # AOP Project Link
    aop_project_id: UUID  # NULL for department-level allocations

    # Budget Amounts
    total_budget: Decimal        # Total from AOP or other source
    allocated_amount: Decimal    # Used by approved proposals
    reserved: Decimal            # Locked by pending proposals/cross-util
    committed_amount: Decimal    # Contracts signed
    spent_amount: Decimal        # Actually spent

    @property
    def available_budget(self) -> Decimal:
        """total_budget - allocated_amount - reserved"""
        return self.total_budget - self.allocated_amount - self.reserved
```

**Budget States**:
```
TOTAL_BUDGET (from AOP)
  ├─ ALLOCATED (approved proposals)
  ├─ RESERVED (pending approvals)
  ├─ AVAILABLE (free to use)
  ├─ COMMITTED (contracts signed)
  └─ SPENT (actually spent)
```

**Polymorphic Design**: BudgetAllocation can be for:
- **Department**: Departmental pool
- **AOPProject**: Specific AOP project line item
- **Workspace**: Workspace-level pool
- **CapExProposal**: Proposal-specific allocation

---

#### 4. BudgetReservation (Reservation Tracking)
```python
class BudgetReservation:
    # Link to Budget
    budget_allocation_id: UUID  # Which BudgetAllocation

    # Reservation Type
    reservation_type: str  # "proposal" or "cross_util_allocation"

    # Entity Being Reserved For
    entity_type: str  # "CapExProposal" or "CrossUtilizationAllocation"
    entity_id: UUID   # ID of the entity

    # Amount and Status
    amount: Decimal
    status: str  # "active", "released", "converted"

    # Timestamps
    reserved_at: datetime
    released_at: datetime
    expires_at: datetime  # Auto-release for stalled proposals

    # Audit
    reserved_by: UUID
    notes: str
```

**Lifecycle**:
1. **ACTIVE**: Budget reserved when proposal/allocation submitted
2. **CONVERTED**: Reservation converted to allocation when approved
3. **RELEASED**: Reservation released when rejected

---

#### 5. CrossUtilizationAllocation (Donor Link)
```python
class CrossUtilizationAllocation:
    # Request Link
    request_id: UUID  # CrossUtilizationRequest

    # Donor Budget Link
    donor_budget_id: UUID       # BudgetAllocation (donor's budget)
    donor_department_id: UUID   # Department providing budget
    donor_project_id: UUID      # AOPProject providing budget (if applicable)

    # Allocation Details
    allocated_amount: Decimal
    status: str  # "pending", "approved", "transferred", "cancelled"

    # Allocation Actor
    allocated_by: UUID
    allocated_by_role: str  # "initiator", "hod", "spg"

    # Versioning (for tracking changes)
    version: int
    superseded_by: UUID  # If allocation was modified
    is_current: bool

    # Donor HOD Approval
    approved_by_donor_hod: UUID
    approved_by_donor_hod_role: str
    approved_by_donor_hod_at: datetime
    donor_hod_notes: str
```

**Key Relationship**: `donor_budget_id` → `BudgetAllocation` (entity_type='AOPProject')
- This links the cross-util allocation to the donor's AOP project budget

---

#### 6. CapExBudgetMovement (Audit Trail)
```python
class CapExBudgetMovement:
    # Movement Type
    movement_type: str  # "reserve", "release", "allocate", "transfer_in", "transfer_out"

    # Budget Link
    budget_allocation_id: UUID

    # Amount and Context
    amount: Decimal
    currency: str
    fiscal_year: int

    # Audit
    performed_by: UUID
    performed_at: datetime
    reason: str

    # Context (before/after snapshots)
    context: dict  # MovementContext with before/after values

    # Entity Links
    proposal_id: UUID
    from_entity: dict  # {"type": "BudgetAllocation", "id": "...", "name": "..."}
    to_entity: dict
```

**Movement Types**:
- **reserve**: Lock budget for pending approval
- **release**: Free budget on rejection
- **allocate**: Convert reservation to allocation on approval
- **transfer_in**: Receive budget from another allocation
- **transfer_out**: Send budget to another allocation

---

### Budget Flow for Cross-Utilization

#### Phase 1: Request Creation
```python
# Initiator creates request
request = CrossUtilizationRequest(
    requesting_entity_type="Department",
    requesting_entity_id=engineering_dept_id,
    requested_amount=Decimal("100000.00"),  # ₹1L
    status="draft"
)
```

**No budget operations yet** - just request created.

---

#### Phase 2: HOD Allocation (`allocate_from_projects`)

**Service Method**: `CrossUtilizationService.allocate_from_projects()`

**Steps**:

1. **HOD selects AOP projects** to take budget from:
```python
project_allocations = [
    {"aop_project_id": "marketing_project_alpha", "allocated_amount": 40000},
    {"aop_project_id": "sales_project_beta", "allocated_amount": 60000}
]
```

2. **For each project allocation**:

a. **Get AOPProject**:
```python
aop_project = await aop_repo.get_by_id(aop_project_id)
# AOPProject: "Marketing Automation Platform"
# department_id: Marketing Department
```

b. **Find BudgetAllocation for this project**:
```python
budget_alloc = await budget_repo.find_one(
    entity_type='AOPProject',
    entity_id=aop_project_id,
    fiscal_year=2024,
    budget_type='capex',
    is_active=True
)
# BudgetAllocation:
#   total_budget: 500,000
#   allocated_amount: 200,000
#   reserved: 0
#   available_budget: 300,000
```

c. **Create CrossUtilizationAllocation**:
```python
allocation = CrossUtilizationAllocation(
    request_id=request_id,
    donor_budget_id=budget_alloc.id,  # Links to BudgetAllocation
    donor_department_id=aop_project.department_id,  # Marketing Dept
    donor_project_id=aop_project.id,  # Marketing Project
    allocated_amount=40000,
    status='pending',
    allocated_by=hod_user_id,
    donor_name=aop_project.name
)
```

d. **Reserve budget** via `BudgetMutationService.reserve_cross_util_allocation()`:
```python
await budget_mutation_service.reserve_cross_util_allocation(
    allocation_id=allocation.id,
    donor_allocation_id=budget_alloc.id,
    amount=40000,
    reserved_by=hod_user_id,
    cross_util_request_id=request_id
)
```

**Budget Mutation Service Does**:

i. **Create BudgetReservation**:
```python
reservation = BudgetReservation(
    budget_allocation_id=budget_alloc.id,
    reservation_type='cross_util_allocation',
    entity_type='CrossUtilizationAllocation',
    entity_id=allocation.id,
    amount=40000,
    status='active',
    reserved_by=hod_user_id
)
```

ii. **Update BudgetAllocation**:
```python
budget_alloc.reserved += 40000
# Before: reserved=0, available=300,000
# After:  reserved=40,000, available=260,000
```

iii. **Update AOPProjectYear**:
```python
await project_service.adjust_reserved_amount(
    aop_project_id,
    fiscal_year=2024,
    delta=40000
)
# AOPProjectYear.reserved_amount += 40000
```

iv. **Create CapExBudgetMovement**:
```python
movement = CapExBudgetMovement(
    movement_type='reserve',
    budget_allocation_id=budget_alloc.id,
    amount=40000,
    context={
        'before_reserved': 0,
        'after_reserved': 40000,
        'before_available': 300000,
        'after_available': 260000
    },
    reason='Cross-util allocation for request {request_id}'
)
```

3. **Repeat for all allocations** (Marketing 40K + Sales 60K)

4. **Update request**:
```python
request.total_allocated = 100000  # Sum of all allocations
request.status = 'allocated'  # Fully allocated
```

**Result**: Budget is now **RESERVED** in:
- BudgetAllocation (reserved field)
- AOPProjectYear (reserved_amount field)
- BudgetReservation (status='active')

---

#### Phase 3: Donor HOD Approval (`approve_donor_hod`)

**Service Method**: `CrossUtilizationService.approve_donor_hod()`

**Steps**:

1. **Donor HOD approves**:
```python
await cross_util_service.approve_donor_hod(
    allocation_id=marketing_allocation_id,
    approved_by=marketing_hod_id,
    approved_by_role='HOD',
    notes='Approved - budget available'
)
```

2. **Update CrossUtilizationAllocation**:
```python
allocation.status = 'approved'
allocation.approved_by_donor_hod = marketing_hod_id
allocation.approved_by_donor_hod_at = datetime.utcnow()
```

3. **Budget stays RESERVED** (not transferred yet!):
```python
# BudgetAllocation.reserved REMAINS 40000
# AOPProjectYear.reserved_amount REMAINS 40000
# BudgetReservation.status REMAINS 'active'
```

**Key Insight** (from code comments at line 972-982):
```
IMPORTANT: DON'T convert reservation yet!
Budget stays in RESERVED state until final workflow approval.

Budget Lifecycle:
1. Allocation created → donor.reserved += amount
2. Donor HOD approves → donor.reserved (no change, stays reserved!)
3. Final approval → donor.reserved -= amount, transfer executes
4. If rejected → donor.reserved -= amount (release)

Conversion happens in CrossUtilWorkflowLifecycleHandler on workflow completion.
This ensures budget can be properly released if senior approver rejects.
```

4. **Check if all allocations approved**:
```python
if all(alloc.status == 'approved' for alloc in all_allocations):
    request.status = 'approved_by_donors'
    # Ready for senior approvals (VP/EVP/etc.)
```

---

#### Phase 4: Budget Transfer (`execute_budget_transfers`)

**Service Method**: `CrossUtilizationService.execute_budget_transfers()`

**Triggered**: After all approvals (donor HODs + senior approvers) complete

**Steps**:

1. **Get/Create target BudgetAllocation** (for requesting department):
```python
target_allocation = await _ensure_target_department_allocation(
    request=request,
    target_department_id=engineering_dept_id,
    fiscal_year=2024,
    created_by=performed_by
)
# Creates BudgetAllocation if not exists:
#   entity_type='Department'
#   entity_id=engineering_dept_id
#   total_budget=0 (will increase via transfers)
```

2. **For each approved allocation**:

a. **Transfer budget** via `BudgetMutationService.record_transfer()`:
```python
await budget_mutation_service.record_transfer(
    from_allocation_id=marketing_budget_alloc.id,  # Donor
    to_allocation_id=target_allocation.id,         # Target (Engineering)
    amount=40000,
    performed_by=performed_by,
    cross_util_request_id=request.id
)
```

**Transfer Does**:

i. **Update donor BudgetAllocation**:
```python
donor.allocated_amount -= 40000
# Before: allocated=200,000
# After:  allocated=160,000
```

ii. **Update target BudgetAllocation**:
```python
recipient.allocated_amount += 40000
# Before: allocated=0
# After:  allocated=40,000
```

iii. **Update AOPProjectYear for donor**:
```python
await project_service.adjust_allocated_amount(
    donor.aop_project_id,
    fiscal_year=2024,
    delta=-40000
)
# AOPProjectYear.allocated_amount -= 40000
```

iv. **Update AOPProjectYear for target** (if target has AOP link):
```python
await project_service.adjust_allocated_amount(
    recipient.aop_project_id,
    fiscal_year=2024,
    delta=40000
)
# AOPProjectYear.allocated_amount += 40000
```

v. **Create 2 CapExBudgetMovements**:
```python
# Donor movement
CapExBudgetMovement(
    movement_type='transfer_out',
    budget_allocation_id=donor.id,
    amount=40000,
    from_entity={'type': 'BudgetAllocation', 'id': donor.id},
    to_entity={'type': 'BudgetAllocation', 'id': recipient.id}
)

# Recipient movement
CapExBudgetMovement(
    movement_type='transfer_in',
    budget_allocation_id=recipient.id,
    amount=40000,
    from_entity={'type': 'BudgetAllocation', 'id': donor.id},
    to_entity={'type': 'BudgetAllocation', 'id': recipient.id}
)
```

b. **Release reservation** via `BudgetMutationService.release_cross_util_allocation()`:
```python
await budget_mutation_service.release_cross_util_allocation(
    allocation_id=allocation.id,
    donor_allocation_id=marketing_budget_alloc.id,
    released_by=performed_by,
    reason='Transfer completed'
)
```

**Release Does**:

i. **Find BudgetReservation**:
```python
reservation = await reservation_repo.find_active_by_entity(
    entity_type='CrossUtilizationAllocation',
    entity_id=allocation.id
)
```

ii. **Update BudgetAllocation**:
```python
donor.reserved -= 40000
# Before: reserved=40,000, available=260,000
# After:  reserved=0, available=300,000
```

iii. **Update BudgetReservation**:
```python
reservation.status = 'released'
reservation.released_at = datetime.utcnow()
```

iv. **Update AOPProjectYear**:
```python
await project_service.adjust_reserved_amount(
    donor.aop_project_id,
    fiscal_year=2024,
    delta=-40000
)
# AOPProjectYear.reserved_amount -= 40000
```

v. **Create CapExBudgetMovement**:
```python
CapExBudgetMovement(
    movement_type='release',
    budget_allocation_id=donor.id,
    amount=40000,
    reason='Cross-util transfer completed'
)
```

c. **Update CrossUtilizationAllocation**:
```python
allocation.status = 'completed'
allocation.transferred_at = datetime.utcnow()
```

3. **Repeat for all allocations** (Marketing 40K + Sales 60K)

4. **Update request**:
```python
request.status = 'completed'
request.completed_at = datetime.utcnow()
```

**Final State**:
```
Donor (Marketing Project):
  BudgetAllocation:
    allocated_amount: 160,000 (was 200,000)  ✅ -40K transferred
    reserved: 0 (was 40,000)                 ✅ Released
    available: 300,000 (unchanged)           ✅ Same (allocated - reserved)

  AOPProjectYear:
    allocated_amount: 160,000 (was 200,000)  ✅ -40K transferred
    reserved_amount: 0 (was 40,000)          ✅ Released
    available: 300,000 (unchanged)           ✅ Same

Target (Engineering Department):
  BudgetAllocation:
    allocated_amount: 100,000 (was 0)        ✅ +100K received (40K+60K)
    reserved: 0
    available: 100,000
```

---

#### Phase 5: Rejection (`reject_donor_hod`)

**Service Method**: `CrossUtilizationService.reject_donor_hod()`

**If any donor HOD rejects**:

1. **Update CrossUtilizationAllocation**:
```python
allocation.status = 'rejected'
allocation.donor_hod_notes = rejection_reason
```

2. **Release reservation** via `BudgetMutationService.release_cross_util_allocation()`:
```python
await budget_mutation_service.release_cross_util_allocation(
    allocation_id=allocation.id,
    donor_allocation_id=donor_budget_alloc.id,
    released_by=rejected_by,
    reason=f'Donor HOD rejected: {rejection_reason}'
)
```

**Release Does** (same as Phase 4b):
- Update BudgetAllocation: reserved -= amount
- Update BudgetReservation: status = 'released'
- Update AOPProjectYear: reserved_amount -= amount
- Create CapExBudgetMovement (movement_type='release')

3. **Update request**:
```python
request.status = 'partially_rejected'
# May need re-allocation from different projects
```

**All-or-Nothing Rejection**:
- If ANY donor HOD rejects → entire request fails
- All other reservations are also released
- Budget returns to AVAILABLE state

---

### Double Accounting Pattern

Budget is tracked in **TWO places** and kept in sync:

#### BudgetAllocation (Central Hub)
```python
BudgetAllocation:
  total_budget: 500,000       # From AOP
  allocated_amount: 200,000   # Approved proposals
  reserved: 40,000            # Pending approvals
  available: 260,000          # Free to use
```

#### AOPProjectYear (Source of Truth)
```python
AOPProjectYear:
  planned: 500,000            # From AOP upload
  allocated_amount: 200,000   # Mirrors BudgetAllocation.allocated_amount
  reserved_amount: 40,000     # Mirrors BudgetAllocation.reserved
  actuals_till_date: 0        # Actually spent
  available: 260,000          # Same calculation
```

**Kept in Sync By**: `BudgetMutationService` + `AOPProjectPortAdapter`
- Every operation that updates BudgetAllocation
- Also updates corresponding AOPProjectYear
- Via `project_service.adjust_reserved_amount()` and `adjust_allocated_amount()`

**Why Double Accounting?**:
1. **BudgetAllocation**: Polymorphic, flexible, queryable across all entity types
2. **AOPProjectYear**: Financial source of truth, matches AOP planning documents
3. **Sync**: Ensures consistency for reporting and auditing

---

### Audit Trail

Every budget operation creates **CapExBudgetMovement** record:

```python
Movement Timeline for 40K Transfer:

[1] RESERVE (HOD allocates)
    movement_type: 'reserve'
    amount: 40,000
    context: {
      before_reserved: 0,
      after_reserved: 40,000,
      before_available: 300,000,
      after_available: 260,000
    }

[2] TRANSFER_OUT (Budget leaves donor)
    movement_type: 'transfer_out'
    amount: 40,000
    from_entity: Marketing Project
    to_entity: Engineering Department
    context: {
      before_allocated: 200,000,
      after_allocated: 160,000
    }

[3] TRANSFER_IN (Budget enters target)
    movement_type: 'transfer_in'
    amount: 40,000
    from_entity: Marketing Project
    to_entity: Engineering Department
    context: {
      before_allocated: 0,
      after_allocated: 40,000
    }

[4] RELEASE (Reservation released)
    movement_type: 'release'
    amount: 40,000
    context: {
      before_reserved: 40,000,
      after_reserved: 0,
      before_available: 260,000,
      after_available: 300,000
    }
```

**Complete audit trail** shows:
- Who performed operation (performed_by)
- When it happened (performed_at)
- Why it happened (reason)
- Before/after state (context)
- Related entities (proposal_id, cross_util_request_id)

---

### Key Insights

1. **Three-Phase Lifecycle**: RESERVE → TRANSFER → RELEASE
   - Budget is locked (reserved) during approvals
   - Transferred only after all approvals
   - Released immediately on rejection

2. **Donor HOD Approval ≠ Transfer**:
   - Approval just records consent
   - Budget stays RESERVED until final approval
   - Allows rollback if senior approver rejects

3. **Double Accounting**:
   - BudgetAllocation: Central tracking
   - AOPProjectYear: Financial source of truth
   - Kept in sync by BudgetMutationService

4. **Polymorphic Design**:
   - BudgetAllocation works for any entity type
   - CrossUtilizationAllocation can pull from any budget source
   - Flexible for future enhancements

5. **Audit Trail**:
   - Every operation logged in CapExBudgetMovement
   - Complete before/after snapshots
   - Full accountability and debugging support

6. **All-or-Nothing**:
   - Any rejection releases all reservations
   - No partial transfers
   - Clean rollback on failure

---

## Section 19: Temporal Workflow Integration

### Overview

Cross-utilization uses **Temporal** for durable workflow orchestration. The system is **database-driven**:
1. Approval matrix stored in database
2. Workflow generator creates steps from matrix
3. Temporal executes steps with retries and durability
4. State survives failures and restarts

**Architecture**:
```
Database (Approval Matrix)
      ↓
CrossUtilWorkflowGenerator (generates steps)
      ↓
DefinitionExecutorWorkflow (Temporal orchestrator)
      ↓
Activities (thin wrappers calling services)
      ↓
Services (business logic)
```

---

### Core Components

#### 1. CrossUtilWorkflowGenerator

**Location**: `core_platform/services/finance/capex/workflow/cross_util_workflow_generator.py`

**Purpose**: Generates workflow steps from approval matrix configuration

**Key Methods**:

```python
class CrossUtilWorkflowGenerator:

    async def generate_workflow(
        self,
        request_id: UUID,
        account_id: UUID
    ) -> Dict[str, Any]:
        """
        Generate complete workflow definition for cross-util request.

        1. Get CrossUtilizationRequest
        2. Match approval matrix (by amount + playbook)
        3. Generate steps from matrix.approval_levels
        4. Return workflow definition for Temporal
        """
        # Match matrix by amount range
        matrix = await self._match_approval_matrix(
            account_id=account_id,
            playbook_id=request.playbook_id,
            amount=request.requested_amount
        )

        # Generate steps
        steps = await self._generate_steps(
            request=request,
            matrix=matrix,
            account_id=account_id
        )

        return {
            "workflow_type": "cross_utilization",
            "request_id": str(request_id),
            "matrix_id": str(matrix.id),
            "steps": steps
        }
```

**Step Types Generated**:
1. **initiator_hod**: Source HOD reviews and adjusts allocations
2. **spg_allocation**: SPG allocates additional budget (conditional)
3. **donor_hod**: Dynamic donor HOD approvals (generated after allocations)
4. **senior_approval**: VP/EVP/Dy.CEO/CEO approval (amount-based)

---

#### 2. Dynamic Donor HOD Step Generation

**Challenge**: Donor HOD approvers unknown until allocations finalized

**Solution**: Two-phase generation

**Phase 1: Initial Workflow Generation**
```python
def _generate_donor_hod_placeholder(self, request, level_config):
    """
    Generate placeholder for donor HOD approvals.

    Actual steps generated after allocations finalized.
    """
    return {
        "step_number": 3,
        "step_type": "donor_hod",
        "step_name": "Donor HOD Approvals",
        "dynamic": True,  # Will be replaced
        "parallel": True,  # All donor HODs approve in parallel
        "note": "Exact approvers determined after allocations"
    }
```

**Phase 2: After HOD Allocates**
```python
async def generate_donor_hod_steps(
    self,
    request_id: UUID,
    account_id: UUID
) -> List[Dict[str, Any]]:
    """
    Generate donor HOD approval steps after allocations finalized.

    Called after:
    - Initiator HOD approves (with or without edits)
    - SPG allocates (if applicable)
    """
    # 1. Get all allocations
    allocations = await self.allocation_repo.find_by_request(request_id)

    # 2. Group by donor department
    dept_allocations: Dict[UUID, List] = {}
    for allocation in allocations:
        dept_id = allocation.donor_department_id
        if dept_id not in dept_allocations:
            dept_allocations[dept_id] = []
        dept_allocations[dept_id].append(allocation)

    # 3. Generate one step per department
    steps = []
    for dept_id, dept_allocs in dept_allocations.items():
        # Calculate total from this department
        total_amount = sum(alloc.allocated_amount for alloc in dept_allocs)

        # Resolve HOD for this department
        hod = await self._resolve_hod(dept_id, account_id)

        step = {
            "step_id": f"donor_hod_{dept_id}",
            "step_type": "donor_hod_approval",
            "department_id": str(dept_id),
            "approver_name": hod.name,
            "approver_email": hod.email,
            "amount": float(total_amount),
            "allocation_ids": [str(a.id) for a in dept_allocs],
            "parallel_group": "donor_hods",  # All execute in parallel
            "sla_hours": 72
        }
        steps.append(step)

    return steps
```

**Result**: Dynamic steps based on actual allocations
- If HOD selects 2 departments → 2 donor HOD steps
- If SPG adds 1 more department → 3 donor HOD steps
- All execute in parallel (require: "all" approval)

---

#### 3. DefinitionExecutorWorkflow

**Location**: `flow/temporal/workflows/definition_executor_workflow.py`

**Purpose**: Main Temporal workflow orchestrator

**Pattern**: Database-driven workflow execution

```python
@workflow.defn
class DefinitionExecutorWorkflow:
    """
    Database-driven workflow executor.

    Executes workflow definitions from database through dynamic agent resolution.
    Supports conditional logic, parallel execution, and state management.
    """

    def __init__(self):
        self.workflow_run_id: UUID = None
        self.state = WorkflowState(
            status=WorkflowStatus.PENDING,
            current_step_id=None,
            completed_steps=[],
            failed_steps=[],
            pending_approvals={},
            context={},
            outputs={}
        )
        self._approval_decisions: Dict[str, ApprovalDecision] = {}

    @workflow.run
    async def run(self, input: WorkflowInput) -> WorkflowOutput:
        """
        Execute workflow with full type safety and observability.

        1. Initialize state
        2. Record workflow start
        3. Execute step groups sequentially
        4. Handle approvals via signals
        5. Track state and events
        6. Return final output
        """
        # Initialize
        self.workflow_run_id = input.workflow_run_id
        self.state.status = WorkflowStatus.RUNNING
        self.state.context = {
            "entity": input.entity_data,
            "entity_type": input.entity_type
        }

        # Record start
        await workflow.execute_activity(
            "record_workflow_started",
            args=[{"workflow_run_id": str(self.workflow_run_id)}],
            task_queue="workflow-execution-queue",
            start_to_close_timeout=timedelta(seconds=10)
        )

        # Execute step groups
        for step_group in input.workflow_definition.step_groups:
            await self._execute_step_group(step_group)

        # Complete
        self.state.status = WorkflowStatus.COMPLETED
        return WorkflowOutput(
            workflow_run_id=self.workflow_run_id,
            status=self.state.status,
            outputs=self.state.outputs
        )
```

**State Management**:
- All state in workflow instance variables
- Survives Temporal worker restarts
- Queryable via workflow queries
- Fully durable and replayed on failure

---

#### 4. Workflow Signals

**Purpose**: External control of running workflows

**Signal Types**:

```python
@workflow.signal
async def approve_step(self, decision: ApprovalDecision):
    """
    Handle approval/rejection of approval steps.

    Args:
        decision: {
            "step_id": "donor_hod_marketing",
            "approved": True,
            "approved_by": user_id,
            "notes": "Approved - budget available"
        }
    """
    self._approval_decisions[decision.step_id] = decision

@workflow.signal
async def pause(self):
    """Pause workflow execution"""
    self._is_paused = True

@workflow.signal
async def resume(self):
    """Resume paused workflow"""
    self._is_paused = False

@workflow.signal
async def cancel(self):
    """Cancel workflow execution"""
    self._is_cancelled = True
```

**Usage Example**:
```python
# From API endpoint
client = await get_temporal_client()

# Send approval decision
await client.get_workflow_handle(workflow_id).signal(
    "approve_step",
    ApprovalDecision(
        step_id="donor_hod_marketing",
        approved=True,
        approved_by=user_id,
        notes="Approved"
    )
)
```

---

#### 5. Workflow Queries

**Purpose**: Read workflow state without modifying it

**Query Types**:

```python
@workflow.query
def get_status(self) -> str:
    """Get current workflow status"""
    return self.state.status

@workflow.query
def get_state(self) -> WorkflowState:
    """Get full workflow state"""
    return self.state

@workflow.query
def get_outputs(self) -> Dict[str, Any]:
    """Get workflow outputs"""
    return self.state.outputs

@workflow.query
def get_pending_approvals(self) -> List[str]:
    """Get list of pending approval step IDs"""
    return [
        step_id for step_id, status in self.state.pending_approvals.items()
        if status == "pending"
    ]
```

**Usage Example**:
```python
# From API endpoint
handle = client.get_workflow_handle(workflow_id)

# Query current status
status = await handle.query("get_status")

# Query pending approvals
pending = await handle.query("get_pending_approvals")
```

---

#### 6. Temporal Activities

**Location**: `flow/temporal/activities/cross_util_activities.py`

**Pattern**: Thin wrappers that delegate to services

**No business logic** - just call services and transform data for Temporal

```python
@activity.defn
async def validate_cross_util_request(request_id: str) -> Dict[str, Any]:
    """
    Validate request - thin wrapper.

    Delegates to: CrossUtilizationService
    """
    activity.logger.info(f"Validating cross-util request | id={request_id}")

    async with get_async_session_context() as session:
        service = CrossUtilizationService(session)

        # ✅ Delegate to service
        request, allocations = await service.get_request_with_allocations(
            UUID(request_id)
        )

        # Return dict format expected by workflow
        return {
            "id": str(request.id),
            "type": request.type,
            "status": request.status,
            "requested_amount": float(request.requested_amount),
            "requesting_department_id": str(request.requesting_department_id)
        }

@activity.defn
async def allocate_from_projects(
    request_id: str,
    project_allocations: List[Dict[str, Any]],
    allocated_by: str
) -> Dict[str, Any]:
    """
    HOD allocates budget from projects - thin wrapper.

    Delegates to: CrossUtilizationService.allocate_from_projects()
    """
    async with get_async_session_context() as session:
        service = CrossUtilizationService(session)

        result = await service.allocate_from_projects(
            request_id=UUID(request_id),
            project_allocations=project_allocations,
            allocated_by=UUID(allocated_by)
        )

        return result.data

@activity.defn
async def approve_donor_hod(
    allocation_id: str,
    approved_by: str,
    notes: Optional[str] = None
) -> Dict[str, Any]:
    """
    Donor HOD approves allocation - thin wrapper.

    Delegates to: CrossUtilizationService.approve_donor_hod()
    """
    async with get_async_session_context() as session:
        service = CrossUtilizationService(session)

        allocation = await service.approve_donor_hod(
            allocation_id=UUID(allocation_id),
            approved_by=UUID(approved_by),
            approved_by_role='HOD',
            notes=notes
        )

        return {
            "allocation_id": str(allocation.id),
            "status": allocation.status,
            "approved_at": allocation.approved_by_donor_hod_at.isoformat()
        }

@activity.defn
async def execute_budget_transfers(
    request_id: str,
    performed_by: str
) -> Dict[str, Any]:
    """
    Execute final budget transfers - thin wrapper.

    Delegates to: CrossUtilizationService.execute_budget_transfers()
    """
    async with get_async_session_context() as session:
        service = CrossUtilizationService(session)

        result = await service.execute_budget_transfers(
            request_id=UUID(request_id),
            performed_by=UUID(performed_by)
        )

        return result
```

**Key Activities**:
1. `validate_cross_util_request` - Validate request
2. `allocate_from_projects` - HOD allocates budget
3. `approve_donor_hod` - Donor HOD approves
4. `execute_budget_transfers` - Transfer budget after all approvals
5. `resolve_hod_approver` - Resolve HOD for department
6. `resolve_spg_approvers` - Resolve SPG members

---

### Workflow Execution Flow

#### Step 1: Workflow Submission

```python
# API endpoint receives proposal
proposal = await proposal_service.create_proposal(...)

# Check if cross-utilization needed
if proposal.requested_amount > department_budget:
    shortfall = proposal.requested_amount - department_budget

    # Create cross-util request
    request = await cross_util_service.create_request(
        triggering_entity_type='CapExProposal',
        triggering_entity_id=proposal.id,
        requested_amount=shortfall
    )

    # Generate workflow definition
    generator = CrossUtilWorkflowGenerator(session)
    workflow_def = await generator.generate_workflow(
        request_id=request.id,
        account_id=proposal.account_id
    )

    # Start Temporal workflow
    client = await get_temporal_client()
    handle = await client.start_workflow(
        DefinitionExecutorWorkflow.run,
        args=[WorkflowInput(
            workflow_run_id=workflow_run.id,
            workflow_definition=workflow_def,
            entity_type='CrossUtilizationRequest',
            entity_id=request.id
        )],
        id=f"cross-util-{request.id}",
        task_queue="workflow-execution-queue"
    )
```

---

#### Step 2: Workflow Execution

**Temporal Orchestrator**:

```python
# DefinitionExecutorWorkflow.run()

# Step 1: Initiator HOD Approval
await workflow.execute_activity(
    "wait_for_hod_approval",
    args=[request_id]
)

# Wait for signal
await workflow.wait_condition(
    lambda: "initiator_hod" in self._approval_decisions
)

hod_decision = self._approval_decisions["initiator_hod"]

if not hod_decision.approved:
    # HOD rejected → end workflow
    return WorkflowOutput(status="rejected")

# Step 2: HOD Allocates Budget
hod_allocations = hod_decision.allocations  # From UI

await workflow.execute_activity(
    "allocate_from_projects",
    args=[request_id, hod_allocations, hod_user_id]
)

# Check if shortfall exists
request_data = await workflow.execute_activity(
    "get_request_status",
    args=[request_id]
)

# Step 3: SPG Allocation (Conditional)
if request_data["has_shortfall"]:
    await workflow.execute_activity(
        "notify_spg",
        args=[request_id, request_data["shortfall"]]
    )

    # Wait for SPG allocation
    await workflow.wait_condition(
        lambda: "spg_allocation" in self._approval_decisions
    )

    spg_decision = self._approval_decisions["spg_allocation"]

    await workflow.execute_activity(
        "allocate_from_projects",
        args=[request_id, spg_decision.allocations, spg_user_id]
    )

# Step 4: Generate Donor HOD Steps (Dynamic)
donor_hod_steps = await workflow.execute_activity(
    "generate_donor_hod_steps",
    args=[request_id, account_id]
)

# Step 5: Donor HOD Approvals (Parallel)
donor_hod_tasks = []
for step in donor_hod_steps:
    task = workflow.wait_condition(
        lambda: step["step_id"] in self._approval_decisions
    )
    donor_hod_tasks.append(task)

# Wait for ALL donor HODs to approve
await asyncio.gather(*donor_hod_tasks)

# Check if any rejection
for step in donor_hod_steps:
    decision = self._approval_decisions[step["step_id"]]
    if not decision.approved:
        # Rejection → release all reservations
        await workflow.execute_activity(
            "release_all_reservations",
            args=[request_id]
        )
        return WorkflowOutput(status="rejected")

# Step 6: Senior Approval (VP/EVP/etc.)
senior_step = workflow_def.steps.find(s => s.type == "senior_approval")
if senior_step:
    await workflow.wait_condition(
        lambda: "senior_approval" in self._approval_decisions
    )

    senior_decision = self._approval_decisions["senior_approval"]

    if not senior_decision.approved:
        await workflow.execute_activity(
            "release_all_reservations",
            args=[request_id]
        )
        return WorkflowOutput(status="rejected")

# Step 7: Execute Budget Transfer
await workflow.execute_activity(
    "execute_budget_transfers",
    args=[request_id, performed_by]
)

# Complete
return WorkflowOutput(status="completed")
```

---

### Approval Matrix Configuration

**Example**: Cross-Utilization Approval Matrix

```json
{
  "id": "cu-matrix-001",
  "name": "Cross-Utilization Approval (₹0-₹50L)",
  "playbook_id": "capex-playbook-001",
  "workflow_type": "cross_utilization",
  "conditions": {
    "workflow_type": "cross_utilization",
    "amount_min": 0,
    "amount_max": 5000000
  },
  "priority": 100,
  "approval_levels": [
    {
      "level": 1,
      "name": "Source HOD Review",
      "step_type": "initiator_hod",
      "business_role_code": "HOD",
      "resolver": "requesting_department",
      "when": "always",
      "can_edit_allocations": true,
      "sla_hours": 48,
      "description": "Source department HOD reviews and can modify budget allocation"
    },
    {
      "level": 2,
      "name": "SPG Allocation",
      "step_type": "spg_allocation",
      "business_role_code": "SPG",
      "resolver": "account",
      "when": "shortfall_exists",
      "strategy": {
        "mode": "parallel",
        "require": "any"
      },
      "sla_hours": 336,
      "description": "SPG allocates additional budget if shortfall exists"
    },
    {
      "level": 3,
      "name": "Donor HOD Approvals",
      "step_type": "donor_hod",
      "business_role_code": "HOD",
      "resolver": "donor_departments",
      "when": "always",
      "strategy": {
        "mode": "parallel",
        "for_each": "donor_departments",
        "require": "all"
      },
      "sla_hours": 72,
      "description": "Donor department HODs approve releasing their budget"
    },
    {
      "level": 4,
      "name": "VP Approval",
      "step_type": "senior_approval",
      "business_role_code": "VP",
      "resolver": "account",
      "when": "always",
      "sla_hours": 48,
      "description": "VP approves cross-utilization"
    }
  ]
}
```

**Matrix Matching**:
```python
# Amount: ₹30L
# Matches: "Cross-Utilization Approval (₹0-₹50L)"

# Amount: ₹60L
# Matches: "Cross-Utilization Approval (₹50L-₹1Cr)"
# Different matrix with EVP instead of VP
```

---

### Error Handling and Retries

#### Activity Retry Policy

```python
# Temporal automatic retries for transient failures
retry_policy = RetryPolicy(
    initial_interval=timedelta(seconds=1),
    maximum_interval=timedelta(seconds=60),
    backoff_coefficient=2.0,
    maximum_attempts=10
)

await workflow.execute_activity(
    "allocate_from_projects",
    args=[...],
    retry_policy=retry_policy,
    start_to_close_timeout=timedelta(minutes=5)
)
```

**Handles**:
- Database connection failures
- Temporary network issues
- Deadlocks and transaction conflicts

---

#### Workflow Error Handling

```python
try:
    await workflow.execute_activity("execute_budget_transfers", ...)
except Exception as e:
    # Log error
    workflow.logger.error(f"Budget transfer failed: {e}")

    # Rollback: release all reservations
    await workflow.execute_activity(
        "release_all_reservations",
        args=[request_id]
    )

    # Notify users
    await workflow.execute_activity(
        "send_failure_notification",
        args=[request_id, str(e)]
    )

    # Mark workflow as failed
    self.state.status = WorkflowStatus.FAILED
    self.state.error = str(e)

    raise
```

---

### Workflow Lifecycle Hooks

**Purpose**: Execute logic at specific workflow events

**Implementation**: Lifecycle handler service

```python
class CrossUtilWorkflowLifecycleHandler:
    """
    Handles lifecycle events for cross-util workflows.

    Called by Temporal activities at workflow milestones.
    """

    async def on_workflow_started(
        self,
        workflow_run_id: UUID,
        request_id: UUID
    ):
        """
        Called when workflow starts.

        - Update request status to 'in_progress'
        - Send notification to initiator HOD
        """
        pass

    async def on_hod_approved(
        self,
        workflow_run_id: UUID,
        request_id: UUID,
        allocations: List[Dict]
    ):
        """
        Called after HOD approves and allocates.

        - Generate donor HOD approval steps
        - Send notifications to donor HODs
        """
        # Generate dynamic steps
        generator = CrossUtilWorkflowGenerator(self.session)
        donor_steps = await generator.generate_donor_hod_steps(
            request_id=request_id,
            account_id=account_id
        )

        # Store in workflow context for Temporal
        return donor_steps

    async def on_all_approvals_complete(
        self,
        workflow_run_id: UUID,
        request_id: UUID
    ):
        """
        Called after all approvals complete.

        - Execute budget transfers
        - Convert reservations to allocations
        - Update request status to 'completed'
        """
        pass

    async def on_workflow_rejected(
        self,
        workflow_run_id: UUID,
        request_id: UUID,
        rejected_by: UUID,
        reason: str
    ):
        """
        Called when workflow is rejected.

        - Release all budget reservations
        - Update request status to 'rejected'
        - Send rejection notifications
        """
        # Release all reservations
        await self.cross_util_service.release_all_reservations(request_id)

        # Update request
        request = await self.request_repo.get_by_id(request_id)
        request.status = 'rejected'
        request.rejection_reason = reason
        request.rejected_by = rejected_by
        request.rejected_at = datetime.utcnow()

        await self.request_repo.update_entity(request)
```

---

### Key Temporal Patterns Used

#### 1. Database-Driven Execution
- Workflow definition stored in database
- Generator reads matrix and creates steps
- Temporal executes steps, not hardcoded logic

#### 2. Dynamic Step Injection
- Donor HOD steps unknown at workflow start
- Generated after allocations finalized
- Inserted into running workflow

#### 3. Signal-Based Approvals
- Approvals don't block activities
- Workflow waits for signals
- UI posts signals via API

#### 4. Parallel Execution
- All donor HODs approve in parallel
- Use `asyncio.gather()` for parallel tasks
- Fail-fast on any rejection

#### 5. State Persistence
- All state in workflow instance variables
- Survives worker restarts
- Queryable via workflow queries

#### 6. Activity Retries
- Automatic retries for transient failures
- Exponential backoff
- Configurable per activity

---

### Temporal Worker Configuration

**Location**: `flow/temporal/worker.py`

**Registration**:
```python
from temporalio.worker import Worker
from flow.temporal.workflows import DefinitionExecutorWorkflow
from flow.temporal.activities import cross_util_activities

async def create_worker(client):
    """Create and configure Temporal worker"""

    # Register workflows
    workflows = [DefinitionExecutorWorkflow]

    # Register activities
    activities = [
        cross_util_activities.validate_cross_util_request,
        cross_util_activities.allocate_from_projects,
        cross_util_activities.approve_donor_hod,
        cross_util_activities.execute_budget_transfers,
        cross_util_activities.resolve_hod_approver,
        cross_util_activities.resolve_spg_approvers,
        # ... more activities
    ]

    # Create worker
    worker = Worker(
        client,
        task_queue="workflow-execution-queue",
        workflows=workflows,
        activities=activities,
        max_concurrent_workflow_tasks=100,
        max_concurrent_activities=100
    )

    return worker

# Start worker
async def main():
    client = await get_temporal_client()
    worker = await create_worker(client)
    await worker.run()
```

---

### Integration Points

#### 1. Proposal Workflow Integration

**Option A**: Cross-util as activity in proposal workflow

```python
@workflow.defn
class CapExProposalWorkflow:

    @workflow.run
    async def run(self, proposal_id: UUID):
        # 1. Validate proposal
        await workflow.execute_activity(validate_proposal, proposal_id)

        # 2. Check budget
        budget_check = await workflow.execute_activity(check_budget, proposal_id)

        # 3. If shortfall → trigger cross-util
        if budget_check.has_shortfall:
            # Start cross-util child workflow
            cu_handle = await workflow.execute_child_workflow(
                DefinitionExecutorWorkflow.run,
                args=[...cross_util_workflow_input...],
                id=f"cross-util-{proposal_id}"
            )

            # Wait for cross-util to complete
            cu_result = await cu_handle.result()

            if cu_result.status != "completed":
                # Cross-util failed → reject proposal
                return ProposalOutput(status="rejected", reason="Budget allocation failed")

        # 4. Continue with proposal approval
        await workflow.execute_activity(request_proposal_approval, proposal_id)
```

**Option B**: Standalone cross-util workflow (current)

- Proposal creates cross-util request
- Workflow runs independently
- Proposal waits for budget transfer via webhook/signal

---

### Monitoring and Observability

#### 1. Temporal UI

**Access**: http://localhost:8080 (development)

**Features**:
- View running workflows
- See workflow history (all events)
- Replay workflows for debugging
- Query workflow state
- Send signals manually

---

#### 2. Workflow Events

**Logged Events**:
```python
# Every step execution logged
workflow.logger.info(
    f"📦 Step {step.name} started | "
    f"type={step.type} | "
    f"approver={approver}"
)

# Every signal received
workflow.logger.info(
    f"📬 Signal received | "
    f"type={signal_name} | "
    f"payload={payload}"
)

# Every activity execution
activity.logger.info(
    f"🔧 Activity {activity_name} | "
    f"args={args}"
)
```

**Available in**:
- Temporal UI (workflow history)
- Application logs
- Database (workflow_tracking_events table)

---

### Key Insights

1. **Database-Driven Architecture**:
   - Workflow configuration in database (not code)
   - Generator creates steps from approval matrix
   - Temporal executes, doesn't define workflow

2. **Dynamic Step Generation**:
   - Donor HOD steps unknown at start
   - Generated after allocations finalized
   - Inserted into running workflow

3. **Signal-Based Approvals**:
   - UI posts approval decisions as signals
   - Workflow waits for signals
   - Non-blocking, async approval flow

4. **Thin Activity Wrappers**:
   - Activities have NO business logic
   - Just call services and transform data
   - Service layer has all logic

5. **Fault Tolerance**:
   - Automatic retries on failures
   - State survives worker restarts
   - Budget reservations protect consistency

6. **Parallel Execution**:
   - All donor HODs approve in parallel
   - Fail-fast on any rejection
   - Efficient for multiple approvers

7. **Lifecycle Hooks**:
   - Handlers for workflow events
   - Budget operations at right times
   - Notifications and state updates

---

**Status**: Technical Design Complete ✅

**Next Steps**:
1. ✅ Budget allocation and tracking documented
2. ✅ Temporal workflow integration documented
3. Implement resolver registry
4. Extend approval matrix entity with `approval_requirement` field
5. Update workflow generator for additional resolver types
6. Build admin UI for matrix configuration
7. Frontend implementation
