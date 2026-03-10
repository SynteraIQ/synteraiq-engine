# User Membership Model - Complete Overview

## 🎯 User Has 3 Types of Memberships

```
User
├── Account Memberships (Which accounts user belongs to)
├── Workspace Memberships (Which workspaces user can access)
└── Department Memberships (Which departments user is associated with - optional)
```

---

## 📊 The 3 Membership Tables

### 1. Account Membership (Tenant Assignment)
**Table**: `account_memberships`

**Purpose**: Link users to accounts (tenant boundary)

```sql
account_memberships
├── id: uuid (PK)
├── account_id: uuid (FK → accounts)
├── user_id: uuid (FK → users)
├── username: varchar (account-scoped, optional)
├── status: varchar (active, invited, suspended)
├── role_hint: varchar (display only)
├── attributes: jsonb (flexible metadata)
├── created_at: timestamp
├── updated_at: timestamp
├── deleted_at: timestamp (soft delete)

Unique Constraint: (account_id, user_id)
```

**Example**:
```
User: alice@example.com
Account Membership:
├── account_id: Acme Corp
├── user_id: alice-uuid
├── username: alice.smith
├── status: active
└── role_hint: Senior Manager
```

---

### 2. Workspace Membership (Data Access)
**Table**: `workspace_memberships`

**Purpose**: Control which workspaces user can access (data isolation)

```sql
workspace_memberships
├── workspace_id: uuid (PK, FK → workspaces)
├── user_id: uuid (PK, FK → users)
├── status: varchar (active, invited, suspended)
├── joined_at: timestamp
├── attributes: jsonb (flexible metadata)
├── created_at: timestamp
├── updated_at: timestamp
├── created_by: uuid
├── updated_by: uuid

Primary Key: (workspace_id, user_id)
```

**Example**:
```
User: alice@example.com

Workspace Memberships:
1. workspace_id: North Region
   ├── status: active
   └── joined_at: 2025-01-15

2. workspace_id: East Region
   ├── status: active
   └── joined_at: 2025-02-01

Result: Alice can access data from BOTH North and East regions
```

---

### 3. Department Membership (Optional Association)
**Table**: `department_memberships`

**Purpose**: Indicate department ownership/expertise (NOT for data isolation)

```sql
department_memberships
├── department_id: uuid (PK, FK → departments)
├── user_id: uuid (PK, FK → users)
├── role: varchar (member, lead, coordinator, viewer)
├── status: varchar (active, inactive, suspended)
├── joined_at: timestamp
├── attributes: jsonb (flexible metadata)
├── created_at: timestamp
├── updated_at: timestamp
├── created_by: uuid
├── updated_by: uuid

Primary Key: (department_id, user_id)
```

**Example**:
```
User: alice@example.com

Department Memberships:
1. department_id: Marketing
   ├── role: lead
   └── status: active

2. department_id: IT
   ├── role: member
   └── status: active

Result:
- Alice "owns" Marketing department (can manage budget)
- Alice is a member of IT department
- But Alice can still see ALL departments (no data isolation)
```

---

## 🔑 Key Differences

| Membership Type | Purpose | Data Isolation? | Multi-Assignment? | Required? |
|----------------|---------|-----------------|-------------------|-----------|
| **Account** | Tenant boundary | ✅ YES | ✅ YES (multi-tenant user) | ✅ Required |
| **Workspace** | Data access control | ✅ YES | ✅ YES (multiple workspaces) | ✅ Required |
| **Department** | Budget ownership | ❌ NO | ✅ YES (multiple departments) | ❌ Optional |

---

## 🎯 Complete User Model

### User Entity
```python
class User(BaseEntity):
    """Global user identity"""

    # Core identity
    id: UUID
    email: str
    display_name: str

    # Relationships to memberships
    account_memberships: List[AccountMembership]
    workspace_memberships: List[WorkspaceMembership]
    department_memberships: List[DepartmentMembership]

    # NO DIRECT ROLES - Roles are assigned at ACCOUNT LEVEL
    # Roles are linked via: User → AccountMembership → Account → UserRoles → Roles
```

