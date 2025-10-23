# Membership Management - End-to-End Testing Guide

## 🎯 Overview

This guide provides step-by-step instructions for testing the complete membership management system across all 3 membership types.

---

## ✅ What We Built

### Backend (synteraiq-engine)
- **Services**: 3 membership services (Department, Workspace, Account)
- **API Endpoints**: 24 total endpoints
- **Architecture**: Clean (services → repositories)

### Frontend (synteraiq-ui)
- **React Query Hooks**: 12 hooks (4 per membership type)
- **UI Components**: 2 Linear-style dialogs
- **Integration**: Embedded in list pages

---

## 🚀 Testing Plan

### Prerequisites
1. API server running: `http://localhost:8000`
2. UI dev server running: `http://localhost:3000`
3. Test account: `beezops` (or your account slug)
4. Test users created (at least 3-4 users)

---

## Test Suite 1: Department Membership

### 1.1 Navigate to Departments
```
URL: http://localhost:3000/beezops/departments
Expected: List of departments with Users icon in actions
```

### 1.2 Open Members Dialog
```
Action: Click Users icon on any department
Expected:
- Dialog opens with title "Manage Members - {Department Name}"
- Shows existing members in LinearTable
- Has "Add User to Department" section at top
```

### 1.3 Assign User to Department
```
Action:
1. Search for a user in search box
2. Select user from dropdown
3. Choose role (Member, Lead, Coordinator, Viewer)
4. Click "Add" button

Expected:
- User appears in members list immediately
- Toast notification: "User assigned to department successfully"
- Role badge displays correctly
```

### 1.4 Update User Role
```
Action:
1. Find user in members list
2. Click role dropdown next to their badge
3. Select new role

Expected:
- Role updates immediately
- Badge changes to new role
- Toast notification: "User role updated successfully"
```

### 1.5 Remove User
```
Action:
1. Find user in members list
2. Click UserMinus icon (remove button)

Expected:
- User disappears from list
- Toast notification: "User removed from department successfully"
```

### 1.6 Search Members
```
Action:
1. Type in "Search members..." box
2. Verify filtering works

Expected:
- Members list filters as you type
- Shows only matching members
```

---

## Test Suite 2: Workspace Membership

### 2.1 Navigate to Workspaces
```
URL: http://localhost:3000/beezops/workspaces
Expected: List of workspaces with Users icon in actions
```

### 2.2 Open Members Dialog
```
Action: Click Users icon on any workspace
Expected:
- Dialog opens with title "Manage Members - {Workspace Name}"
- Shows existing members in LinearTable
- Has "Add User to Workspace" section at top
```

### 2.3 Assign User to Workspace
```
Action:
1. Search for a user
2. Select user from dropdown
3. Choose status (Active, Invited, Suspended)
4. Click "Add" button

Expected:
- User appears in members list
- Toast notification: "User assigned to workspace successfully"
- Status badge displays correctly
```

### 2.4 Update User Status
```
Action:
1. Find user in members list
2. Click status dropdown next to their badge
3. Select new status

Expected:
- Status updates immediately
- Badge changes color/text
- Toast notification: "User status updated successfully"
```

### 2.5 Remove User
```
Action:
1. Find user in members list
2. Click UserMinus icon

Expected:
- User removed from list
- Toast notification: "User removed from workspace successfully"
```

---

## Test Suite 3: API Endpoints (Manual cURL Testing)

### 3.1 Setup
```bash
# Get auth token
TOKEN=$(curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"your-email@example.com","password":"your-password"}' \
  | jq -r '.access_token')

# Set variables
ACCOUNT_ID="your-account-uuid"
WORKSPACE_ID="your-workspace-uuid"
DEPARTMENT_ID="your-department-uuid"
USER_ID="test-user-uuid"
```

### 3.2 Test Department Membership API
```bash
# Get department members
curl -X GET "http://localhost:8000/api/v1/core/department-memberships/departments/$DEPARTMENT_ID/members" \
  -H "Authorization: Bearer $TOKEN"

# Assign user to department
curl -X POST "http://localhost:8000/api/v1/core/department-memberships/departments/$DEPARTMENT_ID/members" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d "{\"user_id\":\"$USER_ID\",\"department_id\":\"$DEPARTMENT_ID\",\"role\":\"member\"}"

# Update role
curl -X PUT "http://localhost:8000/api/v1/core/department-memberships/departments/$DEPARTMENT_ID/members/$USER_ID" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"role":"lead"}'

# Remove user
curl -X DELETE "http://localhost:8000/api/v1/core/department-memberships/departments/$DEPARTMENT_ID/members/$USER_ID" \
  -H "Authorization: Bearer $TOKEN"
```

### 3.3 Test Workspace Membership API
```bash
# Get workspace members
curl -X GET "http://localhost:8000/api/v1/core/workspace-memberships/workspaces/$WORKSPACE_ID/members" \
  -H "Authorization: Bearer $TOKEN"

# Assign user
curl -X POST "http://localhost:8000/api/v1/core/workspace-memberships/workspaces/$WORKSPACE_ID/members" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d "{\"user_id\":\"$USER_ID\",\"workspace_id\":\"$WORKSPACE_ID\",\"status\":\"active\"}"

# Update status
curl -X PUT "http://localhost:8000/api/v1/core/workspace-memberships/workspaces/$WORKSPACE_ID/members/$USER_ID" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"status":"suspended"}'

# Remove user
curl -X DELETE "http://localhost:8000/api/v1/core/workspace-memberships/workspaces/$WORKSPACE_ID/members/$USER_ID" \
  -H "Authorization: Bearer $TOKEN"
```

