# Roles and Users Are at Account Level

## 🎯 Key Principle

**Roles and Users are ALWAYS at the Account level, NOT at the Workspace level.**

---

## 📊 The Model

```
Account (Tenant)
├── Users (via account_memberships)
│   └── User gets roles AT ACCOUNT LEVEL
├── Roles (account-scoped)
│   ├── Permissions (what actions?)
│   └── Resource Access (which resources?)
└── Workspaces (data isolation)
    └── User membership controls DATA ACCESS
        (NOT role assignment)
```

---

## 🔑 Database Schema

### Users Table (Global)
```sql
users
├── id: uuid (PK)
├── email: varchar (globally unique)
├── display_name: varchar
├── created_at: timestamp
└── updated_at: timestamp

-- Users are GLOBAL entities
-- NOT tied to any specific account
```

### Account Memberships (User → Account)
```sql
account_memberships
├── id: uuid (PK)
├── account_id: uuid (FK → accounts) ← User belongs to Account
├── user_id: uuid (FK → users)
├── username: varchar (account-scoped)
├── status: varchar (active, invited, suspended)
├── created_at: timestamp
└── updated_at: timestamp

Unique: (account_id, user_id)

-- This links a user to an account
-- One user can belong to MULTIPLE accounts (multi-tenant)
```

### Roles Table (Account-Scoped)
```sql
roles
├── id: uuid (PK)
├── account_id: uuid (FK → accounts) ← Role belongs to Account
├── name: varchar
├── description: text
├── is_system: boolean (built-in roles)
├── created_at: timestamp
└── updated_at: timestamp

Unique: (account_id, name)

-- Roles are ACCOUNT-SCOPED
-- Each account has its own set of roles
```

### User Roles (User → Role at Account Level)
```sql
user_roles
├── id: uuid (PK)
├── account_id: uuid (FK → accounts) ← IMPORTANT!
├── user_id: uuid (FK → users)
├── role_id: uuid (FK → roles)
├── assigned_by: uuid (FK → users)
├── assigned_at: timestamp
├── created_at: timestamp
└── updated_at: timestamp

Unique: (account_id, user_id, role_id)

-- User gets role AT ACCOUNT LEVEL
-- NOT at workspace level
```

### Workspace Memberships (User → Workspace for Data Access)
```sql
workspace_memberships
├── workspace_id: uuid (PK, FK → workspaces)
├── user_id: uuid (PK, FK → users)
├── status: varchar (active, invited, suspended)
├── joined_at: timestamp
├── created_at: timestamp
└── updated_at: timestamp

Primary Key: (workspace_id, user_id)

-- This controls DATA ACCESS
-- NOT role assignment
-- User's roles come from account_id, not workspace
```

---

## 🔐 Access Control Flow

### Step 1: User Authenticates
```python
# User logs in
user = authenticate("alice@acme.com", password)

# Get user's accounts
accounts = get_user_accounts(user.id)
# → [Acme Corp, Beta Inc]

# User selects account (or uses slug from URL)
selected_account = "acme-corp"
```

### Step 2: Get User's Roles (at Account Level)
```python
# Get roles for THIS account
user_roles = get_user_roles(user.id, account_id="acme-corp")
# → [Account Admin, CapEx Manager]

# Get all permissions from roles
permissions = get_permissions_from_roles(user_roles)
# → ["system.admin", "capex.proposals.create", ...]
```

### Step 3: Get User's Workspaces (Data Access)
```python
# Get workspaces user can access in THIS account
workspaces = get_user_workspaces(user.id, account_id="acme-corp")
# → [North Region, East Region]

# User selects workspace (via X-Workspace-Id header)
current_workspace = "north-region"
```

### Step 4: Construct CurrentUser
```python
current_user = CurrentUser(
    id=user.id,
    email=user.email,
    
    # ACCOUNT context
    account_id="acme-corp",
    
    # ROLES (from account level)
    permissions=["system.admin", "capex.proposals.create", ...],
    is_admin=True,
    
    # WORKSPACES (data access)
    workspace_ids=["north-region", "east-region"],
    current_workspace_id="north-region",  # From header
    
    # DEPARTMENTS (optional)
    department_ids=["marketing", "it"]
)
```

---

## 🎯 Examples

