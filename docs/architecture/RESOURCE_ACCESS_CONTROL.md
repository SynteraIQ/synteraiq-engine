# Resource-Level Access Control (RLAC)

## 🎯 The Problem

Current permissions are **action-based**:
- ✅ `capex.proposals.create` - User can create proposals
- ❌ But can user create proposals in **ALL departments**?
- ❌ Can user access **ALL playbooks**?
- ❌ Can user see **ALL documents**?

**We need Resource-Level Access Control (RLAC)** in addition to RBAC!

---

## 🏗️ Two-Layer Access Model

### Layer 1: RBAC (What actions can user perform?)
```
Role: "CapEx Manager"
Permissions:
├── capex.proposals.create    ← Can create
├── capex.proposals.update    ← Can update
├── capex.approvals.approve   ← Can approve
└── capex.documents.read      ← Can read documents
```

### Layer 2: RLAC (Which resources can user access?)
```
Role: "CapEx Manager" (at Account level)
Resource Access:
├── Playbooks: [CapEx, Budget]           ← Can access these playbooks
├── Departments: [IT, Marketing]         ← Can manage these departments
├── Workflows: [Standard Approval]       ← Can use these workflows
├── Templates: [IT Equipment Template]   ← Can use these templates
└── Document Categories: [Policies, SOPs] ← Can access these categories

NOTE: User gets resource access through ROLES (not direct assignment)
```

**Combined Check**:
```
Can Alice create a proposal for HR department?
├── RBAC: Does Alice have "capex.proposals.create"? ✅
└── RLAC: Does Alice have access to "HR" department? ❌

Result: DENIED (has permission but not resource access)
```

---

## 📊 Resource Access Tables

### 1. User-Playbook Access
**Table**: `user_playbook_access`

**Purpose**: Control which playbooks a user can access

```sql
user_playbook_access
├── id: uuid (PK)
├── user_id: uuid (FK → users)
├── playbook_id: varchar (capex, budget, field)
├── access_level: varchar (read, write, admin)
├── granted_by: uuid (FK → users)
├── granted_at: timestamp
├── expires_at: timestamp (optional)
├── is_active: boolean
├── created_at: timestamp
└── updated_at: timestamp

Unique Constraint: (user_id, playbook_id)
```

**Example**:
```
User: Alice
Playbook Access:
├── CapEx → admin (full access)
├── Budget → read (view only)
└── Field Ops → (no access)
```

---

### 2. User-Department Access
**Table**: `user_department_access`

**Purpose**: Control which departments a user can manage/view

```sql
user_department_access
├── id: uuid (PK)
├── user_id: uuid (FK → users)
├── department_id: uuid (FK → departments)
├── access_level: varchar (read, write, admin)
├── scope: varchar (budget, proposals, documents, all)
├── granted_by: uuid (FK → users)
├── granted_at: timestamp
├── is_active: boolean
├── created_at: timestamp
└── updated_at: timestamp

Unique Constraint: (user_id, department_id)
```

**Example**:
```
User: Bob (IT Manager)
Department Access:
├── IT → admin, scope: all (full control)
├── Marketing → read, scope: budget (view budget only)
└── HR → (no access)
```

---

### 3. User-Workflow Access
**Table**: `user_workflow_access`

**Purpose**: Control which workflow templates a user can use/modify

```sql
user_workflow_access
├── id: uuid (PK)
├── user_id: uuid (FK → users)
├── workflow_template_id: uuid (FK → workflow_templates)
├── access_level: varchar (use, edit, admin)
├── granted_by: uuid (FK → users)
├── granted_at: timestamp
├── is_active: boolean
├── created_at: timestamp
└── updated_at: timestamp

Unique Constraint: (user_id, workflow_template_id)
```

**Example**:
```
User: Charlie (Approver)
Workflow Access:
├── Standard Approval → use (can approve in this workflow)
├── Express Approval → use (can approve in this workflow)
├── Emergency Approval → (no access)
```

---

