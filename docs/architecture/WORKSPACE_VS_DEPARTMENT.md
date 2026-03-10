# Workspace (Organization) vs Department - Clear Distinction

## 🏢 Two Separate Concepts

### 1. **Workspace (Organization)** = Data Isolation Boundary

**Purpose**: Control **who sees what data**

**Use Cases**:
- Sales team has its own workspace → only sees Sales proposals
- Engineering team has its own workspace → only sees Engineering proposals
- Regional offices (e.g., "North Region", "South Region")
- Business units (e.g., "Retail Division", "Manufacturing Division")

**Characteristics**:
- ✅ Users are **members** of workspaces (`workspace_memberships`)
- ✅ User can be in **multiple** workspaces
- ✅ User switches between workspaces (Linear-style)
- ✅ Data is **filtered** by workspace
- ✅ **Strong isolation** - cannot see other workspace's data

**Example**:
```
Workspace: "Sales Team"
├── Members: Alice, Bob, Charlie
└── Data:
    ├── 50 Sales Proposals
    ├── 10 Sales Projects
    └── 5 Sales Documents

Workspace: "Engineering Team"
├── Members: Dave, Eve
└── Data:
    ├── 30 Engineering Proposals
    ├── 20 Engineering Projects
    └── 50 Engineering Documents

Alice (in Sales) CANNOT see Engineering's data.
```

---

### 2. **Department** = Budget Tracking Category + Knowledge Organization

**Purpose**: Track **where money goes** (budget allocation) + Organize **domain knowledge**

**Use Cases**:
- Budget categories: "Marketing", "IT", "Operations", "HR"
- Cost centers for financial reporting
- Budget allocation and tracking
- Fiscal year planning
- **Document organization** - documents assigned to departments
- **Knowledge base** - department-specific guides, templates, SOPs

**Characteristics**:
- ✅ Used for **budget allocations** and **knowledge organization**
- ✅ Linked to fiscal years
- ✅ Has annual budget amounts
- ✅ Documents can be **tagged** with department
- ✅ **NOT for data isolation** - everyone can see all departments' data
- ✅ Users can be **assigned** to departments (optional, for ownership/expertise)

**Example**:
```
Department: "Marketing"
├── FY2025 Budget: ₹50,00,000
├── Spent: ₹30,00,000
├── Available: ₹20,00,000
├── Proposals tagged: 15 proposals
└── Documents:
    ├── Marketing Strategy 2025.pdf
    ├── Brand Guidelines.pdf
    └── Campaign Templates/

Department: "IT"
├── FY2025 Budget: ₹1,00,00,000
├── Spent: ₹75,00,000
├── Available: ₹25,00,000
├── Proposals tagged: 45 proposals
└── Documents:
    ├── IT Security Policy.pdf
    ├── Network Architecture.pdf
    └── SOPs/

All users can see ALL departments' budgets AND documents (transparency).
```

---

## 🔑 Key Differences

| Aspect | Workspace (Organization) | Department |
|--------|-------------------------|------------|
| **Primary Purpose** | Data isolation & access control | Budget tracking & knowledge organization |
| **Membership** | Users are members (via `workspace_memberships`) | Optional assignment (via `department_memberships`) |
| **Data Filtering** | ✅ YES - Strong isolation | ❌ NO - All visible for transparency |
| **User Context** | User switches between workspaces | No switching needed |
| **Visibility** | See ONLY your workspace(s) data | See ALL departments' data & documents |
| **Multi-assignment** | User can be in multiple workspaces | User can be in multiple departments |
| **Use in Forms** | Proposal → assigned to workspace | Proposal → tagged with department for budget |
| **Documents** | Filtered by workspace | Tagged by department (all visible) |
| **RBAC** | Workspace-scoped permissions | No permission scoping |
| **Example Names** | "Sales Team", "North Region", "Retail Division" | "Marketing", "IT", "Operations", "HR" |

---

## 🎯 How They Work Together

### Scenario 1: CapEx Proposal Creation

```
User: Alice (Sales Team)
Current Workspace: "Sales Team"
Department: "Marketing" (for budget tracking)

Creates Proposal:
├── workspace_id: <Sales Team UUID>  ← WHO can see it
├── department_id: <Marketing UUID>  ← WHERE the budget comes from
├── amount: ₹5,00,000
└── account_id: <Account UUID>  ← Always present
```

**Result**:
- ✅ Only "Sales Team" members can see this proposal (workspace isolation)
- ✅ Budget is deducted from "Marketing" department (budget tracking)
- ✅ Finance team can see ALL departments' spending (no department isolation)

---

### Scenario 2: Document Organization

```
User: Bob (Engineering Team)
Current Workspace: "Engineering Team"
Department: "IT" (for categorization)

Uploads Document: "Network Architecture.pdf"
├── workspace_id: <Engineering Team UUID>  ← WHO can see it (isolated)
├── department_id: <IT UUID>  ← WHAT category (organization)
└── account_id: <Account UUID>

Uploads Document: "IT Security Policy.pdf"
├── workspace_id: null  ← NO workspace (account-wide)
├── department_id: <IT UUID>  ← IT department policy
└── account_id: <Account UUID>
```

**Result**:
- ✅ "Network Architecture.pdf" - Only Engineering Team sees (workspace isolation)
- ✅ "IT Security Policy.pdf" - Everyone sees (account-wide, no workspace)
- ✅ Both tagged as "IT" for knowledge organization
- ✅ Browse by department: "IT" shows all IT docs regardless of workspace
- ✅ AI search in "IT" department finds all relevant IT documents

