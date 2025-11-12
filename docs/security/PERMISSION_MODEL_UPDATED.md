# Permission Model Update - READ Access for All

**Date:** 2025-01-10
**Status:** ✅ IMPLEMENTED
**Design Principle:** "READ permissions are public to all authenticated users"

---

## 🎯 Permission Philosophy

### Core Principle
**All authenticated users can VIEW (READ) everything. Only ACTIONS require specific permissions.**

This design:
- ✅ Promotes transparency and collaboration
- ✅ Allows all team members to see the full picture
- ✅ Prevents confusion from hidden information
- ✅ Simplifies permission management
- ✅ Focuses security on actual modifications, not visibility

---

## 🔓 What Changed

### BEFORE (Old Model)
Users needed specific READ permissions to:
- View Business Roles page
- View Approval Matrices
- View Budget data
- View Proposals
- View Approvals
- View AOP Projects
- View Departments

❌ **Problem:** SPG members couldn't see approval workflows, causing confusion

### AFTER (New Model)
**ALL authenticated users can view ALL pages:**
- ✅ Business Roles - everyone can see roles and assignments
- ✅ Approval Matrices - everyone can see approval workflows
- ✅ Budget - everyone can see budget allocations
- ✅ Proposals - everyone can see all proposals
- ✅ Approvals - everyone can see approval queue
- ✅ AOP Projects - everyone can see project data
- ✅ Departments - everyone can see department structure

**ONLY actions require permissions:**
- 🔒 Create - requires CREATE permission
- 🔒 Edit - requires UPDATE permission
- 🔒 Delete - requires DELETE permission
- 🔒 Approve - requires APPROVE permission

---

## 📋 Updated Permission Matrix

| Page/Feature | View Access | Create | Edit | Delete | Special Actions |
|-------------|-------------|--------|------|--------|----------------|
| **Business Roles** | 🌍 All Users | `core.business_role.create` | `core.business_role.update` | `core.business_role.delete` | - |
| **Approval Matrices** | 🌍 All Users | `capex.approval_matrix.create` | `capex.approval_matrix.update` | `capex.approval_matrix.delete` | - |
| **Budget** | 🌍 All Users | `budget.allocation.create` | `budget.allocation.update` | `budget.allocation.delete` | `budget.allocation.approve` |
| **Proposals** | 🌍 All Users | `capex.proposal.create` | `capex.proposal.update` | `capex.proposal.delete` | `capex.proposal.submit` |
| **Approvals** | 🌍 All Users | - | - | - | `capex.approval.approve` |
| **AOP Projects** | 🌍 All Users | - | - | - | `capex.project.upload` |
| **Departments** | 🌍 All Users | `department.create` | `department.update` | `department.delete` | - |
| **Users** | 🌍 All Users | `user.create` | `user.update` | `user.delete` | - |
| **Platform Roles** | 🌍 All Users | `role.create` | `role.update` | `role.delete` | `role.assign` |

🌍 = Public to all authenticated users

---

## 🎭 User Experience by Role

### SPG Member (anand.krishnan@gmrgroup.in)
**Permission:** `capex.approval.approve`

**Can VIEW:**
- ✅ All proposals and their details
- ✅ All approval workflows and chains
- ✅ Budget allocations and spending
- ✅ Business roles and assignments
- ✅ All AOP projects
- ✅ Complete approval queue

**Can DO:**
- ✅ Approve/Reject proposals assigned to SPG role
- ❌ Cannot create proposals
- ❌ Cannot edit approval matrices
- ❌ Cannot manage business roles
- ❌ Cannot upload AOP

**Navigation:**
- ✅ See ALL tabs in playbook navigation
- ✅ Navigate to any page
- 🔘 Action buttons hidden based on permissions

### Initiator/Employee (rajesh.menon@gmrgroup.in)
**Permission:** `capex.proposal.create`, `capex.proposal.update`

