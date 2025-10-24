# AI Studio Platform – Governance & Playbook Layer (Product Specification)

## 🧭 Purpose
AI Studio needs a scalable way to manage **enterprise governance**:

- Who approves?
- What rules apply?
- How do workflows remain flexible across departments and workspaces?

This specification defines the **Playbook Architecture** — a modular foundation supporting domain-specific processes such as **CapEx**, **HR**, **Tax**, and **Procurement**, while keeping implementation simple through the **KISS** principle.

---

## 🧱 High-Level Architecture
Account (tenant)
│
├── Workspaces (business units)
│ ├── Departments
│ └── Playbooks (CapEx, HR, Tax)
│ ├── Business Roles
│ ├── Role Mappings
│ ├── Approval Matrices
│ └── Workflow Templates
│
└── Shared Platform Layer
├── RBAC Roles (permissions)
├── Business Roles (responsibilities)
└── RoleMap Resolver (assignment engine)

yaml
Copy code

### Isolation Levels
| Layer | Isolation Scope | Purpose |
|--------|-----------------|----------|
| **Account** | Tenant isolation | Each customer (e.g., GMR Infra) |
| **Workspace** | Logical BU / project zone | e.g., GMR-Airports |
| **All Others** | Belong to Account or Workspace | Nullable `workspace_id` pattern |

---

## 🧩 Core Entities Overview
| Entity | Purpose | Answers |
|---------|----------|---------|
| **Playbook** | Domain container (CapEx, HR, Tax) | “Which process family is this workflow part of?” |
| **BusinessRole** | Responsibility definition (HOD, SPG, CEO) | “What role is needed for this step?” |
| **RoleMap** | Maps BusinessRoles to users | “Who currently holds this role?” |
| **ApprovalMatrix** | Rule set for approvals | “Which roles approve under what conditions?” |

---

## 🔹 A. Playbook
Container for configuration of a domain (CapEx, HR, Tax).

| Field | Description |
|--------|--------------|
| `account_id` | Tenant ID |
| `workspace_id` | Optional workspace scope |
| `name` | Display name |
| `code` | Short code (e.g., `CAPEX`) |
| `category` | finance / hr / operations |
| `is_custom` | `true` for user-built playbooks |
| `is_active` | Activation flag |

**Example:** CapEx Playbook → contains CapEx Proposal Workflow, Cross-Utilization Workflow, and Approval Matrix.

---

## 🔹 B. BusinessRole
Represents **responsibility**, not permission.
Defined once per **account**, reused by all workspaces.

| Code | Name | Category | Scope |
|------|------|-----------|--------|
| HOD | Head of Department | finance | department |
| SPG | Strategic Planning Group | finance | global |
| CEO | Chief Executive Officer | corporate | global |
| FINMGR | Finance Manager | finance | global |

---

## 🔹 C. RoleMap
Dynamic bridge between **BusinessRole** and **User**.

| Department | BusinessRole | User | Workspace | ValidFrom |
|-------------|---------------|------|------------|------------|
| Infra | HOD | Neha Iyer | Airports | 01-Apr-2024 |
| R&D | HOD | John Reddy | Energy | 01-Apr-2024 |
| — | SPG | Manish Verma | — | 01-Apr-2024 |

**Model Highlights**
```python
account_id, workspace_id?, department_id?,
business_role_id, user_id,
valid_from?, valid_to?
Resolver Logic

python
Copy code
resolve_role(account_id, role_code, workspace_id=None, department_id=None)
Returns the user mapped to the requested role context.

🔹 D. ApprovalMatrix
Defines thresholds and role sequences within a playbook.

MinAmount	MaxAmount	Roles (Sequence)
0	500000	HOD
500001	1000000	HOD → VP
1000001	2000000	HOD → VP → CEO

Each matrix row references BusinessRole codes; the workflow resolves users via RoleMap at runtime.

⚙️ How They Work Together (CapEx Example)
Playbook = CapEx

ApprovalMatrix for amount > 20 L → HOD → VP → CEO

Workflow calls resolve_role() for each role:

HOD + Dept=Infra → Neha Iyer

SPG → Manish Verma

CEO → Anil Singh

Tasks are routed automatically.

No hardcoded users; updating RoleMap updates workflow responsibilities.

🧭 Isolation Recap
Level	Example	Owner	Purpose
Account	GMR Infra	Platform Admin	Tenant boundary
Workspace	GMR-Airports	Workspace Admin	Local context
Department	Infra, R&D	SPG / Finance	Functional grouping

All entities store account_id; workspace_id is nullable for global scope.

🧭 Admin Flow
Define Business Roles (once per account).

Create Role Mappings (assign users to roles per dept/workspace).

Configure Playbook (approval rules + workflows).

Execute Workflows – routing happens via RoleMap + ApprovalMatrix.

🧠 UI Structure
Platform Settings

scss
Copy code
⚙️ Settings
   • Users
   • Roles (RBAC)
   • Business Roles
   • Role Mappings
   • Departments
   • Playbooks
Playbook View (CapEx)

Copy code
📘 CapEx Playbook
   • Workflows
   • Approval Matrix
   • SLAs
   • Notifications
🧩 Incremental Implementation (KISS Plan)
PR	Change	Scope
#1	Add Playbook table + seed CapEx	Backend model
#2	Add playbook_id to ApprovalMatrix & WorkflowTemplate	Migration
#3	Add BusinessRole table	Governance layer
#4	Refactor RoleMap to use BusinessRole	Resolver logic
#5	CapEx workflow uses RoleMap resolver	Integration
#6	Admin UI for BusinessRoles & RoleMap	Frontend
#7	Optional workspace scoping	Enhancement
#8	ApprovalMatrix ↔ RoleMap UX link	Polish

✅ Design Principles
Principle	Description
KISS	Deliver small, reversible PRs
Single Source of Truth	BusinessRoles defined once per account
Dynamic Resolution	Workflows never store user IDs
Loose Coupling	Workflow, ApprovalMatrix, RoleMap independent
Reusability	Same framework for CapEx, HR, Tax, Procurement
Backward Compatible	Legacy CapEx continues to run during migration

🧩 Example Snapshot (GMR)
Entity	Example
Account	GMR Infra
Workspaces	GMR-Airports, GMR-Energy
Departments	R&D, Infra, IT
Playbook	CapEx
BusinessRoles	HOD, SPG, CEO, Finance Manager
RoleMap	HOD (Infra→Neha), SPG (Global→Manish)
ApprovalMatrix	> 20 L → HOD, VP, EVP, CEO
Workflow	CapEx Proposal + Cross Utilization

Summary
Playbook organizes processes,
BusinessRole defines responsibility,
RoleMap assigns people,
ApprovalMatrix defines rules —
together they form a simple, configurable, and scalable governance model for AI Studio workflows.

yaml
Copy code

---