---

## 📊 Data Model

### Workspace Membership (Data Isolation)
```sql
workspace_memberships
├── workspace_id (PK)
├── user_id (PK)
├── status (active, invited, suspended)
└── joined_at

Purpose: Controls which workspace's data user can see
```

### Department Membership (Budget Ownership - Optional)
```sql
department_memberships
├── department_id (PK)
├── user_id (PK)
├── role (member, lead, coordinator)
└── status (active, inactive)

Purpose: Who "owns" or manages this department's budget
```

### Proposal Entity
```sql
capex_proposals
├── id
├── account_id         ← Always required (account boundary)
├── workspace_id       ← For data isolation (who can see)
├── department_id      ← For budget tracking (where money goes)
├── created_by         ← Ownership (who created)
└── amount

Filtering Logic:
1. WHERE account_id = current_user.account_id  (always)
2. WHERE workspace_id IN (current_user.workspace_ids)  (if not admin)
3. Department is just metadata - NO filtering
```

---

## 🚦 Implementation Rules

### Rule 1: Workspace = Data Boundary
```python
# List proposals - FILTER by workspace
query = select(Proposal).where(
    Proposal.account_id == current_user.account_id,
    Proposal.workspace_id.in_(current_user.workspace_ids)  # ← FILTER
)
```

### Rule 2: Department = No Filter, Just Grouping
```python
# List departments - NO filter
query = select(Department).where(
    Department.account_id == current_user.account_id
    # NO workspace filter!
)

# Group proposals by department for budget report
SELECT department_id, SUM(amount)
FROM proposals
WHERE account_id = ?
  AND workspace_id IN (?)  # ← Still filter by workspace!
GROUP BY department_id
```

### Rule 3: Workspace Required, Department Optional
```python
# Creating a proposal
proposal = Proposal(
    account_id=current_user.account_id,          # REQUIRED
    workspace_id=current_user.current_workspace_id,  # REQUIRED
    department_id=form_data.department_id,       # OPTIONAL (can be null)
    created_by=current_user.id
)
```

---

## 🎨 UI Examples

### 1. Workspace Selector (TopBar)
```
┌─────────────────────────────────────┐
│ [🏢 Sales Team ▼]                   │  ← User switches workspace
│                                     │     Filters ALL data
│ Proposals (50) | Projects (10)     │  ← Counts for current workspace
└─────────────────────────────────────┘
```

### 2. Department Dropdown (Form Field)
```
Create Proposal:
┌─────────────────────────────────────┐
│ Workspace: Sales Team (auto-set)   │  ← From current context
│ Department: [Select...     ▼]      │  ← User chooses (optional)
│   - Marketing                       │     All departments visible
│   - IT                              │
│   - Operations                      │
│   - HR                              │
└─────────────────────────────────────┘
```

### 3. Budget Dashboard (Department-Based Access)
- **Admins**: See all departments' budget (no department filter).
- **Non-admin users**: Budget data is scoped by **department membership**. Users see only their departments; approvers with multiple department memberships get a consolidated view across those departments.
- Landing page and Budget view default the department filter from the user's accessible departments (single dept → that dept; multi dept → "My departments"; admin → "All").

---

## Department-Based Budget Access

Budget visibility is driven by **department membership** (`department_memberships`):

| User type | Budget visibility |
|----------|-------------------|
| Admin (e.g. system.admin) | All departments |
| User with 1 department | That department only |
| User with N departments | Consolidated view across those N departments |
| User with 0 departments | No budget data (or empty result) |

APIs enforce this via `UserContextService.get_user_accessible_departments(user_id)`. The auth `/me` response includes `accessible_department_ids` for the frontend.

---

## ✅ Summary

### Workspace (Organization)
- **Data isolation** - control visibility
- Users are **members** → `workspace_memberships`
- User **switches** context (Linear-style)
- Proposals **filtered** by workspace
- Documents **filtered** by workspace
- Example: "Sales Team", "North Region"

### Department
- **Budget tracking** - financial categorization
- **Knowledge organization** - document categorization
- Users **optionally assigned** → `department_memberships`
- **Budget dashboard access** - non-admin users see only their departments' budget data; multi-department users get a consolidated view (see "Department-Based Budget Access" above)
- Proposals **tagged** with department (for budget)
- Documents **tagged** with department (for organization)
- Example: "Marketing", "IT", "Operations"

### Both Together
```
Workspace = WHO can see the data (isolation)
Department = WHERE the money goes (budget) + WHAT category (knowledge)
```

### Document Flexibility
```
Option 1: Workspace-specific document
- workspace_id: <UUID>
- department_id: <UUID>
- Result: Only workspace members see it, categorized by department

Option 2: Account-wide document
- workspace_id: null
- department_id: <UUID>
- Result: Everyone sees it, categorized by department (e.g., company policies)
```

---

## 🔄 Migration Path

Since we already have:
- ✅ `workspace_memberships` table
- ✅ `department_memberships` table
- ✅ Both `workspace_id` and `department_id` on proposals

We just need to:
1. Enforce workspace filtering in queries
2. Keep department as non-filtered metadata
3. UI shows workspace selector for context switching
4. UI shows department dropdown for budget tagging

Perfect! 🎯