### Example 1: Multi-Account User

**User**: alice@example.com

**Account 1: Acme Corp**
```
Account Membership:
├── account_id: acme-corp
├── user_id: alice-uuid
└── status: active

Roles (at Acme Corp account level):
├── Account Admin
└── CapEx Manager

Workspaces (data access in Acme Corp):
├── North Region
└── East Region

Result:
- Alice has Account Admin role in Acme Corp
- Alice can access North + East region data
- Alice's permissions come from Account Admin + CapEx Manager roles
```

**Account 2: Beta Inc**
```
Account Membership:
├── account_id: beta-inc
├── user_id: alice-uuid
└── status: active

Roles (at Beta Inc account level):
└── Budget Viewer (limited role)

Workspaces (data access in Beta Inc):
└── HQ Workspace

Result:
- Alice has Budget Viewer role in Beta Inc (different from Acme Corp!)
- Alice can only access HQ workspace data
- Alice's permissions in Beta Inc come from Budget Viewer role ONLY
```

**Key Point**: Same user, different roles in different accounts! ✅

---

### Example 2: Role Assignment Flow

**Admin wants to make Bob a CapEx Manager**

```python
# ❌ WRONG: Assign role at workspace level
workspace_membership = WorkspaceMembership(
    workspace_id=north_region_id,
    user_id=bob.id,
    role_id=capex_manager_role_id  # ❌ NO! Workspace doesn't have roles
)

# ✅ CORRECT: Assign role at account level
user_role = UserRole(
    account_id=acme_corp_id,  # ✅ Account level
    user_id=bob.id,
    role_id=capex_manager_role_id,
    assigned_by=admin.id
)

# Then separately: Give Bob workspace access (for data)
workspace_membership = WorkspaceMembership(
    workspace_id=north_region_id,
    user_id=bob.id,
    status="active"
)
```

**Result**:
- Bob has CapEx Manager role **across ALL workspaces** in Acme Corp account
- Bob can only see data from North Region workspace (due to workspace membership)
- If you add Bob to East Region workspace → He has same CapEx Manager permissions there too

---

## 🎨 UI Examples

### Admin: Assign Roles to User

```
Manage User: Bob Johnson
Account: Acme Corp

┌─────────────────────────────────────────────┐
│ Roles (Account Level)                       │
├─────────────────────────────────────────────┤
│ ☑ CapEx Manager                             │
│ ☐ Budget Viewer                             │
│ ☐ Account Admin                             │
│ ☐ Approver                                  │
└─────────────────────────────────────────────┘

┌─────────────────────────────────────────────┐
│ Workspace Access (Data Isolation)           │
├─────────────────────────────────────────────┤
│ ☑ North Region                              │
│ ☑ East Region                               │
│ ☐ South Region                              │
│ ☐ West Region                               │
└─────────────────────────────────────────────┘

Note:
- Roles apply to ALL workspaces Bob has access to
- Workspace membership controls which DATA Bob can see
```

### User Profile Display

```
Alice Smith
alice@acme.com

Account: Acme Corp
Roles: Account Admin, CapEx Manager ← Account level

Workspaces: ← Data access
├── North Region (active)
└── East Region (active)

Departments: ← Optional
├── Marketing (lead)
└── IT (member)

Permissions: ← Derived from roles
├── system.admin
├── capex.proposals.create
├── capex.proposals.update
└── ... (100 more)
```

---

## 🔍 Query Patterns

### Get User's Roles in an Account
```python
async def get_user_roles(
    user_id: UUID,
    account_id: UUID
) -> List[Role]:
    """Get all roles for user in specific account"""
    
    query = (
        select(Role)
        .join(UserRole)
        .where(
            UserRole.user_id == user_id,
            UserRole.account_id == account_id,  # ← Account level!
            Role.account_id == account_id
        )
    )
    
    return await session.execute(query)
```

### Get User's Permissions in an Account
```python
async def get_user_permissions(
    user_id: UUID,
    account_id: UUID
) -> List[str]:
    """Get all permissions for user in specific account"""
    
    # Get user's roles in this account
    roles = await get_user_roles(user_id, account_id)
    
    # Get permissions from all roles
    permissions = []
    for role in roles:
        role_perms = await get_role_permissions(role.id)
        permissions.extend(role_perms)
    
    # Remove duplicates
    return list(set(permissions))
```

