# Playbook Architecture - The Complete Picture

## 🎯 What is a Playbook?

A **Playbook** is a **pre-configured business process** with:
- Workflows (approval chains, processes)
- Knowledge base (documents, templates, guides)
- AI agents (specialized for the domain)
- Integrations (external systems)
- Permissions (who can do what)

Think of it as a **"Business Process in a Box"**

---

## 🏗️ The Complete Hierarchy

```
Account
├── Workspaces (Organizations) ← Data Isolation Boundary
│   ├── Members (Users)
│   ├── Playbook Enablement ← Which playbooks this workspace uses
│   └── Playbook Data (isolated per workspace)
│
├── Departments ← Budget Tracking + Knowledge Organization
│   ├── Budget Allocations
│   ├── Documents (categorized)
│   └── Members (optional)
│
└── Playbooks (Enabled at Workspace level)
    ├── CapEx Playbook
    │   ├── Workflows: Proposal → Approval → Project
    │   ├── Knowledge: CapEx guides, templates, policies
    │   ├── AI Agent: CapEx Assistant
    │   └── Integrations: ERP, Accounting systems
    │
    ├── Budget Playbook
    │   ├── Workflows: Budget planning, allocation
    │   ├── Knowledge: Budget templates, guidelines
    │   ├── AI Agent: Budget Advisor
    │   └── Integrations: Financial systems
    │
    └── Field Operations Playbook
        ├── Workflows: Work orders, inspections
        ├── Knowledge: SOPs, safety manuals
        ├── AI Agent: Field Assistant
        └── Integrations: IoT, Mobile apps
```

---

## 🔑 Four Concepts Working Together

### 1. **Account** = Tenant Boundary
- Top-level isolation
- One company/organization
- Example: "Acme Corp"

### 2. **Workspace (Organization)** = Data Isolation + Playbook Enablement
- **WHO** can see **WHAT** data
- **WHICH** playbooks are enabled
- Example: "Sales Team", "North Region", "Engineering Division"

### 3. **Department** = Budget + Knowledge Organization
- **WHERE** money goes (budget tracking)
- **HOW** knowledge is organized (document categories)
- Example: "Marketing", "IT", "Operations"

### 4. **Playbook** = Business Process
- **WHAT** business process/domain
- Pre-configured workflows, knowledge, AI
- Example: "CapEx", "Budget", "Field Operations"

---

## 🎯 How They Work Together

### Scenario: Multi-Region CapEx Management

```
Account: "Acme Corp"

Workspaces:
├── "North Region"
│   ├── Enabled Playbooks: [CapEx, Budget]
│   ├── Members: Alice, Bob, Charlie
│   └── CapEx Data:
│       ├── 50 Proposals (North only)
│       ├── 20 Projects (North only)
│       └── Documents (North region specific)
│
└── "South Region"
    ├── Enabled Playbooks: [CapEx, Field Ops]
    ├── Members: Dave, Eve
    └── CapEx Data:
        ├── 30 Proposals (South only)
        ├── 15 Projects (South only)
        └── Documents (South region specific)

Departments (Account-wide, no filtering):
├── "IT" (Budget: ₹100L)
├── "Marketing" (Budget: ₹50L)
└── "Operations" (Budget: ₹200L)

CapEx Playbook Features:
├── Workflows: Proposal → Approval → Project
├── Knowledge: CapEx policies, templates
├── AI Agent: Ask about CapEx rules
└── Integrations: ERP sync
```

**Result**:
- ✅ Alice (North) only sees North's 50 proposals
- ✅ Dave (South) only sees South's 30 proposals
- ✅ Both can tag proposals with "IT" or "Marketing" department
- ✅ Both use same CapEx workflow (from playbook)
- ✅ Both can ask CapEx AI agent
- ✅ South also has Field Ops playbook enabled

---

## 📊 Data Model

### Core Tables

```sql
-- Account (Tenant)
accounts
├── id
├── name
└── slug

-- Workspace (Data Isolation)
workspaces
├── id
├── account_id
├── name
├── slug
└── type (business_unit, department, other)

-- Department (Budget + Knowledge)
departments
├── id
├── account_id
├── name
├── code
└── workspace_id (optional - for workspace-specific departments)

-- Playbook Definition (System-level)
playbooks
├── id
├── slug (capex, budget, field)
├── name
├── description
└── features (workflows, knowledge, ai, integrations)

-- Workspace Playbook Enablement (Which playbooks a workspace uses)
workspace_playbooks
├── workspace_id (FK)
├── playbook_id (FK)
├── enabled_at
├── configured_by
└── settings (JSONB - playbook-specific config)

PRIMARY KEY (workspace_id, playbook_id)
```

### Membership Tables