### 3.4 Test Account Membership API
```bash
# Get account members
curl -X GET "http://localhost:8000/api/v1/core/account-memberships/accounts/$ACCOUNT_ID/members" \
  -H "Authorization: Bearer $TOKEN"

# Assign user
curl -X POST "http://localhost:8000/api/v1/core/account-memberships/accounts/$ACCOUNT_ID/members" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d "{\"user_id\":\"$USER_ID\",\"account_id\":\"$ACCOUNT_ID\",\"role_hint\":\"member\"}"

# Update role
curl -X PUT "http://localhost:8000/api/v1/core/account-memberships/accounts/$ACCOUNT_ID/members/$USER_ID" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"role_hint":"admin"}'

# Remove user
curl -X DELETE "http://localhost:8000/api/v1/core/account-memberships/accounts/$ACCOUNT_ID/members/$USER_ID" \
  -H "Authorization: Bearer $TOKEN"
```

---

## Test Suite 4: RBAC Integration

### 4.1 Workspace Data Filtering
```
Setup:
1. Create 2 workspaces (WS-A, WS-B)
2. Create 2 users (User-A, User-B)
3. Assign User-A to WS-A only
4. Assign User-B to WS-B only

Test:
1. Login as User-A
2. Navigate to proposals/projects
3. Verify only WS-A data is visible

Expected:
- User-A sees only WS-A data
- User-B sees only WS-B data
- Admin sees all data
```

### 4.2 Department Permissions
```
Setup:
1. Create department "Finance"
2. Create user "Finance-User"
3. Assign Finance-User to Finance dept as "Lead"

Test:
1. Login as Finance-User
2. Check permissions for Finance dept operations

Expected:
- Can manage Finance department
- Can view department members
- Can assign users to Finance department
```

---

## Test Suite 5: Edge Cases

### 5.1 Duplicate Assignment
```
Action:
1. Assign User-X to Department-A
2. Try to assign User-X to Department-A again

Expected:
- Should update existing membership (not create duplicate)
- Or show error message about existing membership
```

### 5.2 Invalid User
```
Action:
1. Try to assign non-existent user

Expected:
- Error toast: "User not found"
- No database changes
```

### 5.3 Invalid Department/Workspace
```
Action:
1. Try to assign user to non-existent department

Expected:
- Error toast: "Department not found"
- No database changes
```

### 5.4 Remove Non-Member
```
Action:
1. Try to remove user who is not a member

Expected:
- Error toast: "User is not a member"
- Or graceful handling
```

---

## Test Suite 6: UI/UX Validation

### 6.1 Linear-Style Compliance
```
Check:
- Dialog size: sm:max-w-[800px] ✅
- Header: pb-4 border-b ✅
- Footer: pt-4 border-t ✅
- Title: text-base font-semibold ✅
- Buttons: h-9 text-sm ✅
- Inputs: h-9 text-sm ✅
- Uses LinearTable ✅
```

### 6.2 Loading States
```
Test:
1. Open members dialog
2. Check for loading indicator while fetching

Expected:
- Shows "Loading members..." message
- No broken UI
```

### 6.3 Empty States
```
Test:
1. Open members dialog for department with no members

Expected:
- Shows empty table state
- "Add User" section still functional
```

### 6.4 Error States
```
Test:
1. Disconnect API server
2. Try to assign user

Expected:
- Error toast with clear message
- UI remains functional
- Can retry after reconnecting
```

---

## 📊 Success Criteria

### Backend
- [ ] All 24 API endpoints respond correctly
- [ ] Proper error messages for invalid inputs
- [ ] Database updates persist correctly
- [ ] Clean architecture compliance (no direct SQL in services)

### Frontend
- [ ] All dialogs open and close correctly
- [ ] Users can be assigned successfully
- [ ] Roles/statuses can be updated
- [ ] Users can be removed
- [ ] Toast notifications work
- [ ] Loading states display properly
- [ ] Error handling works correctly

### RBAC
- [ ] Workspace filtering works correctly
- [ ] Department permissions respected
- [ ] Admin can see all data
- [ ] Regular users see only their data

### Design
- [ ] 100% Linear-style compliance
- [ ] Consistent across all membership types
- [ ] No design violations
- [ ] Responsive and accessible

---

## 🐛 Known Issues (If Any)

_Document any issues found during testing here_

---

## ✅ Sign-off

- [ ] Department Membership - Tested and Working
- [ ] Workspace Membership - Tested and Working
- [ ] Account Membership API - Tested and Working
- [ ] RBAC Integration - Tested and Working
- [ ] UI/UX - Validated and Compliant

**Tested By**: ___________________
**Date**: ___________________
**Version**: 1.0.0

---

## 📞 Support

If you encounter issues:
1. Check API server logs
2. Check browser console for errors
3. Verify database state
4. Review error messages in toast notifications

**API Logs**: `logs/api.log`
**UI Console**: Browser DevTools → Console
**Database**: Check `workspace_memberships`, `department_memberships`, `account_memberships` tables