**Can VIEW:**
- ✅ All proposals (including others' proposals)
- ✅ Approval status of all proposals
- ✅ Budget availability
- ✅ Approval workflows

**Can DO:**
- ✅ Create new proposals
- ✅ Edit own proposals (before submission)
- ✅ Submit proposals for approval
- ❌ Cannot approve proposals
- ❌ Cannot manage approval chains

### VP/GM/HOD Approver
**Permissions:** `capex.approval.approve` + role-specific

**Can VIEW:**
- ✅ Everything (same as all users)
- ✅ Full transparency into organization spending

**Can DO:**
- ✅ Approve/Reject proposals at their level
- ✅ See complete approval chain and history
- ❌ Cannot modify workflows (unless RBAC admin)

### RBAC Administrator (admin.rbac@gmrgroup.in)
**Permissions:** `core.business_role.*`, `role.*`, `user.*`

**Can VIEW:**
- ✅ Everything (same as all users)

**Can DO:**
- ✅ Create/Edit/Delete Business Roles
- ✅ Create/Edit/Delete Platform Roles
- ✅ Assign users to roles
- ✅ Manage permissions
- ❌ Cannot approve proposals (unless also an approver)
- ❌ Cannot create proposals (unless also an initiator)

### System Admin (roja.rani@gmrgroup.in)
**Permission:** `system.admin` (grants ALL permissions)

**Can VIEW:**
- ✅ Everything

**Can DO:**
- ✅ EVERYTHING - full access to all actions

---

## 🔧 Implementation Details

### Views Changed (Removed READ Protection)

1. **Business Roles**
   - File: `BusinessRolesIQView.tsx`
   - Change: Removed `exportWithPermissions` wrapper
   - Now: Direct export, action buttons still protected

2. **Approval Matrices**
   - File: `ApprovalMatricesIQView.tsx`
   - Change: Removed `exportWithPermissions` wrapper
   - Now: Direct export, Create/Edit/Delete buttons protected

3. **Budget**
   - File: `BudgetView.tsx`
   - Change: Removed `exportWithPermissions` wrapper
   - Now: Direct export, modify actions protected

4. **Approvals**
   - File: `ApprovalsListView.tsx`
   - Change: Removed `CAPEX_APPROVAL.READ` requirement
   - Now: All can view, only approve action requires permission

5. **Proposals**
   - File: `ProposalsListView.tsx`
   - Change: Removed `CAPEX_PROPOSAL.READ` requirement
   - Now: All can view, create/edit protected separately

6. **AOP Projects**
   - Files: `AopMergedView.tsx`, `AopListView.tsx`
   - Change: Removed `CAPEX_PROJECT.READ` requirement
   - Now: All can view, upload action requires permission

7. **Departments**
   - File: `DepartmentsIQView.tsx`
   - Change: Removed `DEPARTMENT.READ` requirement
   - Now: All can view, actions protected

### Navigation Updated

**File:** `playbook-navigation-v2.ts`
- Removed all `requiredPermissions` from navigation tabs
- All tabs now visible to all authenticated users
- Comments added explaining READ access policy

**File:** `PlaybookIQPanelView.tsx`
- Removed permission filtering logic
- All tabs displayed to all users
- Cleaner, simpler navigation code

**File:** `useNavItems.ts`
- Removed permission requirement from Business Roles nav item
- Now accessible to all authenticated users

---

## ✅ Security Maintained

### Backend Protection (Still Active)
All backend API endpoints enforce CREATE/UPDATE/DELETE permissions:

```python
# Business Roles
POST /core/business-roles → core.business_role.create ✅
PUT /core/business-roles/{id} → core.business_role.update ✅
DELETE /core/business-roles/{id} → core.business_role.delete ✅
GET /core/business-roles → No permission (public to authenticated) ✅

# Approval Matrices
POST /playbooks/{slug}/approval-matrices → capex.approval_matrix.create ✅
PUT /playbooks/{slug}/approval-matrices/{id} → capex.approval_matrix.update ✅
DELETE /playbooks/{slug}/approval-matrices/{id} → capex.approval_matrix.delete ✅
GET /playbooks/{slug}/approval-matrices → No permission ✅

# Etc...
```

### Frontend Protection (Still Active)
Action buttons conditionally rendered based on permissions:

```typescript
// Example: Business Roles
const { hasPermissions } = usePermissions();
const canCreate = hasPermissions('core.business_role.create');
const canUpdate = hasPermissions('core.business_role.update');
const canDelete = hasPermissions('core.business_role.delete');

// Only show buttons if user has permission
{canCreate && <CreateButton />}
{canUpdate && <EditButton />}
{canDelete && <DeleteButton />}
```

---

## 🧪 Testing Scenarios

### Test 1: SPG Member Views Everything
**User:** anand.krishnan@gmrgroup.in
**Permission:** `capex.approval.approve`

✅ **Expected:**
- Can navigate to all pages
- Can see all data (proposals, budgets, roles, etc.)
- Can ONLY see "Approve/Reject" buttons on assigned approvals
- Cannot see Create/Edit/Delete buttons on any page

### Test 2: Initiator Creates Proposal
**User:** rajesh.menon@gmrgroup.in
**Permission:** `capex.proposal.create`, `capex.proposal.update`

✅ **Expected:**
- Can view all proposals (including others')
- Can see "Create Proposal" button
- Can edit own proposals (before submission)
- Cannot see "Approve" button
- Cannot see approval matrix edit buttons

### Test 3: Viewer/Auditor
**User:** auditor@gmrgroup.in
**Permission:** None (or minimal read-only)

✅ **Expected:**
- Can view all pages and data
- Cannot see ANY action buttons
- Pure read-only access
- Complete transparency for audit purposes

---

## 📖 Documentation References

**Backend Permissions:**
- `/core_platform/configuration/permissions.json` - Line 3: "removed READ permissions (public to authenticated users)"

**Testing Guide:**
- `/docs/testing/CROSS_UTILIZATION_TESTING_GUIDE.md` - All test users and credentials

**RBAC Planning:**
- `/docs/rbac/PERMISSION_CLEANUP_PLAN.md` - Permission structure and philosophy

---

## 🎉 Benefits Achieved

1. **Transparency:** Everyone can see the full picture
2. **Collaboration:** Teams can discuss proposals they can all see
3. **Auditability:** Complete visibility for compliance and audits
4. **Simplicity:** Fewer permission checks, cleaner code
5. **Trust:** Organization operates on transparency, not secrecy
6. **Context:** Users understand workflows even if they can't modify them
7. **Learning:** New users can explore and learn the system

---

## 🚨 Important Notes

### What READ Access Means
- ✅ View lists and details
- ✅ See data and information
- ✅ Navigate through pages
- ✅ Understand workflows and processes
- ❌ Does NOT allow modifications
- ❌ Does NOT grant action permissions
- ❌ Does NOT expose sensitive authentication tokens

### Privacy Considerations
This model assumes:
- Proposals and budgets are organizational data (not personal data)
- Business roles and assignments are public knowledge
- Approval workflows are transparent processes
- Users trust all authenticated users are legitimate employees

If your organization requires data segregation:
- Use workspace-level separation (already implemented)
- Use department-level filtering (can be added to queries)
- Do NOT re-add READ permissions (breaks the model)

---

## 📞 Support

**Questions?**
- Check: `/docs/security/PERMISSION_PROTECTION_SUMMARY.md`
- Review: Backend permissions at `/core_platform/configuration/permissions.json`
- Test with: Users from `/docs/testing/CROSS_UTILIZATION_TESTING_GUIDE.md`

**All test users password:** `Test@1234`