### Check Permission (with Account Context)
```python
async def check_permission(
    user_id: UUID,
    account_id: UUID,
    permission: str
) -> bool:
    """Check if user has permission in account"""
    
    # Get user's permissions in this account
    permissions = await get_user_permissions(user_id, account_id)
    
    # Check exact match or wildcard
    return (
        permission in permissions or
        "system.admin" in permissions or
        f"{permission.split('.')[0]}.*" in permissions
    )
```

---

## 🎯 Why Account-Level Roles?

### ✅ Advantages:

1. **Consistency**
   - User has SAME role across all workspaces in account
   - No confusion about "which role do I have in this workspace?"

2. **Simplicity**
   - One place to manage roles (account level)
   - Not per-workspace, not per-department

3. **Scalability**
   - Adding 100 workspaces? User's role doesn't change
   - No need to assign role 100 times

4. **Multi-Tenancy**
   - User can have DIFFERENT roles in different accounts
   - Perfect for consultants, contractors

5. **Follows Industry Standards**
   - Linear: Roles at org level
   - GitHub: Roles at org level
   - Slack: Roles at workspace level (but workspace = account in their model)

### ❌ What We're NOT Doing:

1. **NOT workspace-level roles**
   - ❌ User has "Admin" in North Region, "Viewer" in East Region
   - This creates confusion and management overhead

2. **NOT department-level roles**
   - ❌ User has "Manager" in IT dept, "Viewer" in Marketing dept
   - Department is just for budget ownership, not access control

---

## 🔐 Complete Access Model

```
User Authentication
├── Account Selection (from URL slug or account picker)
│   └── Determines which ROLES user has
│
├── Role Assignment (at Account level)
│   ├── Determines PERMISSIONS (what actions?)
│   └── Determines RESOURCE ACCESS (which resources?)
│
├── Workspace Selection (via X-Workspace-Id header)
│   └── Determines DATA FILTERING (which data?)
│
└── Department Membership (optional)
    └── For UI hints (budget ownership, expertise)
```

### Access Check Example:
```python
# Can Alice create a proposal in North Region for IT department?

# 1. Check Account-Level Permission
has_permission = await check_permission(
    alice.id,
    "acme-corp",
    "capex.proposals.create"
)  # ✅ True (from CapEx Manager role)

# 2. Check Workspace Access (data filtering)
has_workspace = await check_workspace_access(
    alice.id,
    "north-region"
)  # ✅ True (Alice is member of North Region)

# 3. Check Playbook Enabled in Workspace
is_enabled = await is_playbook_enabled(
    "north-region",
    "capex"
)  # ✅ True (CapEx enabled in North Region)

# 4. Check Resource Access (RLAC - optional)
has_dept_access = await check_department_access(
    alice.id,
    "IT"
)  # ✅ True (Alice has access to IT department)

# Result: ✅ ALLOWED
```

---

## ✅ Summary

### Core Principles:

1. **Users are GLOBAL**
   - Not tied to any account
   - Can belong to multiple accounts

2. **Roles are ACCOUNT-SCOPED**
   - Each account has its own roles
   - User gets roles AT ACCOUNT LEVEL
   - Same user can have different roles in different accounts

3. **Workspaces are for DATA ACCESS**
   - NOT for role assignment
   - User's permissions come from account-level roles
   - Workspace membership just filters which DATA user sees

4. **Departments are OPTIONAL**
   - For budget ownership
   - For knowledge organization
   - NOT for access control

### The Tables:

```sql
users (global)
├── account_memberships (user → account)
│   └── user_roles (user → role AT ACCOUNT LEVEL)
│       └── roles (account-scoped)
│           ├── permissions (RBAC)
│           └── resource_access (RLAC)
│
├── workspace_memberships (data access)
│   └── Controls which data user sees
│
└── department_memberships (optional)
    └── Budget ownership, expertise
```

### Access Flow:

```
User logs in
→ Select account (from URL or picker)
→ Get roles from account (permissions)
→ Get workspaces from account (data access)
→ Select workspace (via header)
→ Get departments (optional context)
→ CurrentUser ready!
```

Perfect! 🎯