### 4. User-Template Access
**Table**: `user_template_access`

**Purpose**: Control which proposal/document templates a user can use

```sql
user_template_access
├── id: uuid (PK)
├── user_id: uuid (FK → users)
├── template_id: uuid (FK → templates)
├── template_type: varchar (proposal, document, sow)
├── access_level: varchar (use, edit, admin)
├── granted_by: uuid (FK → users)
├── granted_at: timestamp
├── is_active: boolean
├── created_at: timestamp
└── updated_at: timestamp

Unique Constraint: (user_id, template_id)
```

**Example**:
```
User: Dave (Procurement)
Template Access:
├── IT Equipment Template → use (can create proposals from it)
├── Software License Template → use
├── Building Construction Template → (no access)
```

---

### 5. User-Document Category Access
**Table**: `user_document_category_access`

**Purpose**: Control which document categories a user can access

```sql
user_document_category_access
├── id: uuid (PK)
├── user_id: uuid (FK → users)
├── category: varchar (policies, sops, contracts, financial)
├── department_id: uuid (FK → departments, optional)
├── playbook_id: varchar (optional)
├── access_level: varchar (read, write, admin)
├── granted_by: uuid (FK → users)
├── granted_at: timestamp
├── is_active: boolean
├── created_at: timestamp
└── updated_at: timestamp

Unique Constraint: (user_id, category, department_id, playbook_id)
```

**Example**:
```
User: Eve (Finance Manager)
Document Category Access:
├── Financial Reports → admin (IT + Marketing depts)
├── Budget Templates → write (all depts)
├── HR Policies → read (all depts)
└── Legal Contracts → (no access)
```

---

## 🎯 Unified Access Control Model

### Role-Based Resource Access (RBRA)
**Instead of individual user assignments, use ROLES to grant resource access**

```sql
-- Role grants both permissions AND resource access
-- Roles are at ACCOUNT LEVEL (not workspace level)
role_resource_access
├── id: uuid (PK)
├── account_id: uuid (FK → accounts)  ← Account-scoped
├── role_id: uuid (FK → roles)
├── resource_type: varchar (playbook, department, workflow, template, category)
├── resource_id: varchar (uuid or string)
├── access_level: varchar (read, write, admin)
├── scope: varchar (optional - specific scope within resource)
├── created_at: timestamp
└── updated_at: timestamp

Unique Constraint: (account_id, role_id, resource_type, resource_id)
```

### Role Definition with Resource Access
```json
{
  "role": {
    "name": "IT Department Manager",
    "permissions": [
      "capex.proposals.create",
      "capex.proposals.update",
      "capex.approvals.approve",
      "capex.documents.read"
    ],
    "resource_access": [
      {
        "resource_type": "playbook",
        "resource_id": "capex",
        "access_level": "admin"
      },
      {
        "resource_type": "department",
        "resource_id": "IT",
        "access_level": "admin",
        "scope": "all"
      },
      {
        "resource_type": "department",
        "resource_id": "Marketing",
        "access_level": "read",
        "scope": "budget"
      },
      {
        "resource_type": "workflow",
        "resource_id": "standard_approval",
        "access_level": "use"
      },
      {
        "resource_type": "template",
        "resource_id": "it_equipment_template",
        "access_level": "use"
      },
      {
        "resource_type": "document_category",
        "resource_id": "policies",
        "access_level": "read"
      }
    ]
  }
}
```

---

## 🔐 Complete Access Check Flow