### CurrentUser (Runtime Context)
```python
class CurrentUser(BaseModel):
    """User context during API request"""

    # User identity
    id: UUID
    email: str
    display_name: str

    # ACCOUNT context (from account_memberships)
    account_id: UUID  # Current account
    account_slug: str

    # WORKSPACE context (from workspace_memberships)
    workspace_ids: List[UUID]  # All accessible workspaces
    current_workspace_id: Optional[UUID]  # Selected workspace (from X-Workspace-Id header)

    # DEPARTMENT context (from department_memberships - optional)
    department_ids: List[UUID]  # Departments user is associated with

    # PERMISSIONS (from roles)
    permissions: List[str]
    is_admin: bool  # Has system.admin permission
```

---

## 📋 User Journey with Memberships

### Step 1: User Signs Up via SSO
```python
# Create user
user = User(
    email="alice@acme.com",
    display_name="Alice Smith"
)

# Create account membership (first user = admin)
account_membership = AccountMembership(
    account_id=acme_corp_id,
    user_id=user.id,
    status="active"
)

# Assign Account Admin role
user_role = UserRole(
    user_id=user.id,
    role_id=account_admin_role_id
)

# At this point: Alice has account access but NO workspace access
```

### Step 2: Admin Assigns Workspace
```python
# Assign to North Region workspace
workspace_membership = WorkspaceMembership(
    workspace_id=north_region_id,
    user_id=alice.id,
    status="active",
    created_by=admin.id
)

# Now: Alice can see North Region's data
```

### Step 3: Optional Department Assignment
```python
# Assign as Marketing lead
department_membership = DepartmentMembership(
    department_id=marketing_id,
    user_id=alice.id,
    role="lead",
    status="active"
)

# Now: Alice "owns" Marketing department budget
# But: Can still see ALL departments (no isolation)
```

### Step 4: User Logs In
```python
# JWT token includes:
{
    "user_id": "alice-uuid",
    "account_id": "acme-corp-uuid",
    "workspace_ids": ["north-region-uuid"],  # From workspace_memberships
    "department_ids": ["marketing-uuid"],    # From department_memberships
    "permissions": ["system.admin", ...]     # From roles
}

# Frontend sends header:
X-Workspace-Id: north-region-uuid

# Backend constructs CurrentUser:
current_user = CurrentUser(
    id=alice.id,
    account_id=acme_corp_id,
    workspace_ids=[north_region_id],
    current_workspace_id=north_region_id,  # From header
    department_ids=[marketing_id],
    is_admin=True
)
```

---

## 🔍 Query Patterns

### Get User's Workspaces
```python
async def get_user_workspaces(user_id: UUID) -> List[Workspace]:
    """Get all workspaces user has access to"""

    query = (
        select(Workspace)
        .join(WorkspaceMembership)
        .where(
            WorkspaceMembership.user_id == user_id,
            WorkspaceMembership.status == 'active'
        )
    )

    return await session.execute(query)
```

### Check Workspace Access
```python
async def has_workspace_access(
    user_id: UUID,
    workspace_id: UUID
) -> bool:
    """Check if user can access workspace"""

    query = (
        select(WorkspaceMembership)
        .where(
            WorkspaceMembership.user_id == user_id,
            WorkspaceMembership.workspace_id == workspace_id,
            WorkspaceMembership.status == 'active'
        )
    )

    result = await session.execute(query)
    return result.scalar_one_or_none() is not None
```

### Get User's Departments
```python
async def get_user_departments(user_id: UUID) -> List[Department]:
    """Get departments user is associated with"""

    query = (
        select(Department)
        .join(DepartmentMembership)
        .where(
            DepartmentMembership.user_id == user_id,
            DepartmentMembership.status == 'active'
        )
    )

    return await session.execute(query)
```

---

## 🎨 UI Examples