```sql
-- Who can access which workspace
workspace_memberships
├── workspace_id (PK)
├── user_id (PK)
├── status (active, invited, suspended)
└── joined_at

-- Who owns/manages which department (optional)
department_memberships
├── department_id (PK)
├── user_id (PK)
├── role (member, lead, coordinator)
└── status (active, inactive)
```

### Playbook Data (Workspace-Isolated)

```sql
-- CapEx Proposals (Workspace + Department)
capex_proposals
├── id
├── account_id (always required)
├── workspace_id (WHO can see - required for isolation)
├── department_id (WHERE budget comes from - optional)
├── created_by
├── amount
└── status

-- Documents (Workspace + Department)
documents
├── id
├── account_id (always required)
├── workspace_id (WHO can see - null = account-wide)
├── department_id (WHAT category - optional)
├── playbook_id (WHICH playbook - optional)
└── file_path

-- Workflow Runs (Workspace-scoped)
workflow_runs
├── id
├── account_id
├── workspace_id (required)
├── playbook_id (which playbook's workflow)
├── entity_type (proposal, project, etc.)
└── entity_id
```

---

## 🚀 Playbook Enablement Flow

### Step 1: User Creates Workspace
```
User: "Create workspace 'North Region'"
Result: Workspace created, no playbooks enabled yet
```

### Step 2: Enable Playbooks for Workspace
```
Admin: "Enable CapEx playbook for North Region"
Result:
├── workspace_playbooks entry created
├── CapEx menu items appear for North Region users
├── CapEx workflows available
├── CapEx AI agent accessible
└── CapEx document library initialized
```

### Step 3: User Switches to Workspace
```
User: Selects "North Region" workspace in UI
Result:
├── Data filtered: Only North Region's proposals, projects, docs
├── Playbooks shown: Only enabled playbooks (CapEx)
├── AI context: CapEx knowledge base for North Region
└── Workflows: CapEx workflows available
```

---

## 🎨 UI/UX Flow

### TopBar (Linear-style)
```
┌────────────────────────────────────────────────────┐
│ [🏢 North Region ▼]  [💼 CapEx ▼]  [Alice ▼]      │
│     └─ Workspace        └─ Playbook   └─ User     │
└────────────────────────────────────────────────────┘
```

**Interactions**:
1. **Workspace Selector**: Switch between assigned workspaces
2. **Playbook Selector**: Switch between enabled playbooks for current workspace
3. **User Menu**: Profile, settings, logout

### LeftNav (Context-Aware)
```
When Workspace = "North Region" AND Playbook = "CapEx":

Account
└── North Region
    └── CapEx
        ├── 📊 AI Insights
        ├── 📁 AOP Upload
        ├── 📋 Projects (20)  ← Filtered by workspace
        ├── 💡 Proposals (50) ← Filtered by workspace
        ├── ✅ Approvals
        ├── 📤 Upload
        └── 💬 Ask
```

### Creating a Proposal
```
Form:
┌──────────────────────────────────────┐
│ Workspace: North Region (locked)    │ ← From context
│ Playbook: CapEx (locked)             │ ← From context
│ Department: [Marketing ▼]           │ ← User selects (all visible)
│ Amount: ₹5,00,000                    │
│ Justification: ...                   │
└──────────────────────────────────────┘

Saved as:
├── workspace_id: North Region
├── playbook_id: CapEx
├── department_id: Marketing
└── account_id: Acme Corp
```

---

## 🔐 Permission System with Playbooks

### Permission Structure
```json
{
  "key": "capex.proposals.create",
  "playbook": "capex",
  "scope": "workspace",
  "category": "capex.proposals"
}
```

### Permission Check Logic
```python
async def check_permission(
    user_id: UUID,
    permission_key: str,
    workspace_id: UUID,
    playbook_id: str
) -> PermissionCheckResult:
    # 1. Check if playbook is enabled for workspace
    if not await is_playbook_enabled(workspace_id, playbook_id):
        return False  # Playbook not available

    # 2. Check if user has workspace access
    if not await has_workspace_access(user_id, workspace_id):
        return False  # User not in workspace

    # 3. Check user's permissions
    user_permissions = await get_user_permissions(user_id)

    # 4. Check for admin wildcards
    if "system.admin" in user_permissions:
        return PermissionCheckResult(True, DataScope.ACCOUNT, [])

    # 5. Check specific permission
    if permission_key in user_permissions:
        return PermissionCheckResult(True, DataScope.WORKSPACE, [workspace_id])

    return False
```

---

## 📝 API Endpoints Structure