### Comprehensive Permission Check
```python
async def check_complete_access(
    user_id: UUID,
    action: str,  # e.g., "capex.proposals.create"
    resource_context: dict
) -> AccessCheckResult:
    """
    Complete access check: RBAC + RLAC
    """

    # 1. Check RBAC (Does user have permission?)
    has_permission = await check_permission(user_id, action)
    if not has_permission:
        return AccessCheckResult(
            allowed=False,
            reason="Missing permission: {action}"
        )

    # 2. Check Playbook Access (Can user access this playbook?)
    if resource_context.get("playbook_id"):
        has_playbook_access = await check_playbook_access(
            user_id,
            resource_context["playbook_id"]
        )
        if not has_playbook_access:
            return AccessCheckResult(
                allowed=False,
                reason=f"No access to playbook: {resource_context['playbook_id']}"
            )

    # 3. Check Department Access (Can user access this department?)
    if resource_context.get("department_id"):
        has_dept_access = await check_department_access(
            user_id,
            resource_context["department_id"],
            scope=resource_context.get("scope", "all")
        )
        if not has_dept_access:
            return AccessCheckResult(
                allowed=False,
                reason=f"No access to department: {resource_context['department_id']}"
            )

    # 3b. Budget APIs and department membership (implemented)
    # CapEx budget endpoints (allocations, movements, projects/available, etc.) enforce department
    # access via UserContextService.get_user_accessible_departments(user_id). Non-admin users are
    # restricted to departments they belong to (department_memberships); admins see all. See
    # USER_MEMBERSHIP_MODEL.md and WORKSPACE_VS_DEPARTMENT.md ("Department-Based Budget Access").

    # 4. Check Workflow Access (Can user use this workflow?)
    if resource_context.get("workflow_id"):
        has_workflow_access = await check_workflow_access(
            user_id,
            resource_context["workflow_id"]
        )
        if not has_workflow_access:
            return AccessCheckResult(
                allowed=False,
                reason=f"No access to workflow: {resource_context['workflow_id']}"
            )

    # 5. Check Template Access (Can user use this template?)
    if resource_context.get("template_id"):
        has_template_access = await check_template_access(
            user_id,
            resource_context["template_id"]
        )
        if not has_template_access:
            return AccessCheckResult(
                allowed=False,
                reason=f"No access to template: {resource_context['template_id']}"
            )

    # All checks passed!
    return AccessCheckResult(allowed=True)
```

---

## 🎨 UI Integration

### Role Management UI
```
Create/Edit Role: "IT Manager"

┌─────────────────────────────────────────────┐
│ Permissions (What actions?)                 │
├─────────────────────────────────────────────┤
│ ☑ Create Proposals                          │
│ ☑ Update Proposals                          │
│ ☑ Approve Proposals                         │
│ ☐ Delete Proposals                          │
└─────────────────────────────────────────────┘

┌─────────────────────────────────────────────┐
│ Playbook Access (Which playbooks?)          │
├─────────────────────────────────────────────┤
│ ☑ CapEx (admin)                             │
│ ☑ Budget (read)                             │
│ ☐ Field Operations                          │
└─────────────────────────────────────────────┘

┌─────────────────────────────────────────────┐
│ Department Access (Which departments?)      │
├─────────────────────────────────────────────┤
│ ☑ IT (admin, all scopes)                    │
│ ☑ Marketing (read, budget only)             │
│ ☐ HR                                        │
│ ☐ Operations                                │
└─────────────────────────────────────────────┘

┌─────────────────────────────────────────────┐
│ Workflow Access (Which workflows?)          │
├─────────────────────────────────────────────┤
│ ☑ Standard Approval (approver)              │
│ ☑ Express Approval (approver)               │
│ ☐ Emergency Approval                        │
└─────────────────────────────────────────────┘

┌─────────────────────────────────────────────┐
│ Template Access (Which templates?)          │
├─────────────────────────────────────────────┤
│ ☑ IT Equipment Template                     │
│ ☑ Software License Template                 │
│ ☐ Building Construction Template            │
└─────────────────────────────────────────────┘
```

---

## 📊 Simplified Approach: Resource Scoping in Permissions

### Alternative: Extend Permission Keys
Instead of separate tables, **encode resource access in permission keys**:

