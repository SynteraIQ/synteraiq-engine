# SynteraIQ Engine Documentation

This directory contains comprehensive documentation for the SynteraIQ Engine architecture and planning.

---

## 📁 Documentation Structure

### `/architecture` - System Architecture
Complete architectural documentation for the platform:

#### Core Architecture
- **[ENTITY_ASSOCIATIONS.md](./architecture/ENTITY_ASSOCIATIONS.md)** - How entities are linked (account_id, workspace_id, playbook_id, department_id)
- **[PLAYBOOK_ARCHITECTURE.md](./architecture/PLAYBOOK_ARCHITECTURE.md)** - Complete Playbook system architecture
- **[WORKSPACE_VS_DEPARTMENT.md](./architecture/WORKSPACE_VS_DEPARTMENT.md)** - Distinction between Workspaces (data isolation) and Departments (budget tracking)

#### Access Control & Security
- **[ROLES_AT_ACCOUNT_LEVEL.md](./architecture/ROLES_AT_ACCOUNT_LEVEL.md)** - Roles and users are at Account level (not workspace)
- **[RESOURCE_ACCESS_CONTROL.md](./architecture/RESOURCE_ACCESS_CONTROL.md)** - Resource-Level Access Control (RLAC) - which resources can user access
- **[USER_MEMBERSHIP_MODEL.md](./architecture/USER_MEMBERSHIP_MODEL.md)** - User membership tables (Account, Workspace, Department)

#### Deployment Models
- **[SIMPLIFIED_DEPLOYMENT_MODELS.md](./architecture/SIMPLIFIED_DEPLOYMENT_MODELS.md)** - 3 deployment models: Solo → Growing → Enterprise

### `/planning` - Implementation Plans
Planning documents and implementation roadmaps:

- **[RBAC_DATA_ISOLATION_PLAN.md](./planning/RBAC_DATA_ISOLATION_PLAN.md)** - RBAC implementation plan with data isolation
- **[RBAC_STATUS.md](./planning/RBAC_STATUS.md)** - Current RBAC status and what needs to be added
- **[ORG_UNITS_IMPLEMENTATION_PLAN.md](./planning/ORG_UNITS_IMPLEMENTATION_PLAN.md)** - Organization units implementation plan

---

## 🎯 Quick Reference

### Key Concepts

#### 1. **Account** (Tenant)
- Top-level isolation boundary
- Each customer = 1 account
- Users and Roles are at Account level

#### 2. **Workspace** (Data Isolation)
- Subdivides data within an account
- User must have workspace membership to see data
- Enables playbooks (CapEx, Budget, Field Ops)

#### 3. **Department** (Optional)
- Budget tracking and ownership
- Knowledge organization
- Does NOT control data access

#### 4. **Playbook** (Business Process)
- Business process definition (CapEx, Budget, Field Ops)
- Enabled per workspace
- Contains workflows, templates, documents

#### 5. **Roles** (Account-Level)
- Defined at Account level
- User gets roles via `user_roles` table
- Roles grant:
  - Permissions (RBAC - what actions?)
  - Resource Access (RLAC - which resources?)

---

## 🔐 Access Control Model

### Two-Layer Access Control

#### Layer 1: RBAC (Role-Based Access Control)
**What actions can user perform?**
- Permissions: `capex.proposals.create`, `budget.allocations.update`, etc.
- Assigned via Roles at Account level

#### Layer 2: RLAC (Resource-Level Access Control)
**Which resources can user access?**
- Playbook Access: Which playbooks?
- Department Access: Which departments?
- Workflow Access: Which workflows?
- Template Access: Which templates?
- Document Category Access: Which document categories?

### Access Check Flow
```
1. User has Account membership? → Tenant access
2. User has Workspace membership? → Data access
3. User has Role with Permission? → Action allowed
4. User has Resource Access? → Resource accessible
```

---

## 📊 Database Schema Overview

