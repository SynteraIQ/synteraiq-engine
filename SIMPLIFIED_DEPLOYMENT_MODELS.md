# Deployment Models - From Simple to Complex

## 🎯 The 4 Core Concepts with Flexibility

### Always Required:
1. ✅ **Account** - Tenant boundary (every customer has this)
2. ✅ **User** - Individual users

### Context-Dependent:
3. ⚠️ **Workspace** - Optional for single-team customers
4. ⚠️ **Department** - Optional for customers without budget tracking

---

## 📊 Three Deployment Models

### Model 1: Individual User / Small Business (Simplest)
**Use Case**: Freelancer, consultant, or small startup

```
Account: "John's Consulting"
├── Users: John (solo)
├── Workspaces: None (uses default account-level workspace)
├── Departments: None
└── Playbooks:
    └── CapEx (enabled at account level)

Proposal Entity:
├── account_id: John's Consulting ✅
├── workspace_id: NULL ⚠️ (uses default account workspace)
├── playbook_id: capex ✅
├── department_id: NULL ⚠️ (no budget tracking needed)
└── created_by: John

Result:
- John sees ALL proposals (no isolation needed)
- No budget tracking (simple amount tracking)
- No department categorization
```

**Benefits**:
- ✅ Simplest setup - just sign up and start
- ✅ No workspace/department management overhead
- ✅ Perfect for solo users and small teams

---

### Model 2: Growing Company (Medium Complexity)
**Use Case**: Mid-size company with multiple teams but no complex budgeting

```
Account: "Tech Startup Inc"
├── Users: 25 people
├── Workspaces:
│   ├── Engineering (10 users)
│   ├── Sales (8 users)
│   └── Operations (7 users)
├── Departments: None (don't need budget tracking yet)
└── Playbooks:
    └── CapEx (enabled for all workspaces)

Proposal Entity:
├── account_id: Tech Startup Inc ✅
├── workspace_id: Engineering ✅ (data isolation)
├── playbook_id: capex ✅
├── department_id: NULL ⚠️ (no budget tracking)
└── created_by: Alice

Result:
- Engineering team sees only their proposals
- Sales team sees only their proposals
- No budget tracking/categorization
- Simple team-based isolation
```