```json
{
  "permissions": [
    // Global permissions (all resources)
    "capex.proposals.read",

    // Department-scoped permissions
    "capex.proposals.create@dept:IT",
    "capex.proposals.create@dept:Marketing",
    "capex.proposals.update@dept:IT",

    // Playbook-scoped permissions
    "budget.allocations.read@playbook:budget",

    // Workflow-scoped permissions
    "workflow.approve@workflow:standard_approval",
    "workflow.approve@workflow:express_approval",

    // Template-scoped permissions
    "template.use@template:it_equipment",

    // Wildcard (admin)
    "capex.*@dept:*"  // All CapEx actions for all departments
  ]
}
```

### Permission Check with Scopes
```python
async def check_permission_with_scope(
    user_permissions: List[str],
    required_permission: str,
    resource_context: dict
) -> bool:
    """
    Check permission with resource scope
    """

    # Build scoped permission strings to check
    checks = [
        # 1. Exact match with scope
        f"{required_permission}@dept:{resource_context['department_id']}",

        # 2. Wildcard for this permission
        f"{required_permission}@dept:*",

        # 3. Global permission (no scope)
        required_permission,

        # 4. Admin wildcard
        "*.admin",
        "system.admin"
    ]

    # Check if user has any of the permission variants
    return any(perm in user_permissions for perm in checks)
```

**Advantages**:
- ✅ Simpler (no additional tables)
- ✅ Permission string is self-documenting
- ✅ Works with existing permission system

**Disadvantages**:
- ❌ Can get verbose for many resources
- ❌ Less flexible than separate tables

---

## 🎯 Recommended Hybrid Approach

### Use Both:
1. **Permissions** for actions (RBAC)
2. **Role Resource Access** for resource constraints (RLAC)

### Database Schema:
```sql
-- Permissions remain simple
permissions
├── key: "capex.proposals.create"
├── name: "Create CapEx Proposals"
└── category: "capex.proposals"

-- NEW: Role-Resource constraints
role_resource_access
├── role_id: uuid
├── resource_type: enum(playbook, department, workflow, template, category)
├── resource_id: varchar
├── access_level: enum(read, write, admin)
└── scope: varchar (optional)

-- User gets permissions through roles
-- User gets resource access through roles
-- Clean separation of concerns!
```

### Access Check:
```python
# Step 1: Check permission (RBAC)
if not await has_permission(user_id, "capex.proposals.create"):
    return False

# Step 2: Check resource access (RLAC)
if not await has_resource_access(user_id, "department", dept_id):
    return False

# Both passed → Allow
return True
```

---

## ✅ Summary

### Resource Access Control Levels:

1. **Playbook Access**
   - Which playbooks can user access?
   - Example: User has CapEx but not Field Ops

2. **Department Access**
   - Which departments can user manage?
   - Example: User manages IT but only views Marketing

3. **Workflow Access**
   - Which workflows can user use/approve?
   - Example: User can use Standard but not Emergency approval

4. **Template Access**
   - Which templates can user use?
   - Example: User can use IT templates but not Construction

5. **Document Category Access**
   - Which document categories can user access?
   - Example: User can read Policies but not Financial reports

### Implementation Options:

**Option A: Separate Tables** (More flexible)
- `user_playbook_access`
- `user_department_access`
- `user_workflow_access`
- `user_template_access`
- `user_document_category_access`

**Option B: Scoped Permissions** (Simpler)
- `capex.proposals.create@dept:IT`
- `workflow.approve@workflow:standard`
- Single permission table, encoded scopes

**Option C: Hybrid (Recommended)**
- Permissions for actions (clean)
- `role_resource_access` for constraints
- Best of both worlds!

### The Complete Model:
```
Account (Tenant)
├── Users (via account_memberships)
│   └── Get roles AT ACCOUNT LEVEL (via user_roles)
│
├── Roles (account-scoped)
│   ├── Permissions (RBAC - What actions?)
│   └── Resource Access (RLAC - Which resources?)
│
├── Workspace Memberships (Data isolation)
│   └── Controls which DATA user sees
│
└── Department Memberships (Optional ownership)
    └── Budget tracking, knowledge organization

KEY: Roles are at ACCOUNT level, NOT workspace level!
```

Perfect! 🎯