### User & Membership Tables
```sql
users                       -- Global user identity
├── account_memberships     -- User → Account (tenant)
│   └── user_roles          -- User → Role (at account level)
│       └── roles           -- Account-scoped roles
│           ├── role_permissions      -- Role → Permissions (RBAC)
│           └── role_resource_access  -- Role → Resources (RLAC)
├── workspace_memberships   -- User → Workspace (data access)
└── department_memberships  -- User → Department (optional)
```

### Entity Associations
Every playbook entity has:
- `account_id` (required) - Tenant boundary
- `workspace_id` (optional) - Data isolation (NULL = account-level)
- `playbook_id` (required) - Business process
- `department_id` (optional) - Budget tracking (NULL = no dept)

---

## 🚀 Deployment Models

### Model 1: Solo User / Small Business
- ✅ Account + User
- ❌ No workspaces (use default)
- ❌ No departments
- Perfect for: Freelancers, consultants, small startups

### Model 2: Growing Company
- ✅ Account + User + Workspaces
- ❌ No departments yet
- Perfect for: Mid-size companies needing team isolation

### Model 3: Enterprise
- ✅ Account + User + Workspaces + Departments
- Perfect for: Large orgs with formal budget process

---

## 📖 Reading Order

### New to SynteraIQ?
1. Start with [PLAYBOOK_ARCHITECTURE.md](./architecture/PLAYBOOK_ARCHITECTURE.md) - Understand the core concept
2. Read [WORKSPACE_VS_DEPARTMENT.md](./architecture/WORKSPACE_VS_DEPARTMENT.md) - Understand data organization
3. Read [SIMPLIFIED_DEPLOYMENT_MODELS.md](./architecture/SIMPLIFIED_DEPLOYMENT_MODELS.md) - See how it scales

### Implementing Access Control?
1. Read [ROLES_AT_ACCOUNT_LEVEL.md](./architecture/ROLES_AT_ACCOUNT_LEVEL.md) - Understand where roles live
2. Read [USER_MEMBERSHIP_MODEL.md](./architecture/USER_MEMBERSHIP_MODEL.md) - Understand user memberships
3. Read [RESOURCE_ACCESS_CONTROL.md](./architecture/RESOURCE_ACCESS_CONTROL.md) - Implement resource-level access
4. Check [RBAC_STATUS.md](./planning/RBAC_STATUS.md) - See what needs to be implemented

### Understanding Entities?
1. Read [ENTITY_ASSOCIATIONS.md](./architecture/ENTITY_ASSOCIATIONS.md) - Understand entity relationships
2. Review specific playbook documentation

---

## 🎯 Design Principles

### 1. Progressive Complexity
- Start simple (Solo user)
- Grow as needed (Add workspaces)
- Scale to enterprise (Add departments)
- No breaking changes

### 2. Clear Separation of Concerns
- **Account** = Tenant boundary
- **Workspace** = Data isolation
- **Department** = Budget tracking (optional)
- **Playbook** = Business process
- **Role** = Permissions + Resource access

### 3. Flexibility
- Workspace is optional (can be NULL for account-level data)
- Department is optional (can be NULL for no budget tracking)
- Feature flags control UI visibility
- Works for 1 user OR 10,000+ users

### 4. Industry Standards
- Follows Linear (workspace switching, account-level roles)
- Follows GitHub (org-level permissions)
- Follows Slack (workspace-based data isolation)

---

## 🛠️ Implementation Status

See [RBAC_STATUS.md](./planning/RBAC_STATUS.md) for current implementation status and roadmap.

---

## 📝 Contributing

When adding new documentation:
- Place architecture docs in `/architecture`
- Place planning docs in `/planning`
- Update this README with links
- Use clear, descriptive filenames
- Include examples and diagrams

---

## ✅ Summary

**SynteraIQ** is a multi-tenant, playbook-driven platform with:
- ✅ Account-level roles and users
- ✅ Workspace-based data isolation
- ✅ Optional department-based budget tracking
- ✅ Two-layer access control (RBAC + RLAC)
- ✅ Progressive complexity (Solo → Enterprise)
- ✅ Industry-standard architecture

Perfect for SaaS applications that need to scale from 1 user to 10,000+ users! 🚀