### User Profile
```
Alice Smith (alice@acme.com)

Account: Acme Corp
Role: Account Admin

Workspaces:
├── North Region (active)
└── East Region (active)

Departments:
├── Marketing (lead)
└── IT (member)
```

### Admin: Manage User
```
User: Bob Johnson

Account Membership:
├── Account: Acme Corp
├── Username: bob.j
└── Status: Active

Workspace Access:
├── [x] North Region
├── [ ] South Region
├── [x] East Region
└── [ ] West Region

Department Assignments (optional):
├── [x] IT (role: coordinator)
├── [ ] Marketing
└── [ ] Operations

Roles:
├── [x] CapEx Manager
└── [x] Budget Viewer
```

---

## 🔐 Permission Flow with Memberships

### Check: Can User Create Proposal?
```python
async def can_create_proposal(
    user_id: UUID,
    workspace_id: UUID
) -> bool:
    # 1. Check workspace membership
    has_access = await has_workspace_access(user_id, workspace_id)
    if not has_access:
        return False  # Not a member of workspace

    # 2. Check playbook enabled for workspace
    is_enabled = await is_playbook_enabled(workspace_id, "capex")
    if not is_enabled:
        return False  # CapEx not enabled

    # 3. Check user permissions
    has_permission = await user_has_permission(user_id, "capex.proposals.create")
    if not has_permission:
        return False  # No create permission

    return True  # All checks passed
```

---

## 📊 Database Relationships Diagram

```
┌─────────┐
│  User   │
└────┬────┘
     │
     ├─────────────────────────────────────────────┐
     │                                             │
     ▼                                             ▼
┌──────────────────────┐                  ┌─────────────┐
│ AccountMembership    │                  │  UserRole   │
├──────────────────────┤                  ├─────────────┤
│ • account_id (FK)    │                  │ • role_id   │
│ • user_id (FK)       │                  └─────────────┘
│ • status             │                          │
│ • username           │                          ▼
└──────────────────────┘                  ┌─────────────┐
     │                                    │    Role     │
     │                                    ├─────────────┤
     ▼                                    │ • name      │
┌──────────────────────┐                  │ • perms     │
│ WorkspaceMembership  │                  └─────────────┘
├──────────────────────┤
│ • workspace_id (FK)  │
│ • user_id (FK)       │
│ • status             │
└──────────────────────┘
     │
     ▼
┌──────────────────────┐
│ DepartmentMembership │
├──────────────────────┤
│ • department_id (FK) │
│ • user_id (FK)       │
│ • role (lead, etc)   │
│ • status             │
└──────────────────────┘
```

---

## ✅ Summary

### User Has 3 Membership Tables:

1. **AccountMembership** (Required)
   - Links user to account(s)
   - Tenant boundary
   - Account-scoped username
   - Multi-tenant users possible

2. **WorkspaceMembership** (Required for data access)
   - Links user to workspace(s)
   - Data isolation boundary
   - User can be in multiple workspaces
   - Determines what data user sees

3. **DepartmentMembership** (Optional)
   - Links user to department(s)
   - Budget ownership/expertise
   - NO data isolation
   - User can be in multiple departments

### Access Check Flow:
```python
1. User has AccountMembership? → Tenant access
2. User has WorkspaceMembership? → Data access
3. User has Permission? → Action allowed
4. Department membership? → Drives budget dashboard access (see below)
```

### Department membership and budget access
- **Budget dashboards** (CapEx budget allocations, movements, project budget) are scoped by department membership for non-admin users.
- Admins (e.g. `system.admin`) see all departments.
- Users with one or more department memberships see only those departments' budget data; users with multiple departments get a consolidated view.
- `UserContextService.get_user_accessible_departments(user_id)` returns the list of department IDs; empty list means admin (full visibility).

### Data Query:
```sql
-- User can see proposals from workspaces they're a member of
SELECT * FROM proposals
WHERE account_id = user.account_id
  AND workspace_id IN (
    SELECT workspace_id
    FROM workspace_memberships
    WHERE user_id = user.id
      AND status = 'active'
  )
```

Perfect! 🎯