**Benefits**:
- ✅ Team isolation (Engineering can't see Sales proposals)
- ✅ No budget complexity
- ✅ Easy to add departments later if needed

---

### Model 3: Enterprise (Full Complexity)
**Use Case**: Large organization with multiple divisions and formal budget process

```
Account: "Acme Corp"
├── Users: 500 people
├── Workspaces:
│   ├── North Region (100 users)
│   ├── South Region (80 users)
│   ├── Corporate (50 users)
│   └── Manufacturing (270 users)
├── Departments:
│   ├── IT (Budget: ₹100L)
│   ├── Marketing (Budget: ₹50L)
│   ├── Operations (Budget: ₹200L)
│   └── HR (Budget: ₹30L)
└── Playbooks:
    ├── CapEx (all workspaces)
    ├── Budget (Corporate only)
    └── Field Ops (Manufacturing only)

Proposal Entity:
├── account_id: Acme Corp ✅
├── workspace_id: North Region ✅ (data isolation)
├── playbook_id: capex ✅
├── department_id: Marketing ✅ (budget tracking)
└── created_by: Bob

Result:
- North Region sees only their proposals
- Marketing budget is tracked
- Department-level reporting
- Complex multi-workspace, multi-department setup
```

**Benefits**:
- ✅ Complete data isolation by region/division
- ✅ Budget tracking and allocation
- ✅ Department-level reporting
- ✅ Document categorization

---

## 🔑 Entity Field Rules

### Always Populated:
```python
# Every entity ALWAYS has:
account_id: UUID  # ✅ REQUIRED - Tenant boundary
playbook_id: str  # ✅ REQUIRED - Business process
created_by: UUID  # ✅ REQUIRED - Audit trail
```

### Context-Dependent:
```python
# Optional based on deployment model:
workspace_id: Optional[UUID]  # NULL = account-level (Model 1)
department_id: Optional[UUID]  # NULL = no budget tracking (Model 1 & 2)
```

---

## 📋 Database Schema Design

### Flexible Schema
```sql
CREATE TABLE capex_proposals (
    -- ALWAYS REQUIRED
    id UUID PRIMARY KEY,
    account_id UUID NOT NULL REFERENCES accounts(id),
    playbook_id VARCHAR(50) NOT NULL,
    created_by UUID NOT NULL REFERENCES users(id),

    -- OPTIONAL (based on deployment model)
    workspace_id UUID REFERENCES workspaces(id),  -- Can be NULL
    department_id UUID REFERENCES departments(id), -- Can be NULL

    -- Business fields
    name VARCHAR(500) NOT NULL,
    amount DECIMAL(15,2) NOT NULL,
    status VARCHAR(50) NOT NULL,

    -- Timestamps
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW(),

    -- Indexes
    INDEX idx_proposals_account (account_id),
    INDEX idx_proposals_workspace (workspace_id),  -- NULL-friendly
    INDEX idx_proposals_department (department_id), -- NULL-friendly
    INDEX idx_proposals_playbook (playbook_id)
);
```

---

## 🔍 Query Patterns by Model

### Model 1: Solo/Simple (No Workspace, No Department)
```python
async def list_proposals_simple(account_id: UUID) -> List[Proposal]:
    """Simple model - user sees all account proposals"""

    query = select(Proposal).where(
        Proposal.account_id == account_id,
        Proposal.playbook_id == "capex"
    )

    # No workspace filter - user sees everything
    # No department grouping - just amount tracking

    return await session.execute(query)
```

### Model 2: Growing (Workspace, No Department)
```python
async def list_proposals_growing(
    account_id: UUID,
    workspace_ids: List[UUID]
) -> List[Proposal]:
    """Growing model - workspace isolation only"""

    query = select(Proposal).where(
        Proposal.account_id == account_id,
        Proposal.playbook_id == "capex",
        Proposal.workspace_id.in_(workspace_ids)  # Team isolation
    )

    # No department grouping - just workspace isolation

    return await session.execute(query)
```

### Model 3: Enterprise (Workspace + Department)
```python
async def list_proposals_enterprise(
    account_id: UUID,
    workspace_ids: List[UUID],
    department_id: Optional[UUID] = None
) -> List[Proposal]:
    """Enterprise model - full isolation + budget tracking"""

    query = select(Proposal).where(
        Proposal.account_id == account_id,
        Proposal.playbook_id == "capex",
        Proposal.workspace_id.in_(workspace_ids)  # Data isolation
    )

    # Optional department filter for budget reports
    if department_id:
        query = query.where(Proposal.department_id == department_id)

    return await session.execute(query)
```

---

## 🎨 UI Adaptation by Model

### Model 1: Solo User
```
TopBar:
┌────────────────────────────────────┐
│ [💼 CapEx ▼]  [John ▼]            │
│     └─ Playbook  └─ User           │
└────────────────────────────────────┘

Create Proposal Form:
┌────────────────────────────────────┐
│ Name: New Equipment                │
│ Amount: ₹5,00,000                  │
│ Justification: ...                 │
│                                    │
│ [Cancel]              [Submit]     │
└────────────────────────────────────┘

# No workspace selector (uses default)
# No department dropdown (not needed)
```

### Model 2: Growing Company
```
TopBar:
┌─────────────────────────────────────────┐
│ [🏢 Engineering ▼]  [💼 CapEx ▼]  [Alice ▼] │
│     └─ Workspace      └─ Playbook  └─ User  │
└─────────────────────────────────────────┘

Create Proposal Form:
┌────────────────────────────────────┐
│ Workspace: Engineering (auto)      │
│ Name: New Equipment                │
│ Amount: ₹5,00,000                  │
│ Justification: ...                 │
│                                    │
│ [Cancel]              [Submit]     │
└────────────────────────────────────┘

# Workspace selector present
# No department dropdown (not enabled)
```

### Model 3: Enterprise
```
TopBar:
┌──────────────────────────────────────────────┐
│ [🏢 North Region ▼]  [💼 CapEx ▼]  [Bob ▼]  │
│     └─ Workspace       └─ Playbook  └─ User  │
└──────────────────────────────────────────────┘

Create Proposal Form:
┌────────────────────────────────────┐
│ Workspace: North Region (auto)     │
│ Department: [Marketing ▼]          │
│ Name: New Equipment                │
│ Amount: ₹5,00,000                  │
│ Justification: ...                 │
│                                    │
│ [Cancel]              [Submit]     │
└────────────────────────────────────┘

# Full UI with workspace + department
```

---

## 🚀 Migration Path (Growth Journey)

### Stage 1: Start Simple
```
Solo user signs up
└── Account created
    └── Default workspace created (hidden from UI)
        └── User starts creating proposals
```

### Stage 2: Add Team Isolation (When team grows)
```
Admin: "Enable workspaces"
└── Create workspace: Engineering
└── Create workspace: Sales
└── Assign users to workspaces
└── Existing proposals stay in default workspace (backward compatible)
```

### Stage 3: Add Budget Tracking (When finance needs it)
```
Admin: "Enable departments"
└── Create department: IT
└── Create department: Marketing
└── Start tagging new proposals with departments
└── Old proposals: department_id = NULL (backward compatible)
```

**Key**: Each stage is backward compatible!

---

## 🎯 Feature Flags / Account Settings

### Account Configuration
```json
{
  "account_id": "acme-corp",
  "features": {
    "workspaces_enabled": false,      // Model 1: false, Model 2+: true
    "departments_enabled": false,     // Model 1&2: false, Model 3: true
    "multi_playbook_enabled": false,  // Advanced: multiple playbooks
    "budget_tracking_enabled": false  // Requires departments
  },
  "deployment_model": "simple"  // simple, growing, enterprise
}
```

### UI Conditional Rendering
```typescript
// Only show workspace selector if enabled
{account.features.workspaces_enabled && (
  <WorkspaceSelector
    workspaces={user.workspaces}
    current={currentWorkspaceId}
  />
)}

// Only show department field if enabled
{account.features.departments_enabled && (
  <DepartmentSelect
    departments={departments}
    value={formData.department_id}
  />
)}
```

---

## ✅ Summary

### The 4 Concepts - Truly Optional:

1. **Account** (Always Required)
   - Every customer has an account
   - Tenant boundary

2. **User** (Always Required)
   - Individual users within account
   - Can be just 1 user (solo) or 500+ (enterprise)

3. **Workspace** (Optional - Feature Flag)
   - Model 1: Disabled (solo/simple)
   - Model 2+: Enabled (team isolation)
   - Can be added later without breaking existing data

4. **Department** (Optional - Feature Flag)
   - Model 1-2: Disabled (no budget tracking)
   - Model 3: Enabled (budget + knowledge organization)
   - Can be added later without breaking existing data

### Database Design:
```sql
-- ALL fields nullable except account_id
workspace_id UUID,      -- NULL for Model 1
department_id UUID,     -- NULL for Model 1 & 2
playbook_id VARCHAR(50) -- Required but defaults handled in code
```

### Migration is Seamless:
```
Solo User (Model 1)
  → Add team members → Enable workspaces (Model 2)
    → Need budget tracking → Enable departments (Model 3)
```

Each step is **additive** and **backward compatible**! 🎯

### Perfect for SaaS:
- ✅ Start simple (low friction signup)
- ✅ Grow complexity as needed
- ✅ No breaking changes
- ✅ Feature flags control UI/UX
- ✅ Works for solopreneurs AND enterprises