### Workspace-Playbook Pattern
```python
# Current workspace + playbook from header
GET /api/v1/capex/proposals
Headers:
  X-Workspace-Id: <workspace-uuid>
  # Playbook inferred from URL path (/capex/)

Response:
  # Only proposals for current workspace + CapEx playbook

# Explicit workspace in URL (admin view)
GET /api/v1/workspaces/{workspace_id}/capex/proposals

# Account-wide (admin only)
GET /api/v1/admin/capex/proposals
  # All workspaces, requires system.admin
```

---

## 🎯 Playbook-Specific Features

### CapEx Playbook
```yaml
workflows:
  - proposal_approval
  - project_tracking
  - aop_upload

knowledge:
  - capex_policies
  - proposal_templates
  - sow_templates

ai_agents:
  - capex_assistant
  - document_analyzer

integrations:
  - erp_sync
  - accounting_export

permissions:
  - capex.proposals.*
  - capex.projects.*
  - capex.approvals.*
```

### Budget Playbook
```yaml
workflows:
  - budget_planning
  - allocation_approval
  - variance_tracking

knowledge:
  - budget_guidelines
  - allocation_templates
  - financial_policies

ai_agents:
  - budget_advisor
  - forecast_analyzer

integrations:
  - financial_systems
  - reporting_tools

permissions:
  - budget.allocations.*
  - budget.reports.*
```

### Field Operations Playbook
```yaml
workflows:
  - work_order_management
  - inspection_tracking
  - maintenance_scheduling

knowledge:
  - safety_procedures
  - equipment_manuals
  - inspection_checklists

ai_agents:
  - field_assistant
  - equipment_advisor

integrations:
  - iot_devices
  - mobile_apps
  - gis_mapping

permissions:
  - field.workflow.*
  - field.knowledge.*
```

---

## 🔄 Data Isolation with Playbooks

### Query Pattern
```python
async def list_proposals(
    current_user: CurrentUser,
    filters: ProposalFilters
) -> List[Proposal]:
    # 1. Always filter by account (tenant isolation)
    query = select(Proposal).where(
        Proposal.account_id == current_user.account_id
    )

    # 2. Filter by playbook (implicit from route)
    query = query.where(Proposal.playbook_id == "capex")

    # 3. Filter by workspace (data isolation)
    if not current_user.is_admin:
        query = query.where(
            Proposal.workspace_id.in_(current_user.workspace_ids)
        )

    # 4. Apply additional filters (status, department, etc.)
    # Note: Department is NOT filtered - used for grouping only

    return await session.execute(query)
```

---

## 🎨 AI Context with Playbooks

### Document RAG (Retrieval Augmented Generation)
```python
# When user asks in CapEx playbook
user_query = "What is the approval threshold for IT equipment?"

# AI searches in:
documents = await search_documents(
    account_id=current_user.account_id,
    workspace_id=current_user.current_workspace_id,  # Workspace-specific docs
    playbook_id="capex",  # CapEx knowledge base
    department_id="IT",  # Optional: filter by department
    query=user_query
)

# Result: Only CapEx-related IT docs from current workspace
```

### Account-Wide Knowledge
```python
# For company policies (workspace_id = null)
documents = await search_documents(
    account_id=current_user.account_id,
    workspace_id=None,  # Account-wide docs
    playbook_id="capex",
    query="company capex policy"
)

# Result: Company-wide CapEx policies visible to all
```

---

## ✅ Complete Summary

### The Four Pillars

1. **Account** = Tenant boundary
   - One company, complete isolation from others

2. **Workspace** = Data isolation + Playbook enablement
   - WHO sees WHAT data
   - WHICH playbooks are available
   - Example: "North Region", "Sales Team"

3. **Department** = Budget tracking + Knowledge organization
   - WHERE money goes
   - HOW knowledge is categorized
   - NO data filtering (transparency)
   - Example: "IT", "Marketing", "Operations"

4. **Playbook** = Business process package
   - WHAT business domain/process
   - Workflows + Knowledge + AI + Integrations
   - Enabled per workspace
   - Example: "CapEx", "Budget", "Field Ops"

### The Magic Formula
```
Account
  └─ Workspace (enables) → Playbook
       ├─ Data (filtered by workspace)
       └─ Department tag (for budget + knowledge)
```

### Example in Action
```
User: Alice @ Acme Corp
Workspace: North Region (selected)
Playbook: CapEx (selected)
Department: Marketing (tagged on proposal)

Creates Proposal:
├── account_id: Acme Corp
├── workspace_id: North Region  ← Data isolation
├── playbook_id: CapEx          ← Business process
├── department_id: Marketing     ← Budget + knowledge
└── Result:
    ├── Only North Region members see it
    ├── Uses CapEx workflows
    ├── CapEx AI can search it
    ├── Deducted from Marketing budget
    └── Categorized under Marketing docs
```

Perfect! 🎯

